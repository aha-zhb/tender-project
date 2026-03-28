"""
Discovery helpers for Gene / Capsule skill assets.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.services.skill.loader import SkillRuleLoader


ROOT_DIR = Path(__file__).resolve().parents[4]
GENE_DIR = ROOT_DIR / "skills" / "genes"
CAPSULE_DIR = ROOT_DIR / "skills" / "capsules"
ISSUE_POLICY_PATH = ROOT_DIR / "skills" / "核心规则" / "issue_policies.json"
RULE_LOADER = SkillRuleLoader()


def _read_title(path: Path) -> str:
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("#"):
                return line.lstrip("#").strip()
    except Exception:
        return path.stem
    return path.stem


def _collect_assets(base_dir: Path, asset_type: str) -> list[dict[str, Any]]:
    assets: list[dict[str, Any]] = []
    if not base_dir.exists():
        return assets
    for path in sorted(base_dir.glob("*.md")):
        if path.name.upper() == "README.MD":
            continue
        assets.append(
            {
                "asset_id": path.stem,
                "asset_type": asset_type,
                "title": _read_title(path),
                "path": str(path),
            }
        )
    return assets


def _read_asset_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except Exception:
        return ""


def list_gene_assets() -> list[dict[str, Any]]:
    return _collect_assets(GENE_DIR, "gene")


def list_capsule_assets() -> list[dict[str, Any]]:
    return _collect_assets(CAPSULE_DIR, "capsule")


def build_skill_asset_index() -> dict[str, list[dict[str, Any]]]:
    return {
        "genes": list_gene_assets(),
        "capsules": list_capsule_assets(),
    }


def load_issue_policies() -> dict[str, dict[str, Any]]:
    try:
        raw = ISSUE_POLICY_PATH.read_text(encoding="utf-8")
        payload = json.loads(raw)
        if isinstance(payload, dict):
            return {str(key): value for key, value in payload.items() if isinstance(value, dict)}
    except Exception:
        return {}
    return {}


def get_issue_policy(issue_key: str) -> dict[str, Any]:
    return load_issue_policies().get(issue_key or "", {})


def recommend_assets_for_issue(issue_key: str) -> dict[str, list[dict[str, Any]]]:
    index = build_skill_asset_index()
    genes = index["genes"]
    capsules = index["capsules"]
    policy = get_issue_policy(issue_key)
    gene_ids = set(policy.get("recommended_genes") or [])
    capsule_ids = set(policy.get("recommended_capsules") or [])
    matched_genes = [asset for asset in genes if asset["asset_id"] in gene_ids]
    matched_capsules = [asset for asset in capsules if asset["asset_id"] in capsule_ids]
    return {
        "genes": matched_genes,
        "capsules": matched_capsules,
    }


def recommend_assets_for_chapter(chapter_type: str, chapter_title: str = "") -> dict[str, list[dict[str, Any]]]:
    index = build_skill_asset_index()
    genes = index["genes"]
    capsules = index["capsules"]
    resolved = RULE_LOADER.resolve_skill_for_chapter(
        (chapter_type or "").lower(),
        chapter_title or "",
        runtime_modes=["chapter_generate", "cover_toc_generate", "directory_extract"],
    )
    gene_ids = set(resolved.recommended_genes or []) if resolved else set()
    capsule_ids = set(resolved.recommended_capsules or []) if resolved else set()
    matched_genes = [asset for asset in genes if asset["asset_id"] in gene_ids]
    matched_capsules = [asset for asset in capsules if asset["asset_id"] in capsule_ids]
    return {
        "genes": matched_genes,
        "capsules": matched_capsules,
    }


def build_strategy_guidance(selection: dict[str, list[dict[str, Any]]], max_chars: int = 2400) -> str:
    sections: list[str] = []
    for label, key in (("Gene", "genes"), ("Capsule", "capsules")):
        assets = selection.get(key) or []
        if not assets:
            continue
        for asset in assets:
            path = Path(str(asset.get("path") or ""))
            raw = _read_asset_text(path).strip()
            if not raw:
                continue
            snippet = raw[: max(200, max_chars // max(1, len(assets) + 1))]
            sections.append(f"【{label}:{asset.get('title') or asset.get('asset_id')}】\n{snippet}")

    guidance = "\n\n".join(sections).strip()
    if len(guidance) > max_chars:
        guidance = guidance[:max_chars].rstrip() + "\n..."
    return guidance
