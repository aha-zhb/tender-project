"""
具体Skill实现
包括：封面目录、声明类、表格类、响应类、技术方案类、服务类、材料类、分析类
"""

from __future__ import annotations

import json
import logging
import re
import ast
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from .base import (
    BaseSkill,
    FillMethod,
    SkillConfig,
    SkillContext,
    SkillRegistry,
    SkillResult,
    SkillStatus,
    SkillType,
)
from .loader import SkillRuleLoader
from ..llm.base import LLMMessage
from ..llm.factory import get_llm_provider

logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parents[4]
CORE_RULES_DIR = ROOT_DIR / "skills" / "核心规则"
_rule_loader = SkillRuleLoader()


def _get_usage_tokens(response) -> int:
    usage = getattr(response, "usage", None)
    if not usage:
        return 0
    return int(usage.get("total_tokens") or usage.get("prompt_tokens") or 0)


def _extract_json_from_text(text: str) -> dict:
    raw = (text or "").strip()
    if not raw:
        return {}
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I | re.M).strip()

    def _find_balanced_json_block(value: str) -> str:
        start = value.find("{")
        if start < 0:
            return value
        depth = 0
        in_string = False
        escape = False
        for idx in range(start, len(value)):
            ch = value[idx]
            if in_string:
                if escape:
                    escape = False
                elif ch == "\\":
                    escape = True
                elif ch == '"':
                    in_string = False
                continue
            if ch == '"':
                in_string = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return value[start : idx + 1]
        return value[start:]

    def _try_parse(payload: str) -> dict:
        payload = payload.strip()
        if not payload:
            return {}
        try:
            parsed = json.loads(payload)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            pass

        repaired = payload.replace("“", '"').replace("”", '"').replace("‘", "'").replace("’", "'")
        repaired = re.sub(r",(\s*[}\]])", r"\1", repaired)
        try:
            parsed = json.loads(repaired)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            pass

        python_like = repaired.replace("null", "None").replace("true", "True").replace("false", "False")
        try:
            parsed = ast.literal_eval(python_like)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}

    payload = _find_balanced_json_block(raw)
    parsed = _try_parse(payload)
    if parsed:
        return parsed
    match = re.search(r"\{[\s\S]*\}", raw)
    return _try_parse(match.group(0) if match else raw)


def _load_core_rules_text() -> str:
    if not CORE_RULES_DIR.exists():
        return ""
    parts: list[str] = []
    for file in sorted(CORE_RULES_DIR.glob("*.md")):
        try:
            parts.append(file.read_text(encoding="utf-8"))
        except Exception:
            continue
    return "\n\n".join(parts)


def _load_skill_rule_text(chapter_type: str) -> str:
    rule = _rule_loader.load_by_chapter_type(chapter_type)
    if not rule:
        return ""

    parts: list[str] = []
    if rule.execution_sop:
        parts.append("【Skill执行步骤】\n" + rule.execution_sop)
    if rule.forbidden:
        forbidden = "\n".join(f"- {item}" for item in rule.forbidden)
        parts.append("【Skill禁止行为】\n" + forbidden)
    if rule.output_spec:
        parts.append("【Skill输出规范】\n" + rule.output_spec)
    return "\n\n".join(parts)


def _compose_prompt(base_prompt: str, context: SkillContext, chapter_type: str) -> str:
    context_prompt = (context.extra or {}).get("four_zone_context", "")
    req_text = (context.extra or {}).get("requirements_text", "")
    core_rules = (context.extra or {}).get("core_rules") or _load_core_rules_text()
    skill_rule_text = _load_skill_rule_text(chapter_type)

    parts = [base_prompt.strip()]
    if context_prompt:
        parts.append("【四区上下文】\n" + context_prompt)
    if req_text:
        parts.append("【关键要求】\n" + req_text)
    if skill_rule_text:
        parts.append(skill_rule_text)
    if core_rules:
        parts.append("【核心规则】\n" + core_rules)
    parts.append("仅输出结果正文，不要解释，不要代码块。")
    return "\n\n".join(parts)


