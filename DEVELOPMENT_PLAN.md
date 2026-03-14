# 智标AI招投标系统 - 开发计划

> **版本**: V1.0  
> **创建日期**: 2026年3月11日  
> **基于架构**: 项目架构文档说明 V2.0

---

## 开发阶段总览

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         开发阶段总览                                    │
├─────────────────────────────────────────────────────────────────────────┤
│  阶段1: 基础架构 (1-2天)                                               │
│  ├── 项目结构搭建                                                      │
│  ├── Docker环境配置                                                    │
│  └── 开发规范制定                                                      │
│                                                                         │
│  阶段2: 后端-数据库与模型 (2-3天)                                     │
│  ├── 数据库配置                                                        │
│  ├── 10张核心表                                                        │
│  └── Pydantic Schema                                                  │
│                                                                         │
│  阶段3: 后端-API与服务 (3-4天)                                        │
│  ├── 11个路由模块                                                      │
│  ├── 9个Service                                                        │
│  └── 核心业务逻辑                                                      │
│                                                                         │
│  阶段4: LLM能力层 (2-3天)                                             │
│  ├── LLM Provider抽象                                                  │
│  ├── DeepSeek/Qwen集成                                                 │
│  └── 上下文管理                                                        │
│                                                                         │
│  阶段5: Skill框架 (3-4天)                                             │
│  ├── Skill加载器/解析器                                                │
│  ├── 16个执行模块                                                      │
│  └── 11个分析Skill                                                     │
│                                                                         │
│  阶段6: Agent编排 (2-3天)                                            │
│  ├── LangGraph状态图                                                   │
│  ├── 4个核心Graph                                                      │
│  └── 承诺提取器                                                        │
│                                                                         │
│  阶段7: 前端基础 (2-3天)                                              │
│  ├── 项目初始化                                                        │
│  ├── 路由配置                                                          │
│  └── 状态管理                                                          │
│                                                                         │
│  阶段8: 前端功能 (3-4天)                                              │
│  ├── 页面组件                                                          │
│  ├── 工作流组件                                                        │
│  └── 对话面板                                                          │
│                                                                         │
│  阶段9: 集成与部署 (2天)                                               │
│  ├── 集成测试                                                          │
│  └── Docker部署                                                        │
│                                                                         │
│  总计: 约 17-24 工作日                                                 │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 阶段1：项目基础架构搭建

### 目标
- 创建完整的项目目录结构
- 配置开发环境
- 建立开发规范

### 任务清单

#### 1.1 项目结构创建
- [ ] `backend/` - 后端主目录
- [ ] `backend/app/` - FastAPI应用
- [ ] `backend/app/api/` - API路由
- [ ] `backend/app/models/` - 数据库模型
- [ ] `backend/app/schemas/` - Pydantic模型
- [ ] `backend/app/services/` - 业务逻辑
- [ ] `backend/storage/` - 文件存储
- [ ] `frontend/` - 前端主目录
- [ ] `frontend/src/pages/` - 页面
- [ ] `frontend/src/components/` - 组件
- [ ] `frontend/src/stores/` - 状态管理
- [ ] `skills/` - Skill规则文件

#### 1.2 配置文件
- [ ] `docker-compose.yml` - 容器编排
- [ ] `backend/requirements.txt` - Python依赖
- [ ] `backend/.env.example` - 环境变量示例
- [ ] `frontend/package.json` - NPM配置
- [ ] `frontend/.env.example` - 前端环境变量

#### 1.3 开发工具配置
- [ ] `pyproject.toml` / `setup.py` - Python项目配置
- [ ] `alembic.ini` - 数据库迁移配置
- [ ] `eslint.config.js` - 前端代码检查
- [ ] `.gitignore` - Git忽略文件

### 交付物
- [ ] 可运行的基础项目骨架
- [ ] Docker环境可启动
- [ ] 开发规范文档

---

## 阶段2：后端-数据库与模型

