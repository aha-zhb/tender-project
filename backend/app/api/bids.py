"""
智标AI招投标系统 - 投标书路由
"""

import asyncio
import re
from typing import Optional, Union
from uuid import UUID
from pathlib import Path
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from app.constants import ProjectStatus, ChapterTimeout
from app.config import get_settings
from app.core.deps import get_current_user
from app.database import get_db
from app.exceptions import NotFoundException
from app.models.bid_version import BidVersion
from app.models.project import Project
from app.models.tender_analysis import TenderAnalysis
from app.models.user import User
from app.schemas.bid import (
    BidGenerationRequest,
    BidGenerationResponse,
    BidVersionListResponse,
    BidVersionResponse,
    BidVersionWithContent,
)
from app.services.context.manager import ContextManager
from app.services.llm.factory import get_llm_provider
from app.services.skill.base import SkillContext
from app.services.skill.executor import get_executor
from app.services.skill.loader import SkillRuleLoader

router = APIRouter()
CORE_RULES_DIR = Path(__file__).resolve().parents[3] / "skills" / "核心规则"
settings = get_settings()


def _load_core_rules() -> str:
    if not CORE_RULES_DIR.exists():
        return ""
    parts: list[str] = []
    for file in sorted(CORE_RULES_DIR.glob("*.md")):
        try:
            parts.append(file.read_text(encoding="utf-8"))
        except Exception:
            continue
    return "\n\n".join(parts)


def _infer_chapter_type_from_title(title: str) -> str:
    text = (title or "").strip()
    if any(k in text for k in ("投标函", "声明", "授权", "承诺函", "保证金")):
        return "declaration"
    if any(k in text for k in ("表", "一览", "偏离", "报价")):
        return "table"
    if any(k in text for k in ("响应", "应答", "对照")):
        return "response"
    if any(k in text for k in ("售后", "服务", "运维", "培训")):
        return "service"
    if any(k in text for k in ("材料", "资质", "证明", "附件", "证书")):
        return "material"
    if any(k in text for k in ("目录", "封面")):
        return "directory"
    return "technical"


def _default_chapters(analysis: Optional[TenderAnalysis], project: Project) -> list[dict]:
    directory = (analysis.bid_directory_framework if analysis else None) or []
    if directory:
        chapters = []
        for idx, item in enumerate(directory[:60], 1):
            title = item.get("chapter") or f"第{idx}章"
            chapter_type = item.get("type") or _infer_chapter_type_from_title(str(title))
            chapter_uid = str(item.get("chapter_uid") or f"chapter_{idx:03d}")
            template = _pick_template_for_chapter({"chapter_uid": chapter_uid, "title": str(title)}, analysis)
            base_content = template or f"{title}\n\n本章根据招标文件要求进行编制，后续可在对话区继续优化细节。"
            chapters.append(
                {
                    "id": chapter_uid,
                    "chapter_uid": chapter_uid,
                    "title": title,
                    "type": chapter_type,
                    "content": base_content,
                    "sections": item.get("sections") or [],
                    "template_ids": item.get("template_ids") or [],
                    "slot_ids": item.get("slot_ids") or [],
                    "material_link_ids": item.get("material_link_ids") or [],
                    "source_span": item.get("source_span") or {},
                }
            )
        return chapters

    return [
        {"id": "chapter_1", "title": "第一章 投标函", "type": "declaration", "content": f"项目：{project.name}\n\n我方确认响应招标文件全部要求。"},
        {"id": "chapter_2", "title": "第二章 商务响应", "type": "response", "content": "我方将按期保质完成项目交付，并满足商务条款。"},
        {"id": "chapter_3", "title": "第三章 技术方案", "type": "technical", "content": "本技术方案围绕架构设计、实施步骤、验收与运维展开。"},
    ]


def _flatten_requirements(analysis: Optional[TenderAnalysis]) -> list[str]:
    requirements: list[str] = []
    if not analysis or not analysis.key_requirements:
        return requirements

    for group in analysis.key_requirements:
        for req in group.get("requirements", []):
            text = str(req).strip()
            if text:
                requirements.append(text)
    return requirements


