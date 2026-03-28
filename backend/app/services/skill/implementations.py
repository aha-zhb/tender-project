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
from .loader import SkillManifest, SkillRuleLoader
from ..llm.base import LLMMessage
from ..llm.factory import get_llm_provider
from ..parse_runtime import load_parse_skill_assets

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


def _load_skill_rule_text(chapter_type: str, skill_id: str | None = None) -> str:
    rule = _rule_loader.load_by_skill_id(skill_id) if skill_id else _rule_loader.load_by_chapter_type(chapter_type)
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


def _compose_prompt(base_prompt: str, context: SkillContext, chapter_type: str, skill_id: str | None = None) -> str:
    context_prompt = (context.extra or {}).get("four_zone_context", "")
    req_text = (context.extra or {}).get("requirements_text", "")
    core_rules = (context.extra or {}).get("core_rules") or _load_core_rules_text()
    skill_rule_text = _load_skill_rule_text(chapter_type, skill_id=skill_id)
    strategy_guidance = (context.extra or {}).get("strategy_guidance", "")
    execution_profile = (context.extra or {}).get("execution_profile", "")

    parts = [base_prompt.strip()]
    if execution_profile:
        parts.append("【执行策略】\n" + execution_profile)
    if strategy_guidance:
        parts.append("【资产策略指导】\n" + strategy_guidance)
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


def _map_skill_type(value: str) -> SkillType:
    mapping = {
        "COVER_TOC": SkillType.COVER_TOC,
        "DECLARATION": SkillType.DECLARATION,
        "TABLE": SkillType.TABLE,
        "RESPONSE": SkillType.RESPONSE,
        "TECHNICAL": SkillType.TECHNICAL,
        "ANALYZE": SkillType.ANALYZE,
    }
    return mapping.get((value or "").upper(), SkillType.TECHNICAL)


def _map_fill_method(value: str) -> FillMethod:
    mapping = {
        "AUTO_GENERATE": FillMethod.AUTO_GENERATE,
        "TEMPLATE_ENFORCER": FillMethod.TEMPLATE_ENFORCER,
        "TEMPLATE_STRUCTURE": FillMethod.TEMPLATE_STRUCTURE,
        "POINT_RESPONSE": FillMethod.POINT_RESPONSE,
        "GENERATE": FillMethod.GENERATE,
        "ANALYZE": FillMethod.ANALYZE,
        "EXTRACT_STRUCTURE": FillMethod.ANALYZE,
        "MATERIAL_REFERENCE": FillMethod.GENERATE,
        "FORMAT_ENFORCE": FillMethod.GENERATE,
    }
    return mapping.get((value or "").upper(), FillMethod.GENERATE)


def _build_config_from_manifest(manifest: SkillManifest) -> SkillConfig:
    return SkillConfig(
        skill_id=manifest.skill_id,
        skill_name=manifest.name,
        skill_type=_map_skill_type(manifest.skill_type),
        fill_method=_map_fill_method(manifest.fill_method),
        timeout_seconds=manifest.timeout_seconds,
        enable_fallback=manifest.enable_fallback,
        fallback_skill_id=manifest.fallback_skill_id,
        priority=manifest.priority,
        description=manifest.description,
    )


def _safe_json(value: Any, max_chars: int = 8000) -> str:
    try:
        text = json.dumps(value, ensure_ascii=False, indent=2)
    except Exception:
        text = str(value)
    if len(text) > max_chars:
        text = text[:max_chars].rstrip() + "\n..."
    return text


def _build_generation_payload(context: SkillContext) -> dict[str, Any]:
    extra = dict(context.extra or {})
    payload = {
        "chapter_title": extra.get("chapter_title"),
        "chapter_type": extra.get("chapter_type"),
        "table_type": extra.get("table_type"),
        "tender_info": context.tender_info,
        "template_content": context.template_content,
        "requirements_text": extra.get("requirements_text"),
        "execution_profile": extra.get("execution_profile"),
        "recommended_genes": extra.get("recommended_genes"),
        "recommended_capsules": extra.get("recommended_capsules"),
        "loop_feedback": extra.get("loop_feedback"),
        "chapter": extra.get("chapter"),
    }
    return {k: v for k, v in payload.items() if v not in (None, "", [], {})}


