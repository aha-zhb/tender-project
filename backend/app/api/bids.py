"""
智标AI招投标系统 - 投标书路由
"""

from __future__ import annotations

import asyncio
import re
from typing import Any, Optional, Union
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
from app.services.ralph import (
    RalphLoopPolicy,
    StageLoopRunner,
    verify_fill_completion,
    verify_format_completion,
    verify_quality_completion,
)
from app.services.skill.base import SkillContext
from app.services.skill.assets import build_strategy_guidance, recommend_assets_for_chapter
from app.services.skill.executor import get_executor
from app.services.skill.loader import SkillRuleLoader
from app.services.workflow import (
    WorkflowStage,
    evaluate_fill_stage,
    evaluate_format_stage,
    evaluate_quality_stage,
)

router = APIRouter()
CORE_RULES_DIR = Path(__file__).resolve().parents[3] / "skills" / "核心规则"
settings = get_settings()
PLACEHOLDER_PATTERN = re.compile(r"(\[待补充\]|\[待填\]|待补充|待填写|__+|＿+|□+)")
SKILL_RULE_LOADER = SkillRuleLoader()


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
    return SKILL_RULE_LOADER.infer_chapter_type_from_title(
        title,
        default="technical",
        runtime_modes=["chapter_generate", "cover_toc_generate"],
    )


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


def _with_bid_artifact_meta(
    payload: dict[str, Any],
    *,
    source: str,
    fallback_used: bool = False,
    fallback_reason: str | None = None,
) -> dict[str, Any]:
    enriched = dict(payload or {})
    meta = dict(enriched.get("meta") or {})
    meta.setdefault("source", source)
    meta["fallback_used"] = bool(fallback_used)
    if fallback_reason:
        meta["fallback_reason"] = fallback_reason
    enriched["meta"] = meta
    return enriched


def _chapter_has_pending_markers(chapter: dict[str, Any]) -> bool:
    content = str(chapter.get("content") or "")
    if chapter.get("generation_status") == "fallback":
        return True
    return bool(PLACEHOLDER_PATTERN.search(content))


def _chapter_needs_refinement(chapter: dict[str, Any]) -> bool:
    return chapter.get("generation_status") == "fallback" or _chapter_has_pending_markers(chapter)


def _resolve_execution_profile(chapter_type: str, strategy_assets: dict[str, list[dict[str, Any]]]) -> str:
    gene_ids = {str(item.get("asset_id")) for item in strategy_assets.get("genes", [])}
    capsule_ids = {str(item.get("asset_id")) for item in strategy_assets.get("capsules", [])}
    if chapter_type == "table" or "GENE_表格结构保真" in gene_ids or "CAPSULE_表格模板继承" in capsule_ids:
        return "structure_first"
    if chapter_type in {"declaration", "response", "material"} or "GENE_模板严格继承" in gene_ids:
        return "template_first"
    if chapter_type == "directory" or "CAPSULE_目录框架构建" in capsule_ids:
        return "hierarchy_first"
    return "standard"


def _build_timeout_ralph_trace(
    stage_name: str,
    artifact: dict[str, Any],
    evaluation: dict[str, Any],
    reason: str,
) -> dict[str, Any]:
    summary = (evaluation or {}).get("summary") or {}
    return {
        "stage_name": stage_name,
        "max_iterations": 1,
        "iterations": 1,
        "completed": False,
        "stopped_by": "timeout",
        "last_reason": reason,
        "attempts": [
            {
                "iteration": 1,
                "complete": False,
                "reason": reason,
                "score": summary.get("score", 0.0),
                "blocking_items": [],
                "next_actions": [],
                "artifact_summary": {
                    "keys": sorted(list((artifact or {}).keys()))[:20],
                    "chapter_nodes": len((artifact.get("chapter_nodes") or [])) if isinstance(artifact, dict) else 0,
                    "slot_list": len((artifact.get("slot_list") or [])) if isinstance(artifact, dict) else 0,
                    "template_records": len((artifact.get("template_records") or [])) if isinstance(artifact, dict) else 0,
                },
            }
        ],
    }


