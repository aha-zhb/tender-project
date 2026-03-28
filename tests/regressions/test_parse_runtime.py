import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.parse_runtime import (
    build_document_windows,
    build_parse_skill_extra,
    load_parse_skill_assets,
)
from app.services.parse_tools import _merge_analysis, _normalize_skill_analysis
from app.services.workflow.evaluators import evaluate_parse_stage


def test_parse_skill_assets_are_loadable():
    assets = load_parse_skill_assets()
    assert isinstance(assets.output_schema, dict)
    assert "parse_profile" in assets.output_schema
    assert isinstance(assets.output_examples, dict)
    assert "full_scan_example" in assets.output_examples


def test_build_document_windows_expose_head_middle_tail():
    text = "A" * 12000 + "B" * 12000 + "C" * 12000
    windows = build_document_windows(text)
    assert windows["text_length"] == len(text)
    assert windows["head"].startswith("A")
    assert "B" in windows["middle"]
    assert windows["tail"].endswith("C" * 8000)


def test_parse_skill_extra_embeds_windows_schema_and_examples():
    extra = build_parse_skill_extra(full_text="项目名称：测试项目\n投标截止时间：2026-03-30")
    assert "document_windows" in extra
    assert "parse_output_schema" in extra
    assert "parse_output_examples" in extra


def test_merge_analysis_keeps_llm_as_final_source():
    merged = _merge_analysis(
        skill_result={
            "project_name": "LLM项目名",
            "key_requirements": [],
            "scoring_criteria": [],
            "bid_directory_framework": [],
            "format_templates": [],
            "slot_list": [],
            "original_template_fragments": [],
            "scoring_table_detail": [],
            "parse_profile": {
                "qualification_and_rejection": {
                    "rejection_conditions": ["仅保留真正的废标条件"]
                }
            },
        },
        structured_result={
            "bid_directory_framework": [{"chapter": "工程目录候选"}],
            "slot_list": [{"slot_id": "rule_slot"}],
            "original_template_fragments": ["工程候选模板"],
        },
        full_text="项目名称：工程规则项目",
        project_name="工程规则项目",
    )
    assert merged["project_name"] == "LLM项目名"
    assert merged["bid_directory_framework"] == []
    assert merged["slot_list"] == []
    assert (
        ((merged.get("parse_profile") or {}).get("qualification_and_rejection") or {}).get("rejection_conditions")
        == ["仅保留真正的废标条件"]
    )


def test_normalize_skill_analysis_backfills_nested_schema():
    normalized = _normalize_skill_analysis(
        {
            "project_name": "测试项目",
            "parse_profile": {
                "project_basic_info": {
                    "project_name": "测试项目",
                },
                "qualification_and_rejection": {
                    "rejection_conditions": None,
                },
            },
        },
        "测试项目",
    )
    profile = normalized["parse_profile"]
    assert profile["project_basic_info"]["project_name"]["value"] == "测试项目"
    assert profile["project_basic_info"]["project_name"]["evidence"] is None
    assert profile["qualification_and_rejection"]["rejection_conditions"] == []
    assert (
        profile["bid_document_composition"]["has_bid_directory_or_chapter_template"]["value"] is False
    )


def test_parse_evaluator_reads_project_basic_info():
    evaluation = evaluate_parse_stage(
        {
            "project_basic_info": {
                "project_name": {"value": "测试项目", "evidence": "项目名称：测试项目"},
                "bid_deadline": {"value": "2026-03-30 09:30", "evidence": "投标截止时间"},
            },
            "bid_document_composition": {
                "format_chapter_location": {"value": "第八章 投标文件格式", "evidence": "第八章 投标文件格式"},
                "has_bid_directory_or_chapter_template": {"value": True, "evidence": "第八章 投标文件格式"},
            },
        },
        {"final_verify": {"coverage": 0.9}},
    )
    checks = {item["check_id"]: item["passed"] for item in evaluation["checks"]}
    assert checks["parse_has_project_name"] is True
    assert checks["parse_has_deadline"] is True
