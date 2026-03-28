"""
Stage evaluators for regression-oriented artifact validation.
"""

from __future__ import annotations

from typing import Any, Dict, List


def _summary(score: int, total: int) -> dict:
    ratio = round((score / total), 4) if total else 0.0
    return {
        "passed_checks": score,
        "total_checks": total,
        "score": ratio,
        "status": "passed" if ratio >= 0.8 else "warning" if ratio >= 0.5 else "failed",
    }


def evaluate_parse_stage(parse_profile: dict | None, parse_agent_trace: dict | None = None) -> dict:
    profile = parse_profile or {}
    trace = parse_agent_trace or {}
    checks: List[dict[str, Any]] = []

    basic = profile.get("project_basic_info") or profile.get("basic_project_info") or {}
    composition = profile.get("bid_document_composition") or {}

    checks.append(
        {
            "check_id": "parse_has_project_name",
            "passed": bool(basic.get("project_name", {}).get("value")),
            "detail": "项目名称应被识别",
        }
    )
    checks.append(
        {
            "check_id": "parse_has_deadline",
            "passed": bool(
                basic.get("bid_deadline", {}).get("value")
                or basic.get("tender_deadline", {}).get("value")
            ),
            "detail": "截止时间类字段应至少识别一个",
        }
    )
    checks.append(
        {
            "check_id": "parse_has_format_location",
            "passed": bool(composition.get("format_chapter_location", {}).get("value")),
            "detail": "应识别投标文件格式所在章节",
        }
    )
    checks.append(
        {
            "check_id": "parse_has_composition_flag",
            "passed": composition.get("has_bid_directory_or_chapter_template", {}).get("value") is not None,
            "detail": "应明确是否存在投标文件目录/模板章节",
        }
    )
    checks.append(
        {
            "check_id": "parse_has_verify_trace",
            "passed": bool(trace.get("final_verify")),
            "detail": "解析阶段应记录 verify 结果",
        }
    )

    passed = sum(1 for item in checks if item["passed"])
    return {"checks": checks, "summary": _summary(passed, len(checks))}


def evaluate_framework_stage(framework_payload: dict | None) -> dict:
    payload = framework_payload or {}
    nodes = payload.get("chapter_nodes") or []
    levels = sorted({int(node.get("level") or 1) for node in nodes}) if nodes else []
    meta = payload.get("meta") or {}
    framework_source = payload.get("framework_source") or {}

    checks = [
        {
            "check_id": "framework_has_nodes",
            "passed": len(nodes) > 0,
            "detail": "目录阶段应输出章节节点",
        },
        {
            "check_id": "framework_is_multilevel",
            "passed": any(level >= 2 for level in levels),
            "detail": "目录阶段应支持多层目录",
        },
        {
            "check_id": "framework_source_marked",
            "passed": bool(framework_source.get("framework_strategy") or meta.get("source")),
            "detail": "目录阶段应标记来源策略",
        },
        {
            "check_id": "framework_no_silent_fallback",
            "passed": meta.get("fallback_used") in {True, False},
            "detail": "目录阶段应显式标记是否 fallback",
        },
    ]
    passed = sum(1 for item in checks if item["passed"])
    return {
        "checks": checks,
        "summary": _summary(passed, len(checks)),
        "observations": {
            "node_count": len(nodes),
            "levels": levels,
            "framework_strategy": framework_source.get("framework_strategy"),
        },
    }


