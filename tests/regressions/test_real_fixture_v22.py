import json
from pathlib import Path


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_real_fixture_v22_files_exist():
    root = Path(__file__).resolve().parents[2]
    sample_dir = root / "tests" / "fixtures" / "sample_road_construction_v22"
    assert sample_dir.exists()
    for name in ["meta.json", "baseline.json", "expected_parse.json", "expected_framework.json", "expected_templates.json", "expected_generation.json"]:
        assert (sample_dir / name).exists(), f"missing {name}"


def test_real_fixture_v22_framework_matches_expected_titles():
    root = Path(__file__).resolve().parents[2]
    sample_dir = root / "tests" / "fixtures" / "sample_road_construction_v22"
    baseline = _load(sample_dir / "baseline.json")
    expected = _load(sample_dir / "expected_framework.json")

    nodes = ((baseline.get("artifacts") or {}).get("framework_stage") or {}).get("chapter_nodes") or []
    titles = [str(node.get("chapter") or node.get("title") or "") for node in nodes]

    for title in expected["top_level_titles"]:
        assert title in titles
    for title in expected["required_leaf_titles"]:
        assert title in titles


def test_real_fixture_v22_parse_has_format_chapter_location():
    root = Path(__file__).resolve().parents[2]
    sample_dir = root / "tests" / "fixtures" / "sample_road_construction_v22"
    baseline = _load(sample_dir / "baseline.json")
    expected = _load(sample_dir / "expected_parse.json")

    parse_profile = ((baseline.get("artifacts") or {}).get("parse_stage") or {}).get("parse_profile") or {}
    composition = parse_profile.get("bid_document_composition") or {}
    location = ((composition.get("format_chapter_location") or {}).get("value") or "")
    assert expected["expected_format_chapter_location_contains"] in location


def test_real_fixture_v22_generation_baseline_exists():
    root = Path(__file__).resolve().parents[2]
    sample_dir = root / "tests" / "fixtures" / "sample_road_construction_v22"
    baseline = _load(sample_dir / "baseline.json")
    expected = _load(sample_dir / "expected_generation.json")

    bid_version = baseline.get("bid_version") or {}
    artifacts = baseline.get("artifacts") or {}
    evaluations = baseline.get("evaluations") or {}

    assert (bid_version.get("chapter_count") or 0) >= expected["min_chapter_count"]
    for artifact_name in expected["required_artifacts"]:
        assert artifact_name in artifacts, f"missing generation artifact: {artifact_name}"
    for evaluation_name in expected["required_evaluations"]:
        assert evaluation_name in evaluations, f"missing generation evaluation: {evaluation_name}"
    assert len(((artifacts.get("format_stage") or {}).get("format_violations") or [])) <= expected["max_format_violations"]
