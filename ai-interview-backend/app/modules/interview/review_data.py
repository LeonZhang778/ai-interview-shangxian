"""Deterministic data-linking helpers used by the interview review surfaces."""

from __future__ import annotations

import json
from copy import deepcopy
from typing import Any, Iterable


def _score(value: Any) -> float | None:
    return float(value) if value is not None else None


def build_score_summary(interviews: Iterable[Any]) -> dict[str, Any]:
    """Build stable latest/adjacent comparison data from authoritative interview rows."""
    ordered = sorted(
        interviews,
        key=lambda row: (row.created_at, row.id),
    )
    latest = ordered[-1] if ordered else None
    previous = ordered[-2] if len(ordered) > 1 else None

    def brief(row: Any) -> dict[str, Any] | None:
        if row is None:
            return None
        return {
            "interview_id": row.id,
            "position": row.target_position or "未知岗位",
            "difficulty": row.difficulty or "medium",
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "overall_score": _score(row.overall_score),
            "report_status": row.report_status or "ready",
        }

    latest_data = brief(latest)
    previous_data = brief(previous)
    comparison = None
    if (latest_data and previous_data
            and latest_data["overall_score"] is not None
            and previous_data["overall_score"] is not None):
        comparison = {
            "latest_interview_id": latest_data["interview_id"],
            "previous_interview_id": previous_data["interview_id"],
            "delta": round(latest_data["overall_score"] - previous_data["overall_score"], 1),
        }

    return {
        "latest_interview": latest_data,
        "previous_interview": previous_data,
        "score_comparison": comparison,
    }


def _question_text(value: Any) -> str | None:
    if isinstance(value, dict):
        value = value.get("question")
    return value.strip() if isinstance(value, str) and value.strip() else None


def attach_candidate_sources(
    report: Any, *, interview_id: int, questions: Any, messages: Iterable[Any]
) -> dict[str, Any] | None:
    """Attach private candidate sources only when session, index and prompt agree.

    Existing reports do not persist source IDs. For that legacy shape we accept
    only the generator's canonical ordered question list and exact prompt match;
    the prompt is a consistency check, never a fuzzy answer lookup.
    """
    if not isinstance(report, dict):
        return None
    result = deepcopy(report)
    question_list = questions if isinstance(questions, list) else []
    expected_by_index: dict[int, str] = {}
    invalid_indexes: set[int] = set()
    for offset, question in enumerate(question_list):
        index = question.get("index", offset) if isinstance(question, dict) else offset
        text = _question_text(question)
        if not isinstance(index, int) or isinstance(index, bool) or index < 0 or text is None:
            continue
        if index in expected_by_index:
            invalid_indexes.add(index)
        expected_by_index[index] = text

    candidates: dict[int, list[Any]] = {}
    for message in messages:
        index = getattr(message, "question_index", None)
        if (getattr(message, "interview_id", None) == interview_id
                and getattr(message, "role", None) == "candidate"
                and isinstance(index, int) and not isinstance(index, bool) and index >= 0):
            candidates.setdefault(index, []).append(message)

    question_scores = result.get("question_scores")
    if not isinstance(question_scores, list):
        return result
    for offset, item in enumerate(question_scores):
        if not isinstance(item, dict):
            continue
        index = item.get("question_index", offset)
        prompt = _question_text(item)
        expected = expected_by_index.get(index) if isinstance(index, int) and not isinstance(index, bool) else None
        matched = candidates.get(index, []) if isinstance(index, int) and not isinstance(index, bool) else []
        message = matched[0] if len(matched) == 1 else None
        answer = getattr(message, "content", None)
        valid = (
            isinstance(index, int) and not isinstance(index, bool)
            and index not in invalid_indexes and expected is not None
            and prompt == expected and len(matched) == 1
            and isinstance(answer, str) and bool(answer.strip())
            and answer.strip() not in {"未回答", "未作答"}
        )
        item["question_index"] = index if isinstance(index, int) and not isinstance(index, bool) else None
        item["source_status"] = "validated" if valid else "unavailable"
        item["source_message_id"] = getattr(message, "id", None) if valid else None
        item["answer"] = answer if valid else None
    return result


def parse_ready_report(report_status: str | None, raw_report: Any) -> tuple[str, dict[str, Any] | None]:
    """Do not represent malformed persisted JSON as a successfully empty report."""
    status = report_status or "ready"
    if status != "ready":
        return status, None
    try:
        parsed = json.loads(raw_report) if isinstance(raw_report, str) else raw_report
    except (json.JSONDecodeError, TypeError):
        return "failed", None
    if not isinstance(parsed, dict):
        return "failed", None
    return "ready", parsed
