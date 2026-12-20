import asyncio
import json
import logging
import time
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.core.config import settings
from app.models.interview import Interview
from app.models.interview_message import InterviewMessage
from app.models.resume import Resume
from app.modules.interview.repository import interview_repository
from app.modules.interview.voice import is_voice, is_realtime, voice_state
from app.infrastructure.ai.realtime import voice_available
from app.models.weakness_stat import WeaknessContribution
from app.modules.interview.review_data import attach_candidate_sources, parse_ready_report
from app.modules.interview.voice_review import attach_voice_reviews
from app.modules.resume.repository import resume_repository
from app.infrastructure.ai.service import AIService
from app.modules.interview.evaluation import evaluation_service
from app.modules.report.service import interview_report_service
from app.modules.interview.gap_service import (
    empty_gap_analysis,
    interview_gap_service,
    normalize_job_description,
)
from app.infrastructure.database.engine import get_session_local
from app.infrastructure.database.session import transaction
from app.shared.exceptions.http import APIException, NotFoundError, ValidationError
from app.shared.utils.utils import safe_parse_json

logger = logging.getLogger(__name__)

# LangGraph 面试状态机（模块级单例，已挂载节点级可观测性）
from app.modules.interview.graph.interview_graph import interview_graph


_STREAM_SENTINEL = object()
_BACKGROUND_ANSWER_TASKS: set[asyncio.Task] = set()


class _SSEChunkQueue:
    """Route graph chunks to an SSE observer; discard future chunks after disconnect."""

    def __init__(self, event_queue: asyncio.Queue):
        self._event_queue = event_queue
        self.connected = True

    async def put(self, content: str) -> None:
        if self.connected:
            self._event_queue.put_nowait({"type": "chunk", "content": content})

    def disconnect(self) -> None:
        self.connected = False
        while True:
            try:
                self._event_queue.get_nowait()
            except asyncio.QueueEmpty:
                break


