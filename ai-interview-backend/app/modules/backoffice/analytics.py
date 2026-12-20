"""Read models for backoffice analytics endpoints."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import Date, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.experience import Experience
from app.models.image_task import ImageTask
from app.models.interview import Interview
from app.models.page_view import PageView
from app.models.user import User


def _value_for_day(rows, days: int, start_date: datetime) -> dict[str, list]:
    date_count = {str(row.date): row.count for row in rows}
    labels = []
    data = []
    for offset in range(days):
        day = (start_date + timedelta(days=offset)).strftime("%Y-%m-%d")
        labels.append(day)
        data.append(date_count.get(day, 0))
    return {"labels": labels, "data": data}


async def get_overview(db: AsyncSession) -> dict[str, int | float]:
    total_users = await db.scalar(select(func.count()).select_from(User)) or 0
    total_interviews = await db.scalar(select(func.count()).select_from(Interview)) or 0
    total_experiences = await db.scalar(select(func.count()).select_from(Experience)) or 0
    total_images = await db.scalar(select(func.count()).select_from(ImageTask)) or 0

    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    today_new_users = await db.scalar(
        select(func.count()).select_from(User).where(User.created_at >= today)
    ) or 0
    today_interviews = await db.scalar(
        select(func.count()).select_from(Interview).where(Interview.created_at >= today)
    ) or 0
    completed = await db.scalar(
        select(func.count()).select_from(Interview).where(Interview.status == "completed")
    ) or 0
    average_score_result = await db.scalar(
        select(func.avg(Interview.overall_score)).where(Interview.overall_score.isnot(None))
    )

    return {
        "total_users": int(total_users),
        "total_interviews": int(total_interviews),
        "total_experiences": int(total_experiences),
        "total_images": int(total_images),
        "today_new_users": int(today_new_users),
        "today_interviews": int(today_interviews),
        "completion_rate": round(completed / total_interviews, 2) if total_interviews else 0,
        "average_score": round(float(average_score_result), 1) if average_score_result else 0,
    }


async def get_daily_trend(db: AsyncSession, timestamp_column, days: int) -> dict[str, list]:
    start_date = datetime.now(timezone.utc) - timedelta(days=days)
    day_column = cast(timestamp_column, Date)
    result = await db.execute(
        select(day_column.label("date"), func.count().label("count"))
        .where(timestamp_column >= start_date)
        .group_by(day_column)
        .order_by(day_column)
    )
    return _value_for_day(result.all(), days, start_date)


async def get_geo_distribution(db: AsyncSession) -> dict[str, list | int]:
    country_result = await db.execute(
        select(PageView.country, func.count().label("count"))
        .where(PageView.country.isnot(None))
        .group_by(PageView.country)
        .order_by(func.count().desc())
        .limit(10)
    )
    province_result = await db.execute(
        select(PageView.province, func.count().label("count"))
        .where(PageView.province.isnot(None))
        .group_by(PageView.province)
        .order_by(func.count().desc())
        .limit(10)
    )
    unique_ips = await db.scalar(
        select(func.count(func.distinct(PageView.ip))).where(PageView.ip.isnot(None))
    ) or 0
    return {
        "top_countries": [{"name": row.country, "count": row.count} for row in country_result.all() if row.country],
        "top_provinces": [{"name": row.province, "count": row.count} for row in province_result.all() if row.province],
        "unique_ips": int(unique_ips),
    }


async def get_active_users(db: AsyncSession) -> dict[str, int]:
    now = datetime.now(timezone.utc)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_ago = now - timedelta(days=7)
    dau = await db.scalar(
        select(func.count()).select_from(User)
        .where(User.last_active_at >= today, User.is_guest.is_(False))
    ) or 0
    wau = await db.scalar(
        select(func.count()).select_from(User)
        .where(User.last_active_at >= week_ago, User.is_guest.is_(False))
    ) or 0
    today_pv = await db.scalar(
        select(func.count()).select_from(PageView).where(PageView.created_at >= today)
    ) or 0
    today_uv = await db.scalar(
        select(func.count(func.distinct(PageView.session_id)))
        .where(PageView.created_at >= today, PageView.session_id.isnot(None))
    ) or 0
    return {"dau": int(dau), "wau": int(wau), "today_pv": int(today_pv), "today_uv": int(today_uv)}