class ManifestDrivenGenerationSkill(BaseSkill):
    """由外部 Skill 资产驱动的章节生成 Skill。"""

    def __init__(self, manifest: SkillManifest):
        self.manifest = manifest
        super().__init__(_build_config_from_manifest(manifest))

    async def _pre_check(self, context: SkillContext) -> None:
        return None

    async def _execute(self, context: SkillContext) -> SkillResult:
        provider = get_llm_provider()
        payload = _build_generation_payload(context)
        base_prompt = (
            f"你正在执行独立业务技能：{self.manifest.name}\n\n"
            f"技能描述：{self.manifest.description or self.manifest.name}\n\n"
            f"请严格依据该 SKILL 资产规则与输入数据完成当前任务。\n"
            f"输入数据如下（JSON）：\n{_safe_json(payload, max_chars=12000)}"
        )
        if self.manifest.output_mode == "json":
            base_prompt += "\n\n仅输出合法 JSON，不要输出解释、Markdown 或代码块。"
        prompt = _compose_prompt(
            base_prompt,
            context,
            (context.extra or {}).get("chapter_type") or (self.manifest.chapter_types[0] if self.manifest.chapter_types else "technical"),
            skill_id=self.skill_id,
        )
        response = await provider.chat(
            messages=[LLMMessage(role="user", content=prompt)],
            temperature=0.2 if self.manifest.output_mode == "json" else 0.3,
            max_tokens=2200 if self.manifest.output_mode == "json" else None,
        )
        content = response.content
        if self.manifest.output_mode == "json":
            content = json.dumps(_extract_json_from_text(response.content), ensure_ascii=False)
        return SkillResult(
            success=True,
            skill_id=self.skill_id,
            status=SkillStatus.SUCCESS,
            content=content,
            tokens_used=_get_usage_tokens(response),
            metadata={"runtime_mode": self.manifest.runtime_mode, "asset_path": self.manifest.path},
        )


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

    def __init__(self, manifest: SkillManifest):
        self.delegate = ManifestDrivenGenerationSkill(manifest)
        super().__init__(self.delegate.config)

    async def _pre_check(self, context: SkillContext) -> None:
        return await self.delegate._pre_check(context)

    async def _execute(self, context: SkillContext) -> SkillResult:
        return await self.delegate._execute(context)