def _pick_template_for_chapter(chapter_ref: Union[dict, str], analysis: Optional[TenderAnalysis]) -> Optional[str]:
    if not analysis:
        return None
    if isinstance(chapter_ref, dict):
        title = str(chapter_ref.get("title") or "").strip()
        chapter_uid = str(chapter_ref.get("chapter_uid") or "").strip()
    else:
        title = str(chapter_ref or "").strip()
        chapter_uid = ""
    norm_title = re.sub(r"[\s:：()（）]", "", title)

    for item in (analysis.format_templates or []):
        if isinstance(item, dict):
            item_chapter_uid = str(item.get("chapter_uid") or "").strip()
            source_title = str(item.get("title") or item.get("chapter") or "").strip()
            norm_source = re.sub(r"[\s:：()（）]", "", source_title)
            content = item.get("content") or item.get("template")
            if chapter_uid and item_chapter_uid and chapter_uid == item_chapter_uid and content:
                return str(content)
            if source_title and content and (
                source_title in title
                or (norm_source and norm_source in norm_title)
                or (norm_title and norm_title in norm_source)
            ):
                return str(content)
        elif isinstance(item, str) and item.strip():
            if title and (title in item or norm_title in re.sub(r"[\s:：()（）]", "", item)):
                return item

    fragments = analysis.original_template_fragments or []
    for frag in fragments:
        if isinstance(frag, dict):
            frag_chapter_uid = str(frag.get("chapter_uid") or "").strip()
            source_title = str(frag.get("title") or frag.get("chapter") or "").strip()
            norm_source = re.sub(r"[\s:：()（）]", "", source_title)
            content = frag.get("content") or frag.get("text")
            if chapter_uid and frag_chapter_uid and chapter_uid == frag_chapter_uid and content:
                return str(content)
            if source_title and content and (
                source_title in title
                or (norm_source and norm_source in norm_title)
                or (norm_title and norm_title in norm_source)
            ):
                return str(content)
    return None


