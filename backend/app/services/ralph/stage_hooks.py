"""
Stage-level verifyCompletion hooks for Ralph loop.
"""

from __future__ import annotations

from typing import Any

from app.services.skill.assets import get_issue_policy, recommend_assets_for_issue
from app.services.workflow import (
    evaluate_fill_stage,
    evaluate_format_stage,
    evaluate_framework_stage,
    evaluate_parse_stage,
    evaluate_quality_stage,
    evaluate_slot_material_stage,
)

from .contracts import RalphCompletionDecision, RalphNextAction


def _build_issue_action(issue_key: str, default_action_type: str, default_description_prefix: str) -> RalphNextAction:
    policy = get_issue_policy(issue_key)
    return RalphNextAction(
        action_type=str(policy.get("next_action") or default_action_type),
        description=str(policy.get("description") or f"{default_description_prefix}：{issue_key}"),
        payload={
            "check_id": issue_key,
            "issue_policy": policy,
            "recommended_assets": recommend_assets_for_issue(issue_key),
        },
    )


def verify_parse_completion(artifact: dict[str, Any]) -> RalphCompletionDecision:
    evaluation = evaluate_parse_stage(
        artifact.get("parse_profile") or {},
        artifact.get("parse_agent_trace") or {},
    )
    failed = [item for item in evaluation["checks"] if not item["passed"]]
    recommendations = {item["check_id"]: recommend_assets_for_issue(item["check_id"]) for item in failed}
    return RalphCompletionDecision(
        complete=not failed and evaluation["summary"]["score"] >= 0.8,
        reason="解析阶段存在未满足的关键字段或验证项" if failed else "解析阶段完成",
        score=evaluation["summary"]["score"],
        blocking_items=[item["check_id"] for item in failed],
        next_actions=[_build_issue_action(item["check_id"], "repair_parse_fields", "修复解析缺失项") for item in failed],
        metadata={"evaluation": evaluation, "asset_recommendations": recommendations},
    )


def verify_framework_completion(artifact: dict[str, Any]) -> RalphCompletionDecision:
    evaluation = evaluate_framework_stage(artifact)
    failed = [item for item in evaluation["checks"] if not item["passed"]]
    recommendations = {item["check_id"]: recommend_assets_for_issue(item["check_id"]) for item in failed}
    return RalphCompletionDecision(
        complete=not failed and evaluation["summary"]["score"] >= 0.8,
        reason="目录阶段存在层级/来源/节点完整性问题" if failed else "目录阶段完成",
        score=evaluation["summary"]["score"],
        blocking_items=[item["check_id"] for item in failed],
        next_actions=[_build_issue_action(item["check_id"], "repair_directory_tree", "修复目录问题") for item in failed],
        metadata={"evaluation": evaluation, "asset_recommendations": recommendations},
    )


def verify_slot_material_completion(artifact: dict[str, Any]) -> RalphCompletionDecision:
    evaluation = evaluate_slot_material_stage(artifact)
    failed = [item for item in evaluation["checks"] if not item["passed"]]
    recommendations = {item["check_id"]: recommend_assets_for_issue(item["check_id"]) for item in failed}
    return RalphCompletionDecision(
        complete=not failed and evaluation["summary"]["score"] >= 0.8,
        reason="模板/空位阶段存在模板继承或格式保真问题" if failed else "模板/空位阶段完成",
        score=evaluation["summary"]["score"],
        blocking_items=[item["check_id"] for item in failed],
        next_actions=[_build_issue_action(item["check_id"], "repair_slot_material_stage", "修复模板/空位问题") for item in failed],
        metadata={"evaluation": evaluation, "asset_recommendations": recommendations},
    )


def verify_fill_completion(artifact: dict[str, Any]) -> RalphCompletionDecision:
    evaluation = evaluate_fill_stage(artifact)
    failed = [item for item in evaluation["checks"] if not item["passed"]]
    recommendations = {item["check_id"]: recommend_assets_for_issue(item["check_id"]) for item in failed}
    return RalphCompletionDecision(
        complete=not failed and evaluation["summary"]["score"] >= 0.8,
        reason="填充阶段仍存在输出不足或待填空位未收敛问题" if failed else "填充阶段完成",
        score=evaluation["summary"]["score"],
        blocking_items=[item["check_id"] for item in failed],
        next_actions=[_build_issue_action(item["check_id"], "repair_fill_stage", "修复填充问题") for item in failed],
        metadata={"evaluation": evaluation, "asset_recommendations": recommendations},
    )


def verify_format_completion(artifact: dict[str, Any]) -> RalphCompletionDecision:
    evaluation = evaluate_format_stage(artifact)
    failed = [item for item in evaluation["checks"] if not item["passed"]]
    recommendations = {item["check_id"]: recommend_assets_for_issue(item["check_id"]) for item in failed}
    return RalphCompletionDecision(
        complete=not failed and evaluation["summary"]["score"] >= 0.8,
        reason="格式阶段仍存在渲染缺失或格式违规" if failed else "格式阶段完成",
        score=evaluation["summary"]["score"],
        blocking_items=[item["check_id"] for item in failed],
        next_actions=[_build_issue_action(item["check_id"], "repair_format_stage", "修复格式问题") for item in failed],
        metadata={"evaluation": evaluation, "asset_recommendations": recommendations},
    )


def verify_quality_completion(artifact: dict[str, Any]) -> RalphCompletionDecision:
    evaluation = evaluate_quality_stage(artifact)
    failed = [item for item in evaluation["checks"] if not item["passed"]]
    recommendations = {item["check_id"]: recommend_assets_for_issue(item["check_id"]) for item in failed}
    return RalphCompletionDecision(
        complete=not failed and evaluation["summary"]["score"] >= 0.8,
        reason="质检阶段仍存在阻塞问题或得分未达标" if failed else "质检阶段完成",
        score=evaluation["summary"]["score"],
        blocking_items=[item["check_id"] for item in failed],
        next_actions=[_build_issue_action(item["check_id"], "repair_quality_stage", "修复质检问题") for item in failed],
        metadata={"evaluation": evaluation, "asset_recommendations": recommendations},
    )
