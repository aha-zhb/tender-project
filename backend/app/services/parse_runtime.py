"""
Parse runtime service.

目标：
1. 为 01_parse 提供精简的 skill 资产加载；
2. 提供长文本窗口裁剪策略；
3. 避免工程候选结果直接参与 LLM 输入。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict


ROOT_DIR = Path(__file__).resolve().parents[3]
PARSE_SKILL_DIR = ROOT_DIR / "skills" / "10_招标书解析"
PARSE_REFERENCE_DIR = PARSE_SKILL_DIR / "references"


@dataclass(frozen=True)
class ParseSkillAssets:
    output_schema: Dict[str, Any]
    output_examples: Dict[str, Any]


def _read_text(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def _read_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_parse_skill_assets() -> ParseSkillAssets:
    return ParseSkillAssets(
        output_schema=_read_json(PARSE_REFERENCE_DIR / "parse_output_schema.json"),
        output_examples=_read_json(PARSE_REFERENCE_DIR / "parse_output_examples.json"),
    )


def build_document_windows(full_text: str) -> Dict[str, Any]:
    text = str(full_text or "")
    total_length = len(text)
    head = text[:10000]
    if total_length <= 22000:
        middle = text[10000:18000]
    else:
        start = max((total_length // 2) - 4000, 0)
        middle = text[start : start + 8000]
    tail = text[-8000:] if total_length > 8000 else text
    return {
        "text_length": total_length,
        "head": head,
        "middle": middle,
        "tail": tail,
    }


def build_parse_skill_extra(
    *,
    full_text: str,
) -> Dict[str, Any]:
    assets = load_parse_skill_assets()
    return {
        "document_windows": build_document_windows(full_text),
        "parse_output_schema": assets.output_schema,
        "parse_output_examples": assets.output_examples,
    }
