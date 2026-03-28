"""
Parse pipeline service.

负责：
- 01_parse 全阶段编排
- analysis rerun 编排
- 数据库存储和状态回写

不负责：
- FastAPI 路由入口
"""

from __future__ import annotations

import asyncio
import time
from pathlib import Path

from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.constants import ProjectStatus
from app.exceptions import FileException
from app.models.document import Document
from app.models.material_checklist import MaterialChecklist
from app.models.project import Project
from app.models.tender_analysis import TenderAnalysis
from app.services.parse_runtime import build_parse_skill_extra
from app.services.parse_tools import (
    _analyze_with_skill,
    _build_default_directory,
    _build_framework_stage_artifact,
    _build_framework_stage_artifact_skill_first,
    _build_material_items_from_analysis,
    _build_slot_material_stage_artifact_skill_first,
    _extract_parse_profile,
    _extract_text_from_file,
    _fallback_analysis,
    _merge_analysis,
    _verify_parse_profile,
)
from app.services.ralph import (
    RalphLoopPolicy,
    StageLoopRunner,
    verify_framework_completion,
    verify_slot_material_completion,
)
from app.services.workflow import (
    BidWorkflowOrchestrator,
    WorkflowStage,
    evaluate_framework_stage,
    evaluate_parse_stage,
    evaluate_slot_material_stage,
)


def _build_parse_payload_from_analysis_model(analysis: TenderAnalysis) -> dict:
    content = analysis.tender_chapter_content or {}
    artifact_baseline = content.get("artifact_baseline") or {}
    parse_payload = artifact_baseline.get("parse_stage") or {}
    if parse_payload:
        return dict(parse_payload)

    return {
        "project_name": analysis.project_name,
        "budget": analysis.budget,
        "key_requirements": analysis.key_requirements or [],
        "scoring_criteria": analysis.scoring_criteria or [],
        "bid_directory_framework": analysis.bid_directory_framework or [],
        "format_templates": analysis.format_templates or [],
        "slot_list": analysis.slot_list or [],
        "original_template_fragments": analysis.original_template_fragments or [],
        "scoring_table_detail": analysis.scoring_table_detail or [],
        "parse_profile": content.get("parse_profile") or {},
        "parse_agent_trace": content.get("parse_agent_trace") or {},
        "meta": {"version": "v1", "source": "analysis_snapshot", "fallback_used": False},
    }


def _build_framework_payload_from_analysis_model(analysis: TenderAnalysis, parse_payload: dict) -> dict:
    content = analysis.tender_chapter_content or {}
    artifact_baseline = content.get("artifact_baseline") or {}
    framework_payload = artifact_baseline.get("framework_stage") or content.get("framework_stage") or {}
    if framework_payload:
        return dict(framework_payload)
    return _build_framework_stage_artifact(parse_payload)


async def _run_parse_stage_once(
    *,
    project_id_str: str,
    project_name: str,
    full_text: str,
) -> dict:
    parse_agent_trace: dict = {
        "mode": "single_pass_skill_windowed",
        "steps": ["prepare_inputs", "run_parse_skill", "normalize_and_validate", "persist"],
    }
    parse_meta = {
        "version": "v2",
        "source": "skill_10_analyze",
        "fallback_used": False,
        "fallback_reason": None,
        "pipeline_mode": "simple_4_step_windowed",
    }

    try:
        llm_extracted = await asyncio.wait_for(
            _analyze_with_skill(
                project_id_str,
                full_text,
                project_name,
                extra=build_parse_skill_extra(full_text=full_text),
            ),
            timeout=120,
        )
    except Exception as exc:
        llm_extracted = _fallback_analysis(full_text, project_name)
        parse_meta["source"] = "fallback_analysis"
        parse_meta["fallback_used"] = True
        parse_meta["fallback_reason"] = "skill_10_analyze_timeout_or_error"
        parse_agent_trace["error"] = str(exc)

    extracted_local = _merge_analysis(
        llm_extracted,
        {},
        full_text,
        project_name,
    )
    parse_agent_trace["final_verify"] = _verify_parse_profile(extracted_local.get("parse_profile") or {})
    extracted_local["parse_agent_trace"] = parse_agent_trace
    extracted_local["meta"] = parse_meta
    return extracted_local


