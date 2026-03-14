"""
智标AI招投标系统 - 投标书Schema
"""

import uuid
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field


class BidChapter(BaseModel):
    """投标书章节"""
    id: str
    title: str
    content: Optional[str] = None
    html: Optional[str] = None
    docx_xml: Optional[str] = None
    type: Optional[str] = None


class BidContent(BaseModel):
    """投标书内容"""
    chapters: List[BidChapter]


class BidVersionBase(BaseModel):
    """投标书版本基础Schema"""
    pass


class BidVersionCreate(BaseModel):
    """投标书版本创建Schema"""
    project_id: uuid.UUID


class BidVersionInDB(BidVersionBase):
    """投标书版本数据库Schema"""
    id: uuid.UUID
    project_id: uuid.UUID
    version_number: int
    content: dict
    word_count: int = 0
    status: str = "draft"
    progress: int = 0
    error_message: Optional[str] = None
    export_file_path: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class BidVersionResponse(BidVersionBase):
    """投标书版本响应Schema"""
    id: uuid.UUID
    project_id: uuid.UUID
    version_number: int
    word_count: int
    status: str
    progress: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class BidVersionWithContent(BidVersionResponse):
    """带内容的投标书版本"""
    content: dict


class BidVersionListResponse(BaseModel):
    """投标书版本列表响应"""
    total: int
    items: List[BidVersionResponse]


class BidGenerationRequest(BaseModel):
    """投标书生成请求"""
    project_id: uuid.UUID
    chapter_ids: Optional[List[str]] = Field(None, description="指定章节ID，为空则生成全部")


class BidGenerationResponse(BaseModel):
    """投标书生成响应"""
    bid_version_id: uuid.UUID
    status: str
    message: str


class BidExportRequest(BaseModel):
    """投标书导出请求"""
    bid_version_id: uuid.UUID
    format: str = Field("docx", description="导出格式: docx/pdf")


class BidExportResponse(BaseModel):
    """投标书导出响应"""
    bid_version_id: uuid.UUID
    file_path: str
    download_url: str