### 目标
- 配置PostgreSQL数据库
- 创建10张核心表
- 实现数据访问层

### 任务清单

#### 2.1 数据库配置
- [ ] `database.py` - 异步数据库连接
- [ ] `config.py` - 配置管理
- [ ] Alembic迁移配置

#### 2.2 数据模型 (10张表)
- [ ] `models/user.py` - User表
- [ ] `models/project.py` - Project表
- [ ] `models/document.py` - Document表
- [ ] `models/tender_analysis.py` - TenderAnalysis表（核心）
- [ ] `models/material_checklist.py` - MaterialChecklist表
- [ ] `models/bid_version.py` - BidVersion表
- [ ] `models/bid_template.py` - BidTemplate表
- [ ] `models/conversation.py` - Conversation表
- [ ] `models/chat_message.py` - ChatMessage表
- [ ] `models/knowledge_item.py` - KnowledgeItem表

#### 2.3 Pydantic Schema
- [ ] `schemas/user.py` - 用户相关
- [ ] `schemas/project.py` - 项目相关
- [ ] `schemas/document.py` - 文档相关
- [ ] `schemas/tender_analysis.py` - 招标解析
- [ ] `schemas/material.py` - 材料相关
- [ ] `schemas/bid.py` - 投标书相关
- [ ] `schemas/chat.py` - 对话相关
- [ ] `schemas/knowledge.py` - 知识库相关

### 交付物
- [ ] 数据库连接池可正常使用
- [ ] 10张表可通过Alembic创建
- [ ] CRUD操作可用

---

## 阶段3：后端-API与服务

### 目标
- 实现11个API路由模块
- 实现9个Service层
- 完整的业务逻辑

### 任务清单

#### 3.1 API路由 (11个模块)
- [ ] `api/auth.py` - 认证（注册/登录/刷新）
- [ ] `api/projects.py` - 项目CRUD
- [ ] `api/documents.py` - 文档上传/解析
- [ ] `api/materials.py` - 材料清单
- [ ] `api/bids.py` - 投标书生成/版本
- [ ] `api/chat.py` - AI对话
- [ ] `api/quality.py` - 质量检查
- [ ] `api/knowledge.py` - 知识库
- [ ] `api/templates.py` - 模板管理
- [ ] `api/websocket.py` - WebSocket实时推送
- [ ] `api/common.py` - 通用接口

#### 3.2 Service层 (9个)
- [ ] `services/auth_service.py` - 认证服务
- [ ] `services/project_service.py` - 项目服务
- [ ] `services/document_service.py` - 文档服务
- [ ] `services/bid_service.py` - 投标书服务
- [ ] `services/chat_service.py` - 对话服务
- [ ] `services/export_service.py` - 导出服务
- [ ] `services/material_service.py` - 材料服务
- [ ] `services/knowledge_service.py` - 知识库服务
- [ ] `services/template_service.py` - 模板服务

#### 3.3 核心功能
- [ ] JWT认证与刷新
- [ ] 文件上传/下载
- [ ] WebSocket管理

### 交付物
- [ ] 完整的RESTful API
- [ ] JWT认证可用
- [ ] 文件上传下载正常
- [ ] WebSocket推送正常

---

## 阶段4：LLM能力层

### 目标
- 抽象LLM Provider
- 集成DeepSeek/Qwen
- 实现四区上下文管理

### 任务清单

#### 4.1 LLM Provider
- [ ] `llm/base.py` - Provider抽象基类
- [ ] `llm/deepseek.py` - DeepSeek实现
- [ ] `llm/qwen.py` - 阿里云Qwen实现
- [ ] `llm/mock.py` - Mock开发调试
- [ ] `llm/factory.py` - Provider工厂
- [ ] `llm/client.py` - 统一客户端

#### 4.2 上下文管理
- [ ] `context/manager.py` - 上下文管理器
- [ ] `context/zones.py` - 四区架构实现
- [ ] `context/token_counter.py` - Token计数
- [ ] `context/compressor.py` - 上下文压缩
- [ ] `context/commitment.py` - 承诺提取器