class DirectoryStructureSkill(BaseSkill):
    """目录生成 Skill"""

    def __init__(self, manifest: SkillManifest):
        self.manifest = manifest
        super().__init__(_build_config_from_manifest(manifest))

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
      "chapter_type_suggestion": "other",
      "source_text": "一、商务文件",
      "anchor_hint": "格式章节中的原文标题"
    }},
    {{
      "node_id": "node_001_001",
      "parent_id": "node_001",
      "level": 2,
      "title": "（一）投标函（第一个信封）",
      "node_type": "leaf",
      "chapter_type_suggestion": "declaration",
      "source_text": "（一）投标函（第一个信封）",
      "anchor_hint": "该节点标题后的模板正文紧邻出现"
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
5) 对每个节点尽量输出 `source_text`，作为该标题在原文中的锚点文本；
6) `anchor_hint` 用于简短说明该节点在原文中的定位特征，便于后续阶段复用；
7) `directory_tree` 里的每个元素只能包含：node_id,parent_id,level,title,node_type,chapter_type_suggestion,source_text,anchor_hint；
6) 不要在 title 中改写原文，不要补充解释，不要输出 markdown，不要输出代码块；
8) `source_text` 应尽量来自原文，不要改写，不要跨节点拼接；
9) 只输出合法 JSON，禁止尾逗号，禁止注释。
"""
        prompt = _compose_prompt(base_prompt, context, "directory", skill_id=self.skill_id)
        logger.info(
            f"[{self.skill_id}] provider.chat started: model={provider.model} "
            f"prompt_length={len(prompt)} format_heading={format_heading!r} "
            f"directory_listing_length={len(directory_listing_text)} scoring_count={len(scoring)}"
        )
        response = await provider.chat(
            messages=[LLMMessage(role="user", content=prompt)],
            temperature=0.1,
            max_tokens=3000,
        )
        logger.info(
            f"[{self.skill_id}] provider.chat returned: finish_reason={response.finish_reason!r} "
            f"usage={response.usage or {}} content_length={len(response.content or '')}"
        )
        parsed = _extract_json_from_text(response.content)
        logger.info(
            f"[{self.skill_id}] json extraction completed: parsed_type={type(parsed).__name__} "
            f"directory_tree_count={len((parsed or {}).get('directory_tree') or []) if isinstance(parsed, dict) else 0}"
        )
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

    def __init__(self, manifest: SkillManifest):
        self.delegate = ManifestDrivenGenerationSkill(manifest)
        super().__init__(self.delegate.config)

    async def _pre_check(self, context: SkillContext) -> None:
        return await self.delegate._pre_check(context)

    async def _execute(self, context: SkillContext) -> SkillResult:
        return await self.delegate._execute(context)


class TableSkill(BaseSkill):
    """表格类Skill"""

    def __init__(self, manifest: SkillManifest):
        self.delegate = ManifestDrivenGenerationSkill(manifest)
        super().__init__(self.delegate.config)

    async def _pre_check(self, context: SkillContext) -> None:
        return await self.delegate._pre_check(context)

    async def _execute(self, context: SkillContext) -> SkillResult:
        return await self.delegate._execute(context)


class ResponseSkill(BaseSkill):
    """响应类Skill"""

    def __init__(self, manifest: SkillManifest):
        self.delegate = ManifestDrivenGenerationSkill(manifest)
        super().__init__(self.delegate.config)

    async def _pre_check(self, context: SkillContext) -> None:
        return await self.delegate._pre_check(context)

    async def _execute(self, context: SkillContext) -> SkillResult:
        return await self.delegate._execute(context)


class TechnicalSkill(BaseSkill):
    """技术方案类Skill"""

    def __init__(self, manifest: SkillManifest):
        self.delegate = ManifestDrivenGenerationSkill(manifest)
        super().__init__(self.delegate.config)

    async def _pre_check(self, context: SkillContext) -> None:
        return await self.delegate._pre_check(context)

    async def _execute(self, context: SkillContext) -> SkillResult:
        return await self.delegate._execute(context)


class ServiceSkill(BaseSkill):
    """服务售后类Skill"""

    def __init__(self, manifest: SkillManifest):
        self.delegate = ManifestDrivenGenerationSkill(manifest)
        super().__init__(self.delegate.config)

    async def _pre_check(self, context: SkillContext) -> None:
        return await self.delegate._pre_check(context)

    async def _execute(self, context: SkillContext) -> SkillResult:
        return await self.delegate._execute(context)


class MaterialSkill(BaseSkill):
    """材料类Skill"""

    def __init__(self, manifest: SkillManifest):
        self.delegate = ManifestDrivenGenerationSkill(manifest)
        super().__init__(self.delegate.config)

    async def _pre_check(self, context: SkillContext) -> None:
        return await self.delegate._pre_check(context)

    async def _execute(self, context: SkillContext) -> SkillResult:
        return await self.delegate._execute(context)


class TemplateSlotExtractSkill(BaseSkill):
    """模板与空位抽取 Skill"""

    def __init__(self, manifest: SkillManifest):
        self.manifest = manifest
        super().__init__(_build_config_from_manifest(manifest))

    async def _pre_check(self, context: SkillContext) -> None:
        if not str((context.extra or {}).get("format_section_text") or "").strip():
            raise ValueError("缺少投标文件格式章节正文")
        if not (context.extra or {}).get("chapter_node"):
            raise ValueError("缺少章节节点")

    async def _execute(self, context: SkillContext) -> SkillResult:
        provider = get_llm_provider()
        node_window_text = str((context.extra or {}).get("node_window_text") or "").strip()
        format_section_text = (node_window_text or str((context.extra or {}).get("format_section_text") or ""))[:7000]
        chapter_node = (context.extra or {}).get("chapter_node") or {}
        chapter_title = str(chapter_node.get("title") or chapter_node.get("chapter") or "")
        chapter_uid = str(chapter_node.get("node_id") or chapter_node.get("chapter_uid") or "")
        chapter_type = str(chapter_node.get("chapter_type_suggestion") or chapter_node.get("type") or "other")
        node_type = str(chapter_node.get("node_type") or "leaf")
        requirements_text = str((context.extra or {}).get("requirements_text") or "").strip()[:2500]
        upstream_framework_context = (context.extra or {}).get("upstream_framework_context") or {}

        base_prompt = f"""你要从“投标文件格式”章节中，为指定目录节点一次性抽取模板正文、待填空位、待补材料，以及表格类节点的结构保真结果。

目标节点：
{json.dumps(chapter_node, ensure_ascii=False)}

节点锚点信息：
{json.dumps(upstream_framework_context, ensure_ascii=False)[:2000]}

该节点对应的正文窗口：
{format_section_text}

关键要求（可选）：
{requirements_text}