async def _generate_single_chapter_with_skill(
    project: Project,
    chapter: dict,
    analysis: Optional[TenderAnalysis],
    context_manager: ContextManager,
    rule_loader: SkillRuleLoader,
    core_rules: str,
) -> dict:
    requirements = _flatten_requirements(analysis)

    req_text = "\n".join(f"- {r}" for r in requirements[:8]) or "- 请严格响应招标文件要求。"
    project_info = {
        "name": project.name,
        "project_name": project.name,
        "budget": float(project.budget_amount) if project.budget_amount is not None else None,
        "deadline": str(project.tender_deadline) if project.tender_deadline else None,
    }

    timeout_by_type = {
        "technical": int(ChapterTimeout.TECHNICAL.value),
        "response": int(ChapterTimeout.RESPONSE.value),
        "service": int(ChapterTimeout.SERVICE.value),
        "declaration": int(ChapterTimeout.DECLARATION.value),
        "table": int(ChapterTimeout.TABLE.value),
        "material": int(ChapterTimeout.MATERIAL.value),
        "directory": int(ChapterTimeout.DIRECTORY.value),
    }

    chapter_type = chapter["type"]
    skill_rule = rule_loader.load_by_chapter_type(chapter_type)
    is_template_chapter = chapter_type in {"declaration", "table"}
    template_content = _pick_template_for_chapter(
        {"chapter_uid": chapter.get("chapter_uid"), "title": chapter.get("title", "")},
        analysis,
    ) or chapter.get("content")

    four_zone = context_manager.build_context_for_chapter(
        project_info=project_info,
        scoring_criteria=(analysis.scoring_criteria if analysis else []) or [],
        qualification={"requirements": requirements[:10]},
        chapter_title=chapter["title"],
        chapter_type=chapter_type,
        template_content=template_content,
        scoring_keywords=[],
        skill_sop=(skill_rule.execution_sop if skill_rule else ""),
        forbidden=(skill_rule.forbidden if skill_rule else []),
        output_format={
            "style": "formal",
            "length": "250-400字" if not is_template_chapter else "按模板填充",
            "template_mode": "strict" if is_template_chapter else "creative",
        },
    )
    context_prompt = four_zone.build_prompt()
    chapter_timeout = min(timeout_by_type.get(chapter_type, 90), settings.bid_chapter_timeout_cap_seconds)

    executor = get_executor()
    tender_payload = {
        "project_name": project.name,
        "tender_no": getattr(analysis, "project_name", "") if analysis else "",
        "budget": project_info["budget"],
        "deadline": project_info["deadline"],
        "requirements": requirements,
    }

    skill_by_type = {
        "directory": "skill_00_cover_toc",
        "declaration": "skill_02_declaration",
        "table": "skill_03_table",
        "response": "skill_04_response",
        "technical": "skill_05_technical",
        "service": "skill_06_service",
        "material": "skill_07_material",
    }
    chapter.setdefault("skill_id", skill_by_type.get(chapter_type, "skill_05_technical"))

    chapter_config = {
        "id": chapter.get("id"),
        "type": chapter_type,
        "table_type": chapter.get("table_type"),
    }
    context = SkillContext(
        project_id=str(project.id),
        tender_id=str(getattr(analysis, "id", "")),
        chapter_id=chapter.get("id"),
        tender_info=tender_payload,
        template_content=template_content,
        extra={
            "chapter_type": chapter_type,
            "chapter_title": chapter.get("title"),
            "table_type": chapter.get("table_type"),
            "four_zone_context": context_prompt,
            "core_rules": core_rules,
            "requirements_text": req_text,
            "template_mode": "strict" if is_template_chapter else "creative",
        },
    )
    try:
        result = await asyncio.wait_for(
            executor.execute_chapter(chapter_config, context),
            timeout=chapter_timeout,
        )
        chapter["skill_id"] = result.skill_id
        if result.success and result.content:
            content = result.content.strip()
            chapter["content"] = content
            chapter["generation_status"] = "success"
            context_manager.extract_and_add_commitments(content, chapter["title"])
            context_manager.add_chapter_abstract(chapter["title"], content[:180])
        else:
            # 降级保底：保留原始章节内容，避免前端一直显示失败
            chapter["generation_status"] = "fallback"
            chapter["error_message"] = result.error_message or "章节生成失败，已保留初稿内容"
            chapter["content"] = chapter.get("content") or f"{chapter.get('title', '章节')}\n\n[待补充]"
    except Exception as exc:
        # 异常保底：显式透出错误，便于前端展示与排障
        chapter["generation_status"] = "fallback"
        chapter["error_message"] = str(exc)
        chapter["content"] = chapter.get("content") or f"{chapter.get('title', '章节')}\n\n[待补充]"
    return chapter


async def _enhance_chapters_with_skills(
    project: Project,
    chapters: list[dict],
    analysis: Optional[TenderAnalysis],
    on_chapter_done=None,
) -> list[dict]:
    provider = get_llm_provider()
    if not getattr(provider, "api_key", None):
        for chapter in chapters:
            chapter.setdefault("skill_id", "no_llm_draft")
            chapter["generation_status"] = "fallback"
            chapter["error_message"] = "未配置LLM API Key，已返回基础草稿内容"
        return chapters

    rule_loader = SkillRuleLoader()
    core_rules = _load_core_rules()
    if settings.bid_parallel_enabled:
        semaphore = asyncio.Semaphore(max(1, settings.bid_parallel_workers))
        callback_lock = asyncio.Lock()

        async def _run_parallel(index: int, chapter: dict):
            async with semaphore:
                local_context_manager = ContextManager()
                updated = await _generate_single_chapter_with_skill(
                    project=project,
                    chapter=chapter,
                    analysis=analysis,
                    context_manager=local_context_manager,
                    rule_loader=rule_loader,
                    core_rules=core_rules,
                )
                if on_chapter_done:
                    async with callback_lock:
                        await on_chapter_done(index, updated)
                return index, updated

        tasks = [_run_parallel(i, chapter) for i, chapter in enumerate(chapters)]
        for index, updated in await asyncio.gather(*tasks):
            chapters[index] = updated
        return chapters

    context_manager = ContextManager()
    for index, chapter in enumerate(chapters):
        updated = await _generate_single_chapter_with_skill(
            project=project,
            chapter=chapter,
            analysis=analysis,
            context_manager=context_manager,
            rule_loader=rule_loader,
            core_rules=core_rules,
        )
        chapters[index] = updated
        if on_chapter_done:
            await on_chapter_done(index, updated)

    return chapters