def evaluate_slot_material_stage(slot_material_payload: dict | None) -> dict:
    payload = slot_material_payload or {}
    nodes = payload.get("chapter_nodes") or []
    templates = payload.get("template_records") or []
    slots = payload.get("slot_list") or []
    table_nodes = [node for node in nodes if str(node.get("type") or "") == "table"]
    nodes_with_template = [node for node in nodes if node.get("template_content") or node.get("template_html") or node.get("template_image_uri")]
    checks = [
        {
            "check_id": "slot_stage_has_nodes",
            "passed": len(nodes) > 0,
            "detail": "模板阶段应接收章节节点",
        },
        {
            "check_id": "slot_stage_has_templates",
            "passed": len(templates) > 0 or len(nodes_with_template) > 0,
            "detail": "模板阶段应输出模板记录或节点模板内容",
        },
        {
            "check_id": "slot_stage_has_slots",
            "passed": len(slots) > 0,
            "detail": "模板阶段应识别待填空位",
        },
        {
            "check_id": "slot_stage_table_preserved",
            "passed": not table_nodes or any(node.get("template_html") or node.get("template_image_uri") for node in table_nodes),
            "detail": "表格类节点应尽量保留结构化格式",
        },
    ]
    passed = sum(1 for item in checks if item["passed"])
    return {
        "checks": checks,
        "summary": _summary(passed, len(checks)),
        "observations": {
            "node_count": len(nodes),
            "template_count": len(templates),
            "slot_count": len(slots),
            "table_node_count": len(table_nodes),
        },
    }


def evaluate_fill_stage(fill_payload: dict | None) -> dict:
    payload = fill_payload or {}
    filled_slots = payload.get("filled_slots") or []
    pending_slots = payload.get("pending_slots") or []
    chapter_outputs = payload.get("chapter_outputs") or []
    checks = [
        {
            "check_id": "fill_has_outputs",
            "passed": len(chapter_outputs) > 0,
            "detail": "填充阶段应产出章节输出",
        },
        {
            "check_id": "fill_pending_slots_controlled",
            "passed": len(pending_slots) <= len(filled_slots) or len(filled_slots) > 0,
            "detail": "待填空位数量应被有效收敛",
        },
    ]
    passed = sum(1 for item in checks if item["passed"])
    return {
        "checks": checks,
        "summary": _summary(passed, len(checks)),
        "observations": {
            "filled_slot_count": len(filled_slots),
            "pending_slot_count": len(pending_slots),
            "chapter_output_count": len(chapter_outputs),
        },
    }


def evaluate_format_stage(format_payload: dict | None) -> dict:
    payload = format_payload or {}
    rendered_chapters = payload.get("rendered_chapters") or []
    format_violations = payload.get("format_violations") or []
    checks = [
        {
            "check_id": "format_has_rendered_output",
            "passed": len(rendered_chapters) > 0,
            "detail": "格式阶段应产出格式化章节",
        },
        {
            "check_id": "format_violations_controlled",
            "passed": len(format_violations) == 0,
            "detail": "格式违规项应被消除或显著减少",
        },
    ]
    passed = sum(1 for item in checks if item["passed"])
    return {
        "checks": checks,
        "summary": _summary(passed, len(checks)),
        "observations": {
            "rendered_chapter_count": len(rendered_chapters),
            "format_violation_count": len(format_violations),
        },
    }


def evaluate_quality_stage(quality_payload: dict | None) -> dict:
    payload = quality_payload or {}
    checks = payload.get("checks") or []
    blocking_issues = payload.get("blocking_issues") or []
    score_summary = payload.get("score_summary") or {}
    quality_score = float(score_summary.get("score") or 0)
    eval_checks = [
        {
            "check_id": "quality_has_checks",
            "passed": len(checks) > 0,
            "detail": "质检阶段应执行检查项",
        },
        {
            "check_id": "quality_no_blocking_issues",
            "passed": len(blocking_issues) == 0,
            "detail": "质检不应残留阻塞问题",
        },
        {
            "check_id": "quality_score_threshold",
            "passed": quality_score >= 0.8,
            "detail": "综合质检得分应达到阈值",
        },
    ]
    passed = sum(1 for item in eval_checks if item["passed"])
    return {
        "checks": eval_checks,
        "summary": _summary(passed, len(eval_checks)),
        "observations": {
            "raw_check_count": len(checks),
            "blocking_issue_count": len(blocking_issues),
            "quality_score": quality_score,
        },
    }
