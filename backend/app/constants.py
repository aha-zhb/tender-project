"""
智标AI招投标系统 - 常量定义
"""

from enum import Enum


# ==================== 项目状态 ====================
class ProjectStatus(str, Enum):
    """项目状态"""
    DRAFT = "draft"           # 草稿
    ANALYZING = "analyzing"   # 解析中
    ANALYZED = "analyzed"     # 已解析
    GENERATING = "generating" # 生成中
    COMPLETED = "completed"   # 已完成


# ==================== 文档类型 ====================
class DocumentType(str, Enum):
    """文档类型"""
    TENDER = "tender"         # 招标书
    BID = "bid"               # 投标书
    MATERIAL = "material"     # 资质材料
    TEMPLATE = "template"     # 模板
    KNOWLEDGE = "knowledge"   # 知识库


# ==================== 章节类型 ====================
class ChapterType(str, Enum):
    """章节类型"""
    DIRECTORY = "directory"           # 目录
    DECLARATION = "declaration"       # 声明类
    TABLE = "table"                   # 表格类
    RESPONSE = "response"             # 响应类
    TECHNICAL = "technical"           # 技术方案类
    SERVICE = "service"               # 服务售后类
    MATERIAL = "material"             # 材料类
    UNKNOWN = "unknown"               # 未知


# ==================== 材料类型 ====================
class MaterialType(str, Enum):
    """材料类型"""
    UPLOAD = "upload"         # 上传型
    FILL = "fill"             # 填写型


# ==================== 材料状态 ====================
class MaterialStatus(str, Enum):
    """材料状态"""
    PENDING = "pending"       # 待准备
    PREPARING = "preparing"   # 准备中
    READY = "ready"           # 已就绪


# ==================== 投标书状态 ====================
class BidStatus(str, Enum):
    """投标书状态"""
    DRAFT = "draft"           # 草稿
    GENERATING = "generating" # 生成中
    COMPLETED = "completed"   # 已完成
    FAILED = "failed"         # 生成失败


# ==================== 对话角色 ====================
class ChatRole(str, Enum):
    """对话角色"""
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


# ==================== 超时配置 ====================
class ChapterTimeout(str, Enum):
    """章节类型超时配置（秒）"""
    TECHNICAL = 300      # 技术方案类 - 5分钟
    RESPONSE = 240       # 响应类 - 4分钟
    DECLARATION = 180    # 声明类 - 3分钟
    TABLE = 180          # 表格类 - 3分钟
    SERVICE = 120        # 服务类 - 2分钟
    MATERIAL = 120       # 材料类 - 2分钟
    DIRECTORY = 60       # 目录类 - 1分钟


# ==================== 承诺类型 ====================
class CommitmentType(str, Enum):
    """承诺类型"""
    PRICE = "price"           # 价格承诺
    TIME = "time"             # 时间承诺
    TECHNICAL = "technical"   # 技术承诺
    SERVICE = "service"       # 服务承诺


# ==================== LLM模型 ====================
class LLMProvider(str, Enum):
    """LLM提供商"""
    DEEPSEEK = "deepseek"
    DASHSCOPE = "dashscope"
    MOCK = "mock"


# ==================== 文件配置 ====================
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50MB
ALLOWED_FILE_EXTENSIONS = [".pdf", ".docx", ".doc"]

# ==================== Token配置 ====================
CONTEXT_WINDOW_LIMIT = 4000  # 上下文窗口限制（约10%）

# 四区上下文token分配
TOKEN_BUDGET_CONSTRAINT = 1500   # 约束区
TOKEN_BUDGET_FOCUS = 1000        # 焦点区
TOKEN_BUDGET_RELATED = 700       # 关联区
TOKEN_BUDGET_RULE = 800          # 规则区
TOKEN_BUDGET_LIMIT = (
    TOKEN_BUDGET_CONSTRAINT
    + TOKEN_BUDGET_FOCUS
    + TOKEN_BUDGET_RELATED
    + TOKEN_BUDGET_RULE
)

# ==================== 分页配置 ====================
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100
