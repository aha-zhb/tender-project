"""
智标AI招投标系统 - 模板路由
"""

from uuid import UUID
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.database import get_db
from app.models.user import User
from app.models.bid_template import BidTemplate
from app.schemas.common import DataResponse, SuccessResponse
from app.core.deps import get_current_user
from app.exceptions import NotFoundException

router = APIRouter()


@router.get("", response_model=DataResponse)
async def list_templates(
    industry: str = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取模板列表"""
    query = select(BidTemplate).where(
        (BidTemplate.user_id == current_user.id) | (BidTemplate.is_system == True)
    )

    if industry:
        query = query.where(BidTemplate.industry == industry)

    result = await db.execute(query.order_by(BidTemplate.created_at.desc()))
    templates = result.scalars().all()

    return DataResponse(
        data={
            "total": len(templates),
            "items": [
                {
                    "id": t.id,
                    "name": t.name,
                    "description": t.description,
                    "industry": t.industry,
                    "is_system": t.is_system,
                }
                for t in templates
            ],
        }
    )


@router.get("/{template_id}", response_model=DataResponse)
async def get_template(
    template_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取模板详情"""
    result = await db.execute(
        select(BidTemplate).where(
            BidTemplate.id == template_id,
            (BidTemplate.user_id == current_user.id) | (BidTemplate.is_system == True),
        )
    )
    template = result.scalar_one_or_none()

    if not template:
        raise NotFoundException("模板", template_id)

    return DataResponse(data=template)


@router.delete("/{template_id}", response_model=SuccessResponse)
async def delete_template(
    template_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """删除模板"""
    result = await db.execute(
        select(BidTemplate).where(
            BidTemplate.id == template_id,
            BidTemplate.user_id == current_user.id,
        )
    )
    template = result.scalar_one_or_none()

    if not template:
        raise NotFoundException("模板", template_id)

    if template.is_system:
        raise NotFoundException("系统模板不可删除")

    await db.delete(template)
    await db.commit()

    return SuccessResponse(message="删除成功")
