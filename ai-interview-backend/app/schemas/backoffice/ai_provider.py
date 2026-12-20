from pydantic import BaseModel, ConfigDict, Field, field_validator
from typing import Optional, Dict, List, Any
from datetime import datetime


class AIProviderBase(BaseModel):
    """AI服务商基础Schema"""
    name: str = Field(..., min_length=1, max_length=100, description="服务商显示名称")
    provider_type: str = Field(..., pattern="^(text|image|realtime_voice)$", description="服务类型: text | image | realtime_voice")
    base_url: str = Field(..., min_length=1, max_length=500, description="API Base URL")
    api_key: str = Field(..., min_length=1, description="API密钥")
    extra_headers: Optional[Dict[str, str]] = Field(None, description="额外HTTP请求头")
    extra_options: Optional[Dict[str, Any]] = Field(None, description="Provider options; set supports_json_schema=true after capability verification")
    selected_model: Optional[str] = Field(None, max_length=100, description="当前选中的模型ID")
    models: Optional[List[Dict[str, Any]]] = Field(default_factory=list, description="持久化的可选模型目录")
    priority: int = Field(
        1,
        ge=1,
        le=100,
        description="故障转移优先级：1=主用，2=备用，3=降级备用",
    )


class AIProviderCreate(AIProviderBase):
    """创建AI服务商Schema"""
    pass


class AIProviderUpdate(BaseModel):
    """更新AI服务商Schema（所有字段可选）"""
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    provider_type: Optional[str] = Field(None, pattern="^(text|image|realtime_voice)$")
    base_url: Optional[str] = Field(None, min_length=1, max_length=500)
    api_key: Optional[str] = Field(None, min_length=1)
    extra_headers: Optional[Dict[str, str]] = None
    extra_options: Optional[Dict[str, Any]] = None
    selected_model: Optional[str] = Field(None, max_length=100)
    models: Optional[List[Dict[str, Any]]] = None
    priority: Optional[int] = Field(None, ge=1, le=100)


class AIProviderResponse(AIProviderBase):
    """AI服务商响应Schema"""
    id: int
    models: Optional[List[Dict[str, Any]]] = Field(None, description="可用模型列表")
    is_active: bool = Field(..., description="是否为当前激活的服务商")
    last_test_status: Optional[str] = Field(None, description="最后一次连接测试状态")
    last_test_message: Optional[str] = Field(None, description="最后一次连接测试消息")
    created_at: datetime
    updated_at: datetime
    last_called_at: Optional[datetime] = None
    last_call_status: Optional[str] = None
    last_call_model: Optional[str] = None

    @field_validator("api_key", mode="before")
    @classmethod
    def redact_api_key(cls, value):
        """Never return provider secrets to a browser client."""
        return "********" if value else ""

    model_config = ConfigDict(from_attributes=True)


class TestConnectionRequest(BaseModel):
    """测试API连接请求Schema"""
    base_url: str = Field(..., min_length=1, max_length=500)
    api_key: str = Field(..., min_length=1)
    extra_headers: Optional[Dict[str, str]] = None


class TestConnectionResponse(BaseModel):
    """测试API连接响应Schema"""
    status: str = Field(..., description="测试状态: success | failed")
    message: str = Field(..., description="测试消息")
    response_time_ms: Optional[int] = Field(None, description="响应时间（毫秒）")


class FetchModelsRequest(BaseModel):
    """获取模型列表请求Schema；编辑已有配置时可复用已保存的密钥。"""
    base_url: str = Field(..., min_length=1, max_length=500)
    api_key: Optional[str] = Field(None)
    extra_headers: Optional[Dict[str, str]] = None
    provider_id: Optional[int] = Field(None, gt=0, description="编辑已有服务商时传入，用于持久化模型目录")


class ModelInfo(BaseModel):
    """模型信息Schema"""
    id: str = Field(..., description="模型ID")
    name: Optional[str] = Field(None, description="模型显示名称")
    context_window: Optional[int] = Field(None, description="上下文窗口大小")
    max_tokens: Optional[int] = Field(None, description="最大生成token数")


class FetchModelsResponse(BaseModel):
    """获取模型列表响应Schema"""
    models: List[ModelInfo] = Field(..., description="模型列表")
    count: int = Field(..., description="模型数量")


class AddModelRequest(BaseModel):
    """手动添加模型请求Schema"""
    model_id: str = Field(..., min_length=1, max_length=100, description="模型ID")
    model_name: Optional[str] = Field(None, max_length=200, description="模型显示名称")
    context_window: Optional[int] = Field(None, gt=0, description="上下文窗口大小")
    max_tokens: Optional[int] = Field(None, gt=0, description="最大生成token数")


class ActivateProviderRequest(BaseModel):
    """激活服务商请求Schema"""
    provider_id: int = Field(..., gt=0, description="服务商ID")
