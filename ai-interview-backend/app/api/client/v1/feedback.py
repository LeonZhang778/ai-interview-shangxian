from typing import Optional
from fastapi import APIRouter, Depends, Query
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings
from app.core.security import AuthBase
from app.infrastructure.database.session import get_db
from app.models.user import User
from app.modules.auth.service import client_auth_service
from app.modules.feedback.service import feedback_service
from app.schemas.response import ApiResponse

router = APIRouter()
oauth2_scheme_optional = OAuth2PasswordBearer(tokenUrl=f"{settings.API_V1_STR}/auth/login", auto_error=False)

async def get_current_user_optional(token: Optional[str] = Depends(oauth2_scheme_optional), db: AsyncSession = Depends(get_db)) -> Optional[User]:
    if not token:
        return None
    payload = AuthBase.verify_token(token, scope="client")
    if not payload:
        return None
    return await client_auth_service.get_active_user(db, int(payload.get("sub")))

class SubmitFeedbackRequest(BaseModel):
    content: str
    feedback_type: str = "bug"
    contact: Optional[str] = None
    page_url: Optional[str] = None
    screenshot_url: Optional[str] = None

@router.post("")
async def submit_feedback(req: SubmitFeedbackRequest, db: AsyncSession = Depends(get_db), current_user: Optional[User] = Depends(get_current_user_optional)):
    item_id = await feedback_service.submit(db, user_id=current_user.id if current_user else None, content=req.content, feedback_type=req.feedback_type, contact=req.contact, page_url=req.page_url, screenshot_url=req.screenshot_url)
    return ApiResponse.success(data={"id": item_id})

@router.get("/my")
async def my_feedbacks(page: int = Query(1, ge=1), per_page: int = Query(20, ge=1, le=100), db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user_optional)):
    if not current_user:
        return ApiResponse.failed(message="请先登录", body_code=1002, http_code=401)
    return ApiResponse.success(data=await feedback_service.list_user(db, user_id=current_user.id, page=page, per_page=per_page))
