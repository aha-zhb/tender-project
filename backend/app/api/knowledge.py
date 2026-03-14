"""
智标AI招投标系统 - 知识库路由
"""

import uuid
from uuid import UUID
from fastapi import APIRouter, Depends, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_

from app.database import get_db
from app.models.user import User
from app.models.knowledge_item import KnowledgeItem
from app.schemas.knowledge import (
    KnowledgeItemResponse,
    KnowledgeItemListResponse,
    KnowledgeItemCreate,
    KnowledgeItemUpdate,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
)
from app.schemas.common import DataResponse, SuccessResponse
from app.core.deps import get_current_user
from app.exceptions import NotFoundException

router = APIRouter()


@router.get("", response_model=KnowledgeItemListResponse)
async def list_knowledge_items(
    category: str = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取知识库列表"""
    query = select(KnowledgeItem).where(KnowledgeItem.user_id == current_user.id)

    if category:
        query = query.where(KnowledgeItem.category == category)

    result = await db.execute(query.order_by(KnowledgeItem.created_at.desc()))
    items = result.scalars().all()

    return KnowledgeItemListResponse(
        total=len(items),
        items=[KnowledgeItemResponse.model_validate(item) for item in items],
    )


@router.post("", response_model=KnowledgeItemResponse, status_code=201)
async def create_knowledge_item(
    item_data: KnowledgeItemCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """创建知识库条目"""
    item = KnowledgeItem(
        user_id=current_user.id,
        category=item_data.category,
        title=item_data.title,
        content=item_data.content,
        tags=item_data.tags,
    )

    db.add(item)
    await db.commit()
    await db.refresh(item)

    return KnowledgeItemResponse.model_validate(item)


@router.get("/{item_id}", response_model=KnowledgeItemResponse)
async def get_knowledge_item(
    item_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取知识库条目"""
    result = await db.execute(
        select(KnowledgeItem).where(
            KnowledgeItem.id == item_id,
            KnowledgeItem.user_id == current_user.id,
        )
    )
    item = result.scalar_one_or_none()

    if not item:
        raise NotFoundException("知识库条目", item_id)

    return KnowledgeItemResponse.model_validate(item)


@router.patch("/{item_id}", response_model=KnowledgeItemResponse)
async def update_knowledge_item(
    item_id: UUID,
    item_data: KnowledgeItemUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """更新知识库条目"""
    result = await db.execute(
        select(KnowledgeItem).where(
            KnowledgeItem.id == item_id,
            KnowledgeItem.user_id == current_user.id,
        )
    )
    item = result.scalar_one_or_none()

    if not item:
        raise NotFoundException("知识库条目", item_id)

    # 更新字段
    update_data = item_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(item, field, value)

    await db.commit()
    await db.refresh(item)

    return KnowledgeItemResponse.model_validate(item)


@router.delete("/{item_id}", response_model=SuccessResponse)
async def delete_knowledge_item(
    item_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """删除知识库条目"""
    result = await db.execute(
        select(KnowledgeItem).where(
            KnowledgeItem.id == item_id,
            KnowledgeItem.user_id == current_user.id,
        )
    )
    item = result.scalar_one_or_none()

    if not item:
        raise NotFoundException("知识库条目", item_id)

    await db.delete(item)
    await db.commit()

    return SuccessResponse(message="删除成功")


@router.post("/search", response_model=KnowledgeSearchResponse)
async def search_knowledge(
    request: KnowledgeSearchRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """搜索知识库"""
    query = select(KnowledgeItem).where(KnowledgeItem.user_id == current_user.id)

    # 搜索标题和内容
    search_filter = or_(
        KnowledgeItem.title.ilike(f"%{request.query}%"),
        KnowledgeItem.content.ilike(f"%{request.query}%"),
    )

    if request.category:
        search_filter = search_filter & (KnowledgeItem.category == request.category)

    query = query.where(search_filter).limit(request.limit)

    result = await db.execute(query)
    items = result.scalars().all()

    return KnowledgeSearchResponse(
        query=request.query,
        results=[KnowledgeItemResponse.model_validate(item) for item in items],
        total=len(items),
    )
