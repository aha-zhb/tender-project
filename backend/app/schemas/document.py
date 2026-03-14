"""
智标AI招投标系统 - 文档Schema
"""

import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field
from app.constants import DocumentType


class DocumentBase(BaseModel):
    """文档基础Schema"""
    type: DocumentType = Field(..., description="文档类型")
    name: str = Field(..., min_length=1, max_length=500, description="文档名称")


class DocumentCreate(DocumentBase):
    """文档创建Schema"""
    pass


class DocumentInDB(DocumentBase):
    """文档数据库Schema"""
    id: uuid.UUID
    project_id: uuid.UUID
    file_path: str
    file_size: int
    mime_type: str
    parsed_content: Optional[dict] = None
    status: str = "pending"
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class DocumentResponse(DocumentBase):
    """文档响应Schema"""
    id: uuid.UUID
    project_id: uuid.UUID
    file_size: int
    mime_type: str
    status: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class DocumentWithContent(DocumentResponse):
    """带解析内容的文档响应"""
    parsed_content: Optional[dict] = None


class DocumentUploadResponse(BaseModel):
    """文档上传响应"""
    document_id: uuid.UUID
    upload_url: str
    message: str = "文件上传成功"


class DocumentParseRequest(BaseModel):
    """文档解析请求"""
    document_id: uuid.UUID


class DocumentParseResponse(BaseModel):
    """文档解析响应"""
    document_id: uuid.UUID
    status: str
    message: str


class DocumentListResponse(BaseModel):
    """文档列表响应"""
    documents: list[DocumentResponse]
    total: int
