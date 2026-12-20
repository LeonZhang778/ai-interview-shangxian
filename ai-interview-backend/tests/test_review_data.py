from datetime import datetime, timedelta
from types import SimpleNamespace

from app.modules.interview.review_data import (
    attach_candidate_sources, build_score_summary, parse_ready_report,
)


def _row(ident, score, created_at=None):
    return SimpleNamespace(
        id=ident, overall_score=score, created_at=created_at or datetime(2026, 1, 1),
        target_position="工程师", difficulty="medium", report_status="ready",
    )


def test_score_summary_uses_latest_and_immediately_previous_even_when_latest_is_null():
    rows = [
        _row(1, 8.3, datetime(2026, 1, 1)),
        _row(2, 8.6, datetime(2026, 1, 2)),
        _row(3, None, datetime(2026, 1, 3)),
    ]
    result = build_score_summary(rows)
    assert result["latest_interview"]["interview_id"] == 3
    assert result["latest_interview"]["overall_score"] is None
    assert result["previous_interview"]["interview_id"] == 2
    assert result["score_comparison"] is None


def test_score_summary_uses_id_as_deterministic_same_timestamp_tiebreaker_and_keeps_zero():
    timestamp = datetime(2026, 1, 1)
    result = build_score_summary([_row(9, 8, timestamp), _row(10, 0, timestamp)])
    assert result["latest_interview"]["interview_id"] == 10
    assert result["latest_interview"]["overall_score"] == 0
    assert result["score_comparison"] == {
        "latest_interview_id": 10, "previous_interview_id": 9, "delta": -8.0,
    }


def test_source_linking_requires_same_interview_candidate_unique_index_and_prompt():
    messages = [
        SimpleNamespace(id=11, interview_id=5, role="candidate", question_index=0, content="真实回答"),
        SimpleNamespace(id=12, interview_id=6, role="candidate", question_index=1, content="他人答案"),
        SimpleNamespace(id=13, interview_id=5, role="interviewer", question_index=1, content="系统问题"),
        SimpleNamespace(id=14, interview_id=5, role="candidate", question_index=1, content="未回答"),
    ]
    report = {"question_scores": [
        {"question": "Q1", "score": 0},
        {"question": "错序问题", "score": 8},
    ]}
    result = attach_candidate_sources(
        report, interview_id=5, questions=[{"question": "Q1"}, {"question": "Q2"}], messages=messages
    )
    q1, q2 = result["question_scores"]
    assert q1["source_status"] == "validated"
    assert q1["source_message_id"] == 11
    assert q1["answer"] == "真实回答"
    assert q1["score"] == 0  # real zero remains valid
    assert q2["source_status"] == "unavailable"
    assert q2["source_message_id"] is None
    assert q2["answer"] is None
    assert report["question_scores"][0].get("source_message_id") is None  # no input mutation


def test_source_linking_rejects_duplicate_candidates_and_duplicate_prompt_mapping():
    messages = [
        SimpleNamespace(id=1, interview_id=5, role="candidate", question_index=0, content="A"),
        SimpleNamespace(id=2, interview_id=5, role="candidate", question_index=0, content="B"),
    ]
    result = attach_candidate_sources(
        {"question_scores": [{"question": "same"}]}, interview_id=5,
        questions=[{"question": "same"}, {"index": 0, "question": "same"}], messages=messages,
    )
    row = result["question_scores"][0]
    assert row["source_status"] == "unavailable" and row["answer"] is None


def test_parse_ready_report_rejects_bad_or_empty_json():
    assert parse_ready_report("ready", "{") == ("failed", None)
    assert parse_ready_report("ready", "{}") == ("ready", {})
    assert parse_ready_report("pending", None) == ("pending", None)
