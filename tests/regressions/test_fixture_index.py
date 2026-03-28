import json
from pathlib import Path


def test_fixture_index_exists_and_has_minimum_samples():
    root = Path(__file__).resolve().parents[2]
    index_path = root / "tests" / "fixtures" / "index.json"
    assert index_path.exists(), "fixtures 索引缺失"

    data = json.loads(index_path.read_text(encoding="utf-8"))
    assert data["version"] == "v1"
    assert isinstance(data["samples"], list)
    assert len(data["samples"]) >= 3


def test_fixture_index_samples_have_required_fields():
    root = Path(__file__).resolve().parents[2]
    index_path = root / "tests" / "fixtures" / "index.json"
    data = json.loads(index_path.read_text(encoding="utf-8"))

    required = {"sample_id", "enabled", "industry", "document_type", "source_status", "expected_assertions"}
    for sample in data["samples"]:
        missing = required - sample.keys()
        assert not missing, f"样本缺字段: {sample.get('sample_id')} missing={missing}"
        assert isinstance(sample["expected_assertions"], dict)
