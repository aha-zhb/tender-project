"""
Skill执行引擎
负责Skill的调度、超时控制、降级处理
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Any

from .base import (
    SkillRegistry,
    SkillContext,
    SkillResult,
    SkillStatus,
    SkillConfig,
    BaseSkill,
    SkillType,
    FillMethod,
)

logger = logging.getLogger(__name__)


class SkillExecutor:
    """Skill执行器"""
    
    def __init__(self):
        self.registry = SkillRegistry()
        self._running_tasks: dict[str, asyncio.Task] = {}
    
    async def execute_skill(
        self,
        skill_id: str,
        context: SkillContext,
        timeout: int | None = None,
    ) -> SkillResult:
        """执行单个Skill"""
        
        skill = self.registry.get(skill_id)
        if not skill:
            return SkillResult(
                success=False,
                skill_id=skill_id,
                status=SkillStatus.FAILED,
                error_message=f"Skill不存在: {skill_id}",
            )
        
        # 使用Skill配置的超时或传入的超时
        effective_timeout = timeout or skill.config.timeout_seconds
        
        try:
            result = await asyncio.wait_for(
                skill.execute(context),
                timeout=effective_timeout,
            )
            return result
            
        except asyncio.TimeoutError:
            logger.warning(f"[{skill_id}] 执行超时 ({effective_timeout}s)")
            
            # 如果启用降级，尝试降级Skill
            if skill.config.enable_fallback and skill.config.fallback_skill_id:
                logger.info(f"[{skill_id}] 尝试降级到 {skill.config.fallback_skill_id}")
                return await self.execute_skill(
                    skill.config.fallback_skill_id,
                    context,
                    timeout=timeout,
                )
            
            return SkillResult(
                success=False,
                skill_id=skill_id,
                status=SkillStatus.TIMEOUT,
                error_message=f"执行超时 ({effective_timeout}s)",
            )
    
    async def execute_chapter(
        self,
        chapter_config: dict,
        context: SkillContext,
    ) -> SkillResult:
        """执行章节生成"""
        
        # 获取章节类型对应的Skill
        chapter_type = chapter_config.get("type", "technical")
        skill_id = self._get_skill_for_chapter(chapter_type)
        
        # 更新上下文中的章节信息
        context.chapter_id = chapter_config.get("id")
        context.extra["chapter"] = chapter_config
        
        return await self.execute_skill(skill_id, context)
    
    def _get_skill_for_chapter(self, chapter_type: str) -> str:
        """根据章节类型获取Skill ID"""
        mapping = {
            "cover": "skill_00_cover_toc",
            "toc": "skill_00_cover_toc",
            "directory": "skill_00_cover_toc",
            "declaration": "skill_02_declaration",
            "letter": "skill_02_declaration",
            "authorization": "skill_02_declaration",
            "table": "skill_03_table",
            "price": "skill_03_table",
            "deviation": "skill_03_table",
            "response": "skill_04_response",
            "technical": "skill_05_technical",
            "construction": "skill_05_technical",
            "organization": "skill_05_technical",
            "service": "skill_06_service",
            "material": "skill_07_material",
            "other": "skill_05_technical",
            "unknown": "skill_05_technical",
        }
        return mapping.get(chapter_type, "skill_05_technical")
    
    async def execute_batch(
        self,
        skill_ids: list[str],
        context: SkillContext,
        parallel: bool = False,
    ) -> list[SkillResult]:
        """批量执行Skill"""
        
        if parallel:
            # 并行执行
            tasks = [
                self.execute_skill(skill_id, context)
                for skill_id in skill_ids
            ]
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            # 处理异常
            processed_results = []
            for i, result in enumerate(results):
                if isinstance(result, Exception):
                    processed_results.append(SkillResult(
                        success=False,
                        skill_id=skill_ids[i],
                        status=SkillStatus.FAILED,
                        error_message=str(result),
                    ))
                else:
                    processed_results.append(result)
            
            return processed_results
        else:
            # 串行执行
            results = []
            for skill_id in skill_ids:
                result = await self.execute_skill(skill_id, context)
                results.append(result)
                
                # 如果失败且不允许继续，跳出
                if not result.success and not result.is_fallback:
                    break
            
            return results
    
    async def execute_with_retry(
        self,
        skill_id: str,
        context: SkillContext,
        max_retries: int = 3,
        retry_delay: float = 1.0,
    ) -> SkillResult:
        """带重试的执行"""
        
        last_result = None
        
        for attempt in range(max_retries):
            logger.info(f"[{skill_id}] 执行尝试 {attempt + 1}/{max_retries}")
            
            result = await self.execute_skill(skill_id, context)
            
            if result.success:
                return result
            
            last_result = result
            
            # 不是超时或降级，不重试
            if result.status not in [SkillStatus.TIMEOUT, SkillStatus.FALLBACK]:
                break
            
            # 等待后重试
            if attempt < max_retries - 1:
                await asyncio.sleep(retry_delay * (attempt + 1))
        
        return last_result
    
    def register_skill(self, skill: BaseSkill) -> None:
        """注册Skill到执行器"""
        self.registry.register(skill)
    
    def list_available_skills(self) -> list[dict]:
        """列出所有可用的Skill"""
        return self.registry.list_skills()


# 全局执行器实例
_executor: SkillExecutor | None = None


def get_executor() -> SkillExecutor:
    """获取全局Skill执行器"""
    global _executor
    if _executor is None:
        _executor = SkillExecutor()
    return _executor
