import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
FIXTURES_DIR = ROOT / "tests" / "fixtures"


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _get_by_path(data: dict, dotted_path: str):
    current = data
    for part in dotted_path.split("."):
        if not isinstance(current, dict):
            return None
        current = current.get(part)
    return current


def test_imported_samples_satisfy_declared_expectations():
    index = _load(FIXTURES_DIR / "index.json")
    imported_samples = [
        sample
        for sample in index["samples"]
        if sample.get("source_status") == "imported_from_project"
        and {"expected_parse", "expected_framework", "expected_templates"} <= set((sample.get("paths") or {}).keys())
    ]
    assert imported_samples, "至少应存在一个已导入的真实样本"

    for sample in imported_samples:
        paths = sample.get("paths") or {}
        baseline = _load(ROOT / paths["baseline"])
        artifacts = baseline.get("artifacts") or {}

        expected_parse = _load(ROOT / paths["expected_parse"])
        parse_profile = ((artifacts.get("parse_stage") or {}).get("parse_profile") or {})
        for field_path in expected_parse.get("required_fields", []):
            value = _get_by_path(parse_profile, field_path)
            assert value is not None, f"{sample['sample_id']} 缺少解析字段: {field_path}"
        format_location = _get_by_path(parse_profile, "bid_document_composition.format_chapter_location.value") or ""
        assert expected_parse.get("expected_format_chapter_location_contains", "") in format_location

        expected_framework = _load(ROOT / paths["expected_framework"])
        nodes = ((artifacts.get("framework_stage") or {}).get("chapter_nodes") or [])
        titles = [str(node.get("chapter") or node.get("title") or "") for node in nodes]
        levels = {int(node.get("level") or 1) for node in nodes}
        if expected_framework.get("must_be_multilevel"):
            assert any(level >= 2 for level in levels), f"{sample['sample_id']} 未形成多层目录"
        for title in expected_framework.get("top_level_titles", []):
            assert title in titles, f"{sample['sample_id']} 缺少一级目录: {title}"
        for title in expected_framework.get("required_leaf_titles", []):
            assert title in titles, f"{sample['sample_id']} 缺少叶子目录: {title}"

        expected_templates = _load(ROOT / paths["expected_templates"])
        slot_material = artifacts.get("slot_material_stage") or {}
        template_records = slot_material.get("template_records") or []
        template_titles = [str(item.get("title") or item.get("chapter") or "") for item in template_records]
        for title in expected_templates.get("required_template_titles", []):
            assert title in template_titles, f"{sample['sample_id']} 缺少模板记录: {title}"

        if "expected_generation" in paths:
            expected_generation = _load(ROOT / paths["expected_generation"])
            bid_version = baseline.get("bid_version") or {}
            assert (bid_version.get("chapter_count") or 0) >= expected_generation.get("min_chapter_count", 1)
            for artifact_name in expected_generation.get("required_artifacts", []):
                assert artifact_name in artifacts, f"{sample['sample_id']} 缺少生成阶段产物: {artifact_name}"
            for evaluation_name in expected_generation.get("required_evaluations", []):
                assert evaluation_name in (baseline.get("evaluations") or {}), f"{sample['sample_id']} 缺少生成阶段评估: {evaluation_name}"
