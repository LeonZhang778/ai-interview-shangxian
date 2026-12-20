from sqlalchemy.ext.asyncio import AsyncSession
from app.models.admin import Admin, UserRole
from app.modules.backoffice.repository import admin_repository
from app.schemas.backoffice.admin import AdminCreate, AdminResponse
from app.shared.exceptions.http import APIException
from typing import List, Optional
from fastapi import status
from app.core.security import AuthBase


class AdminService:
    @staticmethod
    async def create_admin(db: AsyncSession, admin_data: AdminCreate) -> AdminResponse:
        """创建新管理员"""
        # 检查邮箱是否已存在
        if await admin_repository.get_by_email(db, admin_data.email):
            raise APIException(
                status_code=status.HTTP_400_BAD_REQUEST,
                message="Email already exists"
            )
        
        # 创建新管理员
        hashed_password = await AuthBase.hash_token_async(admin_data.password)
        admin = Admin(
            email=admin_data.email,
            first_name=admin_data.first_name,
            last_name=admin_data.last_name,
            password=hashed_password,
            is_active=admin_data.is_active,
            # 角色由入参决定（此前硬编码 superadmin，导致永远创建不出低权限管理员）
            role=admin_data.role,
        )
        
        await admin_repository.create(db, admin)
        
        return AdminResponse.model_validate(admin)
    
    @staticmethod
    async def get_admin(db: AsyncSession, admin_id: int) -> Optional[AdminResponse]:
        """获取管理员详情"""
        admin = await admin_repository.get_by_id(db, admin_id)
        
        if not admin:
            return None
        
        return AdminResponse.model_validate(admin)
    
    @staticmethod
    async def get_admin_by_email(db: AsyncSession, email: str) -> Optional[Admin]:
        """通过邮箱获取管理员"""
        return await admin_repository.get_by_email(db, email)
    
    @staticmethod
    async def list_admins(db: AsyncSession, offset: int = 0, limit: int = 100, email: str = None, sort_by: str = None, sort_order: str = "desc") -> List[AdminResponse]:
        """获取所有管理员列表"""
        admins = await admin_repository.list(db, offset, limit, email, sort_by, sort_order)
        
        return [AdminResponse.model_validate(admin) for admin in admins]
    
    @staticmethod
    async def get_admins_query(db: AsyncSession, email: str = None, sort_by: str = None, sort_order: str = "desc"):
        """获取管理员查询对象，用于分页
        
        Args:
            db: 数据库会话
            email: 可选的邮箱过滤条件
            sort_by: 排序字段，默认为 created_at
            sort_order: 排序方向，asc 或 desc
        """
        return admin_repository.build_list_query(email, sort_by, sort_order)
    
    @staticmethod
    async def update_admin(db: AsyncSession, admin_id: int, admin_data: dict) -> Optional[AdminResponse]:
        """更新管理员信息"""
        # 先检查管理员是否存在
        admin = await admin_repository.get_by_id(db, admin_id)
        
        if not admin:
            return None
        
        if "email" in admin_data and admin_data["email"] is None:
            raise APIException(status_code=400, message="邮箱不能为空")
        update_data = {}
        
        # 检查邮箱是否需要更新且是否已存在
        if "email" in admin_data and admin_data["email"] != admin.email:
            if await admin_repository.get_by_email(db, admin_data["email"], exclude_id=admin_id):
                raise APIException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    message="Email already exists"
                )
            update_data["email"] = admin_data["email"]
        
        # 更新名字
        if "first_name" in admin_data:
            update_data["first_name"] = admin_data["first_name"]
        
        # 更新名字
        if "last_name" in admin_data:
            update_data["last_name"] = admin_data["last_name"]
        
        if any(k in admin_data and admin_data[k] is None for k in ("role", "is_active")):
            raise APIException(status_code=400, message="角色和启用状态不能为空")
        if admin.is_active and admin.role == UserRole.SUPERADMIN:
            if admin_data.get("is_active") is False or admin_data.get("role") == UserRole.ADMIN:
                await AdminService._assert_not_last_superadmin(db, action="禁用或降级")
        for key in ("is_active", "role"):
            if key in admin_data:
                update_data[key] = admin_data[key]

        # 执行更新
        if update_data:
            admin = await admin_repository.update_fields(db, admin_id, update_data)
        
        return AdminResponse.model_validate(admin)
    
    @staticmethod
    async def delete_admin(db: AsyncSession, admin_id: int) -> bool:
        """删除管理员"""
        # 先检查管理员是否存在
        admin = await admin_repository.get_by_id(db, admin_id)
        
        if not admin:
            return False

        # 同 update_admin：不允许删掉最后一个超管，否则后台无人能再管理管理员
        if admin.is_active and admin.role == UserRole.SUPERADMIN:
            await AdminService._assert_not_last_superadmin(db, action="删除")

        if await admin_repository.has_audit_history(db, admin_id):
            raise APIException(status_code=409, message="该管理员已有审计记录，请改为禁用账号")
        await admin_repository.delete_admin(db, admin_id)
        
        return True
    
    @staticmethod
    async def change_password(db: AsyncSession, admin_id: int, current_password: str, new_password: str) -> bool:
        """修改管理员密码"""
        # 先检查管理员是否存在
        admin = await admin_repository.get_by_id(db, admin_id)
        
        if not admin:
            return False
        
        # 验证当前密码
        if not await AuthBase.verify_token_hash_async(current_password, admin.password):
            raise APIException(
                status_code=status.HTTP_400_BAD_REQUEST,
                message="Current password is incorrect"
            )
        
        # 更新密码
        hashed_password = await AuthBase.hash_token_async(new_password)
        await admin_repository.update_password(db, admin_id, hashed_password)
        
        return True
    
    @staticmethod
    async def reset_password(db: AsyncSession, admin_id: int, new_password: str) -> bool:
        """重置管理员密码（仅超管可操作）"""
        # 先检查管理员是否存在
        admin = await admin_repository.get_by_id(db, admin_id)
        
        if not admin:
            return False
        
        # 更新密码
        hashed_password = await AuthBase.hash_token_async(new_password)
        await admin_repository.update_password(db, admin_id, hashed_password)
        
        return True

    @staticmethod
    async def _count_superadmins(db: AsyncSession) -> int:
        """当前超管数量，用于「不能失去最后一个超管」的保护。"""
        return await admin_repository.count_superadmins(db)

    @staticmethod
    async def _assert_not_last_superadmin(db: AsyncSession, action: str) -> None:
        """最后一个超管不允许被降级或删除 —— 否则后台将无人能再管理管理员。"""
        if await AdminService._count_superadmins(db) <= 1:
            raise APIException(
                status_code=status.HTTP_400_BAD_REQUEST,
                message=f"系统必须保留至少一个超级管理员，无法{action}最后一个超管"
            )


# 创建服务实例
admin_service = AdminService()