def _normalize_requirements(raw: Any) -> list[str]:
    if not raw:
        return []
    items: list[str] = []
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, str):
                items.append(item)
            elif isinstance(item, dict):
                if isinstance(item.get("requirements"), list):
                    for sub in item.get("requirements", []):
                        if isinstance(sub, str):
                            items.append(sub)
                        elif isinstance(sub, dict):
                            content = sub.get("content")
                            if content:
                                items.append(str(content))
                else:
                    content = item.get("content")
                    if content:
                        items.append(str(content))
    return [x.strip() for x in items if x and str(x).strip()]


class CoverTOCSkill(BaseSkill):
    """封面目录Skill"""

    def __init__(self):
        super().__init__(
            SkillConfig(
                skill_id="skill_00_cover_toc",
                skill_name="封面目录",
                skill_type=SkillType.COVER_TOC,
                fill_method=FillMethod.AUTO_GENERATE,
                timeout_seconds=60,
                priority=10,
                description="自动生成投标书封面和目录",
            )
        )

    async def _pre_check(self, context: SkillContext) -> None:
        if not context.tender_info.get("project_name"):
            raise ValueError("缺少项目名称")

    async def _execute(self, context: SkillContext) -> SkillResult:
        provider = get_llm_provider()
        project_info = context.tender_info
        base_prompt = f"""生成投标书封面和目录。

项目名称：{project_info.get('project_name', '')}
招标编号：{project_info.get('tender_no', '')}
投标人：{project_info.get('bidder_name', '')}
日期：{datetime.now().strftime('%Y年%m月%d日')}

请以JSON输出：
{{
  "cover": "封面内容",
  "toc": ["第一章 ...", "第二章 ..."]
}}
"""
        prompt = _compose_prompt(base_prompt, context, "directory")

        response = await provider.chat(
            messages=[LLMMessage(role="user", content=prompt)],
            temperature=0.2,
        )

        return SkillResult(
            success=True,
            skill_id=self.skill_id,
            status=SkillStatus.SUCCESS,
            content=response.content,
            tokens_used=_get_usage_tokens(response),
            metadata={"type": "cover_toc"},
        )


class DirectoryStructureSkill(BaseSkill):
    """目录生成 Skill"""

    def __init__(self):
        super().__init__(
            SkillConfig(
                skill_id="skill_01_directory",
                skill_name="目录生成",
                skill_type=SkillType.ANALYZE,
                fill_method=FillMethod.ANALYZE,
                timeout_seconds=120,
                priority=15,
                description="从投标文件格式章节提取多层目录树",
            )
        )

    async def _pre_check(self, context: SkillContext) -> None:
        if not str((context.extra or {}).get("format_section_text") or "").strip():
            raise ValueError("缺少投标文件格式章节正文")

    async def _execute(self, context: SkillContext) -> SkillResult:
        provider = get_llm_provider()
        directory_listing_text = str((context.extra or {}).get("directory_listing_text") or "").strip()
        format_section_text = directory_listing_text or str((context.extra or {}).get("format_section_text") or "")
        format_section_text = format_section_text[:20000]
        format_heading = str((context.extra or {}).get("format_section_heading") or "")
        scoring = context.extra.get("scoring_criteria") or []

        base_prompt = f"""请依据招标书中“投标文件格式/目录”章节，提取完整目录树。

格式章节标题：
{format_heading}

格式章节正文：
{format_section_text}

评分规则（可选，用于识别增强子目录的必要性）：
{json.dumps(scoring, ensure_ascii=False)[:4000]}

输出 JSON：
{{
  "source_location": {{
    "heading": "{format_heading}",
    "strategy": "direct_format_chapter"
  }},
  "directory_tree": [
    {{
      "node_id": "node_001",
      "parent_id": null,
      "level": 1,
      "title": "一、商务文件",
      "node_type": "group",
      "chapter_type_suggestion": "other"
    }},
    {{
      "node_id": "node_001_001",
      "parent_id": "node_001",
      "level": 2,
      "title": "（一）投标函（第一个信封）",
      "node_type": "leaf",
      "chapter_type_suggestion": "declaration"
    }}
  ],
  "validation": {{
    "preserved_original_titles": true,
    "max_level": 2
  }}
}}

规则：
1) 目录层级绝不能写死，招标书给几级就输出几级；
2) 一级/二级/三级标题都必须尽量 100% 继承原文；
3) 不要漏掉一级目录标题下的各子项；
4) 若某节点明显是声明/表格/响应/技术方案/服务/材料，给出 chapter_type_suggestion；
5) `directory_tree` 里的每个元素只能包含：node_id,parent_id,level,title,node_type,chapter_type_suggestion；
6) 不要在 title 中改写原文，不要补充解释，不要输出 markdown，不要输出代码块；
7) 只输出合法 JSON，禁止尾逗号，禁止注释。
"""
        prompt = _compose_prompt(base_prompt, context, "directory")
        response = await provider.chat(
            messages=[LLMMessage(role="user", content=prompt)],
            temperature=0.1,
            max_tokens=2200,
        )
        parsed = _extract_json_from_text(response.content)
        if not isinstance(parsed, dict):
            parsed = {"source_location": {}, "directory_tree": [], "validation": {}}

        return SkillResult(
            success=True,
            skill_id=self.skill_id,
            status=SkillStatus.SUCCESS,
            content=json.dumps(parsed, ensure_ascii=False),
            tokens_used=_get_usage_tokens(response),
            metadata={"type": "directory_tree"},
        )


