"""
智标AI招投标系统 - 对话路由
"""

import asyncio
import time
from datetime import datetime
from typing import Any, Dict, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, BackgroundTasks
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.config import get_settings
from app.database import get_db, get_session_factory
from app.constants import ChatRole, DocumentType
from app.models.user import User
from app.models.project import Project
from app.models.conversation import Conversation
from app.models.chat_message import ChatMessage
from app.models.document import Document
from app.models.tender_analysis import TenderAnalysis
from app.models.bid_version import BidVersion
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
from app.services.chat_commands import build_chat_command_context, parse_chat_command, resolve_rerun_plan

router = APIRouter()
settings = get_settings()
CHAT_COMMAND_PARSE_TIMEOUT_SECONDS = 45
CHAT_BACKGROUND_TIMEOUT_SECONDS = min(max(CHAT_COMMAND_PARSE_TIMEOUT_SECONDS + 45, 90), settings.llm_request_timeout)


def _chat_log_context(project_id: str, conversation_id: str, user_id: str) -> str:
    return f"[chat-rerun project={project_id} conversation={conversation_id} user={user_id}]"


async def _append_assistant_message(
    db: AsyncSession,
    *,
    conversation_id: str,
    content: str,
    metadata_extra: Optional[Dict[str, Any]] = None,
) -> ChatMessage:
    message = ChatMessage(
        conversation_id=conversation_id,
        role=ChatRole.ASSISTANT,
        content=content,
        metadata_extra=metadata_extra,
    )
    db.add(message)
    await db.commit()
    await db.refresh(message)
    return message


async def _append_background_failure_message(
    *,
    conversation_id: str,
    content: str,
    metadata_extra: Dict[str, Any],
) -> None:
    session_factory = get_session_factory()
    async with session_factory() as db:
        await _append_assistant_message(
            db,
            conversation_id=conversation_id,
            content=content,
            metadata_extra=metadata_extra,
        )


