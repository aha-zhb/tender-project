"""
智标AI招投标系统 - 材料Schema
"""

import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field
from app.constants import MaterialType, MaterialStatus


class MaterialBase(BaseModel):
    """材料基础Schema"""
    category: str = Field(..., description="材料分类")
    name: str = Field(..., description="材料名称")
    description: Optional[str] = Field(None, description="材料描述")
    is_required: bool = Field(True, description="是否必须")


class MaterialCreate(MaterialBase):
    """材料创建Schema"""
    project_id: uuid.UUID
    material_type: MaterialType = MaterialType.UPLOAD


class MaterialUpdate(BaseModel):
    """材料更新Schema"""
    name: Optional[str] = None
    description: Optional[str] = None
    is_required: Optional[bool] = None
    material_type: Optional[MaterialType] = None
    status: Optional[MaterialStatus] = None
    content: Optional[str] = None


class MaterialInDB(MaterialBase):
    """材料数据库Schema"""
    id: uuid.UUID
    project_id: uuid.UUID
    material_type: MaterialType
    status: MaterialStatus
    content: Optional[str] = None
    file_path: Optional[str] = None
    sort_order: int = 0
    extra: Optional[dict] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class MaterialResponse(MaterialBase):
    """材料响应Schema"""
    id: uuid.UUID
    project_id: uuid.UUID
    material_type: MaterialType
    status: MaterialStatus
    content: Optional[str] = None
    file_path: Optional[str] = None
    sort_order: int
    created_at: datetime

    class Config:
        from_attributes = True


class MaterialListResponse(BaseModel):
    """材料列表响应"""
    total: int
    items: list[MaterialResponse]


class MaterialUploadResponse(BaseModel):
    """材料上传响应"""
    material_id: uuid.UUID
    file_path: str
    message: str = "上传成功"