输出 JSON：
{{
  "template_record": {{
    "template_id": "template_{chapter_uid}",
    "chapter_uid": "{chapter_uid}",
    "chapter": "{chapter_title}",
    "title": "{chapter_title}",
    "content": "",
    "table_rows": [],
    "table_html": "",
    "visual_fidelity": "high|medium|low",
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
  ],
  "material_items": [
    {{
      "category": "{chapter_title}",
      "name": "待补材料名称",
      "description": "材料用途或备注来源",
      "is_required": true,
      "material_type": "attachment",
      "status": "pending",
      "source_evidence": "原文证据"
    }}
  ],
  "evidence": {{
    "template_hit": "模板命中依据",
    "slot_basis": "空位提取依据",
    "material_basis": "材料提取依据"
  }},
  "warnings": [
    "若有不确定性，在此说明"
  ]
}}

规则：
1) 若该节点是“组节点/父节点”（node_type={node_type}），且本身没有正文模板，可返回空模板与空 slot_list；
2) 若该节点有明确模板正文，必须尽可能完整继承原文，不要摘要化；
3) 对声明/表格/响应类节点，优先严格保留模板原文和空位；
4) 表格类节点除 `content` 外，必须尽量输出 `table_rows`；`table_html` 在过长时可留空，但 `table_rows` 必须尽量完整；
5) 若窗口内能确定表格字段关系，但无法完全恢复样式，也必须尽量恢复行列结构；
6) 若备注/注释/附注中出现“应附/须附/扫描件/证明材料/证书/合同/身份证”等要求，必须抽成 `material_items`；
7) 对无明确模板但应创作的叶子节点，可返回空模板，并生成一个 type=llm_generate 的 slot；
8) 若正文窗口里已经出现了该节点标题后的完整模板，必须优先继承该模板，不要跳到其他节点；
9) 若无法确定该节点模板边界，宁可返回空并在 `warnings` 中说明，不要串到其他节点；
10) 不要输出解释，只输出 JSON。
"""
        prompt = _compose_prompt(
            base_prompt,
            context,
            chapter_type if chapter_type in {"declaration", "table", "response", "technical", "service", "material"} else "directory",
            skill_id=self.skill_id,
        )
        response = await provider.chat(
            messages=[LLMMessage(role="user", content=prompt)],
            temperature=0.1,
            max_tokens=2200,
        )
        parsed = _extract_json_from_text(response.content)
        if not isinstance(parsed, dict):
            parsed = {}

        should_retry_compact = (
            getattr(response, "finish_reason", None) == "length"
            or not parsed
            or not any(key in parsed for key in ("template_record", "slot_list", "material_items"))
        )
        if should_retry_compact:
            compact_prompt = f"""上一次输出过长或 JSON 不完整。请针对同一节点重新输出更紧凑的 JSON，禁止解释。

目标节点：
{json.dumps(chapter_node, ensure_ascii=False)}

正文窗口：
{format_section_text}

紧凑输出要求：
1) `template_record.content` 尽量完整保留；
2) 表格类节点优先保证 `table_rows`，`table_html` 可为空字符串；
3) `slot_list` 只保留必要字段：slot_id, chapter_uid, chapter, label, type, required, description；
4) `description` 必须简短，不超过 18 个字；
5) `material_items` 只保留必要字段：category, name, description, is_required, material_type, status, source_evidence；
6) `warnings` 最多 3 条；
7) 只输出一个合法 JSON 对象，禁止 markdown，禁止代码块，禁止省略大括号。

输出 JSON 结构：
{{
  "template_record": {{
    "template_id": "template_{chapter_uid}",
    "chapter_uid": "{chapter_uid}",
    "chapter": "{chapter_title}",
    "title": "{chapter_title}",
    "content": "",
    "table_rows": [],
    "table_html": "",
    "visual_fidelity": "high|medium|low",
    "source_span": {{
      "anchor_title": "{chapter_title}",
      "strategy": "skill_template_extract"
    }}
  }},
  "slot_list": [],
  "material_items": [],
  "evidence": {{}},
  "warnings": []
}}
"""
            compact_response = await provider.chat(
                messages=[LLMMessage(role="user", content=compact_prompt)],
                temperature=0,
                max_tokens=3200,
            )
            compact_parsed = _extract_json_from_text(compact_response.content)
            if isinstance(compact_parsed, dict) and compact_parsed:
                response = compact_response
                parsed = compact_parsed

        if not isinstance(parsed, dict) or not parsed:
            parsed = {"template_record": None, "slot_list": [], "material_items": [], "evidence": {}, "warnings": []}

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

    def __init__(self, manifest: SkillManifest):
        self.manifest = manifest
        super().__init__(_build_config_from_manifest(manifest))

    async def _pre_check(self, context: SkillContext) -> None:
        if not context.extra.get("document_content"):
            raise ValueError("缺少文档内容")

    async def _execute(self, context: SkillContext) -> SkillResult:
        return await self._execute_full_scan(context)

    async def _execute_full_scan(self, context: SkillContext) -> SkillResult:
        provider = get_llm_provider()
        assets = load_parse_skill_assets()
        document_windows = (context.extra or {}).get("document_windows") or {}
        output_schema = (context.extra or {}).get("parse_output_schema") or assets.output_schema
        output_examples = (context.extra or {}).get("parse_output_examples") or assets.output_examples
        head = str(document_windows.get("head") or "")
        middle = str(document_windows.get("middle") or "")
        tail = str(document_windows.get("tail") or "")
        text_length = int(document_windows.get("text_length") or len(str(context.extra.get("document_content", ""))))

        base_prompt = f"""你正在执行正式的 01_parse 解析技能。

