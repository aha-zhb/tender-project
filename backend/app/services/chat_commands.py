"""
Chat command parsing and rerun planning utilities.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from .llm.base import LLMMessage, BaseLLMProvider
from .llm.factory import get_llm_provider
from .workflow.types import WorkflowStage


class ChatCommandParseResult(BaseModel):
    intent: str = "chat"
    mode: str = "chat"
    target_stage: Optional[str] = None
    chapter_ids: List[str] = Field(default_factory=list)
    chapter_titles: List[str] = Field(default_factory=list)
    chapter_ordinals: List[int] = Field(default_factory=list)
    preserve_upstream: bool = True
    preserve_user_edits: bool = True
    reason: Optional[str] = None
    user_visible_summary: str = ""
    confidence: float = 0.0
    raw_message: str = ""


class RerunExecutionPlan(BaseModel):
    executable: bool = False
    route: Optional[str] = None
    target_stage: Optional[str] = None
    chapter_ids: List[str] = Field(default_factory=list)
    chapter_titles: List[str] = Field(default_factory=list)
    matched_chapters: List[Dict[str, Any]] = Field(default_factory=list)
    summary: str = ""
    fallback_notice: Optional[str] = None
    blockers: List[str] = Field(default_factory=list)


_STAGE_ALIASES = {
    "parse": WorkflowStage.PARSE.value,
    "parse_tender": WorkflowStage.PARSE.value,
    "parse_tender_document": WorkflowStage.PARSE.value,
    "解析": WorkflowStage.PARSE.value,
    "解析招标书": WorkflowStage.PARSE.value,
    "analysis": WorkflowStage.PARSE.value,
    "framework": WorkflowStage.BUILD_FRAMEWORK.value,
    "build_framework": WorkflowStage.BUILD_FRAMEWORK.value,
    "目录": WorkflowStage.BUILD_FRAMEWORK.value,
    "框架": WorkflowStage.BUILD_FRAMEWORK.value,
    "投标书框架": WorkflowStage.BUILD_FRAMEWORK.value,
    "slot_material": WorkflowStage.BUILD_SLOTS_MATERIALS.value,
    "build_slots_materials": WorkflowStage.BUILD_SLOTS_MATERIALS.value,
    "待补充材料": WorkflowStage.BUILD_SLOTS_MATERIALS.value,
    "补充材料": WorkflowStage.BUILD_SLOTS_MATERIALS.value,
    "材料清单": WorkflowStage.BUILD_SLOTS_MATERIALS.value,
    "fill": WorkflowStage.FILL_SLOTS.value,
    "fill_slots": WorkflowStage.FILL_SLOTS.value,
    "生成": WorkflowStage.FILL_SLOTS.value,
    "章节生成": WorkflowStage.FILL_SLOTS.value,
    "format": WorkflowStage.FORMAT_ENFORCE.value,
    "format_enforce": WorkflowStage.FORMAT_ENFORCE.value,
    "格式": WorkflowStage.FORMAT_ENFORCE.value,
    "quality": WorkflowStage.QUALITY_CHECK.value,
    "quality_check": WorkflowStage.QUALITY_CHECK.value,
    "质检": WorkflowStage.QUALITY_CHECK.value,
    "检查": WorkflowStage.QUALITY_CHECK.value,
    "export": WorkflowStage.EXPORT.value,
    "最终投标书": WorkflowStage.EXPORT.value,
    "最终投标": WorkflowStage.EXPORT.value,
    "导出": WorkflowStage.EXPORT.value,
}

_RERUN_HINT_PATTERN = re.compile(r"(只)?(重跑|重新跑|重新生成|重生成|再跑一次|刷新一下|从.+开始重跑)")
_CHAPTER_ORDINAL_PATTERN = re.compile(r"第\s*([0-9零一二三四五六七八九十百两]+)\s*章")
_QUOTED_TITLE_PATTERN = re.compile(r"[\"“](.+?)[\"”]")


def build_chat_command_context(analysis: Optional[Any], latest_bid_version: Optional[Any]) -> Dict[str, Any]:
    chapter_candidates: List[Dict[str, str]] = []
    if latest_bid_version and isinstance(latest_bid_version.content, dict):
        for idx, chapter in enumerate(latest_bid_version.content.get("chapters") or [], 1):
            title = str(chapter.get("title") or "").strip()
            chapter_id = str(chapter.get("id") or chapter.get("chapter_uid") or "").strip()
            if title and chapter_id:
                chapter_candidates.append({"id": chapter_id, "title": title, "ordinal": str(idx)})
    elif analysis:
        for idx, chapter in enumerate((analysis.bid_directory_framework or []), 1):
            title = str(chapter.get("title") or chapter.get("chapter") or "").strip()
            chapter_id = str(chapter.get("chapter_uid") or chapter.get("id") or f"chapter_{idx:03d}").strip()
            if title and chapter_id:
                chapter_candidates.append({"id": chapter_id, "title": title, "ordinal": str(idx)})

    return {
        "available_stages": sorted(set(_STAGE_ALIASES.values())),
        "chapter_candidates": chapter_candidates[:50],
    }


def _normalize_stage(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    return _STAGE_ALIASES.get(str(value).strip().lower()) or _STAGE_ALIASES.get(str(value).strip())


def _normalize_title(value: str) -> str:
    return re.sub(r"[\s:：()（）【】\-_]", "", value or "").lower()


def _extract_json_object(content: str) -> Optional[Dict[str, Any]]:
    content = content.strip()
    if content.startswith("```"):
        match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", content, re.S)
        if match:
            content = match.group(1)
    start = content.find("{")
    end = content.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        return json.loads(content[start : end + 1])
    except json.JSONDecodeError:
        return None


def _cn_to_int(raw: str) -> Optional[int]:
    raw = raw.strip()
    if not raw:
        return None
    if raw.isdigit():
        return int(raw)
    mapping = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
    if raw == "十":
        return 10
    if "十" in raw:
        left, _, right = raw.partition("十")
        tens = mapping.get(left, 1 if left == "" else None)
        ones = mapping.get(right, 0 if right == "" else None)
        if tens is None or ones is None:
            return None
        return tens * 10 + ones
    total = 0
    for ch in raw:
        if ch not in mapping:
            return None
        total = total * 10 + mapping[ch]
    return total


def _fallback_parse_command(message: str) -> ChatCommandParseResult:
    text = message.strip()
    lowered = text.lower()
    if not _RERUN_HINT_PATTERN.search(text):
        return ChatCommandParseResult(
            intent="chat",
            mode="chat",
            user_visible_summary="未识别为重跑指令",
            confidence=0.0,
            raw_message=text,
        )

    chapter_ordinals = [n for n in (_cn_to_int(item) for item in _CHAPTER_ORDINAL_PATTERN.findall(text)) if n]
    chapter_titles = [item.strip() for item in _QUOTED_TITLE_PATTERN.findall(text) if item.strip()]
    target_stage = None
    stage_checks = [
        (("解析", "招标书"), WorkflowStage.PARSE.value),
        (("框架", "目录"), WorkflowStage.BUILD_FRAMEWORK.value),
        (("补充材料", "待补充材料", "材料清单", "空位"), WorkflowStage.BUILD_SLOTS_MATERIALS.value),
        (("格式",), WorkflowStage.FORMAT_ENFORCE.value),
        (("质检", "检查"), WorkflowStage.QUALITY_CHECK.value),
        (("最终投标书", "最终投标", "导出"), WorkflowStage.EXPORT.value),
        (("技术方案", "章节", "生成", "重写"), WorkflowStage.FILL_SLOTS.value),
    ]
    for aliases, stage in stage_checks:
        if any(alias in text or alias in lowered for alias in aliases):
            target_stage = stage
            break

    mode = "stage"
    if chapter_ordinals or chapter_titles:
        mode = "chapter" if len(chapter_ordinals) + len(chapter_titles) == 1 else "chapters"
        if not target_stage:
            target_stage = WorkflowStage.FILL_SLOTS.value
    elif "从" in text and "开始" in text:
        mode = "from_stage"
    elif "全部" in text or "全流程" in text or "整个" in text:
        mode = "full"

    summary = "识别为重跑请求"
    if chapter_ordinals:
        summary = f"识别为按章节重跑请求，目标章节序号: {chapter_ordinals}"
    elif chapter_titles:
        summary = f"识别为按章节重跑请求，目标章节: {chapter_titles}"
    elif target_stage:
        summary = f"识别为阶段重跑请求，目标阶段: {target_stage}"

    return ChatCommandParseResult(
        intent="rerun",
        mode=mode,
        target_stage=target_stage,
        chapter_titles=chapter_titles,
        chapter_ordinals=chapter_ordinals,
        preserve_upstream="不要重新解析" in text or "别动解析" in text or "基于现有解析" in text,
        preserve_user_edits=True,
        reason=text,
        user_visible_summary=summary,
        confidence=0.55 if target_stage or chapter_ordinals or chapter_titles else 0.4,
        raw_message=text,
    )


async def parse_chat_command(
    message: str,
    context: Dict[str, Any],
    provider: Optional[BaseLLMProvider] = None,
) -> ChatCommandParseResult:
    text = message.strip()
    provider = provider or get_llm_provider()
    system_prompt = """
