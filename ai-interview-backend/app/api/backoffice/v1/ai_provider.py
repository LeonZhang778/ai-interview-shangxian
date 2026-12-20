from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.infrastructure.database.session import get_db, transaction
from app.schemas.backoffice.ai_provider import (
    AIProviderCreate,
    AIProviderUpdate,
    AIProviderResponse,
    TestConnectionRequest,
    TestConnectionResponse,
    FetchModelsRequest,
    FetchModelsResponse,
    AddModelRequest,
    ActivateProviderRequest,
)
from app.modules.backoffice.ai_provider import ai_provider_service
from app.api.backoffice.deps import require_superadmin
from app.shared.audit import log_audit, stage_audit
from app.models.admin import Admin
from app.schemas.response import ApiResponse
from app.shared.exceptions.http import APIException
from typing import List

from .realtime_voice import router as voice_router

router = APIRouter()
router.include_router(voice_router)


@router.get("", response_model=List[AIProviderResponse])
async def list_providers(
    provider_type: str = None,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(require_superadmin)
):
    """获取AI服务商列表

    Args:
        provider_type: 可选过滤条件，text（文本生成）、image（图片生成）或 realtime_voice（实时语音）
    """
    result = await ai_provider_service.list_providers(db, provider_type=provider_type)
    await log_audit(db, current_admin.id, "list", "ai_provider")
    return ApiResponse.success(data=result)


@router.post("", response_model=AIProviderResponse)
async def create_provider(
    provider_data: AIProviderCreate,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(require_superadmin)
):
    """创建新的AI服务商配置

    需要superadmin权限
    """
    async with transaction(db):
        result = await ai_provider_service.create_provider(db, provider_data)
        stage_audit(db, current_admin.id, "create", "ai_provider", result.id)
        return ApiResponse.success(data=result)


@router.get("/{provider_id}", response_model=AIProviderResponse)
async def get_provider(
    provider_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(require_superadmin)
):
    """获取AI服务商详情"""
    result = await ai_provider_service.get_provider(db, provider_id)
    if not result:
        raise APIException(
            status_code=status.HTTP_404_NOT_FOUND,
            message="服务商配置不存在"
        )

    await log_audit(db, current_admin.id, "view", "ai_provider", provider_id)
    return ApiResponse.success(data=result)


@router.put("/{provider_id}", response_model=AIProviderResponse)
async def update_provider(
    provider_id: int,
    provider_data: AIProviderUpdate,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(require_superadmin)
):
    """更新AI服务商配置

    需要superadmin权限
    """
    async with transaction(db):
        stage_audit(db, current_admin.id, "update", "ai_provider", provider_id)
        result = await ai_provider_service.update_provider(
            db,
            provider_id,
            provider_data.model_dump(exclude_unset=True)
        )
        if not result:
            raise APIException(
                status_code=status.HTTP_404_NOT_FOUND,
                message="服务商配置不存在"
            )

        return ApiResponse.success(data=result)


@router.delete("/{provider_id}")
async def delete_provider(
    provider_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(require_superadmin)
):
    """删除AI服务商配置

    需要superadmin权限，不能删除激活中的服务商
    """
    async with transaction(db):
        stage_audit(db, current_admin.id, "delete", "ai_provider", provider_id)
        result = await ai_provider_service.delete_provider(db, provider_id)
        if not result:
            raise APIException(
                status_code=status.HTTP_404_NOT_FOUND,
                message="服务商配置不存在"
            )

        return ApiResponse.success(data={"message": "服务商配置删除成功"})


@router.post("/test-connection", response_model=TestConnectionResponse)
async def test_connection(
    request: TestConnectionRequest,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(require_superadmin)
):
    """测试API连接

    验证base_url和api_key是否可用，不需要写入数据库
    """
    result = await ai_provider_service.test_connection(
        base_url=request.base_url,
        api_key=request.api_key,
        extra_headers=request.extra_headers
    )
    await log_audit(db, current_admin.id, "test_connection", "ai_provider")
    return ApiResponse.success(data=result)


@router.post("/fetch-models", response_model=FetchModelsResponse)
async def fetch_models(
    request: FetchModelsRequest,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(require_superadmin)
):
    """获取可用模型列表

    通过API拉取服务商提供的模型列表（OpenAI兼容接口 /v1/models）
    """
    async with transaction(db):
        stage_audit(db, current_admin.id, "fetch_models", "ai_provider", request.provider_id)
        result = await ai_provider_service.fetch_models(
            base_url=request.base_url,
            api_key=request.api_key,
            extra_headers=request.extra_headers,
            db=db,
            provider_id=request.provider_id,
        )
    return ApiResponse.success(data=result)


@router.post("/{provider_id}/add-model")
async def add_model_to_provider(
    provider_id: int,
    model_data: AddModelRequest,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(require_superadmin)
):
    """手动添加模型到服务商

    需要superadmin权限
    """
    async with transaction(db):
        stage_audit(db, current_admin.id, "add_model", "ai_provider", provider_id)
        result = await ai_provider_service.add_model(db, provider_id, model_data)
        if not result:
            raise APIException(
                status_code=status.HTTP_404_NOT_FOUND,
                message="服务商配置不存在"
            )

        return ApiResponse.success(data={"message": "模型添加成功"})


@router.post("/{provider_id}/activate")
async def activate_provider(
    provider_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(require_superadmin)
):
    """激活AI服务商

    需要superadmin权限。同类服务商按优先级参与调用
    """
    async with transaction(db):
        stage_audit(db, current_admin.id, "activate", "ai_provider", provider_id)
        result = await ai_provider_service.activate_provider(db, provider_id)
        if not result:
            raise APIException(
                status_code=status.HTTP_404_NOT_FOUND,
                message="服务商配置不存在"
            )

        return ApiResponse.success(data={"message": "服务商激活成功"})
