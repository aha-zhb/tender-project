import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def test_failure_fixture_v18_keeps_known_regression_signature():
    baseline = _load("tests/fixtures/sample_road_construction_v18_failure/baseline.json")
    framework = (baseline.get("artifacts") or {}).get("framework_stage") or {}
    slot_material = (baseline.get("artifacts") or {}).get("slot_material_stage") or {}

    assert len(framework.get("chapter_nodes") or []) == 5
    assert len(slot_material.get("template_records") or []) == 1
    assert len(slot_material.get("slot_list") or []) == 2


def test_success_fixture_outperforms_failure_fixture():
    success = _load("tests/fixtures/sample_road_construction_v22/baseline.json")
    failure = _load("tests/fixtures/sample_road_construction_v18_failure/baseline.json")

    success_fw = len((((success.get("artifacts") or {}).get("framework_stage") or {}).get("chapter_nodes") or []))
    failure_fw = len((((failure.get("artifacts") or {}).get("framework_stage") or {}).get("chapter_nodes") or []))
    success_tpl = len((((success.get("artifacts") or {}).get("slot_material_stage") or {}).get("template_records") or []))
    failure_tpl = len((((failure.get("artifacts") or {}).get("slot_material_stage") or {}).get("template_records") or []))

    assert success_fw > failure_fw
    assert success_tpl > failure_tpl
