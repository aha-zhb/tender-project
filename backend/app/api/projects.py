"""
智标AI招投标系统 - 项目路由
"""

from typing import List
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.database import get_db
from app.models.user import User
from app.models.project import Project
from app.models.document import Document
from app.models.bid_version import BidVersion
from app.models.tender_analysis import TenderAnalysis
from app.schemas.project import (
    ProjectCreate,
    ProjectUpdate,
    ProjectResponse,
    ProjectListResponse,
    ProjectDetailResponse,
)
from app.schemas.common import SuccessResponse, DataResponse
from app.core.deps import get_current_user
from app.exceptions import NotFoundException

router = APIRouter()


@router.get("", response_model=ProjectListResponse)
async def list_projects(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取项目列表"""

    # 查询总数
    count_result = await db.execute(
        select(func.count()).select_from(Project).where(Project.user_id == current_user.id)
    )
    total = count_result.scalar()

    # 查询列表
    offset = (page - 1) * page_size
    result = await db.execute(
        select(Project)
        .where(Project.user_id == current_user.id)
        .order_by(Project.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    projects = result.scalars().all()

    return ProjectListResponse(
        total=total,
        items=[ProjectResponse.model_validate(p) for p in projects],
    )


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    project_data: ProjectCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """创建项目"""

    project = Project(
        name=project_data.name,
        description=project_data.description,
        user_id=current_user.id,
    )

    db.add(project)
    await db.commit()
    await db.refresh(project)

    return ProjectResponse.model_validate(project)


@router.get("/{project_id}", response_model=ProjectDetailResponse)
async def get_project(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取项目详情"""
    project_id_str = str(project_id)

    result = await db.execute(
        select(Project).where(
            Project.id == project_id_str,
            Project.user_id == current_user.id,
        )
    )
    project = result.scalar_one_or_none()

    if not project:
        raise NotFoundException("项目", project_id)

    # 获取关联数据数量
    doc_count_result = await db.execute(
        select(func.count()).select_from(Document).where(Document.project_id == project_id_str)
    )
    documents_count = doc_count_result.scalar()

    bid_count_result = await db.execute(
        select(func.count()).select_from(BidVersion).where(BidVersion.project_id == project_id_str)
    )
    bid_versions_count = bid_count_result.scalar()

    # 获取分析状态
    analysis_result = await db.execute(
        select(TenderAnalysis).where(TenderAnalysis.project_id == project_id_str)
    )
    analysis = analysis_result.scalar_one_or_none()

    detail = ProjectDetailResponse(
        id=project.id,
        user_id=project.user_id,
        name=project.name,
        description=project.description,
        status=project.status,
        tender_name=project.tender_name,
        tender_deadline=project.tender_deadline,
        budget_amount=project.budget_amount,
        industry=project.industry,
        created_at=project.created_at,
        updated_at=project.updated_at,
        documents_count=documents_count,
        bid_versions_count=bid_versions_count,
        analysis_status=analysis.status if analysis else None,
    )

    return detail


@router.patch("/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: UUID,
    project_data: ProjectUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """更新项目"""
    project_id_str = str(project_id)

    result = await db.execute(
        select(Project).where(
            Project.id == project_id_str,
            Project.user_id == current_user.id,
        )
    )
    project = result.scalar_one_or_none()

    if not project:
        raise NotFoundException("项目", project_id)

    # 更新字段
    update_data = project_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(project, field, value)

    await db.commit()
    await db.refresh(project)

    return ProjectResponse.model_validate(project)


@router.delete("/{project_id}", response_model=SuccessResponse)
async def delete_project(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """删除项目"""
    project_id_str = str(project_id)

    result = await db.execute(
        select(Project).where(
            Project.id == project_id_str,
            Project.user_id == current_user.id,
        )
    )
    project = result.scalar_one_or_none()

    if not project:
        raise NotFoundException("项目", project_id)

    await db.delete(project)
    await db.commit()

    return SuccessResponse(message="项目删除成功")
