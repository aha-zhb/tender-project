# 智标AI招投标系统

> AI驱动的投标书智能生成系统

## 项目介绍

智标AI是一个**AI驱动的投标书智能生成系统**，通过解析招标书、提取关键信息、匹配企业知识库，自动生成符合投标要求的完整投标书。

### 核心价值

```
传统方式：                              智标AI方式：
┌────────────────────┐                ┌────────────────────┐
│ 人工阅读招标书 2小时 │                │ AI 自动解析 5分钟   │
│ 人工编写投标书 3-5天 │       →        │ AI 智能生成 30分钟  │
│ 反复修改校对 1-2天  │                │ AI 对话修改 实时    │
└────────────────────┘                └────────────────────┘
      总计: 5-7 天                          总计: < 1 天
```

## 技术栈

### 前端
- React 18 + TypeScript
- Vite 5
- TailwindCSS + shadcn/ui
- Zustand (状态管理)
- TipTap (富文本编辑器)
- Axios + WebSocket

### 后端
- FastAPI (Python异步Web框架)
- SQLAlchemy 2.0 + asyncpg
- PostgreSQL 15
- LangGraph (Agent状态机编排)
- LangChain (LLM调用封装)

### LLM
- DeepSeek V3 (主模型)
- 通义千问 Qwen (备选)

## 项目结构

```
Dzz/
├── backend/                    # FastAPI后端
│   ├── app/
│   │   ├── api/              # 路由层 (11个模块)
│   │   ├── models/           # 数据库模型 (10张表)
│   │   ├── schemas/          # Pydantic验证
│   │   ├── services/         # 业务逻辑 (9个Service)
│   │   │   ├── agents/       # LangGraph Agent
│   │   │   ├── context/      # 四区上下文架构
│   │   │   ├── skills/       # Skill执行模块
│   │   │   └── llm/         # LLM Provider
│   │   └── core/             # 安全 + 异常处理
│   ├── storage/              # 文件存储
│   └── requirements.txt
│
├── frontend/                  # React前端
│   ├── src/
│   │   ├── pages/           # 页面组件
│   │   ├── components/      # UI组件
│   │   ├── stores/           # Zustand Store
│   │   ├── hooks/            # 自定义Hook
│   │   └── lib/              # 工具函数
│   └── package.json
│
├── skills/                   # Skill规则文件
│   └── SKILL.md
│
├── docker-compose.yml        # 容器化配置
│
└── 文档/
    ├── 项目架构文档说明.md   # 详细技术架构
    └── 技术实现方案总结/
```

## 快速开始

### 环境要求

| 组件 | 版本 |
|------|------|
| Python | 3.11+ |
| Node.js | 20+ |
| PostgreSQL | 15 |
| Redis | 7 |

### 本地开发

```bash
# 1. 克隆项目
git clone <repository-url>
cd Dzz

# 2. 后端配置
cd backend
cp .env.example .env
# 编辑 .env 填入配置

# 3. 安装依赖
pip install -r requirements.txt

# 4. 启动后端
uvicorn app.main:app --reload

# 5. 前端配置
cd ../frontend
npm install
cp .env.example .env

# 6. 启动前端
npm run dev
```

### Docker部署

```bash
docker-compose up -d
```

## 开发规范

### 核心原则

1. **根因分析优先**
   - 遇到问题先问"为什么"
   - 寻找根本原因而非表象
   - 采用通用解决方案

2. **架构设计原则**
   - 分层解耦
   - 规则即代码
   - 状态机编排
   - 异步优先
   - 分级容错

### 详细规范

请参阅 [开发规范文档](./.codebuddy/rules/project-development-rules.md)

### 快速参考

请参阅 [快速参考卡片](./.codebuddy/rules/quick-reference.md)

## 主要功能

| 功能 | 描述 |
|------|------|
| 📄 招标书解析 | 上传PDF/Word，AI提取关键信息 |
| 📋 目录框架生成 | 从招标书提取投标书目录结构 |
| ✍️ 投标书生成 | 按章节类型调用不同Skill生成内容 |
| 📦 材料清单管理 | AI提取招标书要求的投标材料 |
| 💬 AI对话修改 | 通过对话交互修改投标书内容 |
| 📚 知识库管理 | 管理企业资质、案例、技术方案 |
| 🔍 质量检查 | AI对生成的投标书进行质检 |
| 📥 导出下载 | 生成标准格式Word文档 |

## 文档版本

| 版本 | 日期 | 说明 |
|------|------|------|
| V1.0 | 2026-03-05 | 初始版本 |
| V2.0 | 2026-03-10 | Skill V4.0、模板严格继承、四区上下文优化 |

## License

MIT
