"""
智标AI招投标系统 - 用户Schema
"""

import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, EmailStr, Field


# ==================== 用户Schema ====================

class UserBase(BaseModel):
    """用户基础Schema"""
    email: EmailStr = Field(..., description="邮箱")
    nickname: Optional[str] = Field(None, description="昵称")


class UserCreate(UserBase):
    """用户创建Schema"""
    password: str = Field(..., min_length=6, max_length=100, description="密码")


class UserUpdate(BaseModel):
    """用户更新Schema"""
    nickname: Optional[str] = Field(None, description="昵称")
    avatar_url: Optional[str] = Field(None, description="头像URL")


class UserInDB(UserBase):
    """用户数据库Schema"""
    id: uuid.UUID
    password_hash: str
    avatar_url: Optional[str] = None
    is_active: bool = True
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class UserResponse(UserBase):
    """用户响应Schema"""
    id: uuid.UUID
    avatar_url: Optional[str] = None
    is_active: bool = True
    created_at: datetime

    class Config:
        from_attributes = True


# ==================== 认证Schema ====================

class Token(BaseModel):
    """Token响应"""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class TokenPayload(BaseModel):
    """Token载荷"""
    sub: str  # user_id
    exp: int


class LoginRequest(BaseModel):
    """登录请求"""
    email: EmailStr
    password: str


class RefreshTokenRequest(BaseModel):
    """刷新Token请求"""
    refresh_token: str
