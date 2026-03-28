#!/usr/bin/env python3
"""
Compare a project's exported artifact baseline against an existing baseline file.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EXPORTER = ROOT / "scripts" / "export-analysis-baseline.py"


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _extract_summary(data: dict) -> dict:
    artifacts = data.get("artifacts") or {}
    framework = artifacts.get("framework_stage") or {}
    slot_material = artifacts.get("slot_material_stage") or {}
    fill = artifacts.get("fill_stage") or {}
    fmt = artifacts.get("format_stage") or {}
    quality = artifacts.get("quality_stage") or {}
    evaluations = data.get("evaluations") or {}
    return {
        "parse_score": ((evaluations.get("parse") or {}).get("summary") or {}).get("score"),
        "framework_score": ((evaluations.get("framework") or {}).get("summary") or {}).get("score"),
        "slot_material_score": ((evaluations.get("slot_material") or {}).get("summary") or {}).get("score"),
        "fill_score": ((evaluations.get("fill") or {}).get("summary") or {}).get("score"),
        "format_score": ((evaluations.get("format") or {}).get("summary") or {}).get("score"),
        "quality_score": ((evaluations.get("quality") or {}).get("summary") or {}).get("score"),
        "framework_node_count": len(framework.get("chapter_nodes") or []),
        "slot_template_count": len(slot_material.get("template_records") or []),
        "slot_count": len(slot_material.get("slot_list") or []),
        "fill_pending_slot_count": len(fill.get("pending_slots") or []),
        "format_violation_count": len(fmt.get("format_violations") or []),
        "quality_blocking_issue_count": len(quality.get("blocking_issues") or []),
        "framework_fallback_used": ((framework.get("meta") or {}).get("fallback_used")),
        "slot_material_fallback_used": ((slot_material.get("meta") or {}).get("fallback_used")),
        "fill_fallback_used": ((fill.get("meta") or {}).get("fallback_used")),
        "format_fallback_used": ((fmt.get("meta") or {}).get("fallback_used")),
        "quality_fallback_used": ((quality.get("meta") or {}).get("fallback_used")),
    }


def main(project_key: str, baseline_path: str) -> int:
    baseline_file = Path(baseline_path)
    if not baseline_file.exists():
        print(f"[compare] baseline not found: {baseline_file}")
        return 1

    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tmp:
        tmp_path = Path(tmp.name)

    subprocess.run(
        [sys.executable, str(EXPORTER), project_key, str(tmp_path)],
        check=True,
    )

    current = _load_json(tmp_path)
    baseline = _load_json(baseline_file)
    current_summary = _extract_summary(current)
    baseline_summary = _extract_summary(baseline)

    print("[compare] baseline summary:")
    print(json.dumps(baseline_summary, ensure_ascii=False, indent=2))
    print("[compare] current summary:")
    print(json.dumps(current_summary, ensure_ascii=False, indent=2))

    diff = {}
    for key in sorted(set(baseline_summary) | set(current_summary)):
        if baseline_summary.get(key) != current_summary.get(key):
            diff[key] = {"baseline": baseline_summary.get(key), "current": current_summary.get(key)}

    print("[compare] diff:")
    print(json.dumps(diff, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("usage: scripts/compare-analysis-baseline.py <project_name_or_id> <baseline_json>")
        raise SystemExit(1)
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
