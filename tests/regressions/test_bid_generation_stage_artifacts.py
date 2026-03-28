from types import SimpleNamespace
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.api.bids import (  # noqa: E402
    _build_fill_stage_artifact,
    _build_format_stage_artifact,
    _build_quality_stage_artifact,
    _resolve_execution_profile,
)


def test_build_fill_stage_artifact_marks_pending_slots():
    analysis = SimpleNamespace(slot_list=[{"slot_id": "slot_1", "chapter_uid": "c1"}])
    chapters = [
        {
            "id": "c1",
            "chapter_uid": "c1",
            "title": "（一）投标函",
            "type": "declaration",
            "content": "投标函\n\n[待补充]",
            "slot_ids": ["slot_1"],
            "generation_status": "fallback",
        }
    ]

    artifact = _build_fill_stage_artifact(chapters, analysis)

    assert artifact["pending_slots"]
    assert artifact["pending_slots"][0]["slot_id"] == "slot_1"
    assert artifact["meta"]["source"] == "bid_generation_fill_stage"


def test_build_format_stage_artifact_detects_table_structure_loss():
    chapters = [
        {
            "id": "c2",
            "chapter_uid": "c2",
            "title": "（二）投标人基本情况表",
            "type": "table",
            "content": "投标人名称\n注册地址\n联系方式",
        }
    ]

    artifact = _build_format_stage_artifact(chapters)

    assert artifact["format_violations"]
    assert artifact["format_violations"][0]["check_id"] == "table_structure_not_preserved"


def test_build_quality_stage_artifact_collects_blocking_issues():
    chapters = [
        {
            "id": "c1",
            "chapter_uid": "c1",
            "title": "（一）投标函",
            "type": "declaration",
            "content": "投标函\n\n[待补充]",
            "generation_status": "fallback",
        }
    ]
    fill_artifact = {
        "pending_slots": [{"slot_id": "slot_1", "chapter_uid": "c1"}],
    }
    format_artifact = {
        "format_violations": [{"chapter_uid": "c1", "check_id": "table_structure_not_preserved"}],
    }

    artifact = _build_quality_stage_artifact(chapters, fill_artifact, format_artifact)

    issue_names = {item["issue"] for item in artifact["blocking_issues"]}
    assert "fallback_chapters" in issue_names
    assert "pending_slots" in issue_names
    assert "format_violations" in issue_names


def test_execution_profile_prefers_structure_first_for_table_assets():
    assets = {
        "genes": [{"asset_id": "GENE_表格结构保真"}],
        "capsules": [{"asset_id": "CAPSULE_表格模板继承"}],
    }
    assert _resolve_execution_profile("table", assets) == "structure_first"