async def _process_chat_request_impl(
    *,
    project_id: str,
    conversation_id: str,
    user_id: str,
    message_text: str,
) -> None:
    log_prefix = _chat_log_context(project_id, conversation_id, user_id)
    started_at = time.perf_counter()
    session_factory = get_session_factory()
    async with session_factory() as db:
        logger.info(f"{log_prefix} background processing started")
        project_result = await db.execute(
            select(Project).where(
                Project.id == project_id,
                Project.user_id == user_id,
            )
        )
        project = project_result.scalar_one_or_none()
        if not project:
            logger.warning(f"{log_prefix} validation failed: project not found or inaccessible")
            await _append_assistant_message(
                db,
                conversation_id=conversation_id,
                content="项目不存在或当前用户无权访问，无法继续处理本次请求。",
                metadata_extra={"async_status": "failed", "phase": "validation"},
            )
            return

        analysis_result = await db.execute(
            select(TenderAnalysis).where(TenderAnalysis.project_id == project_id)
        )
        analysis = analysis_result.scalar_one_or_none()

        latest_bid_result = await db.execute(
            select(BidVersion)
            .where(BidVersion.project_id == project_id)
            .order_by(BidVersion.version_number.desc())
        )
        latest_bid_version = latest_bid_result.scalars().first()

        logger.info(
            f"{log_prefix} context loaded: analysis={'yes' if analysis else 'no'} "
            f"latest_bid={'yes' if latest_bid_version else 'no'}"
        )
        context = build_chat_command_context(analysis, latest_bid_version)

        logger.info(
            f"{log_prefix} parse_chat_command started: message={message_text!r} "
            f"available_stages={len(context.get('available_stages') or [])} "
            f"chapter_candidates={len(context.get('chapter_candidates') or [])}"
        )
        parse_started_at = time.perf_counter()
        try:
            parsed_command = await asyncio.wait_for(
                parse_chat_command(message_text, context),
                timeout=CHAT_COMMAND_PARSE_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError as exc:
            elapsed = round(time.perf_counter() - parse_started_at, 2)
            logger.error(f"{log_prefix} parse_chat_command timed out after {elapsed}s")
            raise TimeoutError(f"命令解析超时（>{CHAT_COMMAND_PARSE_TIMEOUT_SECONDS}s）") from exc

        parse_elapsed = round(time.perf_counter() - parse_started_at, 2)
        logger.info(
            f"{log_prefix} parse_chat_command completed in {parse_elapsed}s: "
            f"intent={parsed_command.intent} mode={parsed_command.mode} target_stage={parsed_command.target_stage}"
        )

        execution_plan = resolve_rerun_plan(parsed_command, analysis, latest_bid_version)
        logger.info(
            f"{log_prefix} execution plan resolved: executable={execution_plan.executable} "
            f"route={execution_plan.route} target_stage={execution_plan.target_stage} "
            f"chapter_count={len(execution_plan.chapter_ids or [])}"
        )

        assistant_content = "我已收到你的消息。当前聊天入口优先支持“重跑/重新生成”类指令。"
        bid_updated = False
        assistant_metadata = {
            "async_status": "completed",
            "phase": "completed",
            "command_parse": parsed_command.model_dump(mode="json"),
            "execution_plan": execution_plan.model_dump(mode="json"),
        }

        if parsed_command.intent == "rerun":
            if not execution_plan.executable:
                logger.info(f"{log_prefix} rerun request is not executable: {execution_plan.summary}")
                assistant_content = execution_plan.summary
            else:
                try:
                    execution_started_at = time.perf_counter()
                    if execution_plan.route == "analysis":
                        logger.info(f"{log_prefix} analysis rerun started")
                        from app.services.parse_pipeline import analyze_tender_document, rerun_analysis_stage

                        document_result = await db.execute(
                            select(Document)
                            .where(
                                Document.project_id == project_id,
                                Document.type == DocumentType.TENDER,
                            )
                            .order_by(Document.created_at.desc())
                        )
                        document = document_result.scalars().first()
                        if not document:
                            logger.warning(f"{log_prefix} no tender document found for analysis rerun")
                            assistant_content = "没有找到可用于重跑解析的招标书文件。"
                        else:
                            logger.info(
                                f"{log_prefix} analysis rerun document selected: document_id={document.id} "
                                f"target_stage={execution_plan.target_stage}"
                            )
                            if execution_plan.target_stage == "parse_tender":
                                execution_result = await analyze_tender_document(
                                    project=project,
                                    document=document,
                                    db=db,
                                )
                            else:
                                rerun_result = await rerun_analysis_stage(
                                    project=project,
                                    document=document,
                                    analysis=analysis,
                                    db=db,
                                    target_stage=execution_plan.target_stage or "build_framework",
                                )
                                execution_result = rerun_result
                            bid_updated = True
                            execution_elapsed = round(time.perf_counter() - execution_started_at, 2)
                            logger.info(
                                f"{log_prefix} analysis rerun completed in {execution_elapsed}s: "
                                f"result_status={execution_result.get('status') if isinstance(execution_result, dict) else 'unknown'}"
                            )
                            assistant_metadata["execution_result"] = execution_result
                            assistant_content = execution_plan.summary
                            if execution_plan.fallback_notice:
                                assistant_content += f"\n\n说明：{execution_plan.fallback_notice}"
                            assistant_content += "\n\n已完成解析侧重跑，并刷新了相关产物。"
                    elif execution_plan.route == "generation":
                        logger.info(f"{log_prefix} generation rerun started")
                        from app.api.bids import generate_bid, rerun_bid_stage
                        from app.schemas.bid import BidGenerationRequest

                        generation_stage_targets = {"fill_slots", "format_enforce", "quality_check", "export"}
                        if execution_plan.target_stage in generation_stage_targets and latest_bid_version:
                            rerun_result = await rerun_bid_stage(
                                project=project,
                                analysis=analysis,
                                bid_version=latest_bid_version,
                                db=db,
                                target_stage=execution_plan.target_stage or "fill_slots",
                                chapter_ids=execution_plan.chapter_ids or None,
                            )
                            rerun_status = str(rerun_result.get("status") or "completed")
                        else:
                            current_user = User(id=user_id)  # type: ignore[arg-type]
                            generate_response = await generate_bid(
                                project_id=UUID(project_id),
                                request=BidGenerationRequest(
                                    project_id=UUID(project_id),
                                    chapter_ids=execution_plan.chapter_ids or None,
                                ),
                                current_user=current_user,
                                db=db,
                            )
                            rerun_result = generate_response.model_dump(mode="json")
                            rerun_status = generate_response.status
                        bid_updated = True
                        execution_elapsed = round(time.perf_counter() - execution_started_at, 2)
                        logger.info(
                            f"{log_prefix} generation rerun completed in {execution_elapsed}s: status={rerun_status}"
                        )
                        assistant_metadata["execution_result"] = rerun_result
                        assistant_content = execution_plan.summary
                        if execution_plan.chapter_titles:
                            assistant_content += f"\n\n本次重跑章节：{', '.join(execution_plan.chapter_titles)}"
                        assistant_content += f"\n\n已完成生成侧重跑，状态：{rerun_status}。"
                except Exception as exc:
                    logger.exception(f"{log_prefix} rerun execution failed")
                    assistant_metadata["async_status"] = "failed"
                    assistant_metadata["phase"] = "execution"
                    assistant_metadata["execution_error"] = str(exc)
                    assistant_content = f"{execution_plan.summary}\n\n执行失败：{str(exc)}"
        else:
            logger.info(f"{log_prefix} message treated as normal chat")
            assistant_content = (
                "这条消息没有被识别为重跑指令。"
                " 现在你可以直接发自然语言，比如“只重跑技术方案”“从框架开始重跑”“重新生成第3章”。"
            )

        assistant_metadata["bid_updated"] = bid_updated
        total_elapsed = round(time.perf_counter() - started_at, 2)
        logger.info(
            f"{log_prefix} appending final assistant message: async_status={assistant_metadata.get('async_status')} "
            f"bid_updated={bid_updated} total_elapsed={total_elapsed}s"
        )
        await _append_assistant_message(
            db,
            conversation_id=conversation_id,
            content=assistant_content,
            metadata_extra=assistant_metadata,
        )
        logger.info(f"{log_prefix} background processing finished")


async def _process_chat_request_async(
    *,
    project_id: str,
    conversation_id: str,
    user_id: str,
    message_text: str,
) -> None:
    log_prefix = _chat_log_context(project_id, conversation_id, user_id)
    try:
        await asyncio.wait_for(
            _process_chat_request_impl(
                project_id=project_id,
                conversation_id=conversation_id,
                user_id=user_id,
                message_text=message_text,
            ),
            timeout=CHAT_BACKGROUND_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError:
        logger.error(f"{log_prefix} background processing timed out after {CHAT_BACKGROUND_TIMEOUT_SECONDS}s")
        await _append_background_failure_message(
            conversation_id=conversation_id,
            content=f"后台处理超时（>{CHAT_BACKGROUND_TIMEOUT_SECONDS}s），请稍后重试。",
            metadata_extra={
                "async_status": "failed",
                "phase": "background_timeout",
                "execution_error": f"background_timeout_{CHAT_BACKGROUND_TIMEOUT_SECONDS}s",
            },
        )
    except Exception as exc:
        logger.exception(f"{log_prefix} background processing crashed")
        await _append_background_failure_message(
            conversation_id=conversation_id,
            content=f"后台处理失败：{str(exc)}",
            metadata_extra={
                "async_status": "failed",
                "phase": "background",
                "execution_error": str(exc),
            },
        )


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
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """发送消息"""
    project_id_str = str(request.project_id)

    # 验证项目归属
    result = await db.execute(
        select(Project).where(
            Project.id == project_id_str,
            Project.user_id == current_user.id,
        )
    )
    project = result.scalar_one_or_none()
    if not project:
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

    assistant_message = ChatMessage(
        conversation_id=conversation.id,
        role=ChatRole.ASSISTANT,
        content="已收到，正在理解你的请求并准备执行。处理完成后我会补发结果消息。",
        metadata_extra={
            "async_status": "pending",
            "phase": "queued",
            "queued_at": datetime.utcnow().isoformat(),
        },
    )
    db.add(assistant_message)
    await db.commit()
    await db.refresh(assistant_message)

    background_tasks.add_task(
        _process_chat_request_async,
        project_id=project_id_str,
        conversation_id=str(conversation.id),
        user_id=str(current_user.id),
        message_text=request.message,
    )

    return ChatSendResponse(
        conversation_id=conversation.id,
        message=ChatMessageResponse.model_validate(assistant_message),
        bid_updated=False,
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
