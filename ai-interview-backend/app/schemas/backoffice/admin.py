from ..base import BaseSchema, BaseResponseSchema, add_padded_id
from pydantic import EmailStr, Field
from typing import Literal, Optional


class AdminBase(BaseSchema):
    email: EmailStr
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    is_active: Optional[bool] = None


class AdminCreate(AdminBase):
    password: str
    # 保留旧客户端的默认角色；新版管理端显式选择角色，默认普通管理员。
    role: Literal["admin", "superadmin"] = "superadmin"


class AdminUpdate(BaseSchema):
    email: Optional[EmailStr] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    password: Optional[str] = None
    is_active: Optional[bool] = None
    # 此前该字段缺失，但路由 admin.py:111 会读取 admin_data.role —— 只要当前登录者
    # 不是超管就必然 AttributeError 500。该路径此前被「所有管理员都是超管」掩盖着。
    role: Optional[Literal["admin", "superadmin"]] = None


@add_padded_id()
class AdminResponse(BaseResponseSchema, AdminBase):
    is_active: bool
    role: str
    padded_id: Optional[str] = None

    @classmethod
    def model_validate(cls, admin):
        return super().model_validate(admin)


class AdminChangePassword(BaseSchema):
    current_password: str
    new_password: str = Field(..., min_length=8)

class ResetPassword(BaseSchema):
    password: str = Field(..., min_length=8)


class AdminFilter(BaseSchema):
    email: Optional[str] = None
    is_active: Optional[bool] = None
