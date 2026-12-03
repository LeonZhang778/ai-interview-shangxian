import asyncio
import json
import logging
import time
import uuid
from decimal import Decimal
from typing import Any, Dict, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.core.config import settings
from app.models.interview import Interview
from app.models.interview_message import InterviewMessage
from app.models.resume import Resume
from app.services.client.ai_service import AIService
from app.services.client.evaluation_service import evaluation_service
from app.services.client.interview_report_service import interview_report_service
from app.services.client.interview_gap_service import (
    empty_gap_analysis,
    interview_gap_service,
    normalize_job_description,
)
from app.db.session import transaction
from app.exceptions.http_exceptions import APIException, NotFoundError, ValidationError
from app.utils.utils import safe_parse_json

logger = logging.getLogger(__name__)

# LangGraph 面试状态机（模块级单例，已挂载节点级可观测性）
from app.graphs.interview_graph import interview_graph, interview_graph_stream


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
            else:
                question = item
                normalized_item = {"index": index}
            if not isinstance(question, str) or not question.strip():
                raise ValidationError(message="题目生成失败，请重试")
            normalized_item["question"] = question.strip()
            normalized.append(normalized_item)
        return normalized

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
        count = await db.scalar(
            select(func.count())
            .select_from(Interview)
            .where(Interview.user_id == user_id, Interview.status == "in_progress")
        )
        if (count or 0) >= settings.MAX_CONCURRENT_INTERVIEWS:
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
    ) -> Dict:
        """开始新的面试会话"""
        # 验证简历是否存在且已解析
        query = select(Resume).where(
            Resume.id == resume_id,
            Resume.user_id == user_id
        )
        result = await db.execute(query)
        resume = result.scalar_one_or_none()

        if not resume:
            raise NotFoundError(message="简历不存在")
        if resume.status != "completed":
            raise ValidationError(message="简历尚未解析完成")

        parsed_resume = safe_parse_json(resume.parsed_content, {})

        # 并发上限：放在 AI 出题之前，避免超限请求白花一次 LLM 调用
        await InterviewService._assert_concurrent_limit(db, user_id)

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
        result = await db.execute(
            select(Interview).where(
                Interview.id == interview_id,
                Interview.user_id == user_id,
            )
        )
        interview = result.scalar_one_or_none()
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

        try:
            # 执行图
            graph_result = await interview_graph.ainvoke({
                "interview_id": interview_id,
                "user_id": user_id,
                "answer": answer,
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
            if lock_lost.is_set():
                raise APIException(status_code=503, message="评估锁已失效，请重试") from exc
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
        duplicate = await InterviewService._get_duplicate_submission_result(db, interview, answer)
        if duplicate:
            yield f"data: {json.dumps({'type': 'done', **duplicate}, ensure_ascii=False)}\n\n"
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
            yield f"data: {json.dumps({'type': 'done', **duplicate}, ensure_ascii=False)}\n\n"
            return
        if lock_token is None:
            yield f"data: {json.dumps({'type': 'error', 'content': '本题评估仍在进行中，请稍候再试'}, ensure_ascii=False)}\n\n"
            return

        # 与非流式入口使用同一版本空间，隔离旧 Redis Checkpoint。
        thread_id = f"iv:v2:{interview_id}:{question_index}"
        lock_lost = asyncio.Event()
        owner_task = asyncio.current_task()
        lock_heartbeat = asyncio.create_task(
            InterviewService._keep_answer_lock_alive(
                interview_id, question_index, lock_token, owner_task, lock_lost
            )
        )

        # 流式执行图（evaluate 节点内部 LLM token 通过 queue 实时输出）
        # 兜底：任何未预期异常都必须转换成 error 事件发给前端，
        # 绝不能让生成器直接抛异常中断，否则前端收不到终态、永久卡在思考态。
        try:
            try:
                async for event in interview_graph_stream({
                    "interview_id": interview_id,
                    "user_id": user_id,
                    "answer": answer,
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
                    "feedback": "",
                    "skip_type": None,
                    "next_question": None,
                    "is_finished": False,
                    "overall_score": 0.0,
                    "error": None,
                    "result": {},
                }, thread_id=thread_id, context={"db": db, "chunk_queue": None}):
                    yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
            except asyncio.CancelledError:
                if lock_lost.is_set():
                    yield f"data: {json.dumps({'type': 'error', 'content': '评估锁已失效，请重试'}, ensure_ascii=False)}\n\n"
                    return
                raise
            except Exception as e:
                logger.error(f"[submit_answer_stream] 流式执行异常: {e}", exc_info=True)
                yield f"data: {json.dumps({'type': 'error', 'content': '评估服务暂时不可用，请稍后重试。'}, ensure_ascii=False)}\n\n"
        finally:
            lock_heartbeat.cancel()
            await asyncio.gather(lock_heartbeat, return_exceptions=True)
            await InterviewService._release_answer_lock(interview_id, question_index, lock_token)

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
            "score": float(message.score) if message.score is not None else 0.0,
            "feedback": message.feedback or "",
            "question_index": previous_index,
            "is_finished": is_finished,
            "next_question": next_question,
            "idempotent": True,
        }
        if is_finished:
            duplicate["overall_score"] = float(interview.overall_score or 0)
        return duplicate

    # --- 同题并发去重（主规范 §6.2「重复请求不重复调用模型」）---
    # 并发重复提交只允许一个请求进图调模型，其余等待先行请求落库后按幂等返回。
    # 跨 Worker 靠 Redis SET NX 实现；持锁期间续租，Redis 不可用时拒绝进入模型调用。
    ANSWER_LOCK_TTL_SECONDS = 60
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
        from app.services.common.redis import redis_client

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
        from app.services.common.redis import redis_client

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
        from app.services.common.redis import redis_client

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
        overall_score = float(interview.overall_score) if interview.overall_score else 0
        total_questions = interview.total_questions
        report = safe_parse_json(interview.report, {}) if report_status == "ready" else None

        if report_status != "ready":
            # 自愈：报告卡在 pending（任务丢失/worker 重启）或上次生成失败时，
            # 用户打开报告页就等于触发一次重试（带节流，见 request_regeneration）。
            # 这样既不用让用户理解「为什么要手动点重试」，也不会因刷新而任务风暴。
            report_status = await interview_report_service.request_regeneration(db, interview)

        return {
            "interview_id": interview.id,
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
        user_id: int
    ) -> Dict:
        """获取用户的所有面试记录"""
        query = select(Interview).where(
            Interview.user_id == user_id
        ).order_by(Interview.created_at.desc())
        result = await db.execute(query)
        interviews = result.scalars().all()

        items = [
            {
                "interview_id": i.id,
                "target_position": i.target_position,
                "difficulty": i.difficulty,
                "overall_score": float(i.overall_score) if i.overall_score else None,
                "total_questions": i.total_questions,
                "status": i.status,
                "created_at": i.created_at.isoformat() if i.created_at else None
            }
            for i in interviews
        ]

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
        interview.shared_at = datetime.utcnow()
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
            "overall_score": float(interview.overall_score) if interview.overall_score else 0,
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