class DeclarationSkill(BaseSkill):
    """声明类Skill"""

    def __init__(self):
        super().__init__(
            SkillConfig(
                skill_id="skill_02_declaration",
                skill_name="声明类",
                skill_type=SkillType.DECLARATION,
                fill_method=FillMethod.TEMPLATE_ENFORCER,
                timeout_seconds=60,
                priority=20,
                description="生成投标函、授权书等声明类文件",
            )
        )

    async def _pre_check(self, context: SkillContext) -> None:
        if not context.template_content:
            logger.warning("[%s] 未提供模板，使用默认模板", self.skill_id)

    async def _execute(self, context: SkillContext) -> SkillResult:
        provider = get_llm_provider()
        project_info = context.tender_info
        template = context.template_content or self._get_default_template()

        base_prompt = f"""请基于模板生成声明类内容，固定文本必须保持一致，仅替换占位符。

模板：
{template}

项目信息：
- 项目名称：{project_info.get('project_name', '')}
- 招标编号：{project_info.get('tender_no', '')}
- 投标人：{project_info.get('bidder_name', '')}
- 招标代理机构：{project_info.get('agency_name', '')}
"""
        prompt = _compose_prompt(base_prompt, context, "declaration")

        response = await provider.chat(
            messages=[LLMMessage(role="user", content=prompt)],
            temperature=0.1,
        )

        return SkillResult(
            success=True,
            skill_id=self.skill_id,
            status=SkillStatus.SUCCESS,
            content=response.content,
            tokens_used=_get_usage_tokens(response),
        )

    @staticmethod
    def _get_default_template() -> str:
        return """投标函

{{招标人名称}}：

1、我方已仔细研究了{{项目名称}}招标文件的全部内容，愿意以人民币（大写）{{投标总价}}元（小写：{{小写金额}}元）的投标总价按招标文件的要求承包本项目的全部工作。
2、我方承诺在投标有效期内不修改、撤销投标文件。
3、如我方中标，将按招标文件要求签约并履约。

投标人：{{投标人名称}}（盖章）
法定代表人或其委托代理人：{{签字}}（签字或盖章）
日期：{{日期}}
"""


