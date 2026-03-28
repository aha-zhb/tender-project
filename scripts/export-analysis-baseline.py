#!/usr/bin/env python3
"""
Export a project's stage artifacts as baseline JSON for regression curation.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

from app.database import get_session_factory  # noqa: E402
from app.models.bid_version import BidVersion  # noqa: E402
from app.models.project import Project  # noqa: E402
from app.models.tender_analysis import TenderAnalysis  # noqa: E402
from app.services.workflow import evaluate_fill_stage  # noqa: E402
from app.services.workflow import evaluate_format_stage  # noqa: E402
from app.services.workflow import evaluate_quality_stage  # noqa: E402
from app.services.workflow import (  # noqa: E402
    evaluate_framework_stage,
    evaluate_parse_stage,
    evaluate_slot_material_stage,
)
from app.api.bids import (  # noqa: E402
    _build_fill_stage_artifact,
    _build_format_stage_artifact,
    _build_quality_stage_artifact,
)


PARSE_PROFILE_ALIASES = {
    "project_basic_info": "basic_project_info",
    "tender_org_info": "tenderer_and_agency_info",
    "registration_info": "registration_info",
    "qualification_and_rejection": "qualification_and_rejection",
    "pricing_and_business_terms": "pricing_and_business_terms",
    "bid_document_composition": "bid_document_composition",
    "evaluation_requirements": "evaluation_requirements",
    "signature_seal_and_packaging": "signature_seal_and_packaging",
}


def _normalize_parse_profile(profile: dict | None) -> dict:
    raw = dict(profile or {})
    normalized = dict(raw)
    for old_key, new_key in PARSE_PROFILE_ALIASES.items():
        if old_key in raw and new_key not in normalized:
            normalized[new_key] = raw[old_key]
    return normalized


async def main(project_key: str, output_path: str | None = None) -> int:
    session_factory = get_session_factory()
    async with session_factory() as session:
        project_stmt = select(Project).where((Project.id == project_key) | (Project.name == project_key))
        project = (await session.execute(project_stmt)).scalar_one_or_none()
        if not project:
            print(f"[baseline] project not found: {project_key}")
            return 1

        analysis = (
            await session.execute(select(TenderAnalysis).where(TenderAnalysis.project_id == project.id))
        ).scalar_one_or_none()
        if not analysis:
            print(f"[baseline] analysis not found for project: {project.name}")
            return 1
        bid_version = (
            await session.execute(
                select(BidVersion)
                .where(BidVersion.project_id == project.id)
                .order_by(BidVersion.version_number.desc())
            )
        ).scalars().first()

        tender_content = analysis.tender_chapter_content or {}
        normalized_parse_profile = _normalize_parse_profile(tender_content.get("parse_profile") or {})
        artifact_baseline = tender_content.get("artifact_baseline") or {
            "parse_stage": {
                "meta": {"version": "legacy", "source": "tender_chapter_content"},
                "parse_profile": normalized_parse_profile,
                "parse_agent_trace": tender_content.get("parse_agent_trace") or {},
            },
            "framework_stage": tender_content.get("framework_stage") or {},
            "slot_material_stage": tender_content.get("slot_material_stage") or {},
        }
        evaluations = {
            "parse": tender_content.get("parse_evaluation")
            or evaluate_parse_stage(
                (artifact_baseline.get("parse_stage") or {}).get("parse_profile"),
                (artifact_baseline.get("parse_stage") or {}).get("parse_agent_trace"),
            ),
            "framework": tender_content.get("framework_evaluation")
            or evaluate_framework_stage(artifact_baseline.get("framework_stage")),
            "slot_material": tender_content.get("slot_material_evaluation")
            or evaluate_slot_material_stage(artifact_baseline.get("slot_material_stage")),
        }

        bid_payload: dict = {}
        if bid_version:
            bid_content = bid_version.content or {}
            chapters = bid_content.get("chapters") or []
            fill_stage = (bid_content.get("artifacts") or {}).get("fill_stage") or _build_fill_stage_artifact(chapters, analysis)
            format_stage = (bid_content.get("artifacts") or {}).get("format_stage") or _build_format_stage_artifact(chapters, fill_stage)
            quality_stage = (bid_content.get("artifacts") or {}).get("quality_stage") or _build_quality_stage_artifact(
                chapters,
                fill_stage,
                format_stage,
            )
            artifact_baseline["fill_stage"] = fill_stage
            artifact_baseline["format_stage"] = format_stage
            artifact_baseline["quality_stage"] = quality_stage
            evaluations["fill"] = ((bid_content.get("evaluations") or {}).get("fill_stage")) or evaluate_fill_stage(fill_stage)
            evaluations["format"] = ((bid_content.get("evaluations") or {}).get("format_stage")) or evaluate_format_stage(format_stage)
            evaluations["quality"] = ((bid_content.get("evaluations") or {}).get("quality_stage")) or evaluate_quality_stage(quality_stage)
            bid_payload = {
                "id": bid_version.id,
                "version_number": bid_version.version_number,
                "status": bid_version.status,
                "progress": bid_version.progress,
                "word_count": bid_version.word_count,
                "chapter_count": len(chapters),
                "ralph_loop": bid_content.get("ralph_loop") or {},
            }

        payload = {
            "project": {
                "id": project.id,
                "name": project.name,
                "status": project.status,
            },
            "analysis": {
                "id": analysis.id,
                "status": analysis.status,
                "analysis_duration": analysis.analysis_duration,
            },
            "bid_version": bid_payload,
            "artifacts": artifact_baseline,
            "evaluations": evaluations,
        }

    if output_path:
        out_path = Path(output_path)
    else:
        out_path = ROOT / "tests" / "fixtures" / f"{project.name}_baseline.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[baseline] exported to {out_path}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("usage: scripts/export-analysis-baseline.py <project_name_or_id> [output_path]")
        raise SystemExit(1)
    raise SystemExit(asyncio.run(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)))
