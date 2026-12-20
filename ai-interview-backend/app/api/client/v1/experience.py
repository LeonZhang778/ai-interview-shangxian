from typing import Optional
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.client.deps import get_current_user
from app.api.rate_limit import check_ai_rate_limit
from app.infrastructure.database.session import get_db
from app.models.user import User
from app.schemas.response import ApiResponse
from app.modules.experience.service import experience_service
from app.modules.interview.service import interview_service

router = APIRouter()


class ExperienceSubmit(BaseModel):
    title: str
    company: str
    position: str
    content: str
    level: Optional[str] = None
    round: Optional[str] = None
    summary: Optional[str] = None
    tags: Optional[list] = None
    is_anonymous: bool = False


class PracticeRequest(BaseModel):
    question_count: int = 5


class CommentCreate(BaseModel):
    content: str
    parent_id: Optional[int] = None


class CollectionGroupCreate(BaseModel):
    name: str


class CollectionGroupUpdate(BaseModel):
    name: Optional[str] = None
    sort_order: Optional[int] = None


class CollectionMove(BaseModel):
    group_id: Optional[int] = None


@router.get("")
async def get_experiences(
    company: Optional[str] = Query(None),
    position: Optional[str] = Query(None),
    level: Optional[str] = Query(None),
    round: Optional[str] = Query(None),
    q: Optional[str] = Query(None, description="关键词，匹配标题/公司/岗位"),
    sort: str = Query("latest"),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=50),
    db: AsyncSession = Depends(get_db)
):
    result = await experience_service.get_experiences(
        db=db,
        company=company,
        position=position,
        level=level,
        round_=round,
        q=q,
        sort=sort,
        page=page,
        size=size
    )
    return ApiResponse.success(data=result)


@router.get("/filters")
async def get_filter_options(
    db: AsyncSession = Depends(get_db)
):
    result = await experience_service.get_filter_options(db=db)
    return ApiResponse.success(data=result)


@router.post("/submit")
async def submit_experience(
    body: ExperienceSubmit,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await experience_service.submit_experience(
        db=db,
        user_id=current_user.id,
        title=body.title,
        company=body.company,
        position=body.position,
        content=body.content,
        level=body.level,
        round_=body.round,
        summary=body.summary,
        tags=body.tags,
        is_anonymous=body.is_anonymous,
    )
    return ApiResponse.success(data=result)


@router.get("/my/submissions")
async def get_my_experiences(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=50),
    status: Optional[str] = Query(None, description="pending/published/rejected/draft"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await experience_service.get_my_experiences(
        db=db, user_id=current_user.id, page=page, size=size, status=status
    )
    return ApiResponse.success(data=result)


@router.delete("/my/submissions/{experience_id}")
async def delete_my_experience(
    experience_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await experience_service.delete_my_experience(
        db=db, user_id=current_user.id, experience_id=experience_id
    )
    return ApiResponse.success(data=result)


@router.get("/my/submissions/{experience_id}")
async def get_my_experience_detail(
    experience_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await experience_service.get_my_experience_detail(
        db=db, user_id=current_user.id, experience_id=experience_id
    )
    return ApiResponse.success(data=result)


@router.put("/my/submissions/{experience_id}")
async def update_my_experience(
    experience_id: int,
    body: ExperienceSubmit,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await experience_service.update_my_experience(
        db=db,
        user_id=current_user.id,
        experience_id=experience_id,
        title=body.title,
        company=body.company,
        position=body.position,
        content=body.content,
        level=body.level,
        round_=body.round,
        summary=body.summary,
        tags=body.tags,
        is_anonymous=body.is_anonymous,
    )
    return ApiResponse.success(data=result)


@router.get("/collections/my")
async def get_my_collections(
    group_id: Optional[int] = Query(None),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await experience_service.get_user_collections(
        db=db, user_id=current_user.id, group_id=group_id, page=page, size=size
    )
    return ApiResponse.success(data=result)


@router.get("/collections/groups")
async def get_collection_groups(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await experience_service.get_collection_groups(db=db, user_id=current_user.id)
    return ApiResponse.success(data=result)


@router.post("/collections/groups")
async def create_collection_group(
    body: CollectionGroupCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await experience_service.create_collection_group(
        db=db, user_id=current_user.id, name=body.name
    )
    return ApiResponse.success(data=result)


@router.put("/collections/groups/{group_id}")
async def update_collection_group(
    group_id: int,
    body: CollectionGroupUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await experience_service.update_collection_group(
        db=db, user_id=current_user.id, group_id=group_id,
        name=body.name, sort_order=body.sort_order
    )
    return ApiResponse.success(data=result)


@router.delete("/collections/groups/{group_id}")
async def delete_collection_group(
    group_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await experience_service.delete_collection_group(
        db=db, user_id=current_user.id, group_id=group_id
    )
    return ApiResponse.success(data=result)


@router.put("/collections/{experience_id}/move")
async def move_collection(
    experience_id: int,
    body: CollectionMove,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await experience_service.move_collection(
        db=db, user_id=current_user.id, experience_id=experience_id, group_id=body.group_id
    )
    return ApiResponse.success(data=result)


@router.get("/{experience_id}")
async def get_experience_detail(
    experience_id: int,
    db: AsyncSession = Depends(get_db)
):
    result = await experience_service.get_experience_detail(
        db=db,
        experience_id=experience_id
    )
    return ApiResponse.success(data=result)


@router.post("/{experience_id}/practice")
async def start_practice(
    experience_id: int,
    body: PracticeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    # 该接口会调用 AI 依据面经现场出题，按常规档限流
    await check_ai_rate_limit(current_user)
    result = await interview_service.start_practice_from_experience(
        db=db,
        user_id=current_user.id,
        experience_id=experience_id,
        question_count=body.question_count
    )
    return ApiResponse.success(data=result)


@router.post("/{experience_id}/like")
async def like_experience(
    experience_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await experience_service.like_experience(
        db=db,
        experience_id=experience_id,
        user_id=current_user.id
    )
    return ApiResponse.success(data=result)


@router.post("/{experience_id}/collect")
async def collect_experience(
    experience_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await experience_service.collect_experience(
        db=db,
        experience_id=experience_id,
        user_id=current_user.id
    )
    return ApiResponse.success(data=result)


@router.get("/{experience_id}/comments")
async def get_comments(
    experience_id: int,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=50),
    db: AsyncSession = Depends(get_db)
):
    result = await experience_service.get_comments(
        db=db, experience_id=experience_id, page=page, size=size
    )
    return ApiResponse.success(data=result)


@router.post("/{experience_id}/comments")
async def create_comment(
    experience_id: int,
    body: CommentCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await experience_service.create_comment(
        db=db, experience_id=experience_id,
        user_id=current_user.id, content=body.content,
        parent_id=body.parent_id
    )
    return ApiResponse.success(data=result)


@router.delete("/comments/{comment_id}")
async def delete_comment(
    comment_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    await experience_service.delete_comment(
        db=db, comment_id=comment_id, user_id=current_user.id
    )
    return ApiResponse.success(message="评论已删除")


@router.get("/{experience_id}/interaction-status")
async def get_interaction_status(
    experience_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    liked = await experience_service.check_user_liked(db, current_user.id, experience_id)
    collected = await experience_service.check_user_collected(db, current_user.id, experience_id)
    return ApiResponse.success(data={"liked": liked, "collected": collected})
