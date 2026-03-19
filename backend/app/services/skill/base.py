"""
Skill框架基础模块
定义Skill的抽象基类和核心接口
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from enum import Enum
from typing import Any, Callable, Optional
from pydantic import BaseModel, Field
from datetime import datetime
import json
import logging

logger = logging.getLogger(__name__)


class SkillType(str, Enum):
    """Skill类型枚举"""
    # 封面目录类
    COVER_TOC = "00_封面目录"           # auto_generate
    # 声明类
    DECLARATION = "02_声明类"           # template_enforcer
    # 表格类
    TABLE = "03_表格类"                 # template_structure
    # 响应类
    RESPONSE = "04_响应类"             # point_response
    # 技术方案类
    TECHNICAL = "05_技术方案类"          # generate
    # 分析类
    ANALYZE = "10_分析类"              # analyze


class FillMethod(str, Enum):
    """填充方式枚举"""
    AUTO_GENERATE = "auto_generate"        # 自动生成
    TEMPLATE_ENFORCER = "template_enforcer"  # 模板强制
    TEMPLATE_STRUCTURE = "template_structure"  # 模板结构
    POINT_RESPONSE = "point_response"      # 点对点响应
    GENERATE = "generate"                  # LLM生成
    ANALYZE = "analyze"                    # 分析


class SkillStatus(str, Enum):
    """Skill执行状态"""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    TIMEOUT = "timeout"
    FALLBACK = "fallback"  # 降级执行


class SkillConfig(BaseModel):
    """Skill配置"""
    skill_id: str = Field(..., description="Skill唯一标识")
    skill_name: str = Field(..., description="Skill名称")
    skill_type: SkillType = Field(..., description="Skill类型")
    fill_method: FillMethod = Field(..., description="填充方式")
    timeout_seconds: int = Field(60, description="超时时间(秒)")
    enable_fallback: bool = Field(True, description="是否启用降级")
    fallback_skill_id: Optional[str] = Field(None, description="降级Skill ID")
    priority: int = Field(100, description="优先级(数字越小越高)")
    description: str = Field("", description="Skill描述")


class SkillContext(BaseModel):
    """Skill执行上下文"""
    project_id: str
    tender_id: str
    bid_id: Optional[str] = None
    chapter_id: Optional[str] = None
    
    # 招标信息
    tender_info: dict = Field(default_factory=dict)
    
    # 模板信息
    template_content: Optional[str] = None
    template_xml: Optional[str] = None
    
    # 上下文
    context: dict = Field(default_factory=dict)
    
    # 元数据
    created_at: datetime = Field(default_factory=datetime.now)
    extra: dict = Field(default_factory=dict)


class SkillResult(BaseModel):
    """Skill执行结果"""
    success: bool
    skill_id: str
    status: SkillStatus
    
    # 输出内容
    content: Optional[str] = None
    xml_content: Optional[str] = None  # DOCX XML片段
    
    # 执行信息
    tokens_used: int = 0
    duration_seconds: float = 0
    error_message: Optional[str] = None
    
    # 降级信息
    is_fallback: bool = False
    fallback_reason: Optional[str] = None
    
    # 元数据
    metadata: dict = Field(default_factory=dict)
    
    # 承诺提取
    commitments: list[dict] = Field(default_factory=list)


class BaseSkill(ABC):
    """Skill抽象基类"""
    
    def __init__(self, config: SkillConfig):
        self.config = config
        self._handlers: dict[str, Callable] = {}
    
    @property
    def skill_id(self) -> str:
        return self.config.skill_id
    
    @property
    def skill_name(self) -> str:
        return self.config.skill_name
    
    @property
    def skill_type(self) -> SkillType:
        return self.config.skill_type
    
    @property
    def fill_method(self) -> FillMethod:
        return self.config.fill_method
    
    async def execute(self, context: SkillContext) -> SkillResult:
        """执行Skill"""
        start_time = datetime.now()
        
        try:
            logger.info(f"[{self.skill_id}] 开始执行")
            
            # 1. 前置检查
            await self._pre_check(context)
            
            # 2. 执行主逻辑
            result = await self._execute(context)
            
            # 3. 后置处理
            result = await self._post_process(context, result)
            
            # 计算执行时间
            duration = (datetime.now() - start_time).total_seconds()
            result.duration_seconds = duration
            
            logger.info(f"[{self.skill_id}] 执行完成，耗时: {duration:.2f}s")
            return result
            
        except TimeoutError as e:
            duration = (datetime.now() - start_time).total_seconds()
            logger.error(f"[{self.skill_id}] 执行超时: {duration:.2f}s")
            return SkillResult(
                success=False,
                skill_id=self.skill_id,
                status=SkillStatus.TIMEOUT,
                error_message=str(e),
                duration_seconds=duration,
            )
        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds()
            logger.error(f"[{self.skill_id}] 执行失败: {str(e)}")
            
            # 尝试降级
            if self.config.enable_fallback and self.config.fallback_skill_id:
                return SkillResult(
                    success=False,
                    skill_id=self.skill_id,
                    status=SkillStatus.FALLBACK,
                    error_message=str(e),
                    duration_seconds=duration,
                    is_fallback=True,
                    fallback_reason=str(e),
                )
            
            return SkillResult(
                success=False,
                skill_id=self.skill_id,
                status=SkillStatus.FAILED,
                error_message=str(e),
                duration_seconds=duration,
            )
    
    @abstractmethod
    async def _pre_check(self, context: SkillContext) -> None:
        """前置检查"""
        pass
    
    @abstractmethod
    async def _execute(self, context: SkillContext) -> SkillResult:
        """执行主逻辑"""
        pass
    
    async def _post_process(self, context: SkillContext, result: SkillResult) -> SkillResult:
        """后置处理"""
        return result
    
    def register_handler(self, event: str, handler: Callable) -> None:
        """注册事件处理器"""
        self._handlers[event] = handler
    
    async def emit(self, event: str, data: Any) -> None:
        """触发事件"""
        if event in self._handlers:
            await self._handlers[event](data)


class SkillRegistry:
    """Skill注册中心"""
    
    _instance = None
    _skills: dict[str, BaseSkill] = {}
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    @classmethod
    def register(cls, skill: BaseSkill) -> None:
        """注册Skill"""
        cls._skills[skill.skill_id] = skill
        logger.info(f"注册Skill: {skill.skill_id} - {skill.skill_name}")
    
    @classmethod
    def get(cls, skill_id: str) -> BaseSkill | None:
        """获取Skill"""
        return cls._skills.get(skill_id)
    
    @classmethod
    def get_all(cls) -> dict[str, BaseSkill]:
        """获取所有Skill"""
        return cls._skills.copy()
    
    @classmethod
    def get_by_type(cls, skill_type: SkillType) -> list[BaseSkill]:
        """按类型获取Skill"""
        return [s for s in cls._skills.values() if s.skill_type == skill_type]
    
    @classmethod
    def list_skills(cls) -> list[dict]:
        """列出所有Skill"""
        return [
            {
                "skill_id": s.skill_id,
                "skill_name": s.skill_name,
                "skill_type": s.skill_type.value,
                "fill_method": s.fill_method.value,
                "priority": s.config.priority,
            }
            for s in cls._skills.values()
        ]
