from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db, transaction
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
from app.services.backoffice.ai_provider import ai_provider_service
from app.api.backoffice.deps import get_current_admin
from app.models.admin import Admin
from app.schemas.response import ApiResponse
from app.exceptions.http_exceptions import APIException
from typing import List


router = APIRouter()


@router.get("", response_model=List[AIProviderResponse])
async def list_providers(
    provider_type: str = None,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin)
):
    """获取AI服务商列表

    Args:
        provider_type: 可选过滤条件，text（文本生成）或 image（图片生成）
    """
    result = await ai_provider_service.list_providers(db, provider_type=provider_type)
    return ApiResponse.success(data=result)


@router.post("", response_model=AIProviderResponse)
async def create_provider(
    provider_data: AIProviderCreate,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin)
):
    """创建新的AI服务商配置

    需要superadmin权限
    """
    if current_admin.role != "superadmin":
        raise APIException(
            status_code=status.HTTP_403_FORBIDDEN,
            message="需要超级管理员权限"
        )

    async with transaction(db):
        result = await ai_provider_service.create_provider(db, provider_data)
        return ApiResponse.success(data=result)


@router.get("/{provider_id}", response_model=AIProviderResponse)
async def get_provider(
    provider_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin)
):
    """获取AI服务商详情"""
    result = await ai_provider_service.get_provider(db, provider_id)
    if not result:
        raise APIException(
            status_code=status.HTTP_404_NOT_FOUND,
            message="服务商配置不存在"
        )

    return ApiResponse.success(data=result)


@router.put("/{provider_id}", response_model=AIProviderResponse)
async def update_provider(
    provider_id: int,
    provider_data: AIProviderUpdate,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin)
):
    """更新AI服务商配置

    需要superadmin权限
    """
    if current_admin.role != "superadmin":
        raise APIException(
            status_code=status.HTTP_403_FORBIDDEN,
            message="需要超级管理员权限"
        )

    async with transaction(db):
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
    current_admin: Admin = Depends(get_current_admin)
):
    """删除AI服务商配置

    需要superadmin权限，不能删除激活中的服务商
    """
    if current_admin.role != "superadmin":
        raise APIException(
            status_code=status.HTTP_403_FORBIDDEN,
            message="需要超级管理员权限"
        )

    async with transaction(db):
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
    current_admin: Admin = Depends(get_current_admin)
):
    """测试API连接

    验证base_url和api_key是否可用，不需要写入数据库
    """
    result = await ai_provider_service.test_connection(
        base_url=request.base_url,
        api_key=request.api_key,
        extra_headers=request.extra_headers
    )
    return ApiResponse.success(data=result)


@router.post("/fetch-models", response_model=FetchModelsResponse)
async def fetch_models(
    request: FetchModelsRequest,
    current_admin: Admin = Depends(get_current_admin)
):
    """获取可用模型列表

    通过API拉取服务商提供的模型列表（OpenAI兼容接口 /v1/models）
    """
    result = await ai_provider_service.fetch_models(
        base_url=request.base_url,
        api_key=request.api_key,
        extra_headers=request.extra_headers
    )
    return ApiResponse.success(data=result)


@router.post("/{provider_id}/add-model")
async def add_model_to_provider(
    provider_id: int,
    model_data: AddModelRequest,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin)
):
    """手动添加模型到服务商

    需要superadmin权限
    """
    if current_admin.role != "superadmin":
        raise APIException(
            status_code=status.HTTP_403_FORBIDDEN,
            message="需要超级管理员权限"
        )

    async with transaction(db):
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
    current_admin: Admin = Depends(get_current_admin)
):
    """激活AI服务商

    需要superadmin权限。同类型只能有一个激活的服务商，激活时会自动停用同类型的其他服务商
    """
    if current_admin.role != "superadmin":
        raise APIException(
            status_code=status.HTTP_403_FORBIDDEN,
            message="需要超级管理员权限"
        )

    async with transaction(db):
        result = await ai_provider_service.activate_provider(db, provider_id)
        if not result:
            raise APIException(
                status_code=status.HTTP_404_NOT_FOUND,
                message="服务商配置不存在"
            )

        return ApiResponse.success(data={"message": "服务商激活成功"})