#### 4.3 工具函数
- [ ] `llm/prompts.py` - Prompt模板
- [ ] `llm/retry.py` - 重试机制
- [ ] `llm/rate_limit.py` - 限流控制

### 交付物
- [ ] 多模型可切换
- [ ] 上下文控制在4000 tokens
- [ ] 承诺提取可用

---

## 阶段5：Skill框架

### 目标
- 实现"规则即代码"框架
- 16个执行模块
- 11个分析Skill

### 任务清单

#### 5.1 Skill核心框架
- [ ] `skills/skill_loader.py` - 加载器
- [ ] `skills/skill_parser.py` - 解析器
- [ ] `skills/skill_executor.py` - 执行器
- [ ] `skills/output_validator.py` - 输出校验
- [ ] `skills/skill_registry.py` - 注册表
- [ ] `skills/context_builder.py` - 上下文构建

#### 5.2 生成类Skill (3个)
- [ ] `skills/generation/skill_based_generator.py` - 模板生成
- [ ] `skills/generation/context_aware_generator.py` - 上下文生成
- [ ] `skills/generation/enhanced_generator.py` - 增强生成

#### 5.3 分析类Skill (11个)
- [ ] `skills/analysis/deep_tender_analyzer.py` - 深度招标分析
- [ ] `skills/analysis/tender_analyzer.py` - 传统招标分析
- [ ] `skills/analysis/directory_extractor.py` - 目录提取
- [ ] `skills/analysis/docx_fragment_extractor.py` - DOCX片段提取
- [ ] `skills/analysis/template_extractor.py` - 模板提取
- [ ] `skills/analysis/table_extractor.py` - 表格提取
- [ ] `skills/analysis/scoring_table_parser.py` - 评分表解析
- [ ] `skills/analysis/chapter_content_extractor.py` - 章节内容提取
- [ ] `skills/analysis/dynamic_requirement_extractor.py` - 动态材料提取
- [ ] `skills/analysis/requirement_extractor.py` - 传统材料提取

#### 5.4 文档处理
- [ ] `skills/document/pdf_parser.py` - PDF解析
- [ ] `skills/document/docx_parser.py` - Word解析

#### 5.5 其他Skill
- [ ] `skills/quality/quality_checker.py` - 质量检查
- [ ] `skills/knowledge/retriever.py` - 知识检索

### 交付物
- [ ] Skill可动态加载
- [ ] 规则可独立修改
- [ ] 输出可校验

---

## 阶段6：Agent编排

### 目标
- 实现LangGraph状态图
- 4个核心Graph
- 承诺一致性机制

### 任务清单

#### 6.1 招标分析Graph
- [ ] `agents/tender_analysis/graph.py` - 状态图定义
- [ ] `agents/tender_analysis/nodes.py` - 4个节点
- [ ] `agents/tender_analysis/state.py` - 状态定义

#### 6.2 投标书生成Graph
- [ ] `agents/bid_generation/graph.py` - 状态图定义
- [ ] `agents/bid_generation/nodes.py` - 生成节点
- [ ] `agents/bid_generation/router.py` - 数据路由

#### 6.3 对话修改Graph
- [ ] `agents/chat_modify/graph.py` - 状态图定义
- [ ] `agents/chat_modify/nodes.py` - 修改节点

#### 6.4 质量检查Graph
- [ ] `agents/quality_check/graph.py` - 状态图定义
- [ ] `agents/quality_check/nodes.py` - 检查节点

#### 6.5 辅助功能
- [ ] `agents/checkpoint_manager.py` - 断点续传
- [ ] `agents/parallel_scheduler.py` - 并行调度

### 交付物
- [ ] 4个LangGraph可用
- [ ] 流程可追踪调试
- [ ] 支持断点续传

---

## 阶段7：前端基础

