"""失败评估的异步重试任务。

只接收已提交的 InterviewMessage 主键。模型临时失败时由 Celery 最多重试两次；
最终失败会持久化 failed 状态，避免把未评估回答显示成虚构分数。
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select

from app.core.async_runner import run_async
from app.workers.celery_app import celery_app
from app.infrastructure.database.session import async_session
from app.models.experience import Experience
from app.models.interview import Interview
from app.models.interview_message import InterviewMessage
from app.models.resume import Resume
from app.infrastructure.ai.service import AIService
from app.modules.interview.evaluation import DEFAULT_RUBRIC, evaluation_service
from app.modules.interview.metrics import interview_metrics
from app.shared.utils.utils import safe_parse_json

logger = logging.getLogger(__name__)
MAX_RETRIES = 2


@celery_app.task(
    name="interview.retry_evaluation",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": MAX_RETRIES},
)
def retry_evaluation_task(self, interview_message_id: int) -> dict:
    """异步重试一条处于 pending 状态的回答评估。"""
    return run_async(
        _retry_evaluation(
            interview_message_id,
            attempt=int(getattr(self.request, "retries", 0) or 0),
        )
    )


async def _retry_evaluation(interview_message_id: int, attempt: int = 0) -> dict:
    async with async_session() as db:
        message = await db.get(InterviewMessage, interview_message_id)
        if message is None:
            logger.warning("[retry_evaluation] InterviewMessage 不存在: %s", interview_message_id)
            return {"status": "not_found", "message_id": interview_message_id}

        details = message.score_details or {}
        if details.get("status") != "pending":
            return {"status": "not_pending", "message_id": interview_message_id}

        try:
            result = await _evaluate_message(db, message)
            interview_metrics.increment(interview_metrics.ASYNC_RETRY_SUCCESS)
            return result
        except Exception as exc:
            retry_count = attempt + 1
            updated_details = {
                **details,
                "retry_count": retry_count,
                "last_retry_error": str(exc)[:1000],
                "last_retry_at": datetime.now(timezone.utc).isoformat(),
                "status": "failed" if attempt >= MAX_RETRIES else "pending",
            }
            if attempt >= MAX_RETRIES:
                updated_details.update(
                    {
                        "error": str(exc)[:1000],
                        "retry_failed_at": datetime.now(timezone.utc).isoformat(),
                    }
                )
                interview_metrics.increment(interview_metrics.ASYNC_RETRY_FAILED)
                interview_metrics.increment(interview_metrics.EVAL_STATUS_FAILED)

            message.score_details = updated_details
            interview = None
            should_dispatch_report = False
            if attempt >= MAX_RETRIES:
                interview = await db.get(Interview, message.interview_id)
                if interview is not None:
                    has_pending = await _recalculate_overall_score(db, interview)
                    should_dispatch_report = interview.status == "completed" and not has_pending
                    if should_dispatch_report:
                        interview.report = None
                        interview.report_status = "pending"
            await db.commit()

            if should_dispatch_report and interview is not None:
                await _dispatch_report(db, interview.id)
            logger.warning(
                "[retry_evaluation] 重试失败: message_id=%s attempt=%s/%s error=%s",
                interview_message_id,
                retry_count,
                MAX_RETRIES + 1,
                exc,
            )
            raise


async def _evaluate_message(db, message: InterviewMessage) -> dict:
    """加载上下文、完成评估并回写答题结果及综合分。"""
    interview = await db.get(Interview, message.interview_id)
    if interview is None:
        raise ValueError(f"Interview 不存在: {message.interview_id}")

    question_item = _question_item(interview.questions_data, message.question_index)
    question_metadata = ({k: v for k, v in question_item.items() if not k.startswith("_")}
                         if isinstance(question_item, dict) else {})
    question = _question_text(question_item) or "面试问题"
    history_result = await db.execute(
        select(InterviewMessage)
        .where(InterviewMessage.interview_id == message.interview_id)
        .order_by(InterviewMessage.id)
    )
    chat_history = [
        {"role": item.role, "content": item.content}
        for item in history_result.scalars().all()
    ]
    rubric = interview.scoring_rubric or evaluation_service.validate_rubric(DEFAULT_RUBRIC)
    evaluation = await AIService.evaluate_answer(
        question=question,
        answer=message.content,
        resume_context=await _load_resume_context(db, interview),
        chat_history=chat_history,
        rubric=rubric,
        question_metadata=question_metadata,
    )
    # 新版模型只提供维度分，和首轮流式评估使用同一套证据校验和计分规则。
    if "dimension_scores" in evaluation:
        evaluation = evaluation_service.validate_model_output(
            evaluation,
            rubric=rubric,
            answer=message.content,
            category=question_metadata.get("category"),
        )
    score = evaluation.get("score")
    if score is None:
        raise ValueError("重试评估未返回有效分数")

    recovering_initial_evaluation = bool(
        isinstance(message.score_details, dict)
        and message.score_details.get("recovery_of_initial_evaluation")
    )
    message.score = score
    message.feedback = evaluation.get("feedback") or ""
    message.score_details = {**evaluation, "status": "completed"}

    # 首轮评估若在持久化题目进度前中断，重评成功后补做同一轮的进度推进。
    # 既有「已推进题目后的自动/手动补评」不满足 current_index 条件，因此语义不变。
    if (
        recovering_initial_evaluation
        and message.question_index is not None
        and interview.status != "completed"
        and interview.current_question_index == message.question_index
    ):
        next_index = message.question_index + 1
        questions = interview.questions_data if isinstance(interview.questions_data, list) else []
        interview.current_question_index = next_index
        if next_index >= len(questions):
            interview.status = "completed"
            interview.report = None
            interview.report_status = "pending"
        else:
            next_question = _question_text(_question_item(questions, next_index))
            if next_question:
                existing_next_result = await db.execute(
                    select(InterviewMessage).where(
                        InterviewMessage.interview_id == interview.id,
                        InterviewMessage.role == "interviewer",
                        InterviewMessage.question_index == next_index,
                    )
                )
                if existing_next_result.scalar_one_or_none() is None:
                    db.add(InterviewMessage(
                        interview_id=interview.id,
                        role="interviewer",
                        content=next_question,
                        question_index=next_index,
                    ))

    has_pending = await _recalculate_overall_score(db, interview)
    should_dispatch_report = interview.status == "completed" and not has_pending
    if should_dispatch_report:
        # 即使旧版曾提前生成过报告，也要在所有重试结束后用最终消息数据刷新。
        interview.report = None
        interview.report_status = "pending"

    await db.commit()
    if should_dispatch_report:
        await _dispatch_report(db, interview.id)

    logger.info("[retry_evaluation] 重试成功: message_id=%s score=%s", message.id, score)
    return {
        "status": "success",
        "message_id": message.id,
        "score": score,
        "confidence": evaluation.get("confidence", 0),
    }


async def _load_resume_context(db, interview: Interview) -> dict:
    """按面试来源加载上下文，不访问异步 lazy relationship。"""
    if interview.resume_id:
        resume = await db.get(Resume, interview.resume_id)
        return safe_parse_json(resume.parsed_content, {}) if resume else {}
    if interview.experience_id:
        experience = await db.get(Experience, interview.experience_id)
        if experience:
            return {
                "summary": f"面经：{experience.title}",
                "skills": [experience.company, experience.position],
            }
    return {}


async def _recalculate_overall_score(db, interview: Interview) -> bool:
    """回写完整评估后的综合分；有未评分回答时不发布部分平均分。"""
    result = await db.execute(
        select(InterviewMessage).where(
            InterviewMessage.interview_id == interview.id,
            InterviewMessage.role == "candidate",
        )
    )
    messages = result.scalars().all()
    scores = [float(item.score) for item in messages if item.score is not None]
    has_unscored = any(item.score is None for item in messages)
    pending = any(
        item.score is None
        and isinstance(item.score_details, dict)
        and item.score_details.get("status") == "pending"
        for item in messages
    )
    interview.overall_score = (
        round(sum(scores) / len(scores), 1)
        if scores and not has_unscored
        else None
    )
    return pending


async def _dispatch_report(db, interview_id: int) -> None:
    try:
        from app.modules.report.service import interview_report_service

        await interview_report_service.dispatch(db, interview_id)
    except Exception:
        # 评分已保存；报告页已有 pending 状态自愈逻辑。
        logger.exception("[retry_evaluation] 报告重投递失败: interview_id=%s", interview_id)


def _question_item(questions: Any, question_index: int | None) -> Any:
    if not isinstance(questions, list) or question_index is None:
        return None
    for item in questions:
        if isinstance(item, dict) and item.get("index") == question_index:
            return item
    return questions[question_index] if 0 <= question_index < len(questions) else None


def _question_text(item: Any) -> str | None:
    if isinstance(item, dict):
        item = item.get("question")
    return item.strip() if isinstance(item, str) and item.strip() else None


__all__ = ["retry_evaluation_task"]