async def _sync_material_checklist(
    db: AsyncSession,
    project_id_str: str,
    material_items: list[dict],
) -> None:
    existing_materials_result = await db.execute(
        select(MaterialChecklist).where(MaterialChecklist.project_id == project_id_str)
    )
    for material in existing_materials_result.scalars().all():
        await db.delete(material)
    for material in material_items:
        db.add(
            MaterialChecklist(
                project_id=project_id_str,
                category=material["category"],
                name=material["name"],
                description=material["description"],
                is_required=material["is_required"],
                material_type=material["material_type"],
                status=material["status"],
                sort_order=material["sort_order"],
                extra=material["extra"],
            )
        )


async def analyze_tender_document(
    *,
    project: Project,
    document: Document,
    db: AsyncSession,
) -> dict:
    project_id_str = str(project.id)
    document_id_str = str(document.id)
    start_time = time.time()
    analysis = None

    try:
        project.status = ProjectStatus.ANALYZING
        document.status = "processing"

        analysis_result = await db.execute(
            select(TenderAnalysis).where(TenderAnalysis.project_id == project_id_str)
        )
        analysis = analysis_result.scalar_one_or_none()
        if not analysis:
            analysis = TenderAnalysis(project_id=project_id_str)
            db.add(analysis)

        analysis.status = "processing"
        analysis.error_message = None
        analysis.project_name = project.name
        analysis.tender_chapter_content = {
            "workflow_trace": {
                "status": "running",
                "current_stage": "parse",
                "events": [
                    {
                        "event_type": "analysis_started",
                        "stage": "parse",
                        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    }
                ],
            }
        }
        await db.commit()

        file_path = Path(document.file_path)
        if not file_path.exists():
            raise FileException("文档文件不存在，请重新上传")

        file_ext = file_path.suffix.lower()
        full_text = _extract_text_from_file(file_path, file_ext)
        if not full_text.strip():
            raise FileException("文档解析后内容为空")

        orchestrator = BidWorkflowOrchestrator(project_id_str)
        framework_loop_policy = RalphLoopPolicy(max_iterations=2, max_stage_duration_seconds=180, stop_on_score=0.8)
        slot_material_loop_policy = RalphLoopPolicy(max_iterations=2, max_stage_duration_seconds=240, stop_on_score=0.8)

        async def _parse_stage_handler() -> dict:
            return await _run_parse_stage_once(
                project_id_str=project_id_str,
                project_name=project.name,
                full_text=full_text,
            )

        parse_artifact = await orchestrator.run_parse_stage(_parse_stage_handler)
        extracted = parse_artifact.model_dump()
        parse_agent_trace = extracted.get("parse_agent_trace") or {}

        async def _framework_stage_iteration(feedback: dict | None = None) -> dict:
            if feedback:
                extracted.setdefault("meta", {})
                extracted["meta"]["ralph_feedback"] = feedback
            return await _build_framework_stage_artifact_skill_first(extracted, full_text=full_text)

        async def _framework_stage_handler() -> dict:
            runner = StageLoopRunner("framework", framework_loop_policy)
            return await runner.run(_framework_stage_iteration, verify_framework_completion)

        framework_artifact = await orchestrator.run_framework_stage(_framework_stage_handler)
        framework_payload = framework_artifact.model_dump()
        extracted["bid_directory_framework"] = framework_payload.get("bid_directory_framework") or extracted.get(
            "bid_directory_framework"
        )

        async def _slot_material_stage_iteration(feedback: dict | None = None) -> dict:
            framework_payload.setdefault("meta", {})
            if feedback:
                framework_payload["meta"]["ralph_feedback"] = feedback
            return await _build_slot_material_stage_artifact_skill_first(
                extracted,
                framework_payload,
                full_text=full_text,
                source_file_path=str(file_path),
            )

        async def _slot_material_stage_handler() -> dict:
            runner = StageLoopRunner("slot_material", slot_material_loop_policy)
            return await runner.run(_slot_material_stage_iteration, verify_slot_material_completion)

        slot_material_artifact = await orchestrator.run_slot_material_stage(_slot_material_stage_handler)
        slot_material_payload = slot_material_artifact.model_dump()
        extracted["bid_directory_framework"] = (
            slot_material_payload.get("chapter_nodes") or extracted.get("bid_directory_framework") or []
        )
        extracted["slot_list"] = slot_material_payload.get("slot_list") or extracted.get("slot_list") or []
        extracted["format_templates"] = (
            slot_material_payload.get("template_records") or extracted.get("format_templates") or []
        )
        parse_evaluation = evaluate_parse_stage(extracted.get("parse_profile"), parse_agent_trace)
        framework_evaluation = evaluate_framework_stage(framework_payload)
        slot_material_evaluation = evaluate_slot_material_stage(slot_material_payload)

        analysis.project_name = extracted.get("project_name") or project.name
        analysis.budget = extracted.get("budget")
        analysis.key_requirements = extracted.get("key_requirements") or []
        analysis.scoring_criteria = extracted.get("scoring_criteria") or []
        analysis.bid_directory_framework = extracted.get("bid_directory_framework") or _build_default_directory()
        analysis.format_templates = extracted.get("format_templates") or []
        analysis.slot_list = extracted.get("slot_list") or []
        analysis.original_template_fragments = extracted.get("original_template_fragments") or []
        analysis.scoring_table_detail = extracted.get("scoring_table_detail") or []
        orchestrator.complete()
        workflow_trace = orchestrator.get_trace()

        analysis.tender_chapter_content = {
            "full_text_preview": full_text[:5000],
            "parse_profile": extracted.get("parse_profile") or {},
            "parse_fields_version": "v1",
            "parse_agent_trace": parse_agent_trace,
            "ralph_loop": {
                "parse": ((extracted.get("meta") or {}).get("ralph_loop") or {}),
                "framework": ((framework_payload.get("meta") or {}).get("ralph_loop") or {}),
                "slot_material": ((slot_material_payload.get("meta") or {}).get("ralph_loop") or {}),
            },
            "parse_evaluation": parse_evaluation,
            "framework_stage": framework_payload,
            "framework_evaluation": framework_evaluation,
            "slot_material_stage": {
                "meta": slot_material_payload.get("meta") or {},
                "chapter_nodes": slot_material_payload.get("chapter_nodes") or framework_payload.get("chapter_nodes") or [],
                "template_records": slot_material_payload.get("template_records") or [],
                "slot_list": slot_material_payload.get("slot_list") or [],
                "slot_material_links": slot_material_payload.get("slot_material_links") or [],
                "material_count": len(slot_material_payload.get("material_items") or []),
                "template_source": slot_material_payload.get("template_source"),
                "fragment_count": slot_material_payload.get("fragment_count"),
            },
            "slot_material_evaluation": slot_material_evaluation,
            "artifact_baseline": {
                "parse_stage": extracted,
                "framework_stage": framework_payload,
                "slot_material_stage": slot_material_payload,
            },
            "workflow_trace": workflow_trace,
        }
        analysis.total_sections = len(analysis.bid_directory_framework or [])
        analysis.total_tables = 0
        analysis.analysis_duration = int(time.time() - start_time)
        analysis.status = "completed"
        analysis.error_message = None

        document.parsed_content = {
            "full_text": full_text[:200000],
            "text_length": len(full_text),
        }
        document.status = "completed"
        document.error_message = None

        project.status = ProjectStatus.ANALYZED
        project.tender_name = analysis.project_name
        if extracted.get("budget") is not None:
            project.budget_amount = extracted.get("budget")

        material_items = slot_material_payload.get("material_items") or _build_material_items_from_analysis(extracted)
        await _sync_material_checklist(db, project_id_str, material_items)

        await db.commit()
        await db.refresh(analysis)

        return {
            "project_id": project_id_str,
            "document_id": document_id_str,
            "analysis_id": str(analysis.id),
            "status": "completed",
            "project_status": project.status,
            "workflow_status": workflow_trace.get("status"),
        }
    except Exception as exc:
        await db.rollback()

        analysis_result = await db.execute(
            select(TenderAnalysis).where(TenderAnalysis.project_id == project_id_str)
        )
        analysis = analysis_result.scalar_one_or_none()
        if not analysis:
            analysis = TenderAnalysis(project_id=project_id_str)
            db.add(analysis)

        analysis.status = "failed"
        analysis.error_message = str(exc)
        analysis.project_name = project.name
        project.status = ProjectStatus.DRAFT
        document.status = "failed"
        document.error_message = str(exc)
        await db.commit()
        raise FileException(f"解析失败: {str(exc)}")