### 目标
- 创建React项目
- 配置路由
- 状态管理

### 任务清单

#### 7.1 项目初始化
- [ ] Vite + React + TypeScript
- [ ] TailwindCSS配置
- [ ] shadcn/ui配置
- [ ] 目录结构创建

#### 7.2 路由配置
- [ ] `react-router-dom` 配置
- [ ] 页面路由定义
- [ ] 权限路由守卫

#### 7.3 状态管理
- [ ] `stores/authStore.ts` - 认证状态
- [ ] `stores/projectStore.ts` - 项目状态
- [ ] `stores/chatStore.ts` - 对话状态
- [ ] `stores/editorStore.ts` - 编辑状态
- [ ] `stores/knowledgeStore.ts` - 知识库状态

#### 7.4 基础组件
- [ ] Layout组件
- [ ] Header组件
- [ ] 侧边栏组件
- [ ] 通用UI组件

### 交付物
- [ ] 前端项目可运行
- [ ] 路由正常跳转
- [ ] 状态管理可用

---

## 阶段8：前端功能

### 目标
- 实现核心页面
- 工作流组件
- 对话面板

### 任务清单

#### 8.1 页面组件
- [ ] `pages/HomePage.tsx` - 首页
- [ ] `pages/DashboardPage.tsx` - 仪表盘
- [ ] `pages/ProjectWorkspace.tsx` - 项目工作空间
- [ ] `pages/KnowledgePage.tsx` - 知识库

#### 8.2 项目工作空间
- [ ] 工作流步骤条
- [ ] 文件上传组件
- [ ] 文档预览组件
- [ ] 材料清单组件
- [ ] 章节树组件
- [ ] AI对话面板

#### 8.3 核心功能
- [ ] 文件拖拽上传
- [ ] PDF/DOCX预览
- [ ] 实时进度推送
- [ ] 对话流交互

### 交付物
- [ ] 完整页面可交互
- [ ] 工作流可执行
- [ ] 对话功能可用

---

## 阶段9：集成与部署

### 目标
- 前后端集成
- 自动化测试
- Docker部署

### 任务清单

#### 9.1 集成测试
- [ ] API集成测试
- [ ] 端到端测试
- [ ] 性能测试

#### 9.2 部署配置
- [ ] Dockerfile优化
- [ ] Nginx配置
- [ ] 环境变量配置
- [ ] CI/CD配置

#### 9.3 文档
- [ ] 部署文档
- [ ] API文档更新
- [ ] README更新

### 交付物
- [ ] 系统可完整运行
- [ ] 部署文档完备

---

## 开发优先级

### P0 - 核心功能（必须先完成）
1. 数据库模型
2. 基础API
3. LLM调用
4. Skill框架
5. 招标书解析
6. 投标书生成
7. 前端基础框架

### P1 - 重要功能
1. 质量检查
2. 对话修改
3. 知识库
4. 导出功能
5. WebSocket

### P2 - 增强功能
1. 断点续传
2. 并行生成
3. 向量检索
4. 多人协作

---

## 技术风险与应对

| 风险 | 影响 | 应对措施 |
|------|------|---------|
| LLM响应不稳定 | 生成质量波动 | 多模型降级 + 兜底策略 |
| 长文档处理 | 内存/超时 | 分段处理 + 进度推送 |
| 并发控制 | 数据一致性 | 事务管理 + 乐观锁 |
| 上下文膨胀 | Token超限 | 四区压缩 + 滑动窗口 |

---

## 里程碑

| 里程碑 | 目标 | 预计时间 |
|--------|------|---------|
| M1 | 项目骨架可运行 | 第1周末 |
| M2 | 后端核心完成 | 第2周末 |
| M3 | LLM+Skill完成 | 第3周末 |
| M4 | 前端可用 | 第4周末 |
| M5 | 完整系统集成 | 第5周末 |
| M6 | 测试与优化 | 第6周末 |

---

> **最后更新**: 2026年3月11日