class TableSkill(BaseSkill):
    """表格类Skill"""

    def __init__(self):
        super().__init__(
            SkillConfig(
                skill_id="skill_03_table",
                skill_name="表格类",
                skill_type=SkillType.TABLE,
                fill_method=FillMethod.TEMPLATE_STRUCTURE,
                timeout_seconds=90,
                priority=30,
                description="生成报价表、偏离表等表格类内容",
                enable_fallback=True,
                fallback_skill_id="skill_05_technical",
            )
        )

    async def _pre_check(self, context: SkillContext) -> None:
        return None

    async def _execute(self, context: SkillContext) -> SkillResult:
        provider = get_llm_provider()
        table_type = context.extra.get("table_type", "price")
        project_info = context.tender_info
        requirements = _normalize_requirements(project_info.get("requirements"))

        if table_type == "deviation":
            req_text = "\n".join(f"- {r}" for r in requirements[:20])
            base_prompt = f"""生成技术/商务偏离表。

项目名称：{project_info.get('project_name', '')}

招标要求：
{req_text or '- 按招标文件要求逐项响应'}

输出Markdown表格：
| 序号 | 招标要求 | 投标响应 | 偏离情况 | 说明 |
|------|----------|----------|----------|------|

偏离情况仅可为：无偏离/正偏离/负偏离。
"""
        elif table_type == "price":
            base_prompt = f"""生成投标报价表。

项目名称：{project_info.get('project_name', '')}
招标编号：{project_info.get('tender_no', '')}

要求：
1. 分项报价
2. 税率和税金
3. 总报价
4. 金额口径一致（含税或不含税不得混用）
"""
        else:
            table_name = context.extra.get("table_name", "通用表格")
            base_prompt = f"""生成{table_name}。

项目名称：{project_info.get('project_name', '')}
请保留表头语义与顺序，缺失数据标记待补充。
"""

        prompt = _compose_prompt(base_prompt, context, "table")
        response = await provider.chat(
            messages=[LLMMessage(role="user", content=prompt)],
            temperature=0.2,
        )

        return SkillResult(
            success=True,
            skill_id=self.skill_id,
            status=SkillStatus.SUCCESS,
            content=response.content,
            tokens_used=_get_usage_tokens(response),
            metadata={"table_type": table_type},
        )


class ResponseSkill(BaseSkill):
    """响应类Skill"""

    def __init__(self):
        super().__init__(
            SkillConfig(
                skill_id="skill_04_response",
                skill_name="响应类",
                skill_type=SkillType.RESPONSE,
                fill_method=FillMethod.POINT_RESPONSE,
                timeout_seconds=120,
                priority=40,
                description="根据招标要求逐条响应",
                enable_fallback=True,
                fallback_skill_id="skill_05_technical",
            )
        )

    async def _pre_check(self, context: SkillContext) -> None:
        requirements = _normalize_requirements(context.tender_info.get("requirements"))
        if not requirements:
            raise ValueError("缺少招标要求")

    async def _execute(self, context: SkillContext) -> SkillResult:
        provider = get_llm_provider()
        project_info = context.tender_info
        requirements = _normalize_requirements(project_info.get("requirements"))
        req_text = "\n".join(f"{i+1}. {r}" for i, r in enumerate(requirements[:30]))

        base_prompt = f"""请对以下招标要求逐条响应。

项目名称：{project_info.get('project_name', '')}

招标要求：
{req_text}

每条必须包含：
1. 招标要求原文
2. 投标响应
3. 偏离情况
4. 佐证或执行路径
"""
        prompt = _compose_prompt(base_prompt, context, "response")

        response = await provider.chat(
            messages=[LLMMessage(role="user", content=prompt)],
            temperature=0.2,
        )

        return SkillResult(
            success=True,
            skill_id=self.skill_id,
            status=SkillStatus.SUCCESS,
            content=response.content,
            tokens_used=_get_usage_tokens(response),
        )


class TechnicalSkill(BaseSkill):
    """技术方案类Skill"""

    def __init__(self):
        super().__init__(
            SkillConfig(
                skill_id="skill_05_technical",
                skill_name="技术方案",
                skill_type=SkillType.TECHNICAL,
                fill_method=FillMethod.GENERATE,
                timeout_seconds=180,
                priority=50,
                description="生成技术方案、施工组织设计等内容",
                enable_fallback=True,
                fallback_skill_id="skill_04_response",
            )
        )

    async def _pre_check(self, context: SkillContext) -> None:
        return None

    async def _execute(self, context: SkillContext) -> SkillResult:
        provider = get_llm_provider()
        chapter_type = context.extra.get("chapter_type", "technical")
        project_info = context.tender_info

        chapter_hint = "技术方案"
        if chapter_type == "construction":
            chapter_hint = "施工组织设计"
        elif chapter_type == "organization":
            chapter_hint = "项目管理组织结构"

        base_prompt = f"""生成{chapter_hint}章节。

项目名称：{project_info.get('project_name', '')}
预算：{project_info.get('budget', '')}
截止日期：{project_info.get('deadline', '')}

要求：
- 结构化小节输出
- 内容可执行、可验收
- 与前文承诺一致
"""
        prompt = _compose_prompt(base_prompt, context, "technical")

        response = await provider.chat(
            messages=[LLMMessage(role="user", content=prompt)],
            temperature=0.4,
        )

        return SkillResult(
            success=True,
            skill_id=self.skill_id,
            status=SkillStatus.SUCCESS,
            content=response.content,
            tokens_used=_get_usage_tokens(response),
            metadata={"chapter_type": chapter_type},
        )


