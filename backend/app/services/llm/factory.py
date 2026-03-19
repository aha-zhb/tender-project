"""
智标AI招投标系统 - LLM Provider工厂
"""

from typing import Optional
from loguru import logger

from app.services.llm.base import BaseLLMProvider
from app.services.llm.deepseek import DeepSeekProvider
from app.services.llm.qwen import QwenProvider
from app.services.llm.mock import MockProvider
from app.config import get_settings

settings = get_settings()


class LLMProviderFactory:
    """LLM Provider工厂类"""

    _providers = {}
    _default_provider: Optional[str] = None

    @classmethod
    def register(cls, name: str, provider_class: type):
        """注册Provider"""
        cls._providers[name] = provider_class

    @classmethod
    def get_provider(
        cls,
        provider_name: Optional[str] = None,
        **kwargs,
    ) -> BaseLLMProvider:
        """
        获取Provider实例

        Args:
            provider_name: Provider名称 (deepseek/qwen/mock)
            **kwargs: 额外参数

        Returns:
            BaseLLMProvider: Provider实例
        """
        # 默认使用DeepSeek
        if not provider_name:
            provider_name = cls._default_provider or settings.llm_provider or "deepseek"

        # 兼容别名
        if provider_name == "dashscope":
            provider_name = "qwen"

        # 如果未注册，默认使用deepseek
        if provider_name not in cls._providers:
            logger.warning(f"Unknown provider: {provider_name}, using deepseek")
            provider_name = "deepseek"

        provider_class = cls._providers[provider_name]

        # 传递配置
        if kwargs:
            config = kwargs
        elif provider_name == "qwen":
            config = {
                "api_key": settings.dashscope_api_key,
                "base_url": settings.dashscope_base_url,
                "model": settings.dashscope_model,
                "max_tokens": settings.deepseek_max_tokens,
                "temperature": settings.deepseek_temperature,
                "timeout": settings.llm_request_timeout,
            }
        elif provider_name == "mock":
            config = {
                "timeout": settings.llm_request_timeout,
            }
        else:
            config = {
                "api_key": settings.deepseek_api_key,
                "base_url": settings.deepseek_base_url,
                "model": settings.deepseek_model,
                "max_tokens": settings.deepseek_max_tokens,
                "temperature": settings.deepseek_temperature,
                "timeout": settings.llm_request_timeout,
            }

        return provider_class(**config)

    @classmethod
    def set_default(cls, provider_name: str):
        """设置默认Provider"""
        cls._default_provider = provider_name


# 注册Providers
LLMProviderFactory.register("deepseek", DeepSeekProvider)
LLMProviderFactory.register("qwen", QwenProvider)
LLMProviderFactory.register("dashscope", QwenProvider)
LLMProviderFactory.register("mock", MockProvider)

# 默认Provider
LLMProviderFactory.set_default(settings.llm_provider or "deepseek")


def get_llm_provider(
    provider_name: Optional[str] = None,
    **kwargs,
) -> BaseLLMProvider:
    """
    获取LLM Provider快捷函数

    Args:
        provider_name: Provider名称
        **kwargs: 额外参数

    Returns:
        BaseLLMProvider: Provider实例
    """
    return LLMProviderFactory.get_provider(provider_name, **kwargs)