你是“对话重跑命令解析器”。你的任务不是回答用户，而是把用户消息解析成 JSON。

输出要求：
1. 只能输出一个 JSON 对象，不要输出解释。
2. 如果用户不是在表达“重跑/重新生成/从某阶段开始”的意图，则 intent 必须是 "chat"。
3. 如果是重跑意图，则 intent 必须是 "rerun"。
4. mode 只允许: "chat", "stage", "from_stage", "chapter", "chapters", "full"。
5. target_stage 只允许:
   - "parse_tender"
   - "build_framework"
   - "build_slots_materials"
   - "fill_slots"
   - "format_enforce"
   - "quality_check"
   - "export"
   或 null。
6. chapter_titles / chapter_ids 输出数组。
7. chapter_ordinals 输出整数数组。
8. confidence 为 0 到 1 之间的小数。
""".strip()
    user_prompt = json.dumps(
        {
            "user_message": text,
            "available_stages": context.get("available_stages") or [],
            "available_chapters": context.get("chapter_candidates") or [],
            "output_schema": {
                "intent": "chat|rerun",
                "mode": "chat|stage|from_stage|chapter|chapters|full",
                "target_stage": "parse_tender|build_framework|build_slots_materials|fill_slots|format_enforce|quality_check|export|null",
                "chapter_ids": [],
                "chapter_titles": [],
                "chapter_ordinals": [],
                "preserve_upstream": True,
                "preserve_user_edits": True,
                "reason": "string",
                "user_visible_summary": "string",
                "confidence": 0.0,
            },
        },
        ensure_ascii=False,
    )
    try:
        response = await provider.chat(
            messages=[LLMMessage(role="user", content=user_prompt)],
            system_prompt=system_prompt,
            temperature=0.0,
            max_tokens=600,
        )
        payload = _extract_json_object(response.content or "")
        if not payload:
            return _fallback_parse_command(text)
        payload["target_stage"] = _normalize_stage(payload.get("target_stage"))
        payload["raw_message"] = text
        return ChatCommandParseResult.model_validate(payload)
    except Exception:
        return _fallback_parse_command(text)


def resolve_rerun_plan(
    command: ChatCommandParseResult,
    analysis: Optional[Any],
    latest_bid_version: Optional[Any],
) -> RerunExecutionPlan:
    if command.intent != "rerun":
        return RerunExecutionPlan(
            executable=False,
            summary="当前消息不是重跑命令",
        )

    target_stage = _normalize_stage(command.target_stage) or (
        WorkflowStage.FILL_SLOTS.value if command.mode in {"chapter", "chapters"} else None
    )

    chapter_source: List[Dict[str, Any]] = []
    if latest_bid_version and isinstance(latest_bid_version.content, dict):
        for idx, chapter in enumerate(latest_bid_version.content.get("chapters") or [], 1):
            chapter_source.append(
                {
                    "id": str(chapter.get("id") or chapter.get("chapter_uid") or ""),
                    "title": str(chapter.get("title") or ""),
                    "ordinal": idx,
                }
            )
    elif analysis:
        for idx, chapter in enumerate((analysis.bid_directory_framework or []), 1):
            chapter_source.append(
                {
                    "id": str(chapter.get("chapter_uid") or chapter.get("id") or f"chapter_{idx:03d}"),
                    "title": str(chapter.get("title") or chapter.get("chapter") or ""),
                    "ordinal": idx,
                }
            )

    matched: List[Dict[str, Any]] = []
    wanted_ids = {item for item in command.chapter_ids if item}
    wanted_titles = [_normalize_title(item) for item in command.chapter_titles if item]
    wanted_ordinals = set(command.chapter_ordinals)
    for chapter in chapter_source:
        chapter_id = str(chapter.get("id") or "")
        norm_title = _normalize_title(str(chapter.get("title") or ""))
        ordinal = int(chapter.get("ordinal") or 0)
        if chapter_id and chapter_id in wanted_ids:
            matched.append(chapter)
            continue
        if wanted_ordinals and ordinal in wanted_ordinals:
            matched.append(chapter)
            continue
        if wanted_titles and any(wt and (wt in norm_title or norm_title in wt) for wt in wanted_titles):
            matched.append(chapter)

    route = "generation"
    fallback_notice = None
    if target_stage in {
        WorkflowStage.PARSE.value,
        WorkflowStage.BUILD_FRAMEWORK.value,
        WorkflowStage.BUILD_SLOTS_MATERIALS.value,
    }:
        route = "analysis"

    if command.mode in {"chapter", "chapters"}:
        route = "generation"
        target_stage = WorkflowStage.FILL_SLOTS.value

    if route == "analysis" and not analysis:
        return RerunExecutionPlan(
            executable=False,
            route=route,
            target_stage=target_stage,
            summary="项目还没有可复用的解析结果，暂时无法执行解析侧重跑。",
            blockers=["缺少 tender_analysis"],
        )

    if route == "generation" and not analysis:
        return RerunExecutionPlan(
            executable=False,
            route=route,
            target_stage=target_stage,
            summary="项目尚未完成招标解析，暂时无法执行投标书生成侧重跑。",
            blockers=["缺少 tender_analysis"],
        )

    if command.mode in {"chapter", "chapters"} and not matched:
        return RerunExecutionPlan(
            executable=False,
            route=route,
            target_stage=target_stage,
            summary="没有匹配到要重跑的章节，请换一种说法，或者直接说章节标题。",
            blockers=["chapter_not_found"],
        )

    chapter_titles = [str(item.get("title") or "") for item in matched]
    summary = command.user_visible_summary or "识别为重跑命令"
    if route == "analysis":
        summary = f"将执行解析侧重跑，目标阶段: {target_stage or WorkflowStage.PARSE.value}"
    elif matched:
        summary = f"将执行章节级重跑，目标章节: {', '.join(chapter_titles)}"
    else:
        summary = f"将执行投标书生成侧重跑，目标阶段: {target_stage or WorkflowStage.FILL_SLOTS.value}"

    return RerunExecutionPlan(
        executable=True,
        route=route,
        target_stage=target_stage,
        chapter_ids=[str(item.get("id") or "") for item in matched if item.get("id")],
        chapter_titles=chapter_titles,
        matched_chapters=matched,
        summary=summary,
        fallback_notice=fallback_notice,
    )
