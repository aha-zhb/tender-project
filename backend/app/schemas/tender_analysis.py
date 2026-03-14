"""
智标AI招投标系统 - 招标解析Schema
"""

import uuid
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field


class TenderAnalysisBase(BaseModel):
    """招标解析基础Schema"""
    pass


class TenderAnalysisInDB(TenderAnalysisBase):
    """招标解析数据库Schema"""
    id: uuid.UUID
    project_id: uuid.UUID
    project_name: Optional[str] = None
    tender_deadline: Optional[datetime] = None
    budget: Optional[float] = None

    # JSONB字段
    key_requirements: Optional[list] = None
    scoring_criteria: Optional[list] = None
    bid_directory_framework: Optional[list] = None
    format_templates: Optional[list] = None
    slot_list: Optional[list] = None
    original_template_fragments: Optional[list] = None
    scoring_table_detail: Optional[list] = None
    tender_chapter_content: Optional[dict] = None

    # 元数据
    analysis_duration: Optional[int] = None
    total_sections: Optional[int] = None
    total_tables: Optional[int] = None
    status: str = "pending"
    error_message: Optional[str] = None

    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class TenderAnalysisResponse(BaseModel):
    """招标解析响应Schema"""
    id: uuid.UUID
    project_id: uuid.UUID
    project_name: Optional[str] = None
    tender_deadline: Optional[datetime] = None
    budget: Optional[float] = None
    key_requirements: Optional[list] = None
    scoring_criteria: Optional[list] = None
    bid_directory_framework: Optional[list] = None
    format_templates: Optional[list] = None
    slot_list: Optional[list] = None
    original_template_fragments: Optional[list] = None
    scoring_table_detail: Optional[list] = None
    tender_chapter_content: Optional[dict] = None
    analysis_duration: Optional[int] = None
    total_sections: Optional[int] = None
    total_tables: Optional[int] = None
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


class TenderAnalysisProgress(BaseModel):
    """解析进度"""
    project_id: uuid.UUID
    status: str
    progress: int = 0
    message: Optional[str] = None


class BidDirectoryChapter(BaseModel):
    """投标书目录章节"""
    chapter: str
    sections: Optional[List[str]] = None
    type: str


class BidDirectoryResponse(BaseModel):
    """目录框架响应"""
    project_id: uuid.UUID
    directory: List[BidDirectoryChapter]
    total_chapters: int
