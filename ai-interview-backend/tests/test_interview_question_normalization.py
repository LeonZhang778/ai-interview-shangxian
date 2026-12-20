import asyncio
from unittest.mock import AsyncMock

import pytest

from app.exceptions.http_exceptions import ValidationError
from app.modules.interview.service import InterviewService


def test_normalize_questions_matches_requested_count_and_trims_text():
    questions = InterviewService._normalize_questions(
        [
            {"index": 0, "question": " 第一题 "},
            {"index": 1, "question": "第二题"},
            {"index": 2, "question": "模型多生成的题目"},
        ],
        expected_count=2,
    )

    assert questions == [
        {"index": 0, "question": "第一题"},
        {"index": 1, "question": "第二题"},
    ]


def test_normalize_questions_rejects_too_few_questions():
    with pytest.raises(ValidationError, match="题目生成失败"):
        InterviewService._normalize_questions(
            [{"question": "只有一题"}], expected_count=2
        )


def test_normalize_questions_rejects_invalid_later_question():
    with pytest.raises(ValidationError, match="题目生成失败"):
        InterviewService._normalize_questions(
            [{"question": "第一题"}, {"question": "  "}], expected_count=2
        )


def test_normalize_questions_keeps_legacy_string_questions_as_objects():
    assert InterviewService._normalize_questions([" 第一题 "]) == [
        {"index": 0, "question": "第一题"}
    ]


def test_realtime_question_split_preserves_each_source_question(monkeypatch):
    monkeypatch.setattr(
        "app.modules.interview.service.AIService._chat",
        AsyncMock(return_value={
            "items": [
                {"index": 0, "questions": ["项目中如何做缓存？", "如何处理缓存一致性？"]},
                {"index": 1, "questions": ["如何设计回调幂等？"]},
            ]
        }),
    )
    result = asyncio.run(InterviewService._split_realtime_questions([
        {"question": "项目中如何做缓存以及如何处理一致性？"},
        {"question": "如何设计回调幂等？"},
    ]))
    assert [item["question"] for item in result] == [
        "项目中如何做缓存？", "如何处理缓存一致性？", "如何设计回调幂等？"
    ]
    assert [item["index"] for item in result] == [0, 1, 2]


def test_realtime_question_split_falls_back_to_original_when_a_source_is_omitted(monkeypatch):
    original = [{"question": "问题一？"}, {"question": "问题二？"}]
    monkeypatch.setattr(
        "app.modules.interview.service.AIService._chat",
        AsyncMock(return_value={"items": [{"index": 0, "questions": ["问题一？"]}]}),
    )
    result = asyncio.run(InterviewService._split_realtime_questions(original))
    assert result == original