class ServiceSkill(BaseSkill):
    """服务售后类Skill"""

    def __init__(self):
        super().__init__(
            SkillConfig(
                skill_id="skill_06_service",
                skill_name="服务售后",
                skill_type=SkillType.TECHNICAL,
                fill_method=FillMethod.GENERATE,
                timeout_seconds=120,
                priority=55,
                description="生成服务与售后章节",
                enable_fallback=True,
                fallback_skill_id="skill_05_technical",
            )
        )

    async def _pre_check(self, context: SkillContext) -> None:
        return None

    async def _execute(self, context: SkillContext) -> SkillResult:
        provider = get_llm_provider()
        project_info = context.tender_info

        base_prompt = f"""生成服务售后章节。

项目名称：{project_info.get('project_name', '')}
要求覆盖：服务范围、流程、SLA、保障机制、人员安排。
响应时间与修复时限需量化。
"""
        prompt = _compose_prompt(base_prompt, context, "service")
        response = await provider.chat(messages=[LLMMessage(role="user", content=prompt)], temperature=0.3)

        return SkillResult(
            success=True,
            skill_id=self.skill_id,
            status=SkillStatus.SUCCESS,
            content=response.content,
            tokens_used=_get_usage_tokens(response),
        )


class MaterialSkill(BaseSkill):
    """材料类Skill"""

    def __init__(self):
        super().__init__(
            SkillConfig(
                skill_id="skill_07_material",
                skill_name="材料清单",
                skill_type=SkillType.TECHNICAL,
                fill_method=FillMethod.GENERATE,
                timeout_seconds=90,
                priority=60,
                description="生成材料清单与补件说明",
                enable_fallback=True,
                fallback_skill_id="skill_05_technical",
            )
        )

    async def _pre_check(self, context: SkillContext) -> None:
        return None

    async def _execute(self, context: SkillContext) -> SkillResult:
        provider = get_llm_provider()
        project_info = context.tender_info

        base_prompt = f"""生成投标材料清单章节。

项目名称：{project_info.get('project_name', '')}
要求输出每项材料的：名称、类别、是否必需、格式、截止说明、备注。
缺失项必须标记“待补充”。
"""
        prompt = _compose_prompt(base_prompt, context, "material")
        response = await provider.chat(messages=[LLMMessage(role="user", content=prompt)], temperature=0.2)

        return SkillResult(
            success=True,
            skill_id=self.skill_id,
            status=SkillStatus.SUCCESS,
            content=response.content,
            tokens_used=_get_usage_tokens(response),
        )


