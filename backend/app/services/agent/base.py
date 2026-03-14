"""
Agent基类和状态定义
"""
from abc import ABC, abstractmethod
from enum import Enum
from typing import Any, TypedDict, Optional
from pydantic import BaseModel, Field
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class AgentStatus(str, Enum):
    """Agent状态"""
    IDLE = "idle"
    RUNNING = "running"
    WAITING = "waiting"
    SUCCESS = "success"
    FAILED = "failed"
    CANCELLED = "cancelled"


class NodeName(str, Enum):
    """节点名称"""
    # 招标解析图
    TENDER_UPLOAD = "upload_tender"
    TENDER_PARSE = "parse_tender"
    TENDER_EXTRACT = "extract_info"
    TENDER_ANALYZE = "analyze_deep"
    
    # 投标生成图
    BID_INIT = "init_bid"
    BID_PLAN = "plan_chapters"
    BID_GENERATE = "generate_chapter"
    BID_REVIEW = "review_quality"
    BID_ITERATE = "iterate_improve"
    BID_COMPLETE = "complete_bid"
    
    # 对话修改图
    CHAT_RECEIVE = "receive_message"
    CHAT_UNDERSTAND = "understand_intent"
    CHAT_PLAN = "plan_action"
    CHAT_EXECUTE = "execute_action"
    CHAT_FEEDBACK = "feedback_result"


class BaseAgentState(TypedDict, total=False):
    """基础Agent状态"""
    # 通用字段
    status: AgentStatus
    project_id: str
    user_id: str
    error_message: str | None
    start_time: datetime
    end_time: datetime | None
    metadata: dict


class TenderAnalysisState(BaseAgentState):
    """招标解析状态"""
    # 输入
    document_id: str | None
    document_content: str | None
    document_url: str | None
    
    # 解析结果
    tender_info: dict
    requirements: list[dict]
    qualifications: list[dict]
    scoring_criteria: dict
    commitments: list[dict]
    key_chapters: dict
    
    # 分析结果
    analysis_result: dict | None
    quality_score: float | None
    
    # 中间状态
    current_node: str
    chapters_to_process: list[str]
    processed_chapters: list[str]


class BidGenerationState(BaseAgentState):
    """投标生成状态"""
    # 输入
    tender_id: str | None
    tender_info: dict
    template_id: str | None
    
    # 生成进度
    chapters: list[dict]
    current_chapter_index: int
    generated_chapters: dict
    
    # 质量检查
    quality_check_result: dict | None
    quality_score: float | None
    
    # 输出
    bid_id: str | None
    bid_content: str | None
    bid_version: int
    
    # 中间状态
    retry_count: int
    max_retries: int
    need_regenerate: bool


class ChatModifyState(BaseAgentState):
    """对话修改状态"""
    # 输入
    bid_id: str
    user_message: str
    
    # 理解结果
    intent: str | None
    target_chapter: str | None
    modification_type: str | None
    
    # 执行结果
    original_content: str | None
    modified_content: str | None
    skill_result: dict | None
    
    # 对话历史
    conversation_id: str | None
    messages: list[dict]
    
    # 中间状态
    understanding_confidence: float


class AgentConfig(BaseModel):
    """Agent配置"""
    agent_id: str
    agent_name: str
    description: str
    
    # 超时设置
    timeout_seconds: int = 300
    node_timeout_seconds: int = 60
    
    # 重试设置
    max_retries: int = 3
    retry_delay_seconds: float = 1.0
    
    # 启用功能
    enable_checkpointer: bool = True
    enable_interrupt: bool = True
    
    # 回调
    on_node_start: str | None = None
    on_node_end: str | None = None
    on_error: str | None = None


class BaseAgent(ABC):
    """Agent抽象基类"""
    
    def __init__(self, config: AgentConfig):
        self.config = config
        self.graph = None
    
    @property
    @abstractmethod
    def agent_id(self) -> str:
        """Agent ID"""
        pass
    
    @abstractmethod
    def build_graph(self):
        """构建状态图"""
        pass
    
    @abstractmethod
    async def run(self, initial_state: dict) -> dict:
        """运行Agent"""
        pass
    
    @abstractmethod
    async def run_node(self, node_name: str, state: dict) -> dict:
        """运行单个节点"""
        pass
    
    async def _handle_error(self, error: Exception, state: dict) -> dict:
        """错误处理"""
        logger.error(f"[{self.agent_id}] 错误: {str(error)}")
        
        state["status"] = AgentStatus.FAILED
        state["error_message"] = str(error)
        state["end_time"] = datetime.now()
        
        return state
    
    def _log_node(self, node_name: str, state: dict, action: str = "进入"):
        """记录节点日志"""
        logger.info(f"[{self.agent_id}] {action}节点: {node_name}")
