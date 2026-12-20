import asyncio
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.models.interview import Interview
from app.modules.interview import weakness as weakness_module


class FakeDb:
    def __init__(self):
        self.commits = 0
        self.rollbacks = 0

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1


class FakeRepository:
    def __init__(self, interviews):
        self.interviews = interviews
        self.rows = {}
        self.legacy_stats = {"sql": 99}  # Must never be used as a source of truth.

    async def lock_user(self, db, user_id):
        return any(item.user_id == user_id for item in self.interviews)

    async def get_interview_for_update(self, db, interview_id, user_id):
        return next((item for item in self.interviews
                     if item.id == interview_id and item.user_id == user_id), None)

    async def list_interviews_for_update(self, db, user_id):
        return [item for item in self.interviews if item.user_id == user_id]

    async def delete_interview_contributions(self, db, user_id, interview_id):
        self.rows = {key: value for key, value in self.rows.items()
                     if not (key[0] == user_id and key[1] == interview_id)}

    async def delete_user_contributions(self, db, user_id):
        self.rows = {key: value for key, value in self.rows.items() if key[0] != user_id}

    async def add_contributions(self, db, *, user_id, interview, keywords, score, occurred_at):
        for keyword in keywords:
            key = (user_id, interview.id, keyword)
            self.rows[key] = {"score": score, "occurred_at": occurred_at}


def make_interview(interview_id=1, user_id=7, *, report_status="ready", status="completed",
                   report='{"weaknesses": [" SQL ", "sql", " API "]}', score=Decimal("8.0")):
    interview = Interview(
        id=interview_id, user_id=user_id, status=status,
        report_status=report_status, report=report, overall_score=score,
    )
    interview.created_at = datetime(2026, 1, interview_id, tzinfo=timezone.utc)
    interview.updated_at = interview.created_at
    return interview


@pytest.mark.unit
def test_keyword_normalization_and_invalid_report_rules():
    clean = weakness_module.WeaknessService._clean_keywords
    assert clean([" SQL ", "sql", " Api ", "", None, 42]) == ["sql", "api"]
    assert clean(["X" * 101, "x" * 100]) == ["x" * 100]

    invalid = make_interview(report="not-json")
    assert weakness_module.WeaknessService._current_contribution(invalid) is None
    invalid = make_interview(report='{"weaknesses": "sql"}')
    assert weakness_module.WeaknessService._current_contribution(invalid) is None
    assert weakness_module.WeaknessService._current_contribution(
        make_interview(report_status="pending")
    ) is None
    assert weakness_module.WeaknessService._current_contribution(
        make_interview(status="in_progress")
    ) is None


@pytest.mark.unit
def test_record_is_idempotent_and_replaces_current_source(monkeypatch):
    repo = FakeRepository([make_interview()])
    monkeypatch.setattr(weakness_module, "weakness_repository", repo)
    db = FakeDb()

    for _ in range(3):
        asyncio.run(weakness_module.WeaknessService.record_from_interview(db, 7, 1))
    assert set(repo.rows) == {(7, 1, "sql"), (7, 1, "api")}
    assert db.commits == 3

    repo.interviews[0].report = '{"weaknesses": ["sql", "cache"]}'
    repo.interviews[0].overall_score = Decimal("6.0")
    asyncio.run(weakness_module.WeaknessService.record_from_interview(db, 7, 1))
    assert set(repo.rows) == {(7, 1, "sql"), (7, 1, "cache")}
    assert repo.rows[(7, 1, "sql")]["score"] == 6.0

    repo.interviews[0].report_status = "failed"
    asyncio.run(weakness_module.WeaknessService.record_from_interview(db, 7, 1))
    assert repo.rows == {}


@pytest.mark.unit
def test_rebuild_is_repeatable_scoped_and_handles_null_and_zero(monkeypatch):
    interviews = [
        make_interview(1, report='{"weaknesses": ["SQL"]}', score=Decimal("8.0")),
        make_interview(2, report='{"weaknesses": ["sql"]}', score=None),
        make_interview(3, report='{"weaknesses": ["sql"]}', score=Decimal("0.0")),
        make_interview(4, user_id=8, report='{"weaknesses": ["private"]}'),
        make_interview(5, report_status="pending", report='{"weaknesses": ["stale"]}'),
    ]
    repo = FakeRepository(interviews)
    repo.rows[(7, 999, "stale-aggregate")] = {"score": 9, "occurred_at": datetime.now(timezone.utc)}
    repo.rows[(8, 77, "other-user")] = {"score": 9, "occurred_at": datetime.now(timezone.utc)}
    monkeypatch.setattr(weakness_module, "weakness_repository", repo)

    db = FakeDb()
    first = asyncio.run(weakness_module.WeaknessService.rebuild_for_user(db, 7))
    snapshot = dict(repo.rows)
    second = asyncio.run(weakness_module.WeaknessService.rebuild_for_user(db, 7))

    assert first == second == {"reports": 3, "contributions": 3}
    assert repo.rows == snapshot
    assert (8, 77, "other-user") in repo.rows
    scores = [repo.rows[(7, interview_id, "sql")]["score"] for interview_id in (1, 2, 3)]
    assert scores == [8.0, None, 0.0]
    assert repo.legacy_stats == {"sql": 99}


@pytest.mark.unit
def test_wrong_owner_does_not_touch_other_users_source(monkeypatch):
    repo = FakeRepository([make_interview(1, user_id=8)])
    repo.rows[(8, 1, "secret")] = {"score": 5, "occurred_at": datetime.now(timezone.utc)}
    monkeypatch.setattr(weakness_module, "weakness_repository", repo)
    asyncio.run(weakness_module.WeaknessService.record_from_interview(FakeDb(), 7, 1))
    assert (8, 1, "secret") in repo.rows


@pytest.mark.unit
def test_heatmap_keeps_legacy_fields_and_exposes_scored_sample_count(monkeypatch):
    from app.modules.interview.weakness_repository import WeaknessSummary

    class ReadRepository:
        async def list_for_user(self, db, user_id, limit):
            assert user_id == 7
            return [WeaknessSummary("sql", 3, 2, 4.0, datetime(2026, 1, 3, tzinfo=timezone.utc))]

    monkeypatch.setattr(weakness_module, "weakness_repository", ReadRepository())
    data = asyncio.run(weakness_module.WeaknessService.get_weakness_heatmap(FakeDb(), 7))
    assert data["items"][0] == {
        "keyword": "sql", "count": 3, "scored_count": 2,
        "avg_score": 4.0, "last_occurred_at": "2026-01-03T00:00:00+00:00", "heat": 1.0,
    }
