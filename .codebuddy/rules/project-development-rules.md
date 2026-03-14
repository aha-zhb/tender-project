# 智标AI招投标系统 - 开发规范与指导原则

> **项目名称**: 智标AI招投标系统  
> **版本**: V1.0  
> **创建日期**: 2026年3月11日  
> **文档定位**: 通用开发规范，贯穿项目全生命周期

---

## 一、核心开发原则

### 1.1 根因分析优先原则

```
❌ 错误做法：看到问题修问题，头痛医头，脚痛医脚
✅ 正确做法：先分析问题根因，再寻找通用解决方案
```

**具体要求**：
- 每次修复问题时，必须先回答"为什么会出现这个问题"
- 如果是首次出现的问题，需要设计通用的解决方案，防止类似问题再次发生
- 解决方案应该考虑扩展性，不能只针对当前具体问题

**判断标准**：
- 问题是否可能重复出现？
- 问题的根本原因是什么？
- 是否有更通用的设计方案可以避免此类问题？

### 1.2 架构设计原则

| 原则 | 说明 | 实现方式 |
|------|------|---------|
| **分层解耦** | 各层职责清晰，可独立演进 | API → Service → Agent → Skill → LLM |
| **规则即代码** | 业务规则沉淀为可维护文件 | Markdown SOP 格式的 Skill 定义 |
| **状态机编排** | 复杂流程可视化、可调试 | LangGraph 有向图 |
| **异步优先** | 适合 IO 密集型任务 | FastAPI + asyncpg 全链路异步 |
| **渐进式披露** | 避免上下文膨胀 | Skill 按需加载，四区上下文管理 |
| **数据驱动路由** | 根据数据有无选择策略 | original_template_fragments 判空 |
| **分级容错** | 单点失败不阻塞全局 | 超时保护 + 重试 + 兜底内容 |
| **招标书为准** | 严格以原文为准，不自动补充 | 模板/目录/材料清单全部从招标书提取 |

### 1.3 代码质量原则

```
🔍 审查清单（每次提交前必检）：
□ 新增代码是否引入新的依赖？如需引入，说明原因
□ 是否有重复代码可以抽取为公共方法？
□ 错误处理是否完整？（try/catch/finally）
□ 日志记录是否充分？（关键操作、异常）
□ 是否有硬编码需要提取为配置？
□ 单元测试是否覆盖核心逻辑？
□ 性能影响是否可接受？（数据库查询、N+1问题）
```

---

## 二、问题分析与解决规范

### 2.1 问题分类与处理策略

| 问题类型 | 处理策略 | 示例 |
|---------|---------|------|
| **Bug修复** | 根因分析 → 通用方案 → 验证 | 前端fetchProjects无try/catch导致卡死 |
| **功能新增** | 架构评估 → 复用现有能力 → 实现 | 新增质量检查模块 |
| **性能优化** | 瓶颈定位 → 方案对比 → 渐进优化 | 章节串行改并行 |
| **技术债务** | 优先级评估 → 计划迭代 | 断点续传、LLM缓存 |

### 2.2 根因分析模板

```markdown
## 问题描述
[简要描述问题现象]

## 问题影响
- 影响范围：
- 严重程度：

## 根因分析
### 直接原因
[导致问题的直接技术原因]

### 根本原因
[为什么会产生这个原因？设计缺陷？流程问题？]

### 类似问题排查
[是否有其他类似问题？是否需要一并处理？]

## 解决方案
### 方案对比
| 方案 | 优点 | 缺点 | 适用场景 |
|------|------|------|---------|
| 方案A | ... | ... | ... |
| 方案B | ... | ... | ... |

### 最终方案
[选定的解决方案及理由]

## 实施计划
1. [步骤1]
2. [步骤2]

## 验证方法
[如何验证修复有效？]
```

### 2.3 通用解决方案模板