@router.get("", response_model=BidVersionListResponse)
async def list_bid_versions(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取投标书版本列表"""
    project_id_str = str(project_id)

    result = await db.execute(
        select(Project).where(
            Project.id == project_id_str,
            Project.user_id == current_user.id,
        )
    )
    if not result.scalar_one_or_none():
        raise NotFoundException("项目", project_id)

    result = await db.execute(
        select(BidVersion)
        .where(BidVersion.project_id == project_id_str)
        .order_by(BidVersion.version_number.desc())
    )
    versions = result.scalars().all()

    return BidVersionListResponse(
        total=len(versions),
        items=[BidVersionResponse.model_validate(v) for v in versions],
    )


@router.post("/generate", response_model=BidGenerationResponse)
async def generate_bid(
    project_id: UUID,
    request: BidGenerationRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """生成投标书"""
    project_id_str = str(project_id)
    request_project_id = str(request.project_id)
    if request_project_id != project_id_str:
        raise NotFoundException("项目参数不一致")

    result = await db.execute(
        select(Project).where(
            Project.id == project_id_str,
            Project.user_id == current_user.id,
        )
    )
    project = result.scalar_one_or_none()
    if not project:
        raise NotFoundException("项目", request.project_id)

    analysis_result = await db.execute(
        select(TenderAnalysis).where(TenderAnalysis.project_id == project_id_str)
    )
    analysis = analysis_result.scalar_one_or_none()
    if not analysis or analysis.status != "completed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="项目尚未完成解析，无法生成投标书",
        )

    version_result = await db.execute(
        select(BidVersion)
        .where(BidVersion.project_id == project_id_str)
        .order_by(BidVersion.version_number.desc())
    )
    latest_version = version_result.scalars().first()

    # 僵尸任务回收：上次任务异常中断导致项目长期停在 generating 时自动解锁
    if latest_version and latest_version.status == "generating":
        now = datetime.now(timezone.utc)
        last_update = latest_version.updated_at
        if last_update and last_update.tzinfo is None:
            last_update = last_update.replace(tzinfo=timezone.utc)
        elapsed = (now - last_update).total_seconds() if last_update else 0
        recycle_threshold = max(300, settings.bid_generation_timeout_seconds + 60)
        if elapsed > recycle_threshold:
            latest_version.status = "failed"
            latest_version.error_message = "上一次生成任务异常中断，系统已自动回收，可重新生成"
            project.status = ProjectStatus.ANALYZED
            await db.commit()

            version_result = await db.execute(
                select(BidVersion)
                .where(BidVersion.project_id == project_id_str)
                .order_by(BidVersion.version_number.desc())
            )
            latest_version = version_result.scalars().first()

    new_version_number = (latest_version.version_number + 1) if latest_version else 1

    project.status = ProjectStatus.GENERATING
    chapters = _default_chapters(analysis, project)
    if request.chapter_ids:
        chapter_id_set = set(request.chapter_ids)
        chapters = [c for c in chapters if c["id"] in chapter_id_set]

    bid_version = BidVersion(
        project_id=project_id_str,
        version_number=new_version_number,
        content={"chapters": chapters},
        status="generating",
        progress=0,
        word_count=0,
    )
    db.add(bid_version)
    await db.commit()
    await db.refresh(bid_version)
    completed_indices: set[int] = set()

    async def _checkpoint(index: int, updated_chapter: dict):
        if not settings.bid_checkpoint_enabled:
            return
        chapters[index] = updated_chapter
        total = max(1, len(chapters))
        completed_indices.add(index)
        completed = len(completed_indices)
        bid_version.content = {"chapters": chapters}
        flag_modified(bid_version, "content")
        bid_version.progress = min(99, int(completed / total * 100))
        await db.commit()

    try:
        chapters = await asyncio.wait_for(
            _enhance_chapters_with_skills(
                project,
                chapters,
                analysis,
                on_chapter_done=_checkpoint,
            ),
            timeout=settings.bid_generation_timeout_seconds,
        )
    except asyncio.TimeoutError:
        bid_version.content = {"chapters": chapters}
        flag_modified(bid_version, "content")
        bid_version.status = "completed"
        bid_version.progress = 100
        bid_version.error_message = "部分章节生成超时，已返回当前可用内容"
        bid_version.word_count = sum(len((c.get("content") or "").replace(" ", "")) for c in chapters)
        project.status = ProjectStatus.COMPLETED
        await db.commit()
        await db.refresh(bid_version)
        return BidGenerationResponse(
            bid_version_id=bid_version.id,
            status="completed",
            message="投标书生成超时，已返回部分可用内容",
        )
    except Exception as exc:
        bid_version.status = "failed"
        bid_version.error_message = str(exc)
        project.status = ProjectStatus.ANALYZED
        await db.commit()
        raise

    # 统一补齐章节状态，避免前端出现“无状态”导致无法判断进度
    default_skill_by_type = {
        "directory": "skill_00_cover_toc",
        "declaration": "skill_02_declaration",
        "table": "skill_03_table",
        "response": "skill_04_response",
        "technical": "skill_05_technical",
        "service": "skill_06_service",
        "material": "skill_07_material",
    }
    for chapter in chapters:
        ctype = chapter.get("type", "technical")
        chapter.setdefault("skill_id", default_skill_by_type.get(ctype, "skill_05_technical"))
        if not chapter.get("generation_status"):
            chapter["generation_status"] = "fallback"
            chapter["error_message"] = chapter.get("error_message") or "章节未执行到技能生成，已保留基础草稿"
        elif chapter.get("generation_status") == "fallback" and not chapter.get("error_message"):
            chapter["error_message"] = "技能生成未成功，已保留基础草稿"

    word_count = sum(len((c.get("content") or "").replace(" ", "")) for c in chapters)
    bid_version.content = {"chapters": chapters}
    flag_modified(bid_version, "content")
    bid_version.status = "completed"
    bid_version.progress = 100
    bid_version.word_count = word_count
    project.status = ProjectStatus.COMPLETED
    await db.commit()
    await db.refresh(bid_version)

    return BidGenerationResponse(
        bid_version_id=bid_version.id,
        status="completed",
        message="投标书生成完成",
    )


@router.get("/{bid_version_id}", response_model=BidVersionWithContent)
async def get_bid_version(
    project_id: UUID,
    bid_version_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取投标书版本详情"""
    project_id_str = str(project_id)
    bid_version_id_str = str(bid_version_id)

    result = await db.execute(
        select(Project).where(
            Project.id == project_id_str,
            Project.user_id == current_user.id,
        )
    )
    if not result.scalar_one_or_none():
        raise NotFoundException("项目", project_id)

    result = await db.execute(
        select(BidVersion).where(
            BidVersion.id == bid_version_id_str,
            BidVersion.project_id == project_id_str,
        )
    )
    bid_version = result.scalar_one_or_none()
    if not bid_version:
        raise NotFoundException("投标书版本", bid_version_id)

    return BidVersionWithContent.model_validate(bid_version)
