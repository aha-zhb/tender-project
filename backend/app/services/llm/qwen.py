"""
智标AI招投标系统 - 阿里云百炼 Qwen Provider
"""

import json
from typing import Optional, List, Dict, Any
import httpx
from loguru import logger

from app.services.llm.base import BaseLLMProvider, LLMResponse, LLMMessage
from app.config import get_settings

settings = get_settings()


class QwenProvider(BaseLLMProvider):
    """阿里云百炼 Qwen LLM Provider"""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: float = 0.7,
        timeout: int = 300,
    ):
        super().__init__(
            api_key=api_key or settings.dashscope_api_key or "",
            base_url=base_url or settings.dashscope_base_url,
            model=model or settings.dashscope_model,
            max_tokens=max_tokens or 4096,
            temperature=temperature,
            timeout=timeout,
        )

    async def chat(
        self,
        messages: List[LLMMessage],
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        **kwargs,
    ) -> LLMResponse:
        """发送聊天请求"""

        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        prepared_messages = self._prepare_messages(messages, system_prompt)

        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": prepared_messages,
            "temperature": temperature or self.temperature,
            "max_tokens": max_tokens or self.max_tokens,
        }

        # 添加额外参数
        if kwargs:
            payload.update(kwargs)

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.post(url, headers=headers, json=payload)
                response.raise_for_status()

                data = response.json()

                choice = data.get("choices", [{}])[0]
                message = choice.get("message", {})

                return LLMResponse(
                    content=message.get("content", ""),
                    model=data.get("model", self.model),
                    usage=data.get("usage"),
                    finish_reason=choice.get("finish_reason"),
                    raw_response=data,
                )

            except httpx.HTTPStatusError as e:
                logger.error(f"Qwen HTTP error: {e.response.status_code} - {e.response.text}")
                raise Exception(f"Qwen API错误: {e.response.status_code}")

            except Exception as e:
                logger.error(f"Qwen request error: {str(e)}")
                raise Exception(f"Qwen请求失败: {str(e)}")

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