def _extract_feedback_target_chapter_ids(
    feedback: dict[str, Any] | None,
    chapters: list[dict[str, Any]],
    *,
    fill_artifact: dict[str, Any] | None = None,
    format_artifact: dict[str, Any] | None = None,
) -> list[str]:
    chapter_ids: set[str] = set()

    for action in (feedback or {}).get("next_actions") or []:
        payload = action.get("payload") or {}
        explicit_ids = payload.get("chapter_ids") or []
        chapter_ids.update(str(item) for item in explicit_ids if item)

    for slot in (fill_artifact or {}).get("pending_slots") or []:
        chapter_uid = str(slot.get("chapter_uid") or "")
        if chapter_uid:
            chapter_ids.add(chapter_uid)

    for violation in (format_artifact or {}).get("format_violations") or []:
        chapter_uid = str(violation.get("chapter_uid") or "")
        if chapter_uid:
            chapter_ids.add(chapter_uid)

    if not chapter_ids and feedback:
        chapter_ids.update(
            str(chapter.get("id") or chapter.get("chapter_uid"))
            for chapter in chapters
            if _chapter_needs_refinement(chapter)
        )

    return [item for item in chapter_ids if item]


def _mark_chapters_for_loop_repair(
    chapters_by_id: dict[str, dict[str, Any]],
    target_ids: list[str],
    *,
    stage_name: str,
    reason: str,
) -> None:
    for chapter_id in target_ids:
        chapter = chapters_by_id.get(chapter_id)
        if not chapter:
            continue

        chapter["loop_feedback"] = {
            "stage": stage_name,
            "reason": reason,
        }
        chapter["error_message"] = reason

        chapter_type = str(chapter.get("type") or "")
        if stage_name == "format":
            chapter["forced_execution_profile"] = "structure_first" if chapter_type == "table" else "template_first"
        elif stage_name == "quality":
            chapter["forced_execution_profile"] = "structure_first" if chapter_type in {"table", "material"} else "template_first"
        else:
            chapter["forced_execution_profile"] = "template_first"


def _build_fill_stage_artifact(
    chapters: list[dict[str, Any]],
    analysis: Optional[TenderAnalysis],
    feedback: dict[str, Any] | None = None,
) -> dict[str, Any]:
    chapter_outputs: list[dict[str, Any]] = []
    filled_slots: list[dict[str, Any]] = []
    pending_slots: list[dict[str, Any]] = []
    known_slot_ids = {str(slot.get("slot_id")) for slot in ((analysis.slot_list if analysis else []) or []) if slot.get("slot_id")}

    for chapter in chapters:
        chapter_uid = str(chapter.get("chapter_uid") or chapter.get("id") or "")
        content = str(chapter.get("content") or "")
        word_count = len(content.replace(" ", ""))
        pending = _chapter_needs_refinement(chapter)
        chapter_outputs.append(
            {
                "chapter_uid": chapter_uid,
                "title": chapter.get("title"),
                "type": chapter.get("type"),
                "generation_status": chapter.get("generation_status"),
                "skill_id": chapter.get("skill_id"),
                "word_count": word_count,
                "error_message": chapter.get("error_message"),
                "pending": pending,
            }
        )
        for slot_id in chapter.get("slot_ids") or []:
            slot_payload = {
                "slot_id": slot_id,
                "chapter_uid": chapter_uid,
                "chapter_title": chapter.get("title"),
            }
            if pending:
                pending_slots.append(slot_payload)
            else:
                filled_slots.append(slot_payload)

    for slot in ((analysis.slot_list if analysis else []) or []):
        slot_id = str(slot.get("slot_id") or "")
        if not slot_id or slot_id in {item["slot_id"] for item in filled_slots + pending_slots}:
            continue
        slot_payload = {
            "slot_id": slot_id,
            "chapter_uid": slot.get("chapter_uid"),
            "chapter_title": slot.get("chapter_title") or slot.get("title"),
        }
        if slot_id in known_slot_ids:
            pending_slots.append(slot_payload)

    artifact = {
        "chapter_outputs": chapter_outputs,
        "filled_slots": filled_slots,
        "pending_slots": pending_slots,
        "feedback": feedback or {},
    }
    return _with_bid_artifact_meta(artifact, source="bid_generation_fill_stage")


