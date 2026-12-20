import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.interview import Interview
from app.modules.interview.weakness_repository import weakness_repository

logger = logging.getLogger(__name__)


class WeaknessService:
    @staticmethod
    def _parse_report(value: Any) -> dict[str, Any] | None:
        if isinstance(value, dict):
            return value
        if not isinstance(value, str) or not value.strip():
            return None
        try:
            parsed = json.loads(value)
        except (TypeError, json.JSONDecodeError):
            return None
        return parsed if isinstance(parsed, dict) else None

    @staticmethod
    def _clean_keywords(values: Any) -> list[str]:
        if not isinstance(values, list):
            return []
        cleaned: list[str] = []
        seen: set[str] = set()
        for value in values:
            if not isinstance(value, str):
                continue
            keyword = value.strip().lower()[:100]
            if keyword and keyword not in seen:
                seen.add(keyword)
                cleaned.append(keyword)
        return cleaned

    @staticmethod
    def _current_contribution(interview: Interview) -> tuple[list[str], float | None, datetime] | None:
        if interview.status != "completed" or interview.report_status != "ready":
            return None
        report = WeaknessService._parse_report(interview.report)
        if report is None or not isinstance(report.get("weaknesses"), list):
            return None
        keywords = WeaknessService._clean_keywords(report["weaknesses"])
        if not keywords:
            return None

        occurred_at = interview.created_at or interview.updated_at
        if occurred_at is None:
            occurred_at = datetime.now(timezone.utc)
        elif occurred_at.tzinfo is None:
            occurred_at = occurred_at.replace(tzinfo=timezone.utc)
        score = float(interview.overall_score) if interview.overall_score is not None else None
        return keywords, score, occurred_at

    @staticmethod
    async def _replace_interview_contribution(db: AsyncSession, user_id: int, interview: Interview) -> bool:
        # Delete and insert in the same transaction. Readers see either the previous
        # report snapshot or the replacement, never a partially replaced set.
        await weakness_repository.delete_interview_contributions(db, user_id, interview.id)
        contribution = WeaknessService._current_contribution(interview)
        if contribution is None:
            return False
        keywords, score, occurred_at = contribution
        await weakness_repository.add_contributions(
            db, user_id=user_id, interview=interview,
            keywords=keywords, score=score, occurred_at=occurred_at,
        )
        return True

    @staticmethod
    async def record_from_interview(db: AsyncSession, user_id: int, interview_id: int) -> None:
        """Idempotently synchronize one source from its latest committed report state.

        Safe for retries and stale queue deliveries: the job carries only a source ID;
        the service always reads the current authoritative interview row.
        """
        try:
            if not await weakness_repository.lock_user(db, user_id):
                return
            interview = await weakness_repository.get_interview_for_update(db, interview_id, user_id)
            if interview is None:
                await db.commit()
                return
            await WeaknessService._replace_interview_contribution(db, user_id, interview)
            await db.commit()
        except Exception:
            await db.rollback()
            raise

    @staticmethod
    async def rebuild_for_user(db: AsyncSession, user_id: int) -> dict[str, int]:
        """Atomically reconstruct a user's contributions from current valid reports.

        This is also the recovery path for a report whose post-commit side effect failed.
        The per-user row lock serializes live updates and rebuilds; the old aggregate-only
        weakness_stats table is intentionally not used as a historical source.
        """
        try:
            if not await weakness_repository.lock_user(db, user_id):
                return {"reports": 0, "contributions": 0}
            interviews = await weakness_repository.list_interviews_for_update(db, user_id)
            await weakness_repository.delete_user_contributions(db, user_id)
            reports = contributions = 0
            for interview in interviews:
                current = WeaknessService._current_contribution(interview)
                if current is None:
                    continue
                keywords, score, occurred_at = current
                await weakness_repository.add_contributions(
                    db, user_id=user_id, interview=interview,
                    keywords=keywords, score=score, occurred_at=occurred_at,
                )
                reports += 1
                contributions += len(keywords)
            await db.commit()
            return {"reports": reports, "contributions": contributions}
        except Exception:
            await db.rollback()
            raise

    @staticmethod
    async def get_weakness_heatmap(db: AsyncSession, user_id: int, limit: int = 30) -> Dict:
        stats = await weakness_repository.list_for_user(db, user_id, limit)
        max_count = max([item.count or 0 for item in stats], default=1)
        items = [{
            "keyword": item.keyword,
            "count": item.count or 0,
            "scored_count": item.scored_count or 0,
            "avg_score": round(item.avg_score, 1) if item.avg_score is not None else None,
            "last_occurred_at": item.last_occurred_at.isoformat() if item.last_occurred_at else None,
            "heat": round((item.count or 0) / max_count, 2),
        } for item in stats]
        return {"items": items, "total": len(items), "top_3": items[:3]}

    @staticmethod
    async def get_mistake_dashboard(db: AsyncSession, user_id: int) -> Dict:
        total_mistakes = await weakness_repository.count_mistake_notes(db, user_id)
        notes = await weakness_repository.list_recent_mistake_notes(db, user_id)
        heatmap = await WeaknessService.get_weakness_heatmap(db, user_id)
        return {
            "mistake_count": total_mistakes,
            "recent_mistakes": [{
                "id": note.id,
                "title": note.title,
                "tags": note.tags,
                "summary": note.summary,
                "updated_at": note.updated_at.isoformat() if note.updated_at else None,
            } for note in notes],
            "weakness": heatmap,
        }

    @staticmethod
    async def get_recommended_practice(
        db: AsyncSession,
        user_id: int,
        limit: int = 5,
    ) -> List[Dict]:
        weaknesses = await weakness_repository.list_for_user(db, user_id, limit)
        recommendations = []
        for weakness in weaknesses:
            experiences = await weakness_repository.search_practice_experiences(db, weakness.keyword)
            recommendations.append({
                "keyword": weakness.keyword,
                "count": weakness.count or 0,
                "experiences": [{
                    "id": exp.id,
                    "title": exp.title,
                    "company": exp.company,
                    "position": exp.position,
                    "summary": exp.summary,
                } for exp in experiences],
            })
        return recommendations


weakness_service = WeaknessService()