```python
# ❌ 错误：只解决当前具体问题
def handle_specific_error():
    if error_type == "A":
        fix_type_a()
    elif error_type == "B":
        fix_type_b()

# ✅ 正确：设计通用解决方案
class ErrorHandler:
    """通用错误处理基类"""
    
    def __init__(self):
        self.error_registry = {}
    
    def register(self, error_type: str, handler: Callable):
        """注册错误处理器"""
        self.error_registry[error_type] = handler
    
    def handle(self, error: Exception):
        """统一入口：根据错误类型分发处理"""
        error_type = self._classify(error)
        handler = self.error_registry.get(error_type, self._default_handler)
        return handler(error)
```

---

## 三、模块设计规范

### 3.1 API层规范

```
请求流程：Client → JWT验证 → 权限检查 → 业务逻辑 → 响应格式化

✅ 必须包含：
- 请求参数校验（Pydantic V2）
- 统一的错误响应格式
- 详细的日志记录
- 适当的超时控制

❌ 禁止：
- 业务逻辑直接写在路由中
- 硬编码错误消息
- 敏感信息暴露在日志中
```

### 3.2 Service层规范

```
Service职责：
├── 业务逻辑编排
├── 事务管理
├── 外部服务调用
└── 数据转换

✅ 必须包含：
- 清晰的输入输出定义
- 完整的错误处理
- 事务边界清晰
- 可测试性（依赖注入）
```

### 3.3 Agent/Skill层规范

```
设计原则："规则即代码"

Skill文件结构：
skills/
├── SKILL.md              # 规则定义（SOP格式）
├── skill_loader.py       # 加载器
├── skill_parser.py       # 解析器
├── skill_executor.py     # 执行器
└── output_validator.py   # 输出校验

✅ 必须包含：
- 输入输出规范（JSON Schema）
- 多步骤执行流程
- 输出校验规则
- 降级策略
```

### 3.4 前端层规范

```
组件设计原则：
- 单一职责
- 可复用性
- 状态可控
- Props接口清晰

状态管理（Zustand）：
- 每个Store职责明确
- 异步操作必须try/catch
- 失败时正确重置loading状态
```

---

## 四、数据模型规范

### 4.1 数据库设计原则

| 原则 | 说明 |
|------|------|
| **范式化** | 减少数据冗余，但不过度 |
| **可扩展** | 预留JSONB字段应对变化 |
| **审计友好** | 关键表包含created_at/updated_at |
| **命名一致** | 统一使用snake_case |

### 4.2 JSONB字段使用规范

```python
# ✅ 正确：合理使用JSONB
class TenderAnalysis(BaseModel):
    """招标解析结果 - 使用JSONB存储动态结构"""
    bid_directory_framework: dict  # 目录框架，结构可变
    format_templates: dict         # 格式模板
    slot_list: list               # 坑位清单
    scoring_table_detail: dict    # 评分表明细

# ❌ 避免：过度使用JSONB
# 对于稳定的、需要在数据库层面查询的字段，应创建独立列
```

---

## 五、LLM调用规范

### 5.1 模型选择原则

| 场景 | 推荐模型 | 说明 |
|------|---------|------|
| 深度分析 | DeepSeek V3 | 理解能力强 |
| 快速响应 | Qwen Turbo | 速度快 |
| 开发调试 | Mock Provider | 预定义JSON |
| 降级兜底 | Qwen Max | 稳定性优先 |

### 5.2 Prompt设计原则

```
✅ 好的Prompt：
- 角色明确
- 输入输出格式清晰
- 约束条件清晰
- few-shot示例（必要时）

❌ 避免：
- 过长（超过上下文窗口30%）
- 模糊不清的要求
- 缺少示例导致理解偏差
```

### 5.3 错误处理与降级

```python
# 分级降级策略
async def call_llm_with_fallback(prompt: str, context: dict):
    """LLM调用，支持多级降级"""
    
    # 第一级：DeepSeek V3（主模型）
    try:
        return await call_deepseek(prompt, context, timeout=60)
    except TimeoutError:
        pass
    
    # 第二级：Qwen（降级）
    try:
        return await call_qwen(prompt, context, timeout=60)
    except Exception:
        pass
    
    # 第三级：Mock（兜底，开发/测试）
    return get_mock_response(prompt, context)
```

