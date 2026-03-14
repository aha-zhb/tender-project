"""
智标AI招投标系统 - 投标书路由
"""

from uuid import UUID
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.database import get_db
from app.models.user import User
from app.models.project import Project
from app.models.bid_version import BidVersion
from app.schemas.bid import (
    BidVersionResponse,
    BidVersionListResponse,
    BidVersionWithContent,
    BidGenerationRequest,
    BidGenerationResponse,
)
from app.schemas.common import DataResponse, SuccessResponse
from app.core.deps import get_current_user
from app.exceptions import NotFoundException

router = APIRouter()


@router.get("", response_model=BidVersionListResponse)
async def list_bid_versions(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取投标书版本列表"""
    # 验证项目归属
    result = await db.execute(
        select(Project).where(
            Project.id == project_id,
            Project.user_id == current_user.id,
        )
    )
    if not result.scalar_one_or_none():
        raise NotFoundException("项目", project_id)

    # 获取版本列表
    result = await db.execute(
        select(BidVersion)
        .where(BidVersion.project_id == project_id)
        .order_by(BidVersion.version_number.desc())
    )
    versions = result.scalars().all()

    return BidVersionListResponse(
        total=len(versions),
        items=[BidVersionResponse.model_validate(v) for v in versions],
    )


@router.post("/generate", response_model=BidGenerationResponse)
async def generate_bid(
    request: BidGenerationRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """生成投标书"""
    from app.constants import ProjectStatus

    # 验证项目归属
    result = await db.execute(
        select(Project).where(
            Project.id == request.project_id,
            Project.user_id == current_user.id,
        )
    )
    project = result.scalar_one_or_none()
    if not project:
        raise NotFoundException("项目", request.project_id)

    # 检查项目状态
    if project.status not in [ProjectStatus.ANALYZED, ProjectStatus.COMPLETED]:
        raise NotFoundException("项目状态不正确，无法生成投标书")

    # 创建新版本
    version_result = await db.execute(
        select(BidVersion)
        .where(BidVersion.project_id == request.project_id)
        .order_by(BidVersion.version_number.desc())
    )
    latest_version = version_result.scalar_one_or_none()
    new_version_number = (latest_version.version_number + 1) if latest_version else 1

    bid_version = BidVersion(
        project_id=request.project_id,
        version_number=new_version_number,
        content={"chapters": []},
        status="generating",
        progress=0,
    )

    db.add(bid_version)
    await db.commit()
    await db.refresh(bid_version)

    # TODO: 触发异步生成任务

    return BidGenerationResponse(
        bid_version_id=bid_version.id,
        status="generating",
        message="投标书开始生成",
    )


@router.get("/{bid_version_id}", response_model=BidVersionWithContent)
async def get_bid_version(
    project_id: UUID,
    bid_version_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取投标书版本详情"""
    # 验证项目归属
    result = await db.execute(
        select(Project).where(
            Project.id == project_id,
            Project.user_id == current_user.id,
        )
    )
    if not result.scalar_one_or_none():
        raise NotFoundException("项目", project_id)

    # 获取版本
    result = await db.execute(
        select(BidVersion).where(
            BidVersion.id == bid_version_id,
            BidVersion.project_id == project_id,
        )
    )
    bid_version = result.scalar_one_or_none()
    if not bid_version:
        raise NotFoundException("投标书版本", bid_version_id)

    return BidVersionWithContent.model_validate(bid_version)
