"""
智标AI招投标系统 - 通用Schema
"""

from typing import Generic, TypeVar, Optional
from pydantic import BaseModel

T = TypeVar("T")


class ResponseBase(BaseModel):
    """响应基础Schema"""
    success: bool = True
    message: Optional[str] = None


class DataResponse(ResponseBase, Generic[T]):
    """通用数据响应"""
    data: Optional[T] = None


class ListResponse(ResponseBase, Generic[T]):
    """通用列表响应"""
    total: int = 0
    items: list[T] = []


class PageParams(BaseModel):
    """分页参数"""
    page: int = 1
    page_size: int = 20


class ErrorResponse(BaseModel):
    """错误响应"""
    error: str
    message: str
    details: Optional[dict] = None


class SuccessResponse(BaseModel):
    """成功响应"""
    success: bool = True
    message: str


class HealthCheckResponse(BaseModel):
    """健康检查响应"""
    status: str
    version: str
    database: str = "connected"
    redis: Optional[str] = "connected"