def _build_format_stage_artifact(
    chapters: list[dict[str, Any]],
    fill_artifact: dict[str, Any] | None = None,
) -> dict[str, Any]:
    rendered_chapters: list[dict[str, Any]] = []
    format_violations: list[dict[str, Any]] = []

    for chapter in chapters:
        chapter_uid = str(chapter.get("chapter_uid") or chapter.get("id") or "")
        content = str(chapter.get("content") or "")
        html = chapter.get("html")
        lines = [line.strip() for line in content.splitlines() if line.strip()]
        looks_like_flattened_table = (
            chapter.get("type") == "table"
            and len(lines) >= 3
            and not html
            and "|" not in content
            and "┌" not in content
            and "<table" not in content.lower()
        )
        rendered_chapters.append(
            {
                "chapter_uid": chapter_uid,
                "title": chapter.get("title"),
                "type": chapter.get("type"),
                "render_mode": "html" if html else "text",
                "length": len(content),
            }
        )
        if not content.strip():
            format_violations.append(
                {
                    "chapter_uid": chapter_uid,
                    "check_id": "empty_chapter_content",
                    "detail": f"{chapter.get('title') or chapter_uid} 缺少正文内容",
                }
            )
        if looks_like_flattened_table:
            format_violations.append(
                {
                    "chapter_uid": chapter_uid,
                    "check_id": "table_structure_not_preserved",
                    "detail": f"{chapter.get('title') or chapter_uid} 可能未保留表格结构",
                }
            )

    artifact = {
        "rendered_chapters": rendered_chapters,
        "format_violations": format_violations,
        "upstream_fill_summary": (fill_artifact or {}).get("meta", {}).get("ralph_loop", {}),
    }
    return _with_bid_artifact_meta(
        artifact,
        source="bid_generation_format_stage",
        fallback_used=bool(format_violations),
        fallback_reason="format_violations_detected" if format_violations else None,
    )


def _build_quality_stage_artifact(
    chapters: list[dict[str, Any]],
    fill_artifact: dict[str, Any] | None = None,
    format_artifact: dict[str, Any] | None = None,
) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    blocking_issues: list[dict[str, Any]] = []
    chapter_count = len(chapters)
    fallback_count = sum(1 for chapter in chapters if chapter.get("generation_status") == "fallback")
    pending_slot_count = len((fill_artifact or {}).get("pending_slots") or [])
    format_violations = (format_artifact or {}).get("format_violations") or []

    checks.append({"check_id": "quality_has_chapters", "passed": chapter_count > 0})
    checks.append({"check_id": "quality_fallback_controlled", "passed": fallback_count == 0})
    checks.append({"check_id": "quality_pending_slots_controlled", "passed": pending_slot_count == 0})
    checks.append({"check_id": "quality_format_clean", "passed": len(format_violations) == 0})

    if fallback_count > 0:
        blocking_issues.append({"issue": "fallback_chapters", "count": fallback_count})
    if pending_slot_count > 0:
        blocking_issues.append({"issue": "pending_slots", "count": pending_slot_count})
    if format_violations:
        blocking_issues.append({"issue": "format_violations", "count": len(format_violations)})

    passed_count = sum(1 for item in checks if item["passed"])
    score = round(passed_count / len(checks), 4) if checks else 0.0
    artifact = {
        "checks": checks,
        "blocking_issues": blocking_issues,
        "score_summary": {
            "score": score,
            "passed_checks": passed_count,
            "total_checks": len(checks),
        },
    }
    return _with_bid_artifact_meta(
        artifact,
        source="bid_generation_quality_stage",
        fallback_used=bool(blocking_issues),
        fallback_reason="quality_checks_failed" if blocking_issues else None,
    )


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
    strategy_assets = recommend_assets_for_chapter(chapter_type, chapter.get("title", ""))
    strategy_guidance = build_strategy_guidance(strategy_assets)
    execution_profile = str(chapter.get("forced_execution_profile") or _resolve_execution_profile(chapter_type, strategy_assets))
    chapter["strategy_assets"] = strategy_assets
    chapter["strategy_genes"] = [asset.get("asset_id") for asset in strategy_assets.get("genes", [])]
    chapter["strategy_capsules"] = [asset.get("asset_id") for asset in strategy_assets.get("capsules", [])]
    chapter["execution_profile"] = execution_profile
    if execution_profile == "structure_first":
        chapter_timeout = min(chapter_timeout + 30, settings.bid_chapter_timeout_cap_seconds)
    elif execution_profile == "template_first":
        chapter_timeout = min(chapter_timeout + 15, settings.bid_chapter_timeout_cap_seconds)

    executor = get_executor()
    tender_payload = {
        "project_name": project.name,
        "tender_no": getattr(analysis, "project_name", "") if analysis else "",
        "budget": project_info["budget"],
        "deadline": project_info["deadline"],
        "requirements": requirements,
    }

    resolved_skill = rule_loader.resolve_skill_for_chapter(
        chapter_type,
        chapter.get("title", ""),
        runtime_modes=["chapter_generate", "cover_toc_generate"],
    )
    chapter.setdefault("skill_id", resolved_skill.skill_id if resolved_skill else "skill_08_other")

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
            "template_mode": "strict" if is_template_chapter or execution_profile in {"template_first", "structure_first"} else "creative",
            "recommended_assets": strategy_assets,
            "recommended_genes": chapter["strategy_genes"],
            "recommended_capsules": chapter["strategy_capsules"],
            "strategy_guidance": strategy_guidance,
            "execution_profile": execution_profile,
            "loop_feedback": chapter.get("loop_feedback"),
            "chapter": chapter,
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


