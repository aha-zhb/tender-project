"""
Skill 规则文件加载器
从项目根目录的 skills/*/SKILL.md 中读取规则并提取关键段落。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional


ROOT_DIR = Path(__file__).resolve().parents[4]
SKILLS_DIR = ROOT_DIR / "skills"


@dataclass
class SkillRule:
    skill_id: str
    title: str
    path: str
    execution_sop: str = ""
    forbidden: List[str] = field(default_factory=list)
    output_spec: str = ""
    raw_content: str = ""


class SkillRuleLoader:
    """Skill 规则加载器"""

    CHAPTER_KEYWORDS: Dict[str, str] = {
        "declaration": "02_声明类填充",
        "table": "03_表格类填充",
        "response": "04_响应类填充",
        "technical": "05_技术方案类填充",
        "service": "06_服务售后类填充",
        "material": "07_材料类填充",
        "directory": "01_目录生成",
    }

    def __init__(self, skills_dir: Optional[Path] = None):
        self.skills_dir = skills_dir or SKILLS_DIR
        self._cache: Dict[str, SkillRule] = {}

    def load_by_chapter_type(self, chapter_type: str) -> Optional[SkillRule]:
        """按章节类型加载对应规则"""
        folder = self.CHAPTER_KEYWORDS.get(chapter_type)
        if not folder:
            return None
        return self.load_by_folder(folder)

    def load_by_folder(self, folder_name: str) -> Optional[SkillRule]:
        """按目录名加载规则"""
        skill_file = self.skills_dir / folder_name / "SKILL.md"
        if not skill_file.exists():
            return None
        cache_key = str(skill_file)
        if cache_key in self._cache:
            return self._cache[cache_key]

        raw = skill_file.read_text(encoding="utf-8")
        rule = SkillRule(
            skill_id=folder_name,
            title=folder_name,
            path=str(skill_file),
            execution_sop=self._extract_section(raw, ["执行步骤", "SOP", "流程"]),
            forbidden=self._extract_list_section(raw, ["禁止行为", "禁止事项", "约束"]),
            output_spec=self._extract_section(raw, ["输出规范", "输出格式"]),
            raw_content=raw,
        )
        self._cache[cache_key] = rule
        return rule

    @staticmethod
    def _extract_section(text: str, names: List[str]) -> str:
        for name in names:
            # 兼容如 "## SOP (标准作业程序)"、"## 执行步骤：xxx" 这类带后缀标题
            pattern = rf"^##\s*{re.escape(name)}[^\n]*\n([\s\S]*?)(?=^##\s|\Z)"
            m = re.search(pattern, text, flags=re.MULTILINE)
            if m:
                return m.group(1).strip()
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
        return lines
