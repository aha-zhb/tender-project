from backend.app.services.workflow import (
    evaluate_framework_stage,
    evaluate_parse_stage,
    evaluate_slot_material_stage,
)


def test_parse_evaluator_reports_required_checks():
    result = evaluate_parse_stage(
        {
            "basic_project_info": {
                "project_name": {"value": "测试项目"},
                "bid_deadline": {"value": "2026-03-19 09:00:00"},
            },
            "bid_document_composition": {
                "format_chapter_location": {"value": "第八章 投标文件格式"},
                "has_bid_directory_or_chapter_template": {"value": True},
            },
        },
        {"final_verify": {"coverage": 0.8}},
    )
    assert result["summary"]["status"] in {"passed", "warning"}
    assert any(item["check_id"] == "parse_has_format_location" for item in result["checks"])


def test_framework_evaluator_detects_multilevel_structure():
    result = evaluate_framework_stage(
        {
            "meta": {"fallback_used": False, "source": "skill_01_directory"},
            "chapter_nodes": [
                {"chapter_uid": "n1", "level": 1, "title": "一、商务文件"},
                {"chapter_uid": "n1_1", "level": 2, "title": "（一）投标函"},
            ],
            "framework_source": {"framework_strategy": "skill_01_directory"},
        }
    )
    assert result["summary"]["status"] in {"passed", "warning"}
    assert result["observations"]["node_count"] == 2


def test_slot_material_evaluator_requires_table_preservation():
    result = evaluate_slot_material_stage(
        {
            "chapter_nodes": [
                {"chapter_uid": "t1", "type": "table", "template_html": "<table></table>"},
                {"chapter_uid": "d1", "type": "declaration", "template_content": "模板正文"},
            ],
            "template_records": [{"template_id": "tpl_1"}],
            "slot_list": [{"slot_id": "slot_1"}],
        }
    )
    assert result["summary"]["status"] in {"passed", "warning"}
    assert any(item["check_id"] == "slot_stage_table_preserved" and item["passed"] for item in result["checks"])
