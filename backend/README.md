# 智标AI招投标系统后端

## 环境要求

- Python 3.11+
- PostgreSQL 15
- Redis 7

## 快速开始

### 1. 安装依赖

```bash
cd backend
pip install -r requirements.txt
```

### 2. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env 填入配置
```

### 3. 启动服务

```bash
# 开发模式
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# 或使用Docker
docker-compose up -d
```

## 项目结构

```
backend/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI入口
│   ├── config.py            # 配置管理
│   ├── database.py          # 数据库连接
│   ├── exceptions.py        # 自定义异常
│   ├── constants.py        # 常量定义
│   │
│   ├── api/                 # API路由
│   │   ├── __init__.py
│   │   ├── auth.py
│   │   ├── projects.py
│   │   ├── documents.py
│   │   ├── materials.py
│   │   ├── bids.py
│   │   ├── chat.py
│   │   ├── quality.py
│   │   ├── knowledge.py
│   │   ├── templates.py
│   │   └── websocket.py
│   │
│   ├── models/              # 数据库模型
│   │   ├── __init__.py
│   │   ├── user.py
│   │   ├── project.py
│   │   ├── document.py
│   │   ├── tender_analysis.py
│   │   ├── material_checklist.py
│   │   ├── bid_version.py
│   │   ├── bid_template.py
│   │   ├── conversation.py
│   │   ├── chat_message.py
│   │   └── knowledge_item.py
│   │
│   ├── schemas/             # Pydantic模型
│   │   ├── __init__.py
│   │   ├── user.py
│   │   ├── project.py
│   │   ├── document.py
│   │   ├── tender_analysis.py
│   │   ├── material.py
│   │   ├── bid.py
│   │   ├── chat.py
│   │   └── knowledge.py
│   │
│   ├── services/            # 业务逻辑
│   │   ├── __init__.py
│   │   ├── auth_service.py
│   │   ├── project_service.py
│   │   ├── document_service.py
│   │   ├── bid_service.py
│   │   ├── chat_service.py
│   │   ├── export_service.py
│   │   ├── material_service.py
│   │   ├── knowledge_service.py
│   │   └── template_service.py
│   │   │
│   │   ├── agents/          # LangGraph Agent
│   │   ├── context/         # 四区上下文
│   │   ├── skills/          # Skill框架
│   │   └── llm/            # LLM调用
│   │
│   └── core/                # 核心功能
│       ├── __init__.py
│       ├── security.py      # 安全相关
│       ├── deps.py          # 依赖注入
│       └── logging.py       # 日志配置
│
├── storage/                  # 文件存储
│   ├── documents/
│   ├── bids/
│   └── knowledge/
│
├── alembic/                 # 数据库迁移
│   ├── versions/
│   └── env.py
│
├── tests/                   # 测试
│   ├── api/
│   ├── services/
│   └── agents/
│
├── requirements.txt
├── .env.example
├── pyproject.toml
├── alembic.ini
└── Dockerfile
```

## API文档

启动服务后访问：
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## 开发规范

请参阅项目根目录下的 `.codebuddy/rules/` 目录中的开发规范。
