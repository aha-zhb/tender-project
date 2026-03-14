"""
智标AI招投标系统 - 自定义异常
"""

from typing import Any, Dict, Optional
from fastapi import FastAPI, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from loguru import logger


class BaseAPIException(Exception):
    """API基础异常类"""

    def __init__(
        self,
        message: str,
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        details: Optional[Dict[str, Any]] = None,
    ):
        self.message = message
        self.status_code = status_code
        self.details = details or {}
        super().__init__(self.message)


class NotFoundException(BaseAPIException):
    """资源不存在异常"""

    def __init__(self, resource: str, resource_id: Any = None):
        message = f"{resource}"
        if resource_id:
            message += f" (ID: {resource_id})"
        message += " 不存在"
        super().__init__(message, status.HTTP_404_NOT_FOUND)


class UnauthorizedException(BaseAPIException):
    """未授权异常"""

    def __init__(self, message: str = "未登录或登录已过期"):
        super().__init__(message, status.HTTP_401_UNAUTHORIZED)


class ForbiddenException(BaseAPIException):
    """禁止访问异常"""

    def __init__(self, message: str = "没有权限访问该资源"):
        super().__init__(message, status.HTTP_403_FORBIDDEN)


class ValidationException(BaseAPIException):
    """验证失败异常"""

    def __init__(self, message: str = "验证失败"):
        super().__init__(message, status.HTTP_422_UNPROCESSABLE_ENTITY)


class ConflictException(BaseAPIException):
    """资源冲突异常"""

    def __init__(self, message: str = "资源已存在"):
        super().__init__(message, status.HTTP_409_CONFLICT)


class RateLimitException(BaseAPIException):
    """频率限制异常"""

    def __init__(self, message: str = "请求过于频繁，请稍后再试"):
        super().__init__(message, status.HTTP_429_TOO_MANY_REQUESTS)


class LLMException(BaseAPIException):
    """LLM调用异常"""

    def __init__(self, message: str = "AI服务调用失败"):
        super().__init__(message, status.HTTP_502_BAD_GATEWAY)


class FileException(BaseAPIException):
    """文件处理异常"""

    def __init__(self, message: str = "文件处理失败"):
        super().__init__(message, status.HTTP_400_BAD_REQUEST)


def register_exception_handlers(app: FastAPI):
    """注册全局异常处理器"""

    @app.exception_handler(BaseAPIException)
    async def handle_api_exception(request, exc: BaseAPIException):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": exc.__class__.__name__,
                "message": exc.message,
                "details": exc.details,
            },
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(request, exc: HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": exc.__class__.__name__,
                "message": exc.detail,
            },
        )

    @app.exception_handler(SQLAlchemyError)
    async def handle_database_exception(request, exc: SQLAlchemyError):
        logger.error(f"Database error: {exc}")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": "DatabaseError",
                "message": "数据库操作失败，请稍后再试",
            },
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_exception(request, exc: Exception):
        logger.exception(f"Unexpected error: {exc}")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": "InternalServerError",
                "message": "服务器内部错误，请稍后再试",
            },
        )
