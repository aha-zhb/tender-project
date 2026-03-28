"""
Skill 资产加载器

目标形态：
1. 业务规则放在外部 `skills/*/SKILL.md`
2. 结构化协议放在外部 `skills/*/manifest.json`
3. 代码层只负责 runtime / 工具 / 选择与装配
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


ROOT_DIR = Path(__file__).resolve().parents[4]
SKILLS_DIR = ROOT_DIR / "skills"
NON_SKILL_DIRS = {"genes", "capsules", "核心规则", "__pycache__"}


@dataclass
class SkillManifest:
    skill_id: str
    name: str
    description: str = ""
    folder_name: str = ""
    path: str = ""
    chapter_types: List[str] = field(default_factory=list)
    trigger_keywords: List[str] = field(default_factory=list)
    title_patterns: List[str] = field(default_factory=list)
    skill_type: str = ""
    fill_method: str = ""
    timeout_seconds: int = 60
    priority: int = 100
    enable_fallback: bool = True
    fallback_skill_id: Optional[str] = None
    runtime_mode: str = "chapter_generate"
    output_mode: str = "text"
    version: str = ""
    inputs: List[str] = field(default_factory=list)
    outputs: List[str] = field(default_factory=list)
    recommended_genes: List[str] = field(default_factory=list)
    recommended_capsules: List[str] = field(default_factory=list)
    semantic_tags: List[str] = field(default_factory=list)
    runnable: bool = True
    meta: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SkillRule:
    skill_id: str
    title: str
    path: str
    execution_sop: str = ""
    forbidden: List[str] = field(default_factory=list)
    output_spec: str = ""
    raw_content: str = ""
    manifest: Optional[SkillManifest] = None
    sections: Dict[str, str] = field(default_factory=dict)


class SkillRuleLoader:
    """Skill 资产加载器"""

    def __init__(self, skills_dir: Optional[Path] = None):
        self.skills_dir = skills_dir or SKILLS_DIR
        self._rule_cache: Dict[str, SkillRule] = {}
        self._manifest_cache: Dict[str, SkillManifest] = {}

    def discover_skill_folders(self) -> List[str]:
        folders: List[str] = []
        if not self.skills_dir.exists():
            return folders
        for path in sorted(self.skills_dir.iterdir()):
            if not path.is_dir():
                continue
            if path.name in NON_SKILL_DIRS:
                continue
            if (path / "SKILL.md").exists():
                folders.append(path.name)
        return folders

    def list_manifests(self, runtime_modes: Optional[List[str]] = None) -> List[SkillManifest]:
        manifests: List[SkillManifest] = []
        for folder_name in self.discover_skill_folders():
            manifest = self.load_manifest_by_folder(folder_name)
            if not manifest:
                continue
            if not manifest.runnable:
                continue
            if runtime_modes and manifest.runtime_mode not in runtime_modes:
                continue
            manifests.append(manifest)
        return sorted(manifests, key=lambda x: (x.priority, x.skill_id))

    def load_by_chapter_type(self, chapter_type: str) -> Optional[SkillRule]:
        """按章节类型加载生成型 Skill 规则"""
        resolved = self.resolve_skill_for_chapter(chapter_type, runtime_modes=["chapter_generate", "cover_toc_generate"])
        if not resolved:
            return None
        return self.load_by_skill_id(resolved.skill_id)

    def resolve_skill_for_chapter(
        self,
        chapter_type: str,
        chapter_title: str = "",
        runtime_modes: Optional[List[str]] = None,
    ) -> Optional[SkillManifest]:
        chapter_type = (chapter_type or "").strip().lower()
        chapter_title = (chapter_title or "").strip()
        manifests = self.list_manifests(runtime_modes=runtime_modes)
        if not manifests:
            return None

        def _score(manifest: SkillManifest) -> tuple[int, int, int, int]:
            direct_type = 1 if chapter_type and chapter_type in [x.lower() for x in manifest.chapter_types] else 0
            title_score = self._manifest_title_score(manifest, chapter_title)
            keyword_hit = 1 if title_score > 0 else 0
            unknown_bonus = 1 if manifest.skill_id == "skill_08_other" else 0
            return (direct_type, keyword_hit, title_score, -manifest.priority)

        candidates = sorted(manifests, key=_score, reverse=True)
        best = candidates[0] if candidates else None
        if not best:
            return None

        if chapter_type and chapter_type in [x.lower() for x in best.chapter_types]:
            return best
        if chapter_title and self._manifest_title_score(best, chapter_title) > 0:
            return best

        fallback = next((m for m in manifests if m.skill_id == "skill_08_other"), None)
        if fallback:
            return fallback
        return best

    def infer_chapter_type_from_title(
        self,
        chapter_title: str,
        *,
        default: str = "technical",
        runtime_modes: Optional[List[str]] = None,
    ) -> str:
        title = (chapter_title or "").strip()
        if not title:
            return default
        resolved = self.resolve_skill_for_chapter(
            "",
            title,
            runtime_modes=runtime_modes or ["chapter_generate"],
        )
        if not resolved:
            return default
        if self._manifest_title_score(resolved, title) <= 0:
            return default
        return resolved.chapter_types[0] if resolved.chapter_types else default

    def load_by_skill_id(self, skill_id: str) -> Optional[SkillRule]:
        for folder_name in self.discover_skill_folders():
            manifest = self.load_manifest_by_folder(folder_name)
            if manifest and manifest.skill_id == skill_id:
                return self.load_by_folder(folder_name)
        return None

    def load_manifest_by_folder(self, folder_name: str) -> Optional[SkillManifest]:
        skill_dir = self.skills_dir / folder_name
        skill_file = skill_dir / "SKILL.md"
        if not skill_file.exists():
            return None
        cache_key = str(skill_dir)
        if cache_key in self._manifest_cache:
            return self._manifest_cache[cache_key]

        raw = skill_file.read_text(encoding="utf-8")
        manifest_path = skill_dir / "manifest.json"
        payload: Dict[str, Any] = {}
        if manifest_path.exists():
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        else:
            payload = self._infer_manifest_from_markdown(raw, folder_name)

        manifest = SkillManifest(
            skill_id=str(payload.get("skill_id") or folder_name),
            name=str(payload.get("name") or folder_name),
            description=str(payload.get("description") or ""),
            folder_name=folder_name,
            path=str(skill_file),
            chapter_types=self._normalize_list(payload.get("chapter_types") or payload.get("chapter_type")),
            trigger_keywords=self._normalize_list(payload.get("trigger_keywords")),
            title_patterns=self._normalize_list(payload.get("title_patterns")),
            skill_type=str(payload.get("skill_type") or ""),
            fill_method=str(payload.get("fill_method") or ""),
            timeout_seconds=int(payload.get("timeout_seconds") or 60),
            priority=int(payload.get("priority") or 100),
            enable_fallback=bool(payload.get("enable_fallback", True)),
            fallback_skill_id=payload.get("fallback_skill_id"),
            runtime_mode=str(payload.get("runtime_mode") or "chapter_generate"),
            output_mode=str(payload.get("output_mode") or "text"),
            version=str(payload.get("version") or ""),
            inputs=self._normalize_list(payload.get("inputs")),
            outputs=self._normalize_list(payload.get("outputs")),
            recommended_genes=self._normalize_list(payload.get("recommended_genes")),
            recommended_capsules=self._normalize_list(payload.get("recommended_capsules")),
            semantic_tags=self._normalize_list(payload.get("semantic_tags")),
            runnable=bool(payload.get("runnable", manifest_path.exists())),
            meta={k: v for k, v in payload.items() if k not in {
                "skill_id", "name", "description", "chapter_types", "chapter_type",
                "trigger_keywords", "title_patterns", "skill_type", "fill_method", "timeout_seconds",
                "priority", "enable_fallback", "fallback_skill_id", "runtime_mode",
                "output_mode", "version", "inputs", "outputs", "recommended_genes",
                "recommended_capsules", "semantic_tags", "runnable"
            }},
        )
        self._manifest_cache[cache_key] = manifest
        return manifest

    def load_by_folder(self, folder_name: str) -> Optional[SkillRule]:
        skill_file = self.skills_dir / folder_name / "SKILL.md"
        if not skill_file.exists():
            return None
        cache_key = str(skill_file)
        if cache_key in self._rule_cache:
            return self._rule_cache[cache_key]

        raw = skill_file.read_text(encoding="utf-8")
        sections = self._extract_sections(raw)
        manifest = self.load_manifest_by_folder(folder_name)
        title = manifest.name if manifest else folder_name
        rule = SkillRule(
            skill_id=manifest.skill_id if manifest else folder_name,
            title=title,
            path=str(skill_file),
            execution_sop=self._extract_section(raw, ["执行步骤", "SOP", "流程", "标准作业程序"]),
            forbidden=self._extract_list_section(raw, ["禁止行为", "禁止事项", "约束", "强约束"]),
            output_spec=self._extract_section(raw, ["输出规范", "输出格式"]),
            raw_content=raw,
            manifest=manifest,
            sections=sections,
        )
        self._rule_cache[cache_key] = rule
        return rule

    @staticmethod
    def _normalize_list(value: Any) -> List[str]:
        if value is None:
            return []
        if isinstance(value, str):
            return [value.strip()] if value.strip() else []
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        return [str(value).strip()]

    @staticmethod
    def _infer_manifest_from_markdown(raw: str, folder_name: str) -> Dict[str, Any]:
        meta_block = SkillRuleLoader._extract_section(raw, ["元数据"])
        extracted: Dict[str, Any] = {}
        for line in meta_block.splitlines():
            line = line.strip()
            matched = re.match(r"-\s*`?([a-zA-Z0-9_]+)`?\s*:\s*(.+)$", line)
            if not matched:
                continue
            key = matched.group(1).strip()
            value = matched.group(2).strip().strip("`")
            if "," in value and key in {
                "trigger_keywords",
                "chapter_types",
                "title_patterns",
                "recommended_genes",
                "recommended_capsules",
                "semantic_tags",
            }:
                extracted[key] = [item.strip(" `") for item in value.split(",") if item.strip(" `")]
            else:
                extracted[key] = value
        extracted.setdefault("skill_id", folder_name)
        extracted.setdefault("name", folder_name)
        return extracted

    @staticmethod
    def _manifest_title_score(manifest: SkillManifest, chapter_title: str) -> int:
        title = (chapter_title or "").strip()
        if not title:
            return 0
        score = 0
        score += sum(1 for keyword in manifest.trigger_keywords if keyword and keyword in title)
        for pattern in manifest.title_patterns:
            if not pattern:
                continue
            try:
                if re.search(pattern, title):
                    score += 2
            except re.error:
                if pattern in title:
                    score += 1
        return score

    @staticmethod
    def _extract_sections(text: str) -> Dict[str, str]:
        sections: Dict[str, str] = {}
        pattern = re.compile(r"^##\s*(.+?)\s*$", re.MULTILINE)
        matches = list(pattern.finditer(text))
        for idx, match in enumerate(matches):
            title = match.group(1).strip()
            start = match.end()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
            sections[title] = text[start:end].strip()
        return sections

    @staticmethod
    def _extract_section(text: str, names: List[str]) -> str:
        sections = SkillRuleLoader._extract_sections(text)
        for title, content in sections.items():
            if any(name in title for name in names):
                return content.strip()
        return ""

    @staticmethod
    def _extract_list_section(text: str, names: List[str]) -> List[str]:
        content = SkillRuleLoader._extract_section(text, names)
        if not content:
            return []
        lines = []
        for line in content.splitlines():
            s = line.strip()
            if s.startswith("- "):
                lines.append(s[2:].strip())
            elif s.startswith("* "):
                lines.append(s[2:].strip())
            elif re.match(r"^\d+\.\s+", s):
                lines.append(re.sub(r"^\d+\.\s+", "", s).strip())
        return lines
