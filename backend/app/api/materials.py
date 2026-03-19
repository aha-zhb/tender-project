"""
智标AI招投标系统 - 材料路由
"""

from uuid import UUID
from fastapi import APIRouter, Depends, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.user import User
from app.models.project import Project
from app.models.material_checklist import MaterialChecklist
from app.schemas.material import (
    MaterialResponse,
    MaterialListResponse,
    MaterialUploadResponse,
)
from app.schemas.common import DataResponse, SuccessResponse
from app.core.deps import get_current_user
from app.exceptions import NotFoundException

router = APIRouter()


@router.get("", response_model=MaterialListResponse)
async def list_materials(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取材料清单列表"""
    from sqlalchemy import select
    project_id_str = str(project_id)

    # 验证项目归属
    result = await db.execute(
        select(Project).where(
            Project.id == project_id_str,
            Project.user_id == current_user.id,
        )
    )
    if not result.scalar_one_or_none():
        raise NotFoundException("项目", project_id)

    # 获取材料列表
    result = await db.execute(
        select(MaterialChecklist)
        .where(MaterialChecklist.project_id == project_id_str)
        .order_by(MaterialChecklist.sort_order)
    )
    materials = result.scalars().all()

    return MaterialListResponse(
        total=len(materials),
        items=[MaterialResponse.model_validate(m) for m in materials],
    )


@router.post("/{material_id}/upload", response_model=MaterialUploadResponse)
async def upload_material_file(
    project_id: UUID,
    material_id: UUID,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """上传材料文件"""
    from sqlalchemy import select
    project_id_str = str(project_id)
    material_id_str = str(material_id)

    # 验证项目归属
    result = await db.execute(
        select(Project).where(
            Project.id == project_id_str,
            Project.user_id == current_user.id,
        )
    )
    if not result.scalar_one_or_none():
        raise NotFoundException("项目", project_id)

    # 获取材料
    result = await db.execute(
        select(MaterialChecklist).where(
            MaterialChecklist.id == material_id_str,
            MaterialChecklist.project_id == project_id_str,
        )
    )
    material = result.scalar_one_or_none()
    if not material:
        raise NotFoundException("材料", material_id)

    # TODO: 保存文件逻辑

    return MaterialUploadResponse(
        material_id=material_id,
        file_path="",
        message="上传成功",
    )


@router.patch("/{material_id}/status", response_model=DataResponse)
async def update_material_status(
    project_id: UUID,
    material_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """更新材料状态"""
    from sqlalchemy import select
    from app.constants import MaterialStatus
    project_id_str = str(project_id)
    material_id_str = str(material_id)

    # 验证项目归属
    result = await db.execute(
        select(Project).where(
            Project.id == project_id_str,
            Project.user_id == current_user.id,
        )
    )
    if not result.scalar_one_or_none():
        raise NotFoundException("项目", project_id)

    # 获取材料
    result = await db.execute(
        select(MaterialChecklist).where(
            MaterialChecklist.id == material_id_str,
            MaterialChecklist.project_id == project_id_str,
        )
    )
    material = result.scalar_one_or_none()
    if not material:
        raise NotFoundException("材料", material_id)

    # 更新状态为已就绪
    material.status = MaterialStatus.READY
    await db.commit()
    await db.refresh(material)

    return DataResponse(
        data=MaterialResponse.model_validate(material),
        message="状态更新成功",
    )
