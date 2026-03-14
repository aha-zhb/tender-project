"""
智标AI招投标系统 - 质量检查路由
"""

from uuid import UUID
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.database import get_db
from app.models.user import User
from app.models.project import Project
from app.schemas.common import DataResponse, SuccessResponse
from app.core.deps import get_current_user
from app.exceptions import NotFoundException

router = APIRouter()


@router.post("/{project_id}/check", response_model=DataResponse)
async def run_quality_check(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """运行质量检查"""
    # 验证项目归属
    result = await db.execute(
        select(Project).where(
            Project.id == project_id,
            Project.user_id == current_user.id,
        )
    )
    if not result.scalar_one_or_none():
        raise NotFoundException("项目", project_id)

    # TODO: 实现质量检查逻辑

    return DataResponse(
        data={
            "project_id": project_id,
            "status": "pending",
            "completeness_score": 0,
            "consistency_score": 0,
            "total_score": 0,
        },
        message="质量检查已开始",
    )