class TemplateSlotExtractSkill(BaseSkill):
    """模板与空位抽取 Skill"""

    def __init__(self):
        super().__init__(
            SkillConfig(
                skill_id="skill_11_template_slots",
                skill_name="模板与空位抽取",
                skill_type=SkillType.ANALYZE,
                fill_method=FillMethod.ANALYZE,
                timeout_seconds=90,
                priority=18,
                description="按目录节点继承模板内容并识别空位",
            )
        )

    async def _pre_check(self, context: SkillContext) -> None:
        if not str((context.extra or {}).get("format_section_text") or "").strip():
            raise ValueError("缺少投标文件格式章节正文")
        if not (context.extra or {}).get("chapter_node"):
            raise ValueError("缺少章节节点")

    async def _execute(self, context: SkillContext) -> SkillResult:
        provider = get_llm_provider()
        node_window_text = str((context.extra or {}).get("node_window_text") or "").strip()
        format_section_text = (node_window_text or str((context.extra or {}).get("format_section_text") or ""))[:16000]
        chapter_node = (context.extra or {}).get("chapter_node") or {}
        chapter_title = str(chapter_node.get("title") or chapter_node.get("chapter") or "")
        chapter_uid = str(chapter_node.get("node_id") or chapter_node.get("chapter_uid") or "")
        chapter_type = str(chapter_node.get("chapter_type_suggestion") or chapter_node.get("type") or "other")
        node_type = str(chapter_node.get("node_type") or "leaf")

        base_prompt = f"""你要从“投标文件格式”章节中，为指定目录节点抽取模板正文和待填空位。

目标节点：
{json.dumps(chapter_node, ensure_ascii=False)}

该节点对应的正文窗口：
{format_section_text}

输出 JSON：
{{
  "template_record": {{
    "template_id": "template_{chapter_uid}",
    "chapter_uid": "{chapter_uid}",
    "chapter": "{chapter_title}",
    "title": "{chapter_title}",
    "content": "",
    "source_span": {{
      "anchor_title": "{chapter_title}",
      "strategy": "skill_template_extract"
    }}
  }},
  "slot_list": [
    {{
      "slot_id": "slot_001",
      "chapter_uid": "{chapter_uid}",
      "chapter": "{chapter_title}",
      "label": "[待填项]",
      "type": "placeholder",
      "required": true,
      "description": "模板中的待填写字段"
    }}
  ]
}}

规则：
1) 若该节点是“组节点/父节点”（node_type={node_type}），且本身没有正文模板，可返回空模板与空 slot_list；
2) 若该节点有明确模板正文，必须尽可能完整继承原文，不要摘要化；
3) 对声明/表格/响应类节点，优先严格保留模板原文和空位；
4) 对无明确模板但应创作的叶子节点，可返回空模板，并生成一个 type=llm_generate 的 slot；
5) 若正文窗口里已经出现了该节点标题后的完整模板，必须优先继承该模板，不要跳到其他节点；
6) 不要输出解释，只输出 JSON。
"""
        prompt = _compose_prompt(base_prompt, context, chapter_type if chapter_type in {"declaration", "table", "response", "technical", "service", "material"} else "directory")
        response = await provider.chat(
            messages=[LLMMessage(role="user", content=prompt)],
            temperature=0.1,
            max_tokens=2200,
        )
        parsed = _extract_json_from_text(response.content)
        if not isinstance(parsed, dict):
            parsed = {"template_record": None, "slot_list": []}

        return SkillResult(
            success=True,
            skill_id=self.skill_id,
            status=SkillStatus.SUCCESS,
            content=json.dumps(parsed, ensure_ascii=False),
            tokens_used=_get_usage_tokens(response),
            metadata={"type": "template_slots", "chapter_uid": chapter_uid},
        )


