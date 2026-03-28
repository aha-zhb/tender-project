import asyncio
from types import SimpleNamespace

from backend.app.services.chat_commands import (
    build_chat_command_context,
    parse_chat_command,
    resolve_rerun_plan,
)
from backend.app.services.llm.base import LLMResponse


class _FakeProvider:
    def __init__(self, content: str):
        self.content = content

    async def chat(self, *args, **kwargs):
        return LLMResponse(content=self.content, model="fake")


def test_parse_chat_command_accepts_llm_json_result():
    provider = _FakeProvider(
        """
        {
          "intent": "rerun",
          "mode": "stage",
          "target_stage": "build_framework",
          "chapter_ids": [],
          "chapter_titles": [],
          "chapter_ordinals": [],
          "preserve_upstream": true,
          "preserve_user_edits": true,
          "reason": "基于现有解析重跑框架",
          "user_visible_summary": "基于现有解析重跑投标书框架",
          "confidence": 0.94
        }
        """
    )
    parsed = asyncio.run(
        parse_chat_command(
            "基于现有解析，重跑投标书框架",
            {"available_stages": [], "chapter_candidates": []},
            provider=provider,
        )
    )
    assert parsed.intent == "rerun"
    assert parsed.mode == "stage"
    assert parsed.target_stage == "build_framework"
    assert parsed.confidence == 0.94


def test_parse_chat_command_falls_back_for_chapter_message():
    provider = _FakeProvider("not json")
    parsed = asyncio.run(
        parse_chat_command(
            "别动解析，重新生成第3章“技术方案”",
            {"available_stages": [], "chapter_candidates": []},
            provider=provider,
        )
    )
    assert parsed.intent == "rerun"
    assert parsed.mode in {"chapter", "chapters"}
    assert 3 in parsed.chapter_ordinals
    assert "技术方案" in parsed.chapter_titles


def test_resolve_rerun_plan_matches_chapters_from_latest_bid():
    analysis = SimpleNamespace(
        bid_directory_framework=[
            {"chapter_uid": "chapter_001", "chapter": "第一章 投标函"},
            {"chapter_uid": "chapter_002", "chapter": "第二章 技术方案"},
        ]
    )
    latest_bid_version = SimpleNamespace(
        content={
            "chapters": [
                {"id": "chapter_001", "title": "第一章 投标函"},
                {"id": "chapter_002", "title": "第二章 技术方案"},
            ]
        }
    )
    context = build_chat_command_context(analysis, latest_bid_version)
    assert context["chapter_candidates"][1]["title"] == "第二章 技术方案"

    command = SimpleNamespace(
        intent="rerun",
        mode="chapter",
        target_stage="fill_slots",
        chapter_ids=[],
        chapter_titles=["技术方案"],
        chapter_ordinals=[],
        user_visible_summary="重跑技术方案章节",
    )
    plan = resolve_rerun_plan(command, analysis, latest_bid_version)
    assert plan.executable is True
    assert plan.route == "generation"
    assert plan.chapter_ids == ["chapter_002"]
    assert "技术方案" in plan.summary


def test_resolve_rerun_plan_uses_analysis_route_for_framework():
    analysis = SimpleNamespace(bid_directory_framework=[{"chapter_uid": "chapter_001", "chapter": "第一章 投标函"}])
    latest_bid_version = None
    command = SimpleNamespace(
        intent="rerun",
        mode="stage",
        target_stage="build_framework",
        chapter_ids=[],
        chapter_titles=[],
        chapter_ordinals=[],
        user_visible_summary="重跑框架",
    )
    plan = resolve_rerun_plan(command, analysis, latest_bid_version)
    assert plan.executable is True
    assert plan.route == "analysis"
    assert plan.target_stage == "build_framework"
    assert "build_framework" in plan.summary


def test_resolve_rerun_plan_keeps_generation_route_for_format_stage():
    analysis = SimpleNamespace(bid_directory_framework=[{"chapter_uid": "chapter_001", "chapter": "第一章 投标函"}])
    latest_bid_version = SimpleNamespace(content={"chapters": [{"id": "chapter_001", "title": "第一章 投标函"}]})
    command = SimpleNamespace(
        intent="rerun",
        mode="stage",
        target_stage="format_enforce",
        chapter_ids=[],
        chapter_titles=[],
        chapter_ordinals=[],
        user_visible_summary="重跑格式阶段",
    )
    plan = resolve_rerun_plan(command, analysis, latest_bid_version)
    assert plan.executable is True
    assert plan.route == "generation"
    assert plan.target_stage == "format_enforce"
