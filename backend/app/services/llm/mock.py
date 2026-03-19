"""
智标AI招投标系统 - Mock Provider (开发调试用)
"""

import asyncio
import json
import random
from typing import Optional, List, Dict, Any
from loguru import logger

from app.services.llm.base import BaseLLMProvider, LLMResponse, LLMMessage


class MockProvider(BaseLLMProvider):
    """Mock LLM Provider (用于开发调试)"""

    # 模拟响应
    MOCK_RESPONSES = {
        "tender_analysis": {
            "project_name": "某市智慧城市建设项目",
            "budget": 5000000,
            "key_requirements": [
                {
                    "category": "技术要求",
                    "requirements": [
                        "系统响应时间<2秒",
                        "支持1000并发",
                        "数据备份周期≤1小时",
                    ],
                    "priority": 1,
                }
            ],
            "scoring_criteria": [
                {
                    "criterion": "技术方案",
                    "weight": 40,
                    "items": [
                        "系统架构设计 15分",
                        "技术选型合理性 15分",
                        "实施方案可行性 10分",
                    ],
                }
            ],
            "bid_directory_framework": [
                {"chapter": "第一章 投标函", "type": "declaration"},
                {"chapter": "第二章 企业资质", "type": "material"},
                {"chapter": "第三章 技术方案", "type": "technical"},
                {"chapter": "第四章 售后服务", "type": "service"},
            ],
            "total_sections": 8,
            "total_tables": 5,
        },
        "bid_generation": {
            "content": "这是投标书的模拟生成内容...\n\n" * 50,
        },
    }

    def __init__(
        self,
        api_key: str = "mock-key",
        base_url: str = "mock://",
        model: str = "mock-model",
        max_tokens: int = 4096,
        temperature: float = 0.7,
        timeout: int = 30,
    ):
        super().__init__(
            api_key=api_key,
            base_url=base_url,
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            timeout=timeout,
        )
        self.delay_range = (1, 3)  # 模拟延迟范围（秒）

    async def _simulate_delay(self):
        """模拟API延迟"""
        delay = random.uniform(*self.delay_range)
        await asyncio.sleep(delay)

    async def chat(
        self,
        messages: List[LLMMessage],
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        **kwargs,
    ) -> LLMResponse:
        """发送聊天请求（模拟）"""

        await self._simulate_delay()

        # 根据消息内容返回不同的模拟响应
        last_message = messages[-1].content if messages else ""

        # 简单的内容检测
        if "招标" in last_message or "分析" in last_message:
            mock_data = self.MOCK_RESPONSES.get("tender_analysis", {})
            content = f"招标分析结果：\n{json.dumps(mock_data, ensure_ascii=False, indent=2)}"
        elif "投标" in last_message or "生成" in last_message:
            mock_data = self.MOCK_RESPONSES.get("bid_generation", {})
            content = mock_data.get("content", "投标书生成中...")
        else:
            content = "这是Mock Provider的响应。请配置真实的LLM API密钥以使用实际功能。"

        return LLMResponse(
            content=content,
            model=self.model,
            usage={"prompt_tokens": 100, "completion_tokens": 200, "total_tokens": 300},
            finish_reason="stop",
            raw_response={},
        )

    async def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        **kwargs,
    ) -> LLMResponse:
        """生成文本（简化接口）"""

        messages = [LLMMessage(role="user", content=prompt)]

        return await self.chat(
            messages=messages,
            system_prompt=system_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            **kwargs,
        )
