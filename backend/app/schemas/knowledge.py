"""
智标AI招投标系统 - 知识库Schema
"""

import uuid
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field


class KnowledgeItemBase(BaseModel):
    """知识库项基础Schema"""
    category: str = Field(..., description="分类")
    title: str = Field(..., min_length=1, max_length=500, description="标题")
    content: str = Field(..., description="内容")


class KnowledgeItemCreate(KnowledgeItemBase):
    """知识库项创建Schema"""
    tags: Optional[List[str]] = Field(None, description="标签")


class KnowledgeItemUpdate(BaseModel):
    """知识库项更新Schema"""
    category: Optional[str] = None
    title: Optional[str] = Field(None, min_length=1, max_length=500)
    content: Optional[str] = None
    tags: Optional[List[str]] = None


class KnowledgeItemInDB(KnowledgeItemBase):
    """知识库项数据库Schema"""
    id: uuid.UUID
    user_id: uuid.UUID
    file_path: Optional[str] = None
    tags: Optional[List[str]] = None
    extra: Optional[dict] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class KnowledgeItemResponse(KnowledgeItemBase):
    """知识库项响应Schema"""
    id: uuid.UUID
    user_id: uuid.UUID
    file_path: Optional[str] = None
    tags: Optional[List[str]] = None
    created_at: datetime

    class Config:
        from_attributes = True


class KnowledgeItemListResponse(BaseModel):
    """知识库项列表响应"""
    total: int
    items: List[KnowledgeItemResponse]


class KnowledgeSearchRequest(BaseModel):
    """知识库搜索请求"""
    query: str = Field(..., min_length=1, description="搜索关键词")
    category: Optional[str] = Field(None, description="分类筛选")
    tags: Optional[List[str]] = Field(None, description="标签筛选")
    limit: int = Field(10, ge=1, le=100, description="返回数量")


class KnowledgeSearchResponse(BaseModel):
    """知识库搜索响应"""
    query: str
    results: List[KnowledgeItemResponse]
    total: int
