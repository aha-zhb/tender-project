"""
智标AI招投标系统 - 四区上下文架构

四区定义:
- 约束区 (~1500 tokens, 37.5%): 项目信息、评分标准、资格门槛、工期、保证金
- 焦点区 (~1000 tokens, 25%): 当前章节详情、模板原文、子目录、评分关联
- 关联区 (~700 tokens, 17.5%): 承诺记录、术语统一、章节摘要
- 规则区 (~800 tokens, 20%): 动态加载SKILL.md的SOP/禁止行为/输出规范
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from enum import Enum
from loguru import logger

from app.constants import (
    TOKEN_BUDGET_CONSTRAINT,
    TOKEN_BUDGET_FOCUS,
    TOKEN_BUDGET_RELATED,
    TOKEN_BUDGET_RULE,
    TOKEN_BUDGET_LIMIT,
)


class ZoneType(str, Enum):
    """区域类型"""
    CONSTRAINT = "constraint"  # 约束区
    FOCUS = "focus"           # 焦点区
    RELATED = "related"       # 关联区
    RULE = "rule"             # 规则区


@dataclass
class ZoneContent:
    """区域内容"""
    zone_type: ZoneType
    content: str
    tokens: int

    @property
    def percentage(self) -> float:
        """占比"""
        if TOKEN_BUDGET_LIMIT == 0:
            return 0
        return (self.tokens / TOKEN_BUDGET_LIMIT) * 100


@dataclass
class FourZoneContext:
    """
    四区上下文

    用于控制LLM调用的上下文在约4000 tokens（上下文窗口10%以内）
    """

    # 约束区 - 项目信息、评分标准、资格门槛
    constraint: str = ""
    constraint_tokens: int = 0

    # 焦点区 - 当前章节详情、模板原文
    focus: str = ""
    focus_tokens: int = 0

    # 关联区 - 承诺记录、术语统一、章节摘要
    related: str = ""
    related_tokens: int = 0

    # 规则区 - SKILL.md的SOP/禁止行为/输出规范
    rule: str = ""
    rule_tokens: int = 0

    def get_total_tokens(self) -> int:
        """获取总token数"""
        return (
            self.constraint_tokens
            + self.focus_tokens
            + self.related_tokens
            + self.rule_tokens
        )

    def build_prompt(self) -> str:
        """构建完整的Prompt"""
        parts = []

        if self.constraint:
            parts.append(f"【约束区】\n{self.constraint}")
        if self.focus:
            parts.append(f"【焦点区】\n{self.focus}")
        if self.related:
            parts.append(f"【关联区】\n{self.related}")
        if self.rule:
            parts.append(f"【规则区】\n{self.rule}")

        return "\n\n".join(parts)

    def is_within_limit(self) -> bool:
        """是否在限制内"""
        return self.get_total_tokens() <= TOKEN_BUDGET_LIMIT

    def get_summary(self) -> Dict[str, Any]:
        """获取摘要"""
        return {
            "constraint_tokens": self.constraint_tokens,
            "focus_tokens": self.focus_tokens,
            "related_tokens": self.related_tokens,
            "rule_tokens": self.rule_tokens,
            "total_tokens": self.get_total_tokens(),
            "limit": TOKEN_BUDGET_LIMIT,
            "within_limit": self.is_within_limit(),
        }

    # ==================== 便捷设置方法 ====================

    def set_constraint(self, content: str, tokens: int):
        """设置约束区"""
        self.constraint = content
        self.constraint_tokens = tokens

    def set_focus(self, content: str, tokens: int):
        """设置焦点区"""
        self.focus = content
        self.focus_tokens = tokens

    def set_related(self, content: str, tokens: int):
        """设置关联区"""
        self.related = content
        self.related_tokens = tokens

    def set_rule(self, content: str, tokens: int):
        """设置规则区"""
        self.rule = content
        self.rule_tokens = tokens

    def append_related(self, content: str, tokens: int):
        """追加关联区内容"""
        if self.related:
            self.related += f"\n{content}"
        else:
            self.related = content
        self.related_tokens += tokens


class FourZoneContextBuilder:
    """四区上下文构建器"""

    def __init__(self):
        self.context = FourZoneContext()

    def build_constraint_zone(
        self,
        project_info: Dict[str, Any],
        scoring_criteria: List[Dict],
        qualification: Dict[str, Any],
    ) -> "FourZoneContextBuilder":
        """构建约束区"""
        parts = []

        # 项目信息
        if project_info:
            parts.append("【项目信息】")
            parts.append(f"- 项目名称: {project_info.get('name', 'N/A')}")
            parts.append(f"- 预算金额: {project_info.get('budget', 'N/A')}")
            parts.append(f"- 投标截止: {project_info.get('deadline', 'N/A')}")

        # 评分标准
        if scoring_criteria:
            parts.append("\n【评分标准】")
            for criterion in scoring_criteria:
                name = criterion.get("criterion", "")
                weight = criterion.get("weight", 0)
                parts.append(f"- {name}: {weight}分")

        # 资格门槛
        if qualification:
            parts.append("\n【资格要求】")
            for req in qualification.get("requirements", []):
                parts.append(f"- {req}")

        content = "\n".join(parts)
        tokens = self._estimate_tokens(content)

        self.context.set_constraint(content, tokens)
        return self

    def build_focus_zone(
        self,
        chapter_title: str,
        chapter_type: str,
        template_content: Optional[str] = None,
        scoring_keywords: Optional[List[str]] = None,
    ) -> "FourZoneContextBuilder":
        """构建焦点区"""
        parts = []

        # 当前章节信息
        parts.append(f"【当前章节】: {chapter_title}")
        parts.append(f"【章节类型】: {chapter_type}")

        # 模板原文
        if template_content:
            parts.append(f"\n【模板原文】:\n{template_content}")

        # 评分关键词
        if scoring_keywords:
            parts.append(f"\n【需要覆盖的评分关键词】: {', '.join(scoring_keywords)}")

        content = "\n".join(parts)
        tokens = self._estimate_tokens(content)

        self.context.set_focus(content, tokens)
        return self

    def build_related_zone(
        self,
        commitments: Optional[List[Dict]] = None,
        glossary: Optional[Dict[str, str]] = None,
        chapter_abstracts: Optional[List[Dict]] = None,
    ) -> "FourZoneContextBuilder":
        """构建关联区"""
        parts = []

        # 承诺记录
        if commitments:
            parts.append("【已有承诺】")
            for commitment in commitments:
                category = commitment.get("category", "")
                content = commitment.get("content", "")
                parts.append(f"- [{category}] {content}")

        # 术语统一
        if glossary:
            parts.append("\n【术语统一】")
            for term, definition in glossary.items():
                parts.append(f"- {term}: {definition}")

        # 章节摘要
        if chapter_abstracts:
            parts.append("\n【前文摘要】")
            for abstract in chapter_abstracts[-5:]:  # 最多5章
                title = abstract.get("title", "")
                summary = abstract.get("summary", "")
                parts.append(f"- {title}: {summary[:100]}...")

        content = "\n".join(parts)
        tokens = self._estimate_tokens(content)

        self.context.set_related(content, tokens)
        return self

    def build_rule_zone(
        self,
        skill_sop: str,
        forbidden: Optional[List[str]] = None,
        output_format: Optional[Dict] = None,
    ) -> "FourZoneContextBuilder":
        """构建规则区"""
        parts = []

        # SKILL SOP
        if skill_sop:
            parts.append("【执行步骤】\n" + skill_sop)

        # 禁止行为
        if forbidden:
            parts.append("\n【禁止行为】")
            for item in forbidden:
                parts.append(f"- {item}")

        # 输出格式
        if output_format:
            parts.append("\n【输出格式】")
            parts.append(str(output_format))

        content = "\n".join(parts)
        tokens = self._estimate_tokens(content)

        self.context.set_rule(content, tokens)
        return self

    def build(self) -> FourZoneContext:
        """构建上下文"""
        return self.context

    @staticmethod
    def _estimate_tokens(text: str) -> int:
        """估算token数量（简化版）"""
        if not text:
            return 0

        # 中文约1.5字符/token，英文约4字符/token
        chinese_chars = sum(1 for c in text if "\u4e00" <= c <= "\u9fff")
        other_chars = len(text) - chinese_chars
        return int(chinese_chars / 1.5 + other_chars / 4)