任务目标：
1. 先理解字段语义，再判断证据；
2. 直接根据招标书文本窗口提取结构化结果；
3. 严格按 schema 输出完整 JSON；
4. 严禁虚构。

文档总长度：
{text_length}

文档头部窗口（head）：
{head}

文档中部窗口（middle）：
{middle}

文档尾部窗口（tail）：
{tail}

必须满足的输出 schema（JSON）：
{_safe_json(output_schema, max_chars=12000)}

输出示例（JSON）：
{_safe_json(output_examples, max_chars=6000)}

执行规则：
1) 先依据字段描述理解字段含义，再从 3 个文本窗口中寻找证据；
2) `project_name`、`bid_deadline`、`has_bid_directory_or_chapter_template`、`format_chapter_location` 是关键字段，若证据较强必须尽量识别；
3) `has_bid_directory_or_chapter_template` 必须明确返回 true 或 false；
4) `rejection_conditions` 只能保留带“否决/无效/不予受理/拒绝”后果语义的条件句，禁止收录章节标题、前附表、项目基础信息；
5) key_requirements 需要去重并按主题分组；
6) scoring_criteria 只保留可作为后续评分理解依据的内容；
7) 本阶段不要输出目录、模板、空位、原始模板片段等后续阶段字段；
8) 仅输出合法 JSON，不要解释，不要 markdown，不要代码块。
"""
        prompt = _compose_prompt(base_prompt, context, "directory", skill_id=self.skill_id)
        logger.info(
            f"[{self.skill_id}] full_scan started: model={provider.model} prompt_length={len(prompt)} "
            f"text_length={text_length} head_length={len(head)} middle_length={len(middle)} tail_length={len(tail)}"
        )
        response = await provider.chat(
            messages=[LLMMessage(role="user", content=prompt)],
            temperature=0.1,
            max_tokens=4000,
        )
        logger.info(
            f"[{self.skill_id}] full_scan returned: finish_reason={response.finish_reason!r} "
            f"usage={response.usage or {}} content_length={len(response.content or '')}"
        )

        merged = _extract_json_from_text(response.content)
        if not isinstance(merged, dict):
            merged = {}
        logger.info(
            f"[{self.skill_id}] full_scan parsed: top_keys={sorted(list(merged.keys())) if merged else []}"
        )

        return SkillResult(
            success=True,
            skill_id=self.skill_id,
            status=SkillStatus.SUCCESS,
            content=json.dumps(merged, ensure_ascii=False),
            tokens_used=_get_usage_tokens(response),
            metadata={"type": "tender_analysis", "windowed": True},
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
    skills: list[BaseSkill] = []
    for manifest in _rule_loader.list_manifests():
        if manifest.runtime_mode == "cover_toc_generate":
            skills.append(CoverTOCSkill(manifest))
        elif manifest.runtime_mode == "directory_extract":
            skills.append(DirectoryStructureSkill(manifest))
        elif manifest.runtime_mode == "analyze_document":
            skills.append(AnalyzeSkill(manifest))
        elif manifest.runtime_mode == "template_slot_extract":
            skills.append(TemplateSlotExtractSkill(manifest))
        elif manifest.runtime_mode == "chapter_generate":
            if manifest.skill_id == "skill_02_declaration":
                skills.append(DeclarationSkill(manifest))
            elif manifest.skill_id == "skill_03_table":
                skills.append(TableSkill(manifest))
            elif manifest.skill_id == "skill_04_response":
                skills.append(ResponseSkill(manifest))
            elif manifest.skill_id == "skill_05_technical":
                skills.append(TechnicalSkill(manifest))
            elif manifest.skill_id == "skill_06_service":
                skills.append(ServiceSkill(manifest))
            elif manifest.skill_id == "skill_07_material":
                skills.append(MaterialSkill(manifest))
            else:
                skills.append(ManifestDrivenGenerationSkill(manifest))

    for skill in skills:
        SkillRegistry.register(skill)

    logger.info("已注册 %s 个Skill", len(skills))
