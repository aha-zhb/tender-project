import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.ralph import (
    RalphLoopPolicy,
    StageLoopRunner,
    verify_fill_completion,
    verify_format_completion,
    verify_framework_completion,
    verify_parse_completion,
    verify_quality_completion,
    verify_slot_material_completion,
)


def test_verify_parse_completion_returns_actions_on_missing_fields():
    decision = verify_parse_completion({"parse_profile": {}, "parse_agent_trace": {}})
    assert decision.complete is False
    assert decision.blocking_items
    assert decision.next_actions


def test_verify_framework_completion_passes_multilevel_tree():
    artifact = {
        "meta": {"fallback_used": False, "source": "skill_01_directory"},
        "chapter_nodes": [
            {"chapter_uid": "n1", "level": 1, "title": "一、商务文件"},
            {"chapter_uid": "n1_1", "level": 2, "title": "（一）投标函"},
        ],
        "framework_source": {"framework_strategy": "skill_01_directory"},
    }
    decision = verify_framework_completion(artifact)
    assert decision.complete is True


def test_stage_loop_runner_stops_after_completion():
    runner = StageLoopRunner("parse", RalphLoopPolicy(max_iterations=3))
    attempts = {"count": 0}

    async def handler(feedback):
        attempts["count"] += 1
        return {
            "parse_profile": {
                "basic_project_info": {
                    "project_name": {"value": "测试项目"},
                    "bid_deadline": {"value": "2026-03-20"},
                },
                "bid_document_composition": {
                    "format_chapter_location": {"value": "第八章 投标文件格式"},
                    "has_bid_directory_or_chapter_template": {"value": True},
                },
            },
            "parse_agent_trace": {"final_verify": {"coverage": 0.8}},
        }

    result = asyncio.run(runner.run(handler, verify_parse_completion))
    assert attempts["count"] == 1
    assert result["meta"]["ralph_loop"]["completed"] is True


def test_verify_slot_material_completion_recommends_table_assets():
    artifact = {
        "chapter_nodes": [{"chapter_uid": "n1", "type": "table"}],
        "template_records": [],
        "slot_list": [{"slot_id": "s1"}],
    }
    decision = verify_slot_material_completion(artifact)
    assert decision.complete is False
    assert any(action.payload.get("recommended_assets") for action in decision.next_actions)


def test_fill_format_quality_hooks_exist_and_return_decisions():
    fill = verify_fill_completion({"filled_slots": [{"id": 1}], "pending_slots": [], "chapter_outputs": [{"id": 1}]})
    fmt = verify_format_completion({"rendered_chapters": [{"id": 1}], "format_violations": []})
    quality = verify_quality_completion({"checks": [{"id": 1}], "blocking_issues": [], "score_summary": {"score": 0.9}})
    assert fill.complete is True
    assert fmt.complete is True
    assert quality.complete is True
