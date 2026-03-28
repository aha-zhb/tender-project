from pathlib import Path


def test_baseline_tools_exist():
    root = Path(__file__).resolve().parents[2]
    assert (root / "scripts" / "export-analysis-baseline.py").exists()
    assert (root / "scripts" / "compare-analysis-baseline.py").exists()