async def rerun_bid_stage(
    *,
    project: Project,
    analysis: Optional[TenderAnalysis],
    bid_version: BidVersion,
    db: AsyncSession,
    target_stage: str,
    chapter_ids: list[str] | None = None,
) -> dict[str, Any]:
    if not isinstance(bid_version.content, dict):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="当前投标书版本内容不可重跑")

    content = dict(bid_version.content or {})
    chapters = [dict(chapter) for chapter in (content.get("chapters") or [])]
    if not chapters:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="当前投标书版本缺少章节内容")

    selected_ids = {str(item) for item in (chapter_ids or []) if item}
    if selected_ids:
        selected_chapter_ids = [
            str(chapter.get("id") or chapter.get("chapter_uid") or "")
            for chapter in chapters
            if str(chapter.get("id") or chapter.get("chapter_uid") or "") in selected_ids
        ]
        if not selected_chapter_ids:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="未匹配到需要重跑的章节")
    else:
        selected_chapter_ids = [
            str(chapter.get("id") or chapter.get("chapter_uid") or "")
            for chapter in chapters
            if str(chapter.get("id") or chapter.get("chapter_uid") or "")
        ]

    chapters_by_id = {str(chapter.get("id") or chapter.get("chapter_uid")): chapter for chapter in chapters}
    current_artifacts = dict(content.get("artifacts") or {})
    current_evaluations = dict(content.get("evaluations") or {})
    current_loops = dict(content.get("ralph_loop") or {})

    if target_stage == WorkflowStage.FILL_SLOTS.value:
        target_chapters = [dict(chapters_by_id[chapter_id]) for chapter_id in selected_chapter_ids if chapter_id in chapters_by_id]
        enhanced_subset = await _enhance_chapters_with_skills(project, target_chapters, analysis)
        for updated in enhanced_subset:
            chapter_id = str(updated.get("id") or updated.get("chapter_uid"))
            chapters_by_id[chapter_id] = updated
        for idx, chapter in enumerate(chapters):
            chapter_id = str(chapter.get("id") or chapter.get("chapter_uid"))
            chapters[idx] = chapters_by_id.get(chapter_id, chapter)

        fill_artifact = _build_fill_stage_artifact(chapters, analysis)
        current_artifacts["fill_stage"] = fill_artifact
        current_evaluations["fill_stage"] = evaluate_fill_stage(fill_artifact)
        current_loops["fill"] = ((fill_artifact.get("meta") or {}).get("ralph_loop") or {})

    elif target_stage == WorkflowStage.FORMAT_ENFORCE.value:
        fill_artifact = current_artifacts.get("fill_stage") or _build_fill_stage_artifact(chapters, analysis)
        format_artifact = _build_format_stage_artifact(chapters, fill_artifact)
        if selected_ids:
            selected_set = set(selected_chapter_ids)
            format_artifact["rendered_chapters"] = [
                item for item in (format_artifact.get("rendered_chapters") or [])
                if str(item.get("chapter_uid") or "") in selected_set
            ]
            format_artifact["format_violations"] = [
                item for item in (format_artifact.get("format_violations") or [])
                if str(item.get("chapter_uid") or "") in selected_set
            ]
        current_artifacts["fill_stage"] = fill_artifact
        current_artifacts["format_stage"] = format_artifact
        current_evaluations["fill_stage"] = evaluate_fill_stage(fill_artifact)
        current_evaluations["format_stage"] = evaluate_format_stage(format_artifact)
        current_loops["format"] = ((format_artifact.get("meta") or {}).get("ralph_loop") or {})

    elif target_stage == WorkflowStage.QUALITY_CHECK.value:
        fill_artifact = current_artifacts.get("fill_stage") or _build_fill_stage_artifact(chapters, analysis)
        format_artifact = current_artifacts.get("format_stage") or _build_format_stage_artifact(chapters, fill_artifact)
        quality_artifact = _build_quality_stage_artifact(chapters, fill_artifact, format_artifact)
        if selected_ids:
            selected_set = set(selected_chapter_ids)
            related_pending = [
                item for item in (fill_artifact.get("pending_slots") or [])
                if str(item.get("chapter_uid") or "") in selected_set
            ]
            related_violations = [
                item for item in (format_artifact.get("format_violations") or [])
                if str(item.get("chapter_uid") or "") in selected_set
            ]
            blocking_issues = []
            if related_pending:
                blocking_issues.append({"issue": "pending_slots", "count": len(related_pending)})
            if related_violations:
                blocking_issues.append({"issue": "format_violations", "count": len(related_violations)})
            quality_artifact["blocking_issues"] = blocking_issues
            quality_artifact["checks"] = [
                {"check_id": "quality_pending_slots_controlled", "passed": len(related_pending) == 0},
                {"check_id": "quality_format_clean", "passed": len(related_violations) == 0},
            ]
            passed_count = sum(1 for item in quality_artifact["checks"] if item["passed"])
            quality_artifact["score_summary"] = {
                "score": round(passed_count / len(quality_artifact["checks"]), 4) if quality_artifact["checks"] else 0.0,
                "passed_checks": passed_count,
                "total_checks": len(quality_artifact["checks"]),
            }
        current_artifacts["fill_stage"] = fill_artifact
        current_artifacts["format_stage"] = format_artifact
        current_artifacts["quality_stage"] = quality_artifact
        current_evaluations["fill_stage"] = evaluate_fill_stage(fill_artifact)
        current_evaluations["format_stage"] = evaluate_format_stage(format_artifact)
        current_evaluations["quality_stage"] = evaluate_quality_stage(quality_artifact)
        current_loops["quality"] = ((quality_artifact.get("meta") or {}).get("ralph_loop") or {})

    elif target_stage == WorkflowStage.EXPORT.value:
        fill_artifact = current_artifacts.get("fill_stage") or _build_fill_stage_artifact(chapters, analysis)
        format_artifact = current_artifacts.get("format_stage") or _build_format_stage_artifact(chapters, fill_artifact)
        quality_artifact = current_artifacts.get("quality_stage") or _build_quality_stage_artifact(chapters, fill_artifact, format_artifact)
        current_artifacts["fill_stage"] = fill_artifact
        current_artifacts["format_stage"] = format_artifact
        current_artifacts["quality_stage"] = quality_artifact
        current_evaluations["fill_stage"] = evaluate_fill_stage(fill_artifact)
        current_evaluations["format_stage"] = evaluate_format_stage(format_artifact)
        current_evaluations["quality_stage"] = evaluate_quality_stage(quality_artifact)
        content["export_snapshot"] = {
            "chapter_count": len(chapters),
            "selected_chapter_ids": selected_chapter_ids,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "status": "ready",
        }
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"暂不支持该生成阶段重跑: {target_stage}")

    content["chapters"] = chapters
    content["artifacts"] = current_artifacts
    content["evaluations"] = current_evaluations
    content["ralph_loop"] = current_loops
    bid_version.content = content
    flag_modified(bid_version, "content")
    bid_version.status = "completed"
    bid_version.progress = 100
    bid_version.word_count = sum(len((c.get("content") or "").replace(" ", "")) for c in chapters)
    project.status = ProjectStatus.COMPLETED
    await db.commit()
    await db.refresh(bid_version)

    return {
        "bid_version_id": str(bid_version.id),
        "status": bid_version.status,
        "target_stage": target_stage,
        "chapter_count": len(chapters),
        "selected_chapter_ids": selected_chapter_ids,
        "artifact_keys": sorted(list(current_artifacts.keys())),
    }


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
        content={"chapters": chapters, "ralph_loop": {}, "artifacts": {}, "evaluations": {}},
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
        current_content = dict(bid_version.content or {})
        current_content["chapters"] = chapters
        bid_version.content = current_content
        flag_modified(bid_version, "content")
        bid_version.progress = min(99, int(completed / total * 100))
        await db.commit()

    fill_loop_policy = RalphLoopPolicy(
        max_iterations=2,
        max_stage_duration_seconds=max(60, settings.bid_generation_timeout_seconds),
        stop_on_score=0.9,
        breaker_on_repeated_reason=2,
    )

    chapters_by_id = {str(chapter.get("id") or chapter.get("chapter_uid")): chapter for chapter in chapters}

    async def _fill_stage_iteration(feedback: dict | None = None) -> dict:
        current_fill_artifact = bid_version.content.get("artifacts", {}).get("fill_stage") if isinstance(bid_version.content, dict) else None
        target_ids = _extract_feedback_target_chapter_ids(feedback, chapters, fill_artifact=current_fill_artifact)
        if not target_ids:
            target_ids = [
                str(chapter.get("id") or chapter.get("chapter_uid"))
                for chapter in chapters
                if not feedback or _chapter_needs_refinement(chapter)
            ]
        if not target_ids:
            target_ids = [str(chapter.get("id") or chapter.get("chapter_uid")) for chapter in chapters]

        if feedback and target_ids:
            _mark_chapters_for_loop_repair(
                chapters_by_id,
                target_ids,
                stage_name="fill",
                reason=str(feedback.get("reason") or "填充阶段需要继续收敛"),
            )
        target_chapters = [dict(chapters_by_id[chapter_id]) for chapter_id in target_ids if chapter_id in chapters_by_id]
        if target_chapters:
            enhanced_subset = await _enhance_chapters_with_skills(project, target_chapters, analysis)
            for updated in enhanced_subset:
                chapter_id = str(updated.get("id") or updated.get("chapter_uid"))
                chapters_by_id[chapter_id] = updated

        for index, chapter in enumerate(chapters):
            chapter_id = str(chapter.get("id") or chapter.get("chapter_uid"))
            chapters[index] = chapters_by_id.get(chapter_id, chapter)

        return _build_fill_stage_artifact(chapters, analysis, feedback)

    async def _fill_stage_handler() -> dict:
        runner = StageLoopRunner("fill", fill_loop_policy)
        return await runner.run(_fill_stage_iteration, verify_fill_completion)

    async def _format_stage_iteration(feedback: dict | None = None) -> dict:
        artifacts = bid_version.content.get("artifacts", {}) if isinstance(bid_version.content, dict) else {}
        fill_artifact = artifacts.get("fill_stage")
        previous_format_artifact = artifacts.get("format_stage")
        target_ids = _extract_feedback_target_chapter_ids(
            feedback,
            chapters,
            fill_artifact=fill_artifact,
            format_artifact=previous_format_artifact,
        )
        if feedback and target_ids:
            _mark_chapters_for_loop_repair(
                chapters_by_id,
                target_ids,
                stage_name="format",
                reason=str(feedback.get("reason") or "格式阶段需要继续修复"),
            )
            target_chapters = [dict(chapters_by_id[chapter_id]) for chapter_id in target_ids if chapter_id in chapters_by_id]
            if target_chapters:
                enhanced_subset = await _enhance_chapters_with_skills(project, target_chapters, analysis)
                for updated in enhanced_subset:
                    chapter_id = str(updated.get("id") or updated.get("chapter_uid"))
                    chapters_by_id[chapter_id] = updated
                for index, chapter in enumerate(chapters):
                    chapter_id = str(chapter.get("id") or chapter.get("chapter_uid"))
                    chapters[index] = chapters_by_id.get(chapter_id, chapter)
        return _build_format_stage_artifact(chapters, fill_artifact)

    async def _format_stage_handler() -> dict:
        runner = StageLoopRunner("format", RalphLoopPolicy(max_iterations=2, max_stage_duration_seconds=60, stop_on_score=0.9))
        return await runner.run(_format_stage_iteration, verify_format_completion)

    async def _quality_stage_iteration(feedback: dict | None = None) -> dict:
        artifacts = bid_version.content.get("artifacts", {}) if isinstance(bid_version.content, dict) else {}
        fill_artifact = artifacts.get("fill_stage")
        format_artifact = artifacts.get("format_stage")
        target_ids = _extract_feedback_target_chapter_ids(
            feedback,
            chapters,
            fill_artifact=fill_artifact,
            format_artifact=format_artifact,
        )
        if feedback and target_ids:
            _mark_chapters_for_loop_repair(
                chapters_by_id,
                target_ids,
                stage_name="quality",
                reason=str(feedback.get("reason") or "质检阶段需要回退修复"),
            )
            target_chapters = [dict(chapters_by_id[chapter_id]) for chapter_id in target_ids if chapter_id in chapters_by_id]
            if target_chapters:
                enhanced_subset = await _enhance_chapters_with_skills(project, target_chapters, analysis)
                for updated in enhanced_subset:
                    chapter_id = str(updated.get("id") or updated.get("chapter_uid"))
                    chapters_by_id[chapter_id] = updated
                for index, chapter in enumerate(chapters):
                    chapter_id = str(chapter.get("id") or chapter.get("chapter_uid"))
                    chapters[index] = chapters_by_id.get(chapter_id, chapter)
                fill_artifact = _build_fill_stage_artifact(chapters, analysis, feedback)
                format_artifact = _build_format_stage_artifact(chapters, fill_artifact)
                current_content = dict(bid_version.content or {})
                current_content.setdefault("artifacts", {})
                current_content.setdefault("evaluations", {})
                current_content["chapters"] = chapters
                current_content["artifacts"]["fill_stage"] = fill_artifact
                current_content["artifacts"]["format_stage"] = format_artifact
                current_content["evaluations"]["fill_stage"] = evaluate_fill_stage(fill_artifact)
                current_content["evaluations"]["format_stage"] = evaluate_format_stage(format_artifact)
                bid_version.content = current_content
                flag_modified(bid_version, "content")
                await db.commit()
        return _build_quality_stage_artifact(
            chapters,
            fill_artifact,
            format_artifact,
        )

    async def _quality_stage_handler() -> dict:
        runner = StageLoopRunner("quality", RalphLoopPolicy(max_iterations=2, max_stage_duration_seconds=60, stop_on_score=0.9))
        return await runner.run(_quality_stage_iteration, verify_quality_completion)

    try:
        chapters = await asyncio.wait_for(_enhance_chapters_with_skills(project, chapters, analysis, on_chapter_done=_checkpoint), timeout=settings.bid_generation_timeout_seconds)
        fill_artifact = await _fill_stage_handler()
        fill_evaluation = evaluate_fill_stage(fill_artifact)

        current_content = dict(bid_version.content or {})
        current_content["chapters"] = chapters
        current_content.setdefault("artifacts", {})
        current_content.setdefault("evaluations", {})
        current_content.setdefault("ralph_loop", {})
        current_content["artifacts"]["fill_stage"] = fill_artifact
        current_content["evaluations"]["fill_stage"] = fill_evaluation
        current_content["ralph_loop"]["fill"] = ((fill_artifact.get("meta") or {}).get("ralph_loop") or {})
        bid_version.content = current_content
        flag_modified(bid_version, "content")
        await db.commit()

        format_artifact = await _format_stage_handler()
        format_evaluation = evaluate_format_stage(format_artifact)

        current_content = dict(bid_version.content or {})
        current_content["artifacts"]["format_stage"] = format_artifact
        current_content["evaluations"]["format_stage"] = format_evaluation
        current_content["ralph_loop"]["format"] = ((format_artifact.get("meta") or {}).get("ralph_loop") or {})
        bid_version.content = current_content
        flag_modified(bid_version, "content")
        await db.commit()

        quality_artifact = await _quality_stage_handler()
        quality_evaluation = evaluate_quality_stage(quality_artifact)

        current_content = dict(bid_version.content or {})
        current_content["artifacts"]["quality_stage"] = quality_artifact
        current_content["evaluations"]["quality_stage"] = quality_evaluation
        current_content["ralph_loop"]["quality"] = ((quality_artifact.get("meta") or {}).get("ralph_loop") or {})
        bid_version.content = current_content
        flag_modified(bid_version, "content")
        await db.commit()
    except asyncio.TimeoutError:
        timeout_fill_artifact = _build_fill_stage_artifact(chapters, analysis)
        timeout_format_artifact = _build_format_stage_artifact(chapters, timeout_fill_artifact)
        timeout_quality_artifact = _build_quality_stage_artifact(chapters, timeout_fill_artifact, timeout_format_artifact)
        timeout_fill_evaluation = evaluate_fill_stage(timeout_fill_artifact)
        timeout_format_evaluation = evaluate_format_stage(timeout_format_artifact)
        timeout_quality_evaluation = evaluate_quality_stage(timeout_quality_artifact)
        bid_version.content = {
            "chapters": chapters,
            "artifacts": {
                "fill_stage": timeout_fill_artifact,
                "format_stage": timeout_format_artifact,
                "quality_stage": timeout_quality_artifact,
            },
            "evaluations": {
                "fill_stage": timeout_fill_evaluation,
                "format_stage": timeout_format_evaluation,
                "quality_stage": timeout_quality_evaluation,
            },
            "ralph_loop": {
                "fill": _build_timeout_ralph_trace("fill", timeout_fill_artifact, timeout_fill_evaluation, "生成总流程超时，填充阶段提前终止"),
                "format": _build_timeout_ralph_trace("format", timeout_format_artifact, timeout_format_evaluation, "生成总流程超时，格式阶段提前终止"),
                "quality": _build_timeout_ralph_trace("quality", timeout_quality_artifact, timeout_quality_evaluation, "生成总流程超时，质检阶段提前终止"),
            },
        }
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
    rule_loader = SkillRuleLoader()
    for chapter in chapters:
        ctype = chapter.get("type", "technical")
        resolved = rule_loader.resolve_skill_for_chapter(
            ctype,
            str(chapter.get("title") or ""),
            runtime_modes=["chapter_generate", "cover_toc_generate"],
        )
        chapter.setdefault("skill_id", resolved.skill_id if resolved else "skill_08_other")
        if not chapter.get("generation_status"):
            chapter["generation_status"] = "fallback"
            chapter["error_message"] = chapter.get("error_message") or "章节未执行到技能生成，已保留基础草稿"
        elif chapter.get("generation_status") == "fallback" and not chapter.get("error_message"):
            chapter["error_message"] = "技能生成未成功，已保留基础草稿"

    word_count = sum(len((c.get("content") or "").replace(" ", "")) for c in chapters)
    current_content = dict(bid_version.content or {})
    current_content["chapters"] = chapters
    bid_version.content = current_content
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