class InterviewService:

    @staticmethod
    def _normalize_questions(
        questions: Any, expected_count: int | None = None
    ) -> List[Dict[str, Any]]:
        """校验题目列表，并按面试约定统一题目数量。"""
        if not isinstance(questions, list) or not questions:
            raise ValidationError(message="题目生成失败，请重试")

        if expected_count is not None and len(questions) < expected_count:
            raise ValidationError(message="题目生成失败，请重试")

        normalized = []
        selected = questions[:expected_count] if expected_count is not None else questions
        for index, item in enumerate(selected):
            if isinstance(item, dict):
                question = item.get("question")
                normalized_item = dict(item)
                normalized_item.pop("_voice", None)
                normalized_item.pop("_probe", None)
                normalized_item.pop("_voice_cues", None)
            else:
                question = item
                normalized_item = {"index": index}
            if not isinstance(question, str) or not question.strip():
                raise ValidationError(message="题目生成失败，请重试")
            normalized_item["question"] = question.strip()
            normalized.append(normalized_item)
        return normalized

    @staticmethod
    async def _split_realtime_questions(questions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """拆开复合题，并通过来源索引保证每道原题至少保留一个主问题。"""
        source = [item.get("question", "") for item in questions]
        messages = [
            {"role": "system", "content": (
                "你负责整理实时语音面试主问题。对输入中的每一道题分别处理，只把一句中包含多个独立提问或多个必须分别回答的考察点拆成多道题；"
                "本来就是一个完整问题的内容保持原样。不得删减、合并、改换考察点或新增问题。"
                "必须为每个输入 index 返回且仅返回一个分组，每组 questions 至少包含一道题。"
                "输出 JSON 对象，格式为 {\"items\":[{\"index\":0,\"questions\":[\"问题一\",\"问题二\"]}]}，仅输出 JSON。"
            )},
            {"role": "user", "content": json.dumps({"题目": source}, ensure_ascii=False)},
        ]
        try:
            result = await asyncio.wait_for(
                AIService._chat(messages, temperature=0.1, max_tokens=4096), timeout=20
            )
            parsed = AIService._extract_json(result) if isinstance(result, str) else result
            groups = parsed.get("items") if isinstance(parsed, dict) else None
            if not isinstance(groups, list) or len(groups) != len(questions):
                raise ValueError("question groups incomplete")
            by_index = {item.get("index"): item.get("questions") for item in groups
                        if isinstance(item, dict) and isinstance(item.get("index"), int)}
            if set(by_index) != set(range(len(questions))):
                raise ValueError("question source index missing")
            normalized = []
            for index, original in enumerate(questions):
                parts = by_index[index]
                if (not isinstance(parts, list) or not parts or len(parts) > 5
                        or any(not isinstance(part, str) or not part.strip() for part in parts)):
                    raise ValueError("question group empty")
                for part_index, part in enumerate(parts):
                    item = {key: value for key, value in original.items() if key != "question"}
                    item["question"] = part.strip()
                    item["index"] = len(normalized)
                    normalized.append(item)
            return normalized
        except Exception as exc:
            logger.warning("实时面试题拆解失败或题目覆盖不完整，保留原题: %s", type(exc).__name__)
            return questions

    @staticmethod
    async def _persist_new_interview(
        db: AsyncSession,
        interview: Interview,
        first_question: str,
    ) -> None:
        """面试记录与首题消息在同一个事务里落库。

        此前是两次 commit（先建面试记录刷新出主键，再写首题消息）。两次之间进程若中断
        —— 部署重启、内存不足被 kill（服务器只有 1.6Gi 内存）—— 就会留下上面那种孤儿面试。
        """
        async with transaction(db):
            db.add(interview)
            # flush 而非 commit：先拿到自增主键给首题消息用，但事务不结束
            await db.flush()
            db.add(
                InterviewMessage(
                    interview_id=interview.id,
                    role="interviewer",
                    content=first_question,
                    question_index=0,
                )
            )

    @staticmethod
    async def _assert_concurrent_limit(db: AsyncSession, user_id: int) -> None:
        """限制单个用户「同时进行中」的面试数量。

        必须在调用 AI 生成题目之前检查：否则每次超限请求都会先白花一次 LLM 调用，
        然后才把请求拒掉。用户放弃的面试会一直停在 in_progress，所以提示里要给出去路
        （完成它，或从列表里删掉）。
        """
        count = await interview_repository.count_in_progress(db, user_id)
        if count >= settings.MAX_CONCURRENT_INTERVIEWS:
            raise ValidationError(
                message=(
                    f"同时进行的面试最多 {settings.MAX_CONCURRENT_INTERVIEWS} 场，"
                    "请先完成或删除已有的面试"
                )
            )

    @staticmethod
    async def start_interview(
        db: AsyncSession,
        user_id: int,
        resume_id: int,
        target_position: str,
        difficulty: str,
        total_questions: int,
        job_description: str | None = None,
        mode: str = "text",
        realtime: bool = False,
    ) -> Dict:
        """开始新的面试会话"""
        # 验证简历是否存在且已解析
        resume = await resume_repository.get_by_id_for_user(db, resume_id, user_id)

        if not resume:
            raise NotFoundError(message="简历不存在")
        if resume.status != "completed":
            raise ValidationError(message="简历尚未解析完成")

        parsed_resume = safe_parse_json(resume.parsed_content, {})

        # 并发上限：放在 AI 出题之前，避免超限请求白花一次 LLM 调用
        await InterviewService._assert_concurrent_limit(db, user_id)
        if realtime and (mode != "voice" or not await voice_available(db)):
            raise ValidationError(message="实时语音服务暂不可用，请重新选择面试方式")

        normalized_job_description = normalize_job_description(job_description)
        scoring_rubric = await evaluation_service.get_current_rubric()
        gap_analysis_status, gap_analysis = await interview_gap_service.analyze(
            parsed_resume=parsed_resume,
            target_position=target_position,
            job_description=normalized_job_description,
        )

        # 通过 AI 生成面试题目
        questions = await AIService.generate_questions(
            parsed_resume=parsed_resume,
            target_position=target_position,
            difficulty=difficulty,
            count=total_questions,
            gap_analysis=gap_analysis,
        )

        # 先校验所有题目并统一数量，再建记录，避免坏题卡住流程或题数不一致。
        questions = InterviewService._normalize_questions(questions, total_questions)
        if realtime:
            questions = await InterviewService._split_realtime_questions(questions)
        if mode == "voice":
            questions[0]["_voice"] = {"revision": 0}
            if realtime:
                questions[0]["_voice"]["realtime"] = True
            for index, question in enumerate(questions):
                question["index"] = index
        first_question = questions[0]["question"]

        # 创建面试记录（与首题消息同事务落库）
        interview = Interview(
            user_id=user_id,
            resume_id=resume_id,
            target_position=target_position,
            job_description=normalized_job_description or None,
            gap_analysis=gap_analysis,
            gap_analysis_status=gap_analysis_status,
            scoring_rubric_version=scoring_rubric["version"],
            scoring_rubric=scoring_rubric,
            difficulty=difficulty,
            total_questions=len(questions),
            current_question_index=0,
            questions_data=questions,
            status="in_progress"
        )
        await InterviewService._persist_new_interview(db, interview, first_question)

        return {
            "interview_id": interview.id,
            "first_question": first_question,
            "question_index": 0,
            "total_questions": len(questions),
            "gap_analysis_status": gap_analysis_status,
            "gap_analysis": gap_analysis,
        }

    @staticmethod
    async def get_gap_analysis(
        db: AsyncSession, user_id: int, interview_id: int
    ) -> Dict[str, Any]:
        """读取当前用户面试的岗位差距分析。"""
        interview = await interview_repository.get_by_id_for_user(db, interview_id, user_id)
        if not interview:
            raise NotFoundError(message="面试记录不存在")
        return {
            "interview_id": interview.id,
            "status": interview.gap_analysis_status or "not_requested",
            "has_job_description": bool(interview.job_description),
            "analysis": interview.gap_analysis or empty_gap_analysis(),
        }

    @staticmethod
    async def submit_answer(
        db: AsyncSession,
        user_id: int,
        interview_id: int,
        answer: str
    ) -> Dict:
        """提交当前题目的回答并获取 AI 评估（通过 LangGraph 执行）"""
        # 前置校验
        query = select(Interview).where(
            Interview.id == interview_id,
            Interview.user_id == user_id
        )
        result = await db.execute(query)
        interview = result.scalar_one_or_none()

        if not interview:
            raise NotFoundError(message="面试记录不存在")
        if is_voice(interview):
            raise ValidationError(message="请在沉浸式面试间作答")
        duplicate = await InterviewService._get_duplicate_submission_result(db, interview, answer)
        if duplicate:
            return duplicate
        if interview.status == "completed":
            raise ValidationError(message="面试已结束")

        # 同题并发去重：先抢锁，抢不到等先行请求落库后按幂等返回（主规范 §6.2，不重复调用模型）
        question_index = interview.current_question_index or 0
        lock_token, duplicate = await InterviewService._acquire_or_wait_duplicate(
            db, interview, answer, question_index
        )
        if duplicate:
            return duplicate
        if lock_token is None:
            raise ValidationError(message="本题评估仍在进行中，请稍候再试")

        # v2 隔离新节点名称与旧 Redis Checkpoint，避免恢复到已重命名的节点 ID。
        # 同题幂等仍由入口校验与 persist_interview_turn_node 的数据库唯一约束共同保证。
        thread_id = f"iv:v2:{interview_id}:{question_index}"
        lock_lost = asyncio.Event()
        owner_task = asyncio.current_task()
        lock_heartbeat = asyncio.create_task(
            InterviewService._keep_answer_lock_alive(
                interview_id, question_index, lock_token, owner_task, lock_lost
            )
        )

        answer_message_id = None
        try:
            answer_message_id = await InterviewService._persist_pending_answer(
                db, user_id, interview_id, question_index, answer
            )
            # 执行图；图只更新这条已确认保存的候选人消息，不再等评估后才首次落库。
            graph_result = await interview_graph.ainvoke({
                "interview_id": interview_id,
                "user_id": user_id,
                "answer": answer,
                "answer_message_id": answer_message_id,
                # 以下字段由 load_context 节点填充
                "current_question": "",
                "parsed_resume": {},
                "chat_history": [],
                "history_summary": None,
                "questions": [],
                "current_index": 0,
                "target_position": "",
                "resume_id": None,
                "experience_id": None,
                "scoring_rubric": {},
                "question_metadata": {},
                # 以下字段由 evaluate / determine_next_step 节点填充
                "evaluation": {},
                "score": 0.0,
                "feedback": "",
                "skip_type": None,
                "next_question": None,
                "is_finished": False,
                "overall_score": 0.0,
                "error": None,
                "result": {},
            }, context={"db": db, "chunk_queue": None}, config={"configurable": {"thread_id": thread_id}})

            result = graph_result["result"]
            if result.get("error"):
                if result["error"] == "面试记录不存在":
                    raise NotFoundError(message=result["error"])
                raise ValidationError(message=result["error"])
            return result
        except asyncio.CancelledError as exc:
            if answer_message_id is not None:
                await InterviewService._mark_initial_evaluation_failed(
                    interview_id, answer_message_id, "评估任务已中断，请重新评估已保存的回答"
                )
            if lock_lost.is_set():
                raise APIException(status_code=503, message="评估锁已失效，请重试") from exc
            raise
        except Exception as exc:
            if answer_message_id is not None:
                await InterviewService._mark_initial_evaluation_failed(
                    interview_id, answer_message_id, str(exc)
                )
            raise
        finally:
            lock_heartbeat.cancel()
            await asyncio.gather(lock_heartbeat, return_exceptions=True)
            await InterviewService._release_answer_lock(interview_id, question_index, lock_token)

    @staticmethod
    async def submit_answer_stream(
        db: AsyncSession,
        user_id: int,
        interview_id: int,
        answer: str
    ):
        """流式提交回答 - 通过 LangGraph + asyncio.Queue 实现实时 token 流"""
        # 前置校验
        query = select(Interview).where(
            Interview.id == interview_id,
            Interview.user_id == user_id
        )
        result = await db.execute(query)
        interview = result.scalar_one_or_none()

        if not interview:
            yield f"data: {json.dumps({'type': 'error', 'content': '面试记录不存在'})}\n\n"
            return
        if is_voice(interview):
            yield f"data: {json.dumps({'type': 'error', 'content': '请在沉浸式面试间作答'})}\n\n"
            return
        duplicate = await InterviewService._get_duplicate_submission_result(db, interview, answer)
        if duplicate:
            event_type = "accepted" if duplicate.get("accepted") else "done"
            yield f"data: {json.dumps({'type': event_type, **duplicate}, ensure_ascii=False)}\n\n"
            return
        if interview.status == "completed":
            yield f"data: {json.dumps({'type': 'error', 'content': '面试已结束'})}\n\n"
            return

        # 同题并发去重（主规范 §6.2）：抢锁进图，抢不到等先行请求落库后按幂等返回
        question_index = interview.current_question_index or 0
        try:
            lock_token, duplicate = await InterviewService._acquire_or_wait_duplicate(
                db, interview, answer, question_index
            )
        except APIException as exc:
            yield f"data: {json.dumps({'type': 'error', 'content': exc.detail}, ensure_ascii=False)}\n\n"
            return
        if duplicate:
            event_type = "accepted" if duplicate.get("accepted") else "done"
            yield f"data: {json.dumps({'type': event_type, **duplicate}, ensure_ascii=False)}\n\n"
            return
        if lock_token is None:
            yield f"data: {json.dumps({'type': 'error', 'content': '本题评估仍在进行中，请稍候再试'}, ensure_ascii=False)}\n\n"
            return

        # 与非流式入口使用同一版本空间，隔离旧 Redis Checkpoint。
        thread_id = f"iv:v2:{interview_id}:{question_index}"
        event_queue = asyncio.Queue()
        chunk_queue = _SSEChunkQueue(event_queue)
        graph_input = {
            "interview_id": interview_id,
            "user_id": user_id,
            "answer": answer,
            "answer_message_id": None,
            "current_question": "",
            "parsed_resume": {},
            "chat_history": [],
            "history_summary": None,
            "questions": [],
            "current_index": 0,
            "target_position": "",
            "resume_id": None,
            "experience_id": None,
            "scoring_rubric": {},
            "question_metadata": {},
            "evaluation": {},
            "score": 0.0,
            "feed_type": None,
            "nexback": "",
            "skipt_question": None,
            "is_finished": False,
            "overall_score": 0.0,
            "error": None,
            "result": {},
        }

        async def _run_answer_evaluation():
            """Own the graph, its DB session, and the answer lock beyond the SSE lifetime."""
            lock_lost = asyncio.Event()
            owner_task = asyncio.current_task()
            lock_heartbeat = asyncio.create_task(
                InterviewService._keep_answer_lock_alive(
                    interview_id, question_index, lock_token, owner_task, lock_lost
                )
            )
            answer_message_id = None
            try:
                async with get_session_local()() as task_db:
                    answer_message_id = await InterviewService._persist_pending_answer(
                        task_db, user_id, interview_id, question_index, answer
                    )
                    graph_input["answer_message_id"] = answer_message_id
                    if chunk_queue.connected:
                        event_queue.put_nowait({
                            "type": "accepted",
                            "message_id": answer_message_id,
                            "question_index": question_index,
                            "evaluation": {"status": "pending", "stage": "initial_evaluation"},
                        })
                    graph_result = await interview_graph.ainvoke(
                        graph_input,
                        context={"db": task_db, "chunk_queue": chunk_queue},
                        config={"configurable": {"thread_id": thread_id}},
                    )

                result = graph_result.get("result", {}) or {}
                if result.get("error"):
                    await InterviewService._mark_initial_evaluation_failed(
                        interview_id, answer_message_id, result["error"]
                    )
                    if chunk_queue.connected:
                        event_queue.put_nowait({"type": "error", "content": result["error"]})
                elif chunk_queue.connected:
                    event_queue.put_nowait({"type": "done", **result})
            except asyncio.CancelledError:
                if answer_message_id is not None:
                    await InterviewService._mark_initial_evaluation_failed(
                        interview_id, answer_message_id,
                        "评估锁已失效，已保存的回答可重新评估",
                    )
                if lock_lost.is_set():
                    if chunk_queue.connected:
                        event_queue.put_nowait({"type": "error", "content": "评估锁已失效，请重试"})
                else:
                    raise
            except Exception as e:
                if answer_message_id is not None:
                    await InterviewService._mark_initial_evaluation_failed(
                        interview_id, answer_message_id, str(e)
                    )
                logger.error(f"[submit_answer_stream] 流式执行异常: {e}", exc_info=True)
                if chunk_queue.connected:
                    event_queue.put_nowait({
                        "type": "error",
                        "content": "评估服务暂时不可用，请稍后重试。",
                    })
            finally:
                lock_heartbeat.cancel()
                await asyncio.gather(lock_heartbeat, return_exceptions=True)
                await InterviewService._release_answer_lock(
                    interview_id, question_index, lock_token
                )
                event_queue.put_nowait(_STREAM_SENTINEL)

        # 保留强引用直到任务完成；客户端断开不会取消图或释放评估锁。
        graph_task = asyncio.create_task(_run_answer_evaluation())
        _BACKGROUND_ANSWER_TASKS.add(graph_task)
        graph_task.add_done_callback(_BACKGROUND_ANSWER_TASKS.discard)

        try:
            while True:
                event = await event_queue.get()
                if event is _STREAM_SENTINEL:
                    break
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        finally:
            # SSE 只是结果观察者。关闭观察者后清空已缓存 token，并丢弃后续 token；
            # 后台任务仍持有独立 DB session，继续执行到落库及锁释放。
            chunk_queue.disconnect()

    @staticmethod
    async def _persist_pending_answer(
        db: AsyncSession,
        user_id: int,
        interview_id: int,
        question_index: int,
        answer: str,
    ) -> int:
        """Commit the candidate answer before any model call and return its stable DB ID."""
        result = await db.execute(
            select(Interview)
            .where(Interview.id == interview_id, Interview.user_id == user_id)
            .with_for_update()
        )
        interview = result.scalar_one_or_none()
        if interview is None:
            raise NotFoundError(message="面试记录不存在")
        if interview.status == "completed":
            raise ValidationError(message="面试已结束")
        if (interview.current_question_index or 0) != question_index:
            raise ValidationError(message="面试进度已更新，请刷新后继续")

        existing_result = await db.execute(
            select(InterviewMessage).where(
                InterviewMessage.interview_id == interview_id,
                InterviewMessage.role == "candidate",
                InterviewMessage.question_index == question_index,
            ).with_for_update()
        )
        existing = existing_result.scalars().first()
        if existing is not None:
            if existing.content != answer:
                raise ValidationError(message="本题已有已提交回答，请勿替换已保存的答案")
            return existing.id

        message = InterviewMessage(
            interview_id=interview_id,
            role="candidate",
            content=answer,
            question_index=question_index,
            score=None,
            feedback=None,
            score_details={"status": "pending", "stage": "initial_evaluation"},
        )
        db.add(message)
        await db.commit()
        return message.id

    @staticmethod
    async def _mark_initial_evaluation_failed(
        interview_id: int, message_id: int | None, error: str
    ) -> None:
        """Make an accepted answer retryable if its in-process first evaluation stops."""
        if message_id is None:
            return
        try:
            async with get_session_local()() as db:
                message = await db.get(InterviewMessage, message_id)
                if message is None or message.interview_id != interview_id or message.score is not None:
                    return
                details = dict(message.score_details) if isinstance(message.score_details, dict) else {}
                if details.get("stage") != "initial_evaluation":
                    return
                details.update({
                    "status": "failed",
                    "error": (error or "评估服务暂时不可用")[:1000],
                    "failed_at": datetime.now(timezone.utc).isoformat(),
                })
                message.score_details = details
                await db.commit()
        except Exception:
            logger.exception(
                "标记首轮评估失败状态失败: interview_id=%s message_id=%s",
                interview_id, message_id,
            )

    @staticmethod
    async def _get_duplicate_submission_result(
        db: AsyncSession,
        interview: Interview,
        answer: str
    ) -> Dict | None:
        """兼容无幂等键的旧前端：相同答案重试上一题时返回已有结果。"""
        questions = interview.questions_data or []
        if not isinstance(questions, list):
            return None
        current_index = interview.current_question_index or 0
        current_result = await db.execute(
            select(InterviewMessage)
            .where(
                InterviewMessage.interview_id == interview.id,
                InterviewMessage.role == "candidate",
                InterviewMessage.question_index == current_index,
            )
            .order_by(InterviewMessage.id.desc())
            .limit(1)
        )
        current_message = current_result.scalar_one_or_none()
        if current_message is not None:
            if current_message.content != answer:
                raise ValidationError(message="本题已有已提交回答，请勿重复提交其他答案")
            if current_message.score is None:
                return {
                    "accepted": True,
                    "message_id": current_message.id,
                    "question_index": current_index,
                    "evaluation": current_message.score_details or {"status": "pending"},
                    "idempotent": True,
                }

        previous_index = current_index - 1
        if previous_index < 0:
            return None

        result = await db.execute(
            select(InterviewMessage)
            .where(
                InterviewMessage.interview_id == interview.id,
                InterviewMessage.role == "candidate",
                InterviewMessage.question_index == previous_index,
            )
            .order_by(InterviewMessage.id.desc())
            .limit(1)
        )
        message = result.scalars().first()
        if not message or message.content != answer:
            return None

        is_finished = interview.status == "completed" or current_index >= len(questions)
        next_question = None
        if not is_finished:
            question = questions[current_index]
            next_question = question.get("question") if isinstance(question, dict) else str(question)
        duplicate = {
            "score": float(message.score) if message.score is not None else None,
            "feedback": message.feedback or "",
            "question_index": previous_index,
            "is_finished": is_finished,
            "next_question": next_question,
            "idempotent": True,
        }
        if is_finished:
            duplicate["overall_score"] = float(interview.overall_score) if interview.overall_score is not None else None
        return duplicate

    # --- 同题并发去重（主规范 §6.2「重复请求不重复调用模型」）---
    # 并发重复提交只允许一个请求进图调模型，其余等待先行请求落库后按幂等返回。
    # 跨 Worker 靠 Redis SET NX 实现；持锁期间续租，Redis 不可用时拒绝进入模型调用。
    ANSWER_LOCK_TTL_SECONDS = 180
    ANSWER_LOCK_RENEW_INTERVAL_SECONDS = 15.0
    ANSWER_LOCK_WAIT_SECONDS = 15.0
    ANSWER_LOCK_POLL_SECONDS = 0.2
    _ANSWER_LOCK_RELEASE_SCRIPT = (
        "if redis.call('get', KEYS[1]) == ARGV[1] then "
        "return redis.call('del', KEYS[1]) else return 0 end"
    )
    _ANSWER_LOCK_RENEW_SCRIPT = (
        "if redis.call('get', KEYS[1]) == ARGV[1] then "
        "return redis.call('expire', KEYS[1], ARGV[2]) else return 0 end"
    )

    @staticmethod
    def _answer_lock_key(interview_id: int, question_index: int) -> str:
        return f"interview:answer_lock:{interview_id}:{question_index}"

    @staticmethod
    async def _try_answer_lock(interview_id: int, question_index: int) -> str | None:
        """尝试获取同题评估锁；Redis 故障时失败关闭，避免无锁调用模型。"""
        from app.infrastructure.redis.client import redis_client

        token = uuid.uuid4().hex
        try:
            ok = await redis_client.redis.set(
                InterviewService._answer_lock_key(interview_id, question_index),
                token,
                nx=True,
                ex=InterviewService.ANSWER_LOCK_TTL_SECONDS,
            )
            return token if ok else None
        except Exception as e:
            logger.error(f"[answer_lock] Redis 不可用，拒绝提交以避免重复模型调用: {e}")
            raise APIException(
                status_code=503,
                message="面试评估暂不可用，请稍后重试",
            ) from e

    @staticmethod
    async def _keep_answer_lock_alive(
        interview_id: int,
        question_index: int,
        token: str,
        owner_task: asyncio.Task | None,
        lock_lost: asyncio.Event,
    ) -> None:
        """持锁评估期间定期续租；进程异常退出时仍由 TTL 回收锁。"""
        from app.infrastructure.redis.client import redis_client

        key = InterviewService._answer_lock_key(interview_id, question_index)
        while True:
            await asyncio.sleep(InterviewService.ANSWER_LOCK_RENEW_INTERVAL_SECONDS)
            try:
                renewed = await redis_client.redis.eval(
                    InterviewService._ANSWER_LOCK_RENEW_SCRIPT,
                    1,
                    key,
                    token,
                    InterviewService.ANSWER_LOCK_TTL_SECONDS,
                )
                if not renewed:
                    logger.error(f"[answer_lock] 锁已丢失: interview={interview_id}, question={question_index}")
                    lock_lost.set()
                    if owner_task and not owner_task.done():
                        owner_task.cancel()
                    return
            except Exception as e:
                logger.error(f"[answer_lock] 续租失败: interview={interview_id}, question={question_index}: {e}")
                lock_lost.set()
                if owner_task and not owner_task.done():
                    owner_task.cancel()
                return

    @staticmethod
    async def _release_answer_lock(interview_id: int, question_index: int, token: str) -> None:
        """按 token 比对释放锁（Lua 原子），失败靠 TTL 自愈。"""
        from app.infrastructure.redis.client import redis_client

        try:
            await redis_client.redis.eval(
                InterviewService._ANSWER_LOCK_RELEASE_SCRIPT, 1,
                InterviewService._answer_lock_key(interview_id, question_index), token,
            )
        except Exception as e:
            logger.warning(f"[answer_lock] 释放锁失败（依赖 TTL 自愈）: {e}")

    @staticmethod
    async def _acquire_or_wait_duplicate(
        db: AsyncSession, interview: Interview, answer: str, question_index: int
    ) -> tuple:
        """获取同题评估锁；被占用则等待先行请求完成后返回幂等结果。

        Returns:
            (token, None)：拿到锁，继续执行图；
            (None, duplicate)：返回既有结果（不调用模型）；
            (None, None)：等待超时，调用方应提示「评估进行中」。
        """
        deadline = time.monotonic() + InterviewService.ANSWER_LOCK_WAIT_SECONDS
        while True:
            token = await InterviewService._try_answer_lock(interview.id, question_index)
            if token is not None:
                # 拿到锁后必须复核一次：先行请求可能在锁释放前刚落库，
                # 否则等待方抢到锁会把同题再评估一遍（模型重复调用）。
                await db.refresh(interview)
                duplicate = await InterviewService._get_duplicate_submission_result(db, interview, answer)
                if duplicate:
                    await InterviewService._release_answer_lock(interview.id, question_index, token)
                    return None, duplicate
                return token, None
            await db.refresh(interview)
            duplicate = await InterviewService._get_duplicate_submission_result(db, interview, answer)
            if duplicate:
                return None, duplicate
            if time.monotonic() >= deadline:
                return None, None
            await asyncio.sleep(InterviewService.ANSWER_LOCK_POLL_SECONDS)

    @staticmethod
    async def get_report(
        db: AsyncSession,
        user_id: int,
        interview_id: int
    ) -> Dict:
        """获取面试评估报告。报告未就绪时返回生成中状态，而不是把它当成错误。"""
        query = select(Interview).where(
            Interview.id == interview_id,
            Interview.user_id == user_id
        )
        result = await db.execute(query)
        interview = result.scalar_one_or_none()

        if not interview:
            raise NotFoundError(message="面试记录不存在")
        # 这里仍以 status 拦「面试没做完」——它是问答是否结束，与报告是否就绪无关
        if interview.status != "completed":
            raise ValidationError(message="面试尚未完成")

        # 先把需要的字段取出来，再决定是否投递重试：
        # request_regeneration 里的 UPDATE 会同步 ORM 对象的属性，提前取值可避免
        # 依赖已被刷新的对象状态（异步会话下访问过期属性会触发隐式 IO）。
        report_status = interview.report_status or "ready"
        overall_score = float(interview.overall_score) if interview.overall_score is not None else None
        total_questions = interview.total_questions
        report_status, report = parse_ready_report(report_status, interview.report)
        if report_status == "ready":
            messages = await interview_repository.list_messages(db, interview_id)
            report = attach_candidate_sources(
                report,
                interview_id=interview.id,
                questions=interview.questions_data,
                messages=messages,
            )
            if is_realtime(interview):
                attach_voice_reviews(report, interview.questions_data[0]["_voice"])

        if report_status != "ready":
            # 自愈：报告卡在 pending（任务丢失/worker 重启）或上次生成失败时，
            # 用户打开报告页就等于触发一次重试（带节流，见 request_regeneration）。
            # 这样既不用让用户理解「为什么要手动点重试」，也不会因刷新而任务风暴。
            report_status = await interview_report_service.request_regeneration(db, interview)

        return {
            "interview_id": interview.id,
            "target_position": interview.target_position,
            "created_at": interview.created_at.isoformat() if interview.created_at else None,
            "overall_score": overall_score,
            "total_questions": total_questions,
            "report_status": report_status,
            "report": report,
            "gap_analysis_status": interview.gap_analysis_status or "not_requested",
            "gap_analysis": interview.gap_analysis,
        }

    @staticmethod
    async def regenerate_report(
        db: AsyncSession,
        user_id: int,
        interview_id: int
    ) -> Dict:
        """用户主动请求重新生成报告（报告页「重新生成」按钮）。

        与 get_report 里的自动自愈共用同一套节流逻辑，区别只是间隔更短（30 秒）：
        这是明确的用户动作，应当即时响应。
        """
        query = select(Interview).where(
            Interview.id == interview_id,
            Interview.user_id == user_id
        )
        result = await db.execute(query)
        interview = result.scalar_one_or_none()

        if not interview:
            raise NotFoundError(message="面试记录不存在")
        if interview.status != "completed":
            raise ValidationError(message="面试尚未完成")

        if (interview.report_status or "ready") == "ready" and interview.report:
            return {"report_status": "ready", "message": "报告已生成，无需重新生成"}

        status = await interview_report_service.request_regeneration(
            db,
            interview,
            min_interval_seconds=interview_report_service.MANUAL_MIN_INTERVAL_SECONDS,
        )
        return {"report_status": status, "message": "报告生成已重新排入队列"}

    @staticmethod
    async def get_interviews(
        db: AsyncSession,
        user_id: int,
        include_weaknesses: bool = False,
    ) -> Dict:
        """获取用户的所有面试记录"""
        query = select(Interview).where(
            Interview.user_id == user_id
        ).order_by(Interview.created_at.desc(), Interview.id.desc())
        result = await db.execute(query)
        interviews = result.scalars().all()

        keywords: dict[int, list[str]] = {}
        if include_weaknesses:
            rows = await db.execute(
                select(WeaknessContribution.interview_id, WeaknessContribution.keyword)
                .where(WeaknessContribution.user_id == user_id)
                .order_by(WeaknessContribution.id)
            )
            for interview_id, keyword in rows:
                keywords.setdefault(interview_id, []).append(keyword)

        items = []
        for i in interviews:
            # 状态机统一出口：status 只表示「问答是否结束」，report_status 才表示
            # 「报告能不能读」。前端必须同时拿到两者才能渲染唯一状态，否则会出现
            # 列表显示「已完成」而报告页显示「评估中」的互相矛盾（见 02-练习评审）。
            item = {
                "interview_id": i.id,
                "mode": "voice" if is_voice(i) else "text",
                "target_position": i.target_position,
                "difficulty": i.difficulty,
                "overall_score": float(i.overall_score) if i.overall_score is not None else None,
                "total_questions": i.total_questions,
                "status": i.status,
                "report_status": i.report_status or "ready",
                "current_question_index": i.current_question_index,
                "created_at": i.created_at.isoformat() if i.created_at else None,
            }
            if include_weaknesses and i.status == "completed":
                status, _ = parse_ready_report(item["report_status"], i.report)
                item["report_status"] = status
                item["weaknesses"] = keywords.get(i.id, []) if status == "ready" else []
            # 已就绪报告里最低分的维度，供列表卡片展示「薄弱维度」标签；
            # 解析失败或报告未就绪时静默跳过，不影响列表。
            if (i.report_status or "ready") == "ready" and i.report:
                try:
                    report_data = safe_parse_json(i.report, {})
                    dims = report_data.get("dimension_scores") or {}
                    scored = [(k, float(v)) for k, v in dims.items() if isinstance(v, (int, float))]
                    if scored:
                        key, value = min(scored, key=lambda pair: pair[1])
                        item["weakest_dimension"] = {"key": key, "score": value}
                except Exception:  # noqa: BLE001 - 单条报告损坏不应影响整个列表
                    pass
            items.append(item)

        return {
            "total": len(items),
            "items": items
        }

    @staticmethod
    async def get_interview_messages(
        db: AsyncSession,
        user_id: int,
        interview_id: int
    ) -> List[Dict]:
        """获取面试的所有对话消息"""
        # 验证面试归属权
        interview_query = select(Interview).where(
            Interview.id == interview_id,
            Interview.user_id == user_id
        )
        interview_result = await db.execute(interview_query)
        interview = interview_result.scalar_one_or_none()
        if not interview:
            raise NotFoundError(message="面试记录不存在")

        query = select(InterviewMessage).where(
            InterviewMessage.interview_id == interview_id
        ).order_by(InterviewMessage.id)
        result = await db.execute(query)
        messages = result.scalars().all()

        return {
            "mode": "voice" if is_voice(interview) else "text",
            "voice": voice_state(interview) if is_voice(interview) else None,
            "realtime": is_realtime(interview),
            "target_position": interview.target_position,
            "items": [
                {
                    "id": m.id,
                    "role": m.role,
                    "content": m.content,
                    "question_index": m.question_index,
                    "score": float(m.score) if m.score is not None else None,
                    "feedback": m.feedback,
                    "evaluation": m.score_details or {},
                    "created_at": m.created_at.isoformat() if m.created_at else None
                }
                for m in messages
            ],
            "total_questions": interview.total_questions,
            # 回传面试状态：前端据此判断面试是否已结束。
            # 若最后一题的 done 事件因流中断而丢失，或用户刷新/重进页面，
            # 前端仍能依据 status=completed 恢复到“面试结束→查看报告”态，
            # 避免永久卡在问答页无法进入报告。
            "status": interview.status,
            # 报告就绪标记：status=completed 只说明问答结束，报告可能仍在后台生成。
            # 前端据此在结束态显示“报告生成中”并轮询，而不是直接跳进一个空白报告页。
            "report_status": interview.report_status or "ready",
            "current_question_index": interview.current_question_index,
            "gap_analysis_status": interview.gap_analysis_status or "not_requested",
            "gap_analysis": interview.gap_analysis,
        }

    @staticmethod
    async def retry_evaluation(
        db: AsyncSession,
        user_id: int,
        interview_id: int,
        message_id: int,
    ) -> Dict:
        """为当前用户重新排队一条失败或长时间 pending 的回答评估。"""
        interview_result = await db.execute(
            select(Interview)
            .where(Interview.id == interview_id, Interview.user_id == user_id)
            .with_for_update()
        )
        interview = interview_result.scalar_one_or_none()
        if interview is None:
            raise NotFoundError(message="面试记录不存在")

        message_result = await db.execute(
            select(InterviewMessage)
            .where(
                InterviewMessage.id == message_id,
                InterviewMessage.interview_id == interview_id,
                InterviewMessage.role == "candidate",
            )
            .with_for_update()
        )
        message = message_result.scalar_one_or_none()
        if message is None:
            raise NotFoundError(message="待评估回答不存在")
        if message.score is not None:
            raise ValidationError(message="该回答已完成评估")

        details = dict(message.score_details) if isinstance(message.score_details, dict) else {}
        evaluation_status = details.get("status")
        if evaluation_status not in ("pending", "failed"):
            raise ValidationError(message="该回答当前无需重新评估")

        now = datetime.now(timezone.utc)
        if evaluation_status == "pending":
            if details.get("stage") == "initial_evaluation":
                from app.infrastructure.redis.client import redis_client

                try:
                    active_lock = await redis_client.redis.get(
                        InterviewService._answer_lock_key(interview_id, message.question_index or 0)
                    )
                except Exception as exc:
                    raise APIException(
                        status_code=503,
                        message="暂时无法确认评估任务状态，请稍后重试",
                    ) from exc
                if active_lock:
                    raise ValidationError(message="AI 仍在评估这条已保存的回答，请稍候")

            created_at = message.created_at
            if created_at is None:
                raise ValidationError(message="评估任务时间信息缺失，请稍后重试")
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)
            retry_after = (
                timedelta(minutes=5)
                if details.get("stage") == "initial_evaluation"
                else timedelta(hours=1)
            )
            if now - created_at < retry_after:
                raise ValidationError(message="评估任务仍在运行或自动重试，请稍后再试")

        last_manual_retry = details.get("manual_retry_at")
        if last_manual_retry:
            try:
                last_manual_retry_at = datetime.fromisoformat(
                    str(last_manual_retry).replace("Z", "+00:00")
                )
                if last_manual_retry_at.tzinfo is None:
                    last_manual_retry_at = last_manual_retry_at.replace(tzinfo=timezone.utc)
                if now - last_manual_retry_at < timedelta(seconds=30):
                    raise ValidationError(message="操作过于频繁，请稍后再试")
            except ValueError:
                logger.warning("忽略无效的手动重评时间: message_id=%s", message_id)

        previous_report = (interview.report_status, interview.report)
        recovering_initial_evaluation = (
            details.get("stage") == "initial_evaluation"
            or details.get("recovery_of_initial_evaluation") is True
        )
        details.update(
            {
                "status": "pending",
                "stage": "retry_queued",
                "recovery_of_initial_evaluation": recovering_initial_evaluation,
                "manual_retry_at": now.isoformat(),
            }
        )
        details.pop("manual_retry_enqueue_error", None)
        message.score_details = details
        if interview.status == "completed":
            interview.report_status = "pending"
            interview.report = None

        await db.commit()

        try:
            from app.modules.interview.tasks.evaluation_retry import retry_evaluation_task

            retry_evaluation_task.apply_async(args=[message.id], queue="celery")
        except Exception as exc:
            details.update(
                {
                    "status": "failed",
                    "manual_retry_enqueue_error": str(exc)[:1000],
                }
            )
            message.score_details = details
            interview.report_status, interview.report = previous_report
            await db.commit()
            from app.modules.interview.metrics import interview_metrics

            interview_metrics.increment(interview_metrics.ASYNC_RETRY_ENQUEUE_FAILED)
            logger.warning("手动重评任务入队失败: message_id=%s error=%s", message_id, exc)
            raise APIException(
                status_code=503,
                message="重新评估任务暂时无法排队，请稍后重试",
            ) from exc

        from app.modules.interview.metrics import interview_metrics

        interview_metrics.increment(interview_metrics.ASYNC_RETRY_QUEUED)
        return {"status": "pending", "message_id": message.id}

    @staticmethod
    async def delete_interview(
        db: AsyncSession,
        user_id: int,
        interview_id: int
    ) -> Dict:
        """删除面试记录及其关联的对话消息"""
        from sqlalchemy import delete as sql_delete

        query = select(Interview).where(
            Interview.id == interview_id,
            Interview.user_id == user_id
        )
        result = await db.execute(query)
        interview = result.scalar_one_or_none()

        if not interview:
            raise NotFoundError(message="面试记录不存在")

        # 先删除关联的对话消息
        await db.execute(
            sql_delete(InterviewMessage).where(InterviewMessage.interview_id == interview_id)
        )
        # 再删除面试记录
        await db.delete(interview)
        await db.commit()

        return {"message": "面试记录已删除"}

    @staticmethod
    async def list_interviews_admin(
        db: AsyncSession, page: int, per_page: int, status: str | None = None
    ) -> dict[str, Any]:
        rows, total = await interview_repository.list_for_admin(db, page, per_page, status)
        items = [
            {
                "id": interview.id,
                "user_email": email,
                "target_position": interview.target_position,
                "difficulty": interview.difficulty,
                "total_questions": interview.total_questions,
                "overall_score": float(interview.overall_score) if interview.overall_score else None,
                "status": interview.status,
                "created_at": interview.created_at.isoformat() if interview.created_at else None,
            }
            for interview, email in rows
        ]
        return {"items": items, "total": total, "page": page, "per_page": per_page}

    async def get_interview_admin_detail(
        self, db: AsyncSession, interview_id: int
    ) -> dict[str, Any] | None:
        interview = await interview_repository.get_by_id(db, interview_id)
        if not interview:
            return None
        messages = await interview_repository.list_messages(db, interview_id)
        report_status = interview.report_status or "ready"
        report = safe_parse_json(interview.report, {}) if report_status == "ready" else {}
        return {
            "id": interview.id,
            "target_position": interview.target_position,
            "difficulty": interview.difficulty,
            "total_questions": interview.total_questions,
            "overall_score": float(interview.overall_score) if interview.overall_score else None,
            "status": interview.status,
            "report_status": report_status,
            "report": report,
            "messages": [
                {
                    "id": message.id,
                    "role": message.role,
                    "content": message.content,
                    "question_index": message.question_index,
                    "score": float(message.score) if message.score else None,
                    "feedback": message.feedback,
                }
                for message in messages
            ],
            "created_at": interview.created_at.isoformat() if interview.created_at else None,
        }

    @staticmethod
    async def delete_interview_admin(
        db: AsyncSession,
        interview_id: int
    ) -> Dict:
        """管理员删除面试记录（不校验用户归属）"""
        from sqlalchemy import delete as sql_delete

        interview = await db.get(Interview, interview_id)
        if not interview:
            raise NotFoundError(message="面试记录不存在")

        await db.execute(
            sql_delete(InterviewMessage).where(InterviewMessage.interview_id == interview_id)
        )
        await db.delete(interview)
        await db.commit()

        return {"message": "面试记录已删除"}

    @staticmethod
    async def share_interview(
        db: AsyncSession,
        user_id: int,
        interview_id: int
    ) -> Dict:
        """生成面试分享链接"""
        import secrets
        from datetime import datetime

        query = select(Interview).where(
            Interview.id == interview_id,
            Interview.user_id == user_id
        )
        result = await db.execute(query)
        interview = result.scalar_one_or_none()

        if not interview:
            raise NotFoundError(message="面试记录不存在")
        if interview.status != "completed":
            raise ValidationError(message="面试尚未完成，无法分享")
        # 分享出去的是报告页，报告还没生成完就分享会得到一个空白页
        if (interview.report_status or "ready") != "ready":
            raise ValidationError(message="报告仍在生成中，请稍后再试")

        # 如果已有分享token，直接返回
        if interview.is_shared and interview.share_token:
            return {
                "share_token": interview.share_token,
                "is_shared": True,
                "shared_at": interview.shared_at.isoformat() if interview.shared_at else None
            }

        # 生成新的分享token
        interview.share_token = secrets.token_urlsafe(24)[:32]
        interview.is_shared = True
        interview.shared_at = datetime.now(timezone.utc)
        await db.commit()

        return {
            "share_token": interview.share_token,
            "is_shared": True,
            "shared_at": interview.shared_at.isoformat()
        }

    @staticmethod
    async def unshare_interview(
        db: AsyncSession,
        user_id: int,
        interview_id: int
    ) -> Dict:
        """取消面试分享"""
        query = select(Interview).where(
            Interview.id == interview_id,
            Interview.user_id == user_id
        )
        result = await db.execute(query)
        interview = result.scalar_one_or_none()

        if not interview:
            raise NotFoundError(message="面试记录不存在")

        interview.is_shared = False
        interview.share_token = None
        interview.shared_at = None
        await db.commit()

        return {"message": "已取消分享", "is_shared": False}

    @staticmethod
    async def get_shared_report(
        db: AsyncSession,
        share_token: str
    ) -> Dict:
        """通过分享token获取面试报告（公开接口）"""
        query = select(Interview).where(
            Interview.share_token == share_token,
            Interview.is_shared == True,
            Interview.status == "completed",
            # 报告未就绪（后台仍在生成）时不对外暴露分享页，避免访客看到空报告。
            # 历史数据的 report_status 由迁移置为 ready，不受影响。
            Interview.report_status == "ready",
        )
        result = await db.execute(query)
        interview = result.scalar_one_or_none()

        if not interview:
            raise NotFoundError(message="分享链接无效或已失效")

        report = safe_parse_json(interview.report, {})

        return {
            "interview_id": interview.id,
            "overall_score": float(interview.overall_score) if interview.overall_score is not None else None,
            "total_questions": interview.total_questions,
            "target_position": interview.target_position,
            "difficulty": interview.difficulty,
            "created_at": interview.created_at.isoformat() if interview.created_at else None,
            "report": report
        }

    @staticmethod
    async def start_practice_from_experience(
        db: AsyncSession,
        user_id: int,
        experience_id: int,
        question_count: int = 5
    ) -> Dict:
        """基于面经创建模拟面试"""
        from app.models.experience import Experience

        experience = await db.get(Experience, experience_id)
        if not experience or experience.status != "published":
            raise NotFoundError(message="面经不存在")

        # 并发上限：同样放在 AI 出题之前
        await InterviewService._assert_concurrent_limit(db, user_id)
        scoring_rubric = await evaluation_service.get_current_rubric()

        # 通过 AI 生成面试题
        questions = await AIService.generate_questions_from_experience(
            title=experience.title,
            company=experience.company,
            position=experience.position,
            content=experience.content,
            count=question_count
        )

        # 先校验所有题目，再建记录（total_questions 依赖最终列表长度）。
        questions = InterviewService._normalize_questions(questions)
        first_question = questions[0]["question"]

        # 创建面试记录（与首题消息同事务落库）
        interview = Interview(
            user_id=user_id,
            resume_id=None,
            experience_id=experience_id,
            target_position=f"{experience.company} - {experience.position}",
            difficulty="medium",
            total_questions=len(questions),
            current_question_index=0,
            questions_data=questions,
            scoring_rubric_version=scoring_rubric["version"],
            scoring_rubric=scoring_rubric,
            status="in_progress"
        )
        await InterviewService._persist_new_interview(db, interview, first_question)

        return {
            "interview_id": interview.id,
            "first_question": first_question,
            "question_index": 0,
            "total_questions": len(questions)
        }


interview_service = InterviewService()
