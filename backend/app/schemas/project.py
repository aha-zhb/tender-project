"""
智标AI招投标系统 - 项目Schema
"""

import uuid
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field
from app.constants import ProjectStatus


class ProjectBase(BaseModel):
    """项目基础Schema"""
    name: str = Field(..., min_length=1, max_length=255, description="项目名称")
    description: Optional[str] = Field(None, description="项目描述")


class ProjectCreate(ProjectBase):
    """项目创建Schema"""
    pass


class ProjectUpdate(BaseModel):
    """项目更新Schema"""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None


class ProjectInDB(ProjectBase):
    """项目数据库Schema"""
    id: uuid.UUID
    user_id: uuid.UUID
    status: ProjectStatus
    tender_name: Optional[str] = None
    tender_deadline: Optional[datetime] = None
    budget_amount: Optional[float] = None
    industry: Optional[str] = None
    extra: Optional[dict] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ProjectResponse(ProjectBase):
    """项目响应Schema"""
    id: uuid.UUID
    user_id: uuid.UUID
    status: ProjectStatus
    tender_name: Optional[str] = None
    tender_deadline: Optional[datetime] = None
    budget_amount: Optional[float] = None
    industry: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ProjectListResponse(BaseModel):
    """项目列表响应"""
    total: int
    items: List[ProjectResponse]


class ProjectDetailResponse(ProjectResponse):
    """项目详情响应（包含关联数据）"""
    documents_count: int = 0
    bid_versions_count: int = 0
    analysis_status: Optional[str] = None

    class Config:
        from_attributes = True