class AnalyzeSkill(BaseSkill):
    """分析类Skill"""

    def __init__(self):
        super().__init__(
            SkillConfig(
                skill_id="skill_10_analyze",
                skill_name="分析类",
                skill_type=SkillType.ANALYZE,
                fill_method=FillMethod.ANALYZE,
                timeout_seconds=180,
                priority=5,
                description="分析招标书、提取关键信息",
            )
        )

    async def _pre_check(self, context: SkillContext) -> None:
        if not context.extra.get("document_content"):
            raise ValueError("缺少文档内容")

    async def _execute(self, context: SkillContext) -> SkillResult:
        mode = str((context.extra or {}).get("analyze_mode") or "full_scan")
        if mode == "targeted_extract":
            return await self._execute_targeted(context)
        return await self._execute_full_scan(context)

    async def _execute_full_scan(self, context: SkillContext) -> SkillResult:
        provider = get_llm_provider()
        doc_content = str(context.extra.get("document_content", ""))
        max_length = 8000
        segments = [doc_content[i : i + max_length] for i in range(0, len(doc_content), max_length)] or [""]

        all_results: list[dict] = []
        for i, segment in enumerate(segments, 1):
            base_prompt = f"""请分析以下招标书内容并返回JSON。

部分：{i}/{len(segments)}
内容：
{segment}

JSON字段要求：
{{
  "project_name": "",
  "tender_no": "",
  "budget": null,
  "timeline": "",
  "requirements": [],
  "qualifications": [],
  "scoring_criteria": [],
  "keywords": [],
  "bid_directory_framework": [],
  "format_templates": [],
  "slot_list": [],
  "original_template_fragments": [],
  "parse_profile": {{
    "project_basic_info": {{
      "project_name": {{"value": null, "evidence": null}},
      "project_no": {{"value": null, "evidence": null}},
      "project_location": {{"value": null, "evidence": null}},
      "tender_method": {{"value": null, "evidence": null}},
      "funding_source_and_status": {{"value": null, "evidence": null}},
      "bid_open_time": {{"value": null, "evidence": null}},
      "bid_deadline": {{"value": null, "evidence": null}},
      "bid_open_location": {{"value": null, "evidence": null}},
      "bid_submission_location": {{"value": null, "evidence": null}}
    }},
    "tender_org_info": {{
      "tenderer_name": {{"value": null, "evidence": null}},
      "tenderer_address": {{"value": null, "evidence": null}},
      "tenderer_contact": {{"value": null, "evidence": null}},
      "agency_name": {{"value": null, "evidence": null}},
      "agency_address": {{"value": null, "evidence": null}},
      "agency_contact": {{"value": null, "evidence": null}},
      "bid_bond_amount": {{"value": null, "evidence": null}},
      "agency_fee": {{"value": null, "evidence": null}}
    }},
    "registration_info": {{
      "registration_deadline": {{"value": null, "evidence": null}},
      "registration_requirements": {{"value": null, "evidence": null}}
    }},
    "qualification_and_rejection": {{
      "bidder_qualification_requirements": [],
      "deviation_requirements": [],
      "rejection_conditions": []
    }},
    "pricing_and_business_terms": {{
      "pricing_requirements": [],
      "business_terms": []
    }},
    "bid_document_composition": {{
      "composition_form": {{"value": null, "evidence": null}},
      "has_bid_directory_or_chapter_template": {{"value": false, "evidence": null}},
      "format_chapter_location": {{"value": null, "evidence": null}}
    }},
    "evaluation_requirements": {{
      "scoring_summary": []
    }},
    "signature_seal_and_packaging": {{
      "signature_and_seal_requirements": [],
      "packaging_and_sealing_requirements": []
    }}
  }}
}}

要求：
1) 严禁虚构，缺失就填 null/[]；
2) evidence 字段尽量放原文片段（不超过120字）；
3) bid_directory_framework 优先继承招标书原目录，不要自拟；
4) format_templates 尽量保留模板原句。
"""
            prompt = _compose_prompt(base_prompt, context, "directory")
            response = await provider.chat(
                messages=[LLMMessage(role="user", content=prompt)],
                temperature=0.2,
                max_tokens=1200,
            )

            try:
                parsed = _extract_json_from_text(response.content)
                if isinstance(parsed, dict):
                    all_results.append(parsed)
            except Exception:
                all_results.append({"raw_content": response.content})

        merged = self._merge_results(all_results)

        return SkillResult(
            success=True,
            skill_id=self.skill_id,
            status=SkillStatus.SUCCESS,
            content=json.dumps(merged, ensure_ascii=False),
            tokens_used=0,
            metadata={"segments": len(segments), "type": "tender_analysis"},
        )

    async def _execute_targeted(self, context: SkillContext) -> SkillResult:
        """
        定向补抽模式：由上层路由器指定任务，仅补齐缺失字段，避免全量重算。
        """
        provider = get_llm_provider()
        doc_content = str(context.extra.get("document_content", ""))[:120000]
        target_tasks = context.extra.get("target_tasks") or []
        current_profile = context.extra.get("current_profile") or {}

        base_prompt = f"""你是招标文件信息抽取专家。请根据“待补任务”仅返回缺失字段补丁(JSON)。

待补任务：
{json.dumps(target_tasks, ensure_ascii=False)}

当前已抽取的 parse_profile（可能不完整）：
{json.dumps(current_profile, ensure_ascii=False)[:12000]}

招标书内容：
{doc_content}

输出要求（仅JSON，不要解释）：
{{
  "parse_profile_patch": {{
    "project_basic_info": {{}},
    "tender_org_info": {{}},
    "registration_info": {{}},
    "qualification_and_rejection": {{}},
    "pricing_and_business_terms": {{}},
    "bid_document_composition": {{}},
    "evaluation_requirements": {{}},
    "signature_seal_and_packaging": {{}}
  }},
  "requirements": [],
  "scoring_criteria": []
}}

规则：
1) 严禁虚构，缺失字段保持空对象或空数组；
2) 仅返回补丁字段，不要重写全部；
3) value/evidence 结构保持一致；
4) 重点补齐“公告中的递交截止/报名信息”和“投标文件格式章节位置”。
"""
        prompt = _compose_prompt(base_prompt, context, "directory")
        response = await provider.chat(
            messages=[LLMMessage(role="user", content=prompt)],
            temperature=0.1,
            max_tokens=1400,
        )

        parsed = _extract_json_from_text(response.content)
        if not isinstance(parsed, dict):
            parsed = {"parse_profile_patch": {}}

        return SkillResult(
            success=True,
            skill_id=self.skill_id,
            status=SkillStatus.SUCCESS,
            content=json.dumps(parsed, ensure_ascii=False),
            tokens_used=_get_usage_tokens(response),
            metadata={"mode": "targeted_extract", "task_count": len(target_tasks)},
        )

    def _merge_results(self, results: list[dict]) -> dict:
        merged: dict[str, Any] = {
            "project_name": "",
            "tender_no": "",
            "budget": None,
            "timeline": "",
            "requirements": [],
            "qualifications": [],
            "scoring_criteria": [],
            "keywords": [],
            "bid_directory_framework": [],
            "format_templates": [],
            "slot_list": [],
            "original_template_fragments": [],
            "scoring_table_detail": [],
            "parse_profile": {},
        }

        for result in results:
            if result.get("project_name"):
                merged["project_name"] = result["project_name"]
            if result.get("tender_no"):
                merged["tender_no"] = result["tender_no"]
            if result.get("budget") not in (None, ""):
                merged["budget"] = result.get("budget")
            if result.get("timeline"):
                merged["timeline"] = result["timeline"]

            for key in [
                "requirements",
                "qualifications",
                "keywords",
                "bid_directory_framework",
                "format_templates",
                "slot_list",
                "original_template_fragments",
                "scoring_table_detail",
            ]:
                value = result.get(key)
                if isinstance(value, list):
                    merged[key].extend(value)

            parse_profile = result.get("parse_profile")
            if isinstance(parse_profile, dict) and parse_profile:
                merged["parse_profile"] = self._merge_parse_profile(merged.get("parse_profile") or {}, parse_profile)

            score_val = result.get("scoring_criteria")
            if isinstance(score_val, list):
                merged["scoring_criteria"].extend(score_val)
            elif isinstance(score_val, dict):
                merged["scoring_criteria"].append(score_val)

        # 去重（仅对字符串列表）
        for key in ["requirements", "qualifications", "keywords"]:
            seen: set[str] = set()
            uniq: list[str] = []
            for item in merged[key]:
                text = str(item).strip()
                if text and text not in seen:
                    seen.add(text)
                    uniq.append(text)
            merged[key] = uniq

        return merged

    def _merge_parse_profile(self, base: dict, incoming: dict) -> dict:
        """
        递归合并 parse_profile：
        - dict 递归合并
        - list 追加去重
        - 标量保留已有值，缺失时补入
        """
        result = dict(base or {})
        for k, v in (incoming or {}).items():
            old = result.get(k)
            if isinstance(old, dict) and isinstance(v, dict):
                result[k] = self._merge_parse_profile(old, v)
                continue
            if isinstance(v, list):
                current = old if isinstance(old, list) else []
                merged_list = [*current]
                for item in v:
                    if item not in merged_list:
                        merged_list.append(item)
                result[k] = merged_list
                continue
            if old in (None, "", [], {}):
                result[k] = v
            elif isinstance(old, dict) and isinstance(v, dict):
                result[k] = self._merge_parse_profile(old, v)
            else:
                result[k] = old
        return result


# Skill注册函数

def register_all_skills() -> None:
    """注册所有Skill到注册中心"""

    skills = [
        CoverTOCSkill(),
        DirectoryStructureSkill(),
        DeclarationSkill(),
        TableSkill(),
        ResponseSkill(),
        TechnicalSkill(),
        ServiceSkill(),
        MaterialSkill(),
        TemplateSlotExtractSkill(),
        AnalyzeSkill(),
    ]

    for skill in skills:
        SkillRegistry.register(skill)

    logger.info("已注册 %s 个Skill", len(skills))
