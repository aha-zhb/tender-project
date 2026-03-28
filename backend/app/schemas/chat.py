"""
智标AI招投标系统 - 对话Schema
"""

import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class ConversationBase(BaseModel):
    """对话基础Schema"""
    title: str = Field(..., description="对话标题")


class ConversationCreate(ConversationBase):
    """对话创建Schema"""
    project_id: uuid.UUID


class ConversationInDB(ConversationBase):
    """对话数据库Schema"""
    id: uuid.UUID
    project_id: uuid.UUID
    user_id: uuid.UUID
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ConversationResponse(ConversationBase):
    """对话响应Schema"""
    id: uuid.UUID
    project_id: uuid.UUID
    created_at: datetime

    class Config:
        from_attributes = True


class ConversationListResponse(BaseModel):
    """对话列表响应"""
    total: int
    items: list[ConversationResponse]


# ==================== 消息Schema ====================

class ChatMessageBase(BaseModel):
    """消息基础Schema"""
    role: str = Field(..., description="角色: user/assistant/system")
    content: str = Field(..., description="消息内容")


class ChatMessageCreate(ChatMessageBase):
    """消息创建Schema"""
    conversation_id: uuid.UUID


class ChatMessageInDB(ChatMessageBase):
    """消息数据库Schema"""
    id: uuid.UUID
    conversation_id: uuid.UUID
    target_section: Optional[str] = None
    applied: bool = False
    metadata_extra: Optional[dict] = None
    created_at: datetime

    class Config:
        from_attributes = True


class ChatMessageResponse(ChatMessageBase):
    """消息响应Schema"""
    id: uuid.UUID
    conversation_id: uuid.UUID
    target_section: Optional[str] = None
    applied: bool = False
    metadata_extra: Optional[dict] = None
    created_at: datetime

    class Config:
        from_attributes = True


class ChatMessageListResponse(BaseModel):
    """消息列表响应"""
    total: int
    items: list[ChatMessageResponse]


# ==================== 对话请求/响应 ====================

class ChatSendRequest(BaseModel):
    """发送消息请求"""
    project_id: uuid.UUID
    message: str = Field(..., description="用户消息")
    conversation_id: Optional[uuid.UUID] = Field(None, description="对话ID，为空则创建新对话")
    target_section: Optional[str] = Field(None, description="目标章节")


class ChatSendResponse(BaseModel):
    """发送消息响应"""
    conversation_id: uuid.UUID
    message: ChatMessageResponse
    bid_updated: bool = Field(False, description="是否更新了投标书")
