from fastapi import APIRouter, Depends, UploadFile, File, Form
from sqlalchemy.ext.asyncio import AsyncSession
from app.infrastructure.database.session import get_db
from app.api.client.deps import get_current_user
from app.api.rate_limit import check_heavy_ai_rate_limit
from app.modules.resume.service import resume_service
from app.schemas.response import ApiResponse
from app.models.user import User
from app.shared.exceptions.http import ValidationError

router = APIRouter()


@router.post("/upload")
async def upload_resume(
    file: UploadFile = File(...),
    target_position: str = Form(default="Python后端开发工程师"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """上传简历（PDF / DOCX / TXT / MD）并触发 AI 解析"""
    # 限流放在读取文件之前：既防刷解析，也避免有人反复上传大文件白占带宽与内存
    await check_heavy_ai_rate_limit(current_user)

    # 验证文件类型（与 document_parser 对齐）
    filename = file.filename or ""
    if not filename.lower().endswith((".pdf", ".docx", ".txt", ".md", ".text")):
        raise ValidationError(message="仅支持 PDF / DOCX / TXT / MD 格式文件")

    # 验证文件大小（最大 30MB），分块读取避免一次性大文件读入
    max_size = 30 * 1024 * 1024
    chunks = []
    total_size = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total_size += len(chunk)
        if total_size > max_size:
            raise ValidationError(message="文件大小不能超过 30MB")
        chunks.append(chunk)
    content = b"".join(chunks)

    result = await resume_service.upload_and_parse(
        db=db,
        user_id=current_user.id,
        file_content=content,
        file_name=filename,
        target_position=target_position
    )
    return ApiResponse.success(data=result)


@router.get("/{resume_id}")
async def get_resume(
    resume_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """获取简历详情（含解析内容和分析报告）"""
    result = await resume_service.get_resume(db, resume_id, current_user.id)
    return ApiResponse.success(data=result)


@router.delete("/{resume_id}")
async def delete_resume(
    resume_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """删除当前用户的一份历史简历。"""
    result = await resume_service.delete_resume(db, resume_id, current_user.id)
    return ApiResponse.success(data=result)


@router.post("/{resume_id}/retry")
async def retry_resume_parse(
    resume_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Retry a failed parse for a resume owned by the current user."""
    result = await resume_service.retry_parse_resume(db, resume_id, current_user.id)
    return ApiResponse.success(data=result)


@router.get("")
async def get_resumes(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """获取当前用户的所有简历列表"""
    result = await resume_service.get_user_resumes(db, current_user.id)
    return ApiResponse.success(data=result)