---

## 六、日志与监控规范

### 6.1 日志级别

| 级别 | 使用场景 |
|------|---------|
| DEBUG | 开发调试信息 |
| INFO | 关键业务操作 |
| WARNING | 可恢复的异常 |
| ERROR | 需要关注的错误 |
| CRITICAL | 系统级严重问题 |

### 6.2 日志内容规范

```python
# ✅ 正确：结构化日志
logger.info(
    "tender_analysis_completed",
    extra={
        "project_id": project_id,
        "duration_ms": duration,
        "sections_count": len(sections),
        "templates_count": len(templates)
    }
)

# ❌ 避免：信息不足或过度
logger.info("分析完成")  # 信息不足
logger.info(f"项目{project_id}分析完成，耗时{duration}ms")  # 结构化不足
```

---

## 七、测试规范

### 7.1 测试金字塔

```
        /\
       /  \      E2E测试（少量）
      /----\     集成测试（中等）
     /      \    单元测试（大量）
    /--------\
```

### 7.2 单元测试规范

```python
# ✅ 好的单元测试
class TestChapterClassifier:
    """章节分类器测试"""
    
    def test_classify_technical_section(self):
        """技术方案类章节识别"""
        # Arrange
        title = "施工组织设计方案"
        
        # Act
        result = classifier.classify(title)
        
        # Assert
        assert result == ChapterType.TECHNICAL
    
    def test_classify_with_keywords(self):
        """多关键词匹配"""
        # 多个测试用例...
```

### 7.3 集成测试场景

```
必须覆盖的集成场景：
□ API认证流程（注册/登录/刷新Token）
□ 项目创建流程（CRUD）
□ 招标书解析流程（上传→解析→结果）
□ 投标书生成流程（生成→版本管理）
□ 文件导出流程（Word生成）
□ WebSocket实时推送
```

---

## 八、部署与运维规范

### 8.1 环境划分

| 环境 | 用途 | 特点 |
|------|------|------|
| 开发 | 本地开发 | 热重载，详细日志 |
| 测试 | CI/CD自动化测试 | 自动化，隔离数据 |
| 预发布 | 上线前验证 | 接近生产，真实数据 |
| 生产 | 正式环境 | 稳定，高可用 |

### 8.2 容器化规范

```yaml
# Docker Compose 服务划分
services:
  frontend:
    build: ./frontend
    ports:
      - "3000:80"
  
  backend:
    build: ./backend
    environment:
      - DATABASE_URL=postgresql://...
      - REDIS_URL=redis://...
    depends_on:
      - postgres
      - redis
  
  postgres:
    image: postgres:15
    volumes:
      - postgres_data:/var/lib/postgresql/data
  
  redis:
    image: redis:7
```

---

## 九、代码审查规范

### 9.1 提交前自检

```markdown
## 代码提交检查清单

### 功能性
- [ ] 代码逻辑正确，实现了预期功能
- [ ] 边界情况已考虑
- [ ] 错误处理完整

### 可维护性
- [ ] 代码可读性良好
- [ ] 无重复代码
- [ ] 变量/函数命名清晰

### 性能
- [ ] 无明显性能问题
- [ ] 数据库查询已优化（无N+1）
- [ ] 资源使用合理

### 安全
- [ ] 无敏感信息泄露
- [ ] 权限校验正确
- [ ] 输入验证完整

### 测试
- [ ] 单元测试通过
- [ ] 集成测试覆盖核心流程
```

### 9.2 Commit Message规范

