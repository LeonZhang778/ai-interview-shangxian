from fastapi import APIRouter, BackgroundTasks, Request
from pydantic import BaseModel
from typing import Optional
from app.modules.tracking.service import tracking_service
from app.schemas.response import ApiResponse
from app.shared.utils.request import get_client_ip
import logging

router = APIRouter()
logger = logging.getLogger(__name__)


class PageViewRequest(BaseModel):
    page_path: str
    session_id: Optional[str] = None


@router.post("/pageview")
async def track_pageview(
    body: PageViewRequest,
    request: Request,
    background_tasks: BackgroundTasks,
):
    """记录页面浏览（公开接口，支持匿名）"""
    client_ip = get_client_ip(request)
    background_tasks.add_task(
        _save_pageview, body.page_path, body.session_id, client_ip
    )
    return ApiResponse.success(data=None)


async def _save_pageview(
    page_path: str,
    session_id: Optional[str],
    client_ip: Optional[str],
):
    from app.infrastructure.database.session import async_session
    try:
        async with async_session() as db:
            await tracking_service.save_pageview(
                db, page_path=page_path, session_id=session_id, client_ip=client_ip,
            )
    except Exception as exc:
        logger.warning("Failed to save pageview (%s)", type(exc).__name__)
