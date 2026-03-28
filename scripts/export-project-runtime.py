#!/usr/bin/env python3
"""
Export a project's stage inputs/outputs into a local folder tree for debugging.
"""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

from app.database import get_session_factory  # noqa: E402
from app.models.bid_version import BidVersion  # noqa: E402
from app.models.document import Document  # noqa: E402
from app.models.project import Project  # noqa: E402
from app.models.tender_analysis import TenderAnalysis  # noqa: E402


EXPORT_ROOT = ROOT / "project_runtime"


def _slugify(text: str) -> str:
    safe = re.sub(r"[^\w\u4e00-\u9fff-]+", "_", text.strip())
    safe = re.sub(r"_+", "_", safe).strip("_")
    return safe or "project"


def _write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _copy_if_exists(src: Path, dst: Path) -> None:
    if not src.exists():
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_file():
        shutil.copy2(src, dst)


async def main(project_key: str) -> int:
    session_factory = get_session_factory()
    async with session_factory() as session:
        project_stmt = select(Project).where((Project.id == project_key) | (Project.name == project_key))
        project = (await session.execute(project_stmt)).scalar_one_or_none()
        if not project:
            print(f"[runtime-export] project not found: {project_key}")
            return 1

        documents = (
            await session.execute(select(Document).where(Document.project_id == project.id).order_by(Document.created_at.asc()))
        ).scalars().all()
        analysis = (
            await session.execute(select(TenderAnalysis).where(TenderAnalysis.project_id == project.id))
        ).scalar_one_or_none()
        bid_version = (
            await session.execute(
                select(BidVersion).where(BidVersion.project_id == project.id).order_by(BidVersion.version_number.desc())
            )
        ).scalars().first()

        project_dir = EXPORT_ROOT / f"{_slugify(project.name)}__{project.id}"
        if project_dir.exists():
            shutil.rmtree(project_dir)
        project_dir.mkdir(parents=True, exist_ok=True)

        _write_json(
            project_dir / "00_project" / "project.json",
            {
                "id": project.id,
                "name": project.name,
                "status": project.status,
                "tender_name": getattr(project, "tender_name", None),
                "created_at": str(project.created_at),
                "updated_at": str(project.updated_at),
            },
        )

        source_files_dir = project_dir / "00_project" / "source_files"
        for doc in documents:
            _write_json(
                project_dir / "00_project" / "documents" / f"{doc.id}.json",
                {
                    "id": doc.id,
                    "name": doc.name,
                    "status": doc.status,
                    "type": str(doc.type),
                    "file_path": doc.file_path,
                    "file_size": doc.file_size,
                    "mime_type": doc.mime_type,
                    "error_message": doc.error_message,
                },
            )
            if doc.file_path:
                _copy_if_exists(Path(doc.file_path), source_files_dir / Path(doc.file_path).name)

        if analysis:
            tender_content = analysis.tender_chapter_content or {}
            parse_stage = ((tender_content.get("artifact_baseline") or {}).get("parse_stage")) or {
                "parse_profile": tender_content.get("parse_profile") or {},
                "parse_agent_trace": tender_content.get("parse_agent_trace") or {},
            }
            framework_stage = ((tender_content.get("artifact_baseline") or {}).get("framework_stage")) or tender_content.get("framework_stage") or {}
            slot_stage = ((tender_content.get("artifact_baseline") or {}).get("slot_material_stage")) or tender_content.get("slot_material_stage") or {}

            full_text = ""
            if documents and documents[0].parsed_content:
                full_text = str((documents[0].parsed_content or {}).get("full_text") or "")

            _write_json(
                project_dir / "01_parse" / "inputs" / "document_input.json",
                {
                    "document_id": documents[0].id if documents else None,
                    "document_name": documents[0].name if documents else None,
                    "full_text_preview": full_text[:12000],
                },
            )
            _write_json(project_dir / "01_parse" / "outputs" / "parse_stage.json", parse_stage)
            _write_json(project_dir / "01_parse" / "outputs" / "parse_evaluation.json", tender_content.get("parse_evaluation") or {})

            _write_json(
                project_dir / "02_framework" / "inputs" / "framework_input.json",
                {
                    "format_chapter_location": (
                        ((parse_stage.get("parse_profile") or {}).get("bid_document_composition") or {})
                        .get("format_chapter_location", {})
                    ),
                    "full_text_preview": full_text[:12000],
                },
            )
            _write_json(project_dir / "02_framework" / "outputs" / "framework_stage.json", framework_stage)
            _write_json(project_dir / "02_framework" / "outputs" / "framework_evaluation.json", tender_content.get("framework_evaluation") or {})

            _write_json(
                project_dir / "03_slot_material" / "inputs" / "slot_material_input.json",
                {
                    "chapter_node_count": len(framework_stage.get("chapter_nodes") or []),
                    "source_file_path": documents[0].file_path if documents else None,
                    "full_text_length": len(full_text),
                    "full_text_preview": full_text[:12000],
                    "parse_payload": {
                        "parse_profile": parse_stage.get("parse_profile") or {},
                        "parse_agent_trace": parse_stage.get("parse_agent_trace") or {},
                        "format_templates": parse_stage.get("format_templates") or [],
                        "slot_list": parse_stage.get("slot_list") or [],
                        "original_template_fragments": parse_stage.get("original_template_fragments") or [],
                    },
                    "framework_payload": framework_stage,
                },
            )
            _write_json(project_dir / "03_slot_material" / "outputs" / "slot_material_stage.json", slot_stage)
            _write_json(project_dir / "03_slot_material" / "outputs" / "slot_material_evaluation.json", tender_content.get("slot_material_evaluation") or {})
            _write_json(project_dir / "03_slot_material" / "outputs" / "ralph_loop.json", (tender_content.get("ralph_loop") or {}).get("slot_material") or {})

        if bid_version:
            bid_content = bid_version.content or {}
            chapters = bid_content.get("chapters") or []
            artifacts = bid_content.get("artifacts") or {}
            evaluations = bid_content.get("evaluations") or {}
            ralph_loop = bid_content.get("ralph_loop") or {}

            _write_json(
                project_dir / "04_fill" / "inputs" / "fill_input.json",
                {
                    "chapter_count": len(chapters),
                    "chapter_titles": [chapter.get("title") or chapter.get("chapter") for chapter in chapters[:50]],
                },
            )
            _write_json(project_dir / "04_fill" / "outputs" / "fill_stage.json", artifacts.get("fill_stage") or {})
            _write_json(project_dir / "04_fill" / "outputs" / "fill_evaluation.json", evaluations.get("fill_stage") or {})
            _write_json(project_dir / "04_fill" / "outputs" / "ralph_loop.json", ralph_loop.get("fill") or {})

            _write_json(
                project_dir / "05_format" / "inputs" / "format_input.json",
                {
                    "chapter_count": len(chapters),
                },
            )
            _write_json(project_dir / "05_format" / "outputs" / "format_stage.json", artifacts.get("format_stage") or {})
            _write_json(project_dir / "05_format" / "outputs" / "format_evaluation.json", evaluations.get("format_stage") or {})
            _write_json(project_dir / "05_format" / "outputs" / "ralph_loop.json", ralph_loop.get("format") or {})

            _write_json(
                project_dir / "06_quality" / "inputs" / "quality_input.json",
                {
                    "chapter_count": len(chapters),
                    "has_fill_artifact": bool(artifacts.get("fill_stage")),
                    "has_format_artifact": bool(artifacts.get("format_stage")),
                },
            )
            _write_json(project_dir / "06_quality" / "outputs" / "quality_stage.json", artifacts.get("quality_stage") or {})
            _write_json(project_dir / "06_quality" / "outputs" / "quality_evaluation.json", evaluations.get("quality_stage") or {})
            _write_json(project_dir / "06_quality" / "outputs" / "ralph_loop.json", ralph_loop.get("quality") or {})

            _write_json(
                project_dir / "07_bid" / "outputs" / "bid_version.json",
                {
                    "id": bid_version.id,
                    "version_number": bid_version.version_number,
                    "status": bid_version.status,
                    "progress": bid_version.progress,
                    "word_count": bid_version.word_count,
                    "error_message": bid_version.error_message,
                    "chapter_count": len(chapters),
                    "chapters": chapters,
                },
            )

        print(f"[runtime-export] exported to {project_dir}")
        return 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("usage: python3 scripts/export-project-runtime.py <项目名或项目ID>")
        raise SystemExit(1)
    raise SystemExit(asyncio.run(main(sys.argv[1])))
