"""
智标AI招投标系统 - 应用配置
使用 pydantic-settings 管理配置
"""

from functools import lru_cache
from typing import List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """应用配置"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # ==================== 应用配置 ====================
    app_name: str = "智标AI招投标系统"
    app_version: str = "2.0.0"
    debug: bool = True
    secret_key: str = "dev-secret-key-change-in-production"

    # ==================== 数据库配置 ====================
    # 开发环境使用SQLite，生产环境使用PostgreSQL
    database_url: str = "sqlite+aiosqlite:///./tender_ai.db"
    database_pool_size: int = 20
    database_max_overflow: int = 10

    # ==================== Redis配置 ====================
    redis_url: str = "redis://localhost:6379/0"

    # ==================== LLM配置 ====================
    # DeepSeek (主模型)
    deepseek_api_key: Optional[str] = None
    deepseek_base_url: str = "https://api.deepseek.com/v1"
    deepseek_model: str = "deepseek-chat"
    deepseek_max_tokens: int = 4096
    deepseek_temperature: float = 0.7

    # 阿里云百炼 (备选模型)
    dashscope_api_key: Optional[str] = None
    dashscope_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    dashscope_model: str = "qwen-plus"

    # ==================== 文件存储 ====================
    storage_path: str = "./storage"
    max_file_size: int = 50 * 1024 * 1024  # 50MB

    # ==================== JWT配置 ====================
    jwt_secret_key: str = "jwt-secret-key-change-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # ==================== CORS配置 ====================
    cors_origins: List[str] = ["http://localhost:5173", "http://localhost:3000"]

    # ==================== 日志配置 ====================
    log_level: str = "INFO"
    log_file_path: str = "./logs/app.log"

    # ==================== LLM超时配置 ====================
    llm_request_timeout: int = 300  # 5分钟
    llm_max_retries: int = 2

    @property
    def is_production(self) -> bool:
        """是否为生产环境"""
        return not self.debug


@lru_cache
def get_settings() -> Settings:
    """获取配置单例"""
    return Settings()