async def rerun_analysis_stage(
    *,
    project: Project,
    document: Document,
    analysis: TenderAnalysis,
    db: AsyncSession,
    target_stage: str,
) -> dict:
    project_id_str = str(project.id)
    started_at = time.time()
    file_path = Path(document.file_path)
    logger.info(
        f"[analysis-rerun project={project_id_str}] started: target_stage={target_stage} "
        f"document_id={document.id} file_path={document.file_path}"
    )
    if not file_path.exists():
        raise FileException("文档文件不存在，请重新上传")

    full_text = str((document.parsed_content or {}).get("full_text") or "").strip()
    if not full_text:
        full_text = _extract_text_from_file(file_path, file_path.suffix.lower())
        document.parsed_content = {
            "full_text": full_text[:200000],
            "text_length": len(full_text),
        }

    parse_payload = _build_parse_payload_from_analysis_model(analysis)
    parse_profile = parse_payload.get("parse_profile") or {}
    parse_agent_trace = parse_payload.get("parse_agent_trace") or {}
    framework_payload = _build_framework_payload_from_analysis_model(analysis, parse_payload)
    slot_material_payload = (
        ((analysis.tender_chapter_content or {}).get("artifact_baseline") or {}).get("slot_material_stage") or {}
    )

    framework_loop_policy = RalphLoopPolicy(max_iterations=2, max_stage_duration_seconds=180, stop_on_score=0.8)
    slot_material_loop_policy = RalphLoopPolicy(max_iterations=2, max_stage_duration_seconds=240, stop_on_score=0.8)

    if target_stage == WorkflowStage.BUILD_FRAMEWORK.value:

        async def _framework_stage_iteration(feedback: dict | None = None) -> dict:
            if feedback:
                parse_payload.setdefault("meta", {})
                parse_payload["meta"]["ralph_feedback"] = feedback
            logger.info(
                f"[analysis-rerun project={project_id_str}] framework iteration handler invoked: "
                f"feedback_keys={sorted(list((feedback or {}).keys()))}"
            )
            return await _build_framework_stage_artifact_skill_first(parse_payload, full_text=full_text)

        async def _framework_stage_handler() -> dict:
            runner = StageLoopRunner("framework_rerun", framework_loop_policy)
            return await runner.run(_framework_stage_iteration, verify_framework_completion)

        framework_payload = await _framework_stage_handler()
        logger.info(
            f"[analysis-rerun project={project_id_str}] framework stage completed: "
            f"chapter_nodes={len(framework_payload.get('chapter_nodes') or [])} "
            f"source={(framework_payload.get('meta') or {}).get('source')}"
        )

        async def _slot_material_stage_iteration(feedback: dict | None = None) -> dict:
            framework_payload.setdefault("meta", {})
            if feedback:
                framework_payload["meta"]["ralph_feedback"] = feedback
            logger.info(
                f"[analysis-rerun project={project_id_str}] slot-material iteration handler invoked: "
                f"feedback_keys={sorted(list((feedback or {}).keys()))}"
            )
            return await _build_slot_material_stage_artifact_skill_first(
                parse_payload,
                framework_payload,
                full_text=full_text,
                source_file_path=str(file_path),
            )

        async def _slot_material_stage_handler() -> dict:
            runner = StageLoopRunner("slot_material_rerun", slot_material_loop_policy)
            return await runner.run(_slot_material_stage_iteration, verify_slot_material_completion)

        slot_material_payload = await _slot_material_stage_handler()
        logger.info(
            f"[analysis-rerun project={project_id_str}] slot-material stage completed: "
            f"slot_count={len(slot_material_payload.get('slot_list') or [])} "
            f"template_count={len(slot_material_payload.get('template_records') or [])} "
            f"source={(slot_material_payload.get('meta') or {}).get('source')}"
        )
    elif target_stage == WorkflowStage.BUILD_SLOTS_MATERIALS.value:
        if not framework_payload:
            framework_payload = _build_framework_stage_artifact(parse_payload, full_text=full_text)

        async def _slot_material_stage_iteration(feedback: dict | None = None) -> dict:
            framework_payload.setdefault("meta", {})
            if feedback:
                framework_payload["meta"]["ralph_feedback"] = feedback
            return await _build_slot_material_stage_artifact_skill_first(
                parse_payload,
                framework_payload,
                full_text=full_text,
                source_file_path=str(file_path),
            )

        async def _slot_material_stage_handler() -> dict:
            runner = StageLoopRunner("slot_material_rerun", slot_material_loop_policy)
            return await runner.run(_slot_material_stage_iteration, verify_slot_material_completion)

        slot_material_payload = await _slot_material_stage_handler()
    else:
        raise FileException(f"暂不支持该解析阶段重跑: {target_stage}")

    parse_evaluation = evaluate_parse_stage(parse_profile, parse_agent_trace)
    framework_evaluation = evaluate_framework_stage(framework_payload)
    slot_material_evaluation = evaluate_slot_material_stage(slot_material_payload)

    material_items = slot_material_payload.get("material_items") or _build_material_items_from_analysis(
        {
            "slot_list": slot_material_payload.get("slot_list") or [],
            "bid_directory_framework": (
                slot_material_payload.get("chapter_nodes") or framework_payload.get("chapter_nodes") or []
            ),
        }
    )

    analysis.bid_directory_framework = (
        slot_material_payload.get("chapter_nodes")
        or framework_payload.get("chapter_nodes")
        or framework_payload.get("bid_directory_framework")
        or analysis.bid_directory_framework
        or []
    )
    analysis.format_templates = slot_material_payload.get("template_records") or analysis.format_templates or []
    analysis.slot_list = slot_material_payload.get("slot_list") or analysis.slot_list or []
    analysis.status = "completed"
    analysis.error_message = None
    analysis.analysis_duration = int(time.time() - started_at)
    analysis.total_sections = len(analysis.bid_directory_framework or [])

    prior_content = dict(analysis.tender_chapter_content or {})
    prior_baseline = dict(prior_content.get("artifact_baseline") or {})
    prior_baseline["parse_stage"] = parse_payload
    prior_baseline["framework_stage"] = framework_payload
    prior_baseline["slot_material_stage"] = slot_material_payload
    prior_content["parse_profile"] = parse_profile
    prior_content["parse_agent_trace"] = parse_agent_trace
    prior_content["parse_evaluation"] = parse_evaluation
    prior_content["framework_stage"] = framework_payload
    prior_content["framework_evaluation"] = framework_evaluation
    prior_content["slot_material_stage"] = {
        "meta": slot_material_payload.get("meta") or {},
        "chapter_nodes": slot_material_payload.get("chapter_nodes") or framework_payload.get("chapter_nodes") or [],
        "template_records": slot_material_payload.get("template_records") or [],
        "slot_list": slot_material_payload.get("slot_list") or [],
        "slot_material_links": slot_material_payload.get("slot_material_links") or [],
        "material_count": len(material_items),
        "template_source": slot_material_payload.get("template_source"),
        "fragment_count": slot_material_payload.get("fragment_count"),
    }
    prior_content["slot_material_evaluation"] = slot_material_evaluation
    prior_content["artifact_baseline"] = prior_baseline
    prior_content["workflow_trace"] = {
        "status": "completed",
        "current_stage": target_stage,
        "events": [
            {
                "event_type": "stage_rerun_completed",
                "stage": target_stage,
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "payload": {
                    "mode": "chat_rerun",
                    "duration_seconds": analysis.analysis_duration,
                },
            }
        ],
    }
    analysis.tender_chapter_content = prior_content

    project.status = ProjectStatus.ANALYZED
    document.status = "completed"
    document.error_message = None
    await _sync_material_checklist(db, project_id_str, material_items)
    await db.commit()
    await db.refresh(analysis)
    logger.info(
        f"[analysis-rerun project={project_id_str}] finished: target_stage={target_stage} "
        f"material_count={len(material_items)} elapsed={round(time.time() - started_at, 2)}s"
    )

    return {
        "project_id": project_id_str,
        "document_id": str(document.id),
        "analysis_id": str(analysis.id),
        "status": "completed",
        "project_status": project.status,
        "workflow_status": "completed",
        "target_stage": target_stage,
        "material_count": len(material_items),
        "framework_chapter_count": len(framework_payload.get("chapter_nodes") or []),
        "slot_count": len(slot_material_payload.get("slot_list") or []),
    }