```
<type>(<scope>): <subject>

<body>

<footer>

类型说明：
- feat: 新功能
- fix: Bug修复
- docs: 文档更新
- style: 代码格式
- refactor: 重构
- perf: 性能优化
- test: 测试相关
- chore: 构建/工具

示例：
fix(chatStore): 修复API失败时isLoading无法重置的问题

- 添加try/catch包裹fetchProjects
- 失败时正确设置isLoading=false
- 拦截器同时处理401和403错误

Closes #123
```

---

## 十、文档维护规范

### 10.1 必要文档

| 文档 | 更新时机 | 负责人 |
|------|---------|--------|
| 项目架构文档 | 重大架构变更 | 技术负责人 |
| API接口文档 | 接口变更 | 后端开发 |
| 部署文档 | 部署流程变更 | 运维/后端 |
| README.md | 新成员加入 | 项目成员 |

### 10.2 注释规范

```python
# ✅ 必要的注释
class CommitmentExtractor:
    """承诺提取器
    
    从招标书和投标书中提取4类承诺：
    - 价格承诺
    - 时间承诺
    - 技术承诺
    - 服务承诺
    
    使用32种正则模式匹配，支持中英文。
    """
    
    def extract(self, text: str) -> List[Commitment]:
        """提取文本中的承诺信息
        
        Args:
            text: 待分析的文本
            
        Returns:
            承诺列表，按置信度排序
        """
        pass
```

---

## 十一、常见问题处理指引

### 11.1 前端问题

| 问题 | 根因分析方向 | 通用解决方案 |
|------|-------------|-------------|
| 页面卡死 | 异步操作无try/catch，loading状态未重置 | 统一在finally中重置状态 |
| 数据不更新 | 状态管理未正确触发更新 | 使用Zustand的set或subscribe |
| 接口401/403 | Token过期未处理 | 统一拦截器处理+自动刷新 |

### 11.2 后端问题

| 问题 | 根因分析方向 | 通用解决方案 |
|------|-------------|-------------|
| 响应超时 | LLM调用慢/数据库查询慢 | 超时控制+降级策略 |
| 数据不一致 | 事务边界不清/异步问题 | 明确事务范围+补偿机制 |
| 内存泄漏 | 大对象未释放/缓存无限增长 | 资源生命周期管理 |

### 11.3 LLM问题

| 问题 | 根因分析方向 | 通用解决方案 |
|------|-------------|-------------|
| 输出格式不稳定 | Prompt不够清晰 | 强化输出格式要求+验证 |
| 内容质量差 | Prompt信息不足/模型选择不当 | 优化Prompt/切换模型 |
| 调用失败 | 网络/配额/服务问题 | 降级策略+重试+兜底 |

---

## 十二、版本迭代规范

### 12.1 版本号规范

```
主版本.次版本.修订号

- 主版本：架构重大变更，不兼容的API修改
- 次版本：新增功能，向后兼容
- 修订号：Bug修复，向后兼容

示例：V2.0.1
- V2: 主版本
- .0: 次版本（新增质量检查模块）
- .1: 修订号（修复章节生成超时问题）
```

### 12.2 变更记录模板

```markdown
## V2.0.1 (2026-03-10)

### 新增
- 质量检查模块（QualityCheckGraph）

### 优化
- 四区上下文压缩算法
- 超时保护分级策略

### 修复
- #123: 修复fetchProjects无try/catch导致卡死
- #124: 修复403错误未触发Token刷新

### 文档
- 更新项目架构文档说明.md
```

---

## 附录

### A. 技术栈版本

| 组件 | 版本 |
|------|------|
| Python | 3.11+ |
| FastAPI | 0.109+ |
| SQLAlchemy | 2.0+ |
| PostgreSQL | 15 |
| Redis | 7 |
| Node.js | 20+ |
| React | 18 |
| Vite | 5 |

### B. 参考资料

- [项目架构文档说明.md](./项目架构文档说明.md) - 详细技术架构
- [Skill开发规范](./skills/SKILL.md) - Skill规则定义
- [API接口文档](./docs/api.md) - 接口详细说明

---

> **最后更新**: 2026年3月11日  
> **维护人**: CodeBuddy Development Team
