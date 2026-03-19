"""
智标AI招投标系统 - 对话路由
"""

from uuid import UUID
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.database import get_db
from app.models.user import User
from app.models.project import Project
from app.models.conversation import Conversation
from app.models.chat_message import ChatMessage
from app.schemas.chat import (
    ConversationResponse,
    ConversationListResponse,
    ChatMessageResponse,
    ChatMessageListResponse,
    ChatSendRequest,
    ChatSendResponse,
)
from app.schemas.common import DataResponse
from app.core.deps import get_current_user
from app.exceptions import NotFoundException

router = APIRouter()


@router.get("/conversations", response_model=ConversationListResponse)
async def list_conversations(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取对话列表"""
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

    # 获取对话列表
    result = await db.execute(
        select(Conversation)
        .where(Conversation.project_id == project_id_str)
        .order_by(Conversation.updated_at.desc())
    )
    conversations = result.scalars().all()

    return ConversationListResponse(
        total=len(conversations),
        items=[ConversationResponse.model_validate(c) for c in conversations],
    )


@router.post("/send", response_model=ChatSendResponse)
async def send_message(
    request: ChatSendRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """发送消息"""
    from app.constants import ChatRole
    project_id_str = str(request.project_id)

    # 验证项目归属
    result = await db.execute(
        select(Project).where(
            Project.id == project_id_str,
            Project.user_id == current_user.id,
        )
    )
    if not result.scalar_one_or_none():
        raise NotFoundException("项目", request.project_id)

    # 获取或创建对话
    if request.conversation_id:
        result = await db.execute(
            select(Conversation).where(
                Conversation.id == str(request.conversation_id),
                Conversation.project_id == project_id_str,
            )
        )
        conversation = result.scalar_one_or_none()
        if not conversation:
            raise NotFoundException("对话", request.conversation_id)
    else:
        # 创建新对话
        conversation = Conversation(
            project_id=project_id_str,
            user_id=current_user.id,
            title=request.message[:50],
        )
        db.add(conversation)
        await db.commit()
        await db.refresh(conversation)

    # 创建用户消息
    user_message = ChatMessage(
        conversation_id=conversation.id,
        role=ChatRole.USER,
        content=request.message,
        target_section=request.target_section,
    )
    db.add(user_message)
    await db.commit()
    await db.refresh(user_message)

    # TODO: 调用LLM生成回复

    # 创建助手消息（临时）
    assistant_message = ChatMessage(
        conversation_id=conversation.id,
        role=ChatRole.ASSISTANT,
        content="AI回复功能正在开发中...",
    )
    db.add(assistant_message)
    await db.commit()
    await db.refresh(assistant_message)

    return ChatSendResponse(
        conversation_id=conversation.id,
        message=ChatMessageResponse.model_validate(assistant_message),
    )


@router.get("/conversations/{conversation_id}/messages", response_model=ChatMessageListResponse)
async def get_messages(
    project_id: UUID,
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取对话消息"""
    from sqlalchemy import select
    project_id_str = str(project_id)
    conversation_id_str = str(conversation_id)

    # 验证项目归属
    result = await db.execute(
        select(Project).where(
            Project.id == project_id_str,
            Project.user_id == current_user.id,
        )
    )
    if not result.scalar_one_or_none():
        raise NotFoundException("项目", project_id)

    # 验证对话归属
    result = await db.execute(
        select(Conversation).where(
            Conversation.id == conversation_id_str,
            Conversation.project_id == project_id_str,
        )
    )
    if not result.scalar_one_or_none():
        raise NotFoundException("对话", conversation_id)

    # 获取消息列表
    result = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.conversation_id == conversation_id_str)
        .order_by(ChatMessage.created_at)
    )
    messages = result.scalars().all()

    return ChatMessageListResponse(
        total=len(messages),
        items=[ChatMessageResponse.model_validate(m) for m in messages],
    )
