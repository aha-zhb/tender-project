# 智标AI招投标系统 Ralph Loop 融合实施路线图

> 版本：V1.0  
> 日期：2026-03-20  
> 适用分支：`shijianlun`  
> 关联文档：  
> - [一步到位方案设计.md](/Users/zhanghongbin/CodeBuddy/招投标项目/一步到位方案设计.md)  
> - [实施路线图.md](/Users/zhanghongbin/CodeBuddy/招投标项目/实施路线图.md)  
> 文档定位：在既有“一步到位方案”基础上，给出 Ralph Loop 是否采用、如何采用、哪些开源项目可借鉴、接下来如何落地的最终执行结论。

---

## 一、最终结论

### 1.1 总结论

**采用 Ralph Loop 思想，但不直接采用 Ralph Loop 开源项目作为主框架。**

本项目最终采用的方案是：

**现有主架构不变：**

- 状态机驱动
- 事件驱动
- Agent + Skill-first
- Gene / Capsule 演化
- 自动回归 / 样本基线 / 阶段验收

**在此之上增加 Ralph Loop 外层循环器：**

- 负责“未达阶段验收标准 -> 自动继续下一轮修复”
- 负责“显式 completion verification”
- 负责“多轮修复的退出门与安全控制”

换句话说：

> Ralph Loop 在本项目中的角色，不是替代总体架构，而是作为外层持续优化控制器。


### 1.2 是否直接采用文末几个 Git 项目

**结论：不直接采用为主工程框架。**

原因：

1. 技术栈不匹配  
   文末项目大多面向 Claude Code / AI SDK / DeepAgents / JS 插件生态，而当前项目主链路是 Python + FastAPI + 自研 Skill Runtime。

2. 业务模型不匹配  
   我们是多阶段、强结构化、强格式保真、强可追溯的招投标生产型 Agent，不是单纯通用 Coding Agent。

3. 已有架构积累较深  
   当前项目已经形成：
   - 状态机
   - Workflow artifact
   - Skill/Gene/Capsule
   - Fixtures/Baseline
   - Evaluator
   如果强行迁移开源框架，会破坏现有投资，收益不成比例。


### 1.3 对外部方案的最终采纳策略

采用方式统一为：

- **借鉴机制**
- **不直接替换主框架**
- **必要时做局部实现**

也就是：

1. 借鉴 Ralph Loop 的外层完成判定与持续迭代思想  
2. 借鉴参考项目的 `verifyCompletion`、`circuit breaker`、`resume`、`max iterations` 等机制  
3. 在本项目内做一套 Python 原生实现  

---

## 二、参考项目最终判断

### 2.1 `langchain-ai/deepagents` `ralph_mode`

**判断：可借鉴，不直接采用**

借鉴点：

1. 双层循环结构  
   - 内层 agent/tool loop
   - 外层 Ralph loop

2. `verifyCompletion` 思想  
   适合映射到我们的阶段验收器。

3. 迭代次数上限  
   可直接引入到 `StageLoopRunner`。

不直接采用原因：

- LangChain/DeepAgents 体系过重
- 与当前自研 Skill Runtime 重叠大


### 2.2 `vercel-labs/ralph-loop-agent`

**判断：高价值借鉴，不直接采用**

借鉴点：

1. `verifyCompletion -> {complete, reason}` 机制  
2. 把失败原因回注入下一轮执行  
3. “完成条件”由外部 verifier 决定，而不是模型自评

这与我们当前最契合，建议成为 Ralph Runner 的核心接口设计参考。


### 2.3 `frankbria/ralph-claude-code`

**判断：最值得借鉴机制，不直接采用代码**

重点借鉴：

1. 双退出门  
2. circuit breaker  
3. rate limit / max iterations / timeout  
4. resume / 恢复机制  
5. response analyzer  
6. 监控与日志

这是后续本项目 Ralph Runner 的最重要工程参考来源。


### 2.4 `anthropic/claude-code` ralph-wiggum plugin

**判断：适合作为 Ralph 最小闭环原理参考**

借鉴点：

1. stop hook
2. completion promise
3. max iterations

不直接采用原因：

- 强依赖 Claude Code 插件机制


### 2.5 `ralph-wiggum-marketer`

**判断：弱参考**

可参考：

- 插件组织方式
- 命令化任务管理
- pipeline 状态查询思路

不建议直接采用。

---

## 三、项目最终技术路线

### 3.1 最终架构表达

本项目采用：

```text
State Machine
  -> Stage Orchestrator
    -> Agent + Skill + Tool
    -> Evaluator / Baseline Diff / Rule Checker
    -> Ralph Loop Runner
        -> pass: 下一阶段
        -> fail: 生成 reason / next_actions / retry plan
```

即：

1. **内层主业务执行**
- 由 Skill / Gene / Capsule 完成具体业务能力

2. **中层阶段编排**
- 由 Workflow 状态机控制阶段推进

3. **外层 Ralph Loop**
- 负责在阶段内持续优化直到满足验收器


### 3.2 Ralph Loop 在本项目中的具体角色

Ralph Loop 只接管以下问题：

1. 某阶段结果未达标怎么办
2. 某阶段失败后如何自动再来一轮
3. 如何决定“现在真的可以进入下一阶段”
4. 如何避免无限循环和无效重试

它不接管：

1. Skill 规则本身
2. 文档解析工具
3. 状态机定义
4. 业务数据库模型

---

## 四、必须采用的 Ralph 机制

以下能力必须在本项目中实现，且不可省略：

### 4.1 `verifyCompletion`

每个阶段必须有明确完成判定函数：

- `verify_parse_completion`
- `verify_framework_completion`
- `verify_template_completion`
- `verify_slot_material_completion`
- `verify_fill_completion`
- `verify_format_completion`
- `verify_quality_completion`

输出统一格式：

```json
{
  "complete": false,
  "reason": "目录树缺少关键二级目录：投标人基本情况表",
  "next_actions": [
    "重新执行 skill_01_directory",
    "缩小目录来源文本窗口",
    "复核格式章节锚点"
  ],
  "score": 0.72
}
```


### 4.2 多轮修复循环

当 `verifyCompletion.complete = false` 时：

1. 不直接宣布阶段完成
2. 把 `reason + next_actions` 作为下一轮输入
3. 再调用相关 Skill / Tool
4. 再次验证


### 4.3 双重退出门

阶段结束必须同时满足：

1. `Skill 执行结束`
2. `Evaluator / Verifier 判定通过`

二者缺一不可。


### 4.4 安全控制

必须具备：

1. `max_iterations`
2. `max_stage_duration`
3. `circuit_breaker`
4. `rate_limit`
5. `resume`

这些机制全部必须进入实现，不允许省略。


### 4.5 失败原因结构化

失败原因不能只存字符串，必须结构化：

- `reason_type`
- `reason_message`
- `blocking_fields`
- `blocking_nodes`
- `recommended_fix_actions`

---

## 五、与现有方案融合后的最终分层

### 5.1 保留不变的层

以下层保持当前路线图方向不变：

1. `State Machine`
2. `Workflow Artifacts`
3. `Skill-first`
4. `Gene / Capsule`
5. `Fixtures / Baseline / Regression`
6. `Format Preservation`


### 5.2 新增的 Ralph 层

新增一层：

`backend/app/services/ralph/`

建议模块：

1. `runner.py`
- Ralph loop 运行器

2. `contracts.py`
- `verifyCompletion` 标准协议

3. `policies.py`
- iterations / breaker / timeout / retry policy

4. `stage_hooks.py`
- 各阶段 verify hook

5. `memory.py`
- 读取 artifact、baseline、trace、failure reasons


### 5.3 与 Workflow 的关系

关系定义如下：

- Workflow 决定“当前在什么阶段”
- Ralph Runner 决定“该阶段是否还要继续下一轮”

所以 Ralph Runner 不是新的状态机，而是状态机每个阶段里的子循环器。

---

## 六、最终实施顺序

这是后续开发必须遵守的顺序。

### Phase A：保持现有路线图继续推进

继续完成当前已开始的：

1. Fixtures 样本库扩充
2. Baseline Diff 完善
3. Gene / Capsule 资产化
4. 阶段 Evaluator 完善

原因：

- Ralph Loop 的价值建立在“有明确验收器”之上
- 如果评估器和 baseline 还不完整，Ralph Loop 无法正确工作


### Phase B：引入 Ralph 合同层

必须实现：

1. `verifyCompletion` 协议
2. 阶段完成判定结果结构化
3. `reason / next_actions / score`

这是 Ralph 的第一落地点。


### Phase C：实现 `StageLoopRunner`

先只接两个阶段：

1. `parse`
2. `framework`

原因：

- 这两个阶段最适合先验证 Ralph Loop
- 已有 evaluator 支撑较好


### Phase D：接入 `slot_material`

让模板和空位阶段也进入 Ralph 外层循环。


### Phase E：接入 `fill / format / quality`

形成完整全链路：

`解析 -> 目录 -> 模板 -> 空位 -> 填充 -> 格式 -> 质检`

全部可循环优化。


### Phase F：将 Gene/Capsule 引入 Ralph 的 next action

这一步非常关键：

- Ralph 给出 `next_actions`
- Agent 不是自由发挥，而是优先选择合适的 Gene/Capsule 组合

这会让 Ralph Loop 真正适配我们的 Skill-first 架构，而不是变成纯 prompt 反复调用。

---

## 七、哪些事情现在就禁止做

为了避免偏航，后续开发中禁止以下行为：

1. 不允许因为看到 Ralph 好用，就推翻现有 Workflow / Skill 架构
2. 不允许引入某个外部 Ralph 项目后强行重构全栈
3. 不允许把 Ralph 实现成简单 while 循环
4. 不允许只做“自动重试”，不做 completion verification
5. 不允许没有 breaker / max_iterations 就上线阶段循环

---

## 八、接下来开发的强制任务

从现在起，后续开发优先级强制调整为：

### T1
继续扩充真实 fixtures：

- 成功样本
- 退化样本
- 失败样本


### T2
完善阶段 evaluator：

- parse
- framework
- slot_material
- fill
- format
- quality


### T3
实现 `verifyCompletion` 标准协议


### T4
实现 `StageLoopRunner`


### T5
接入 `parse/framework`


### T6
接入 `slot_material`


### T7
将 Gene/Capsule 索引接入 next action 选择

---

## 九、最终完成标准

只有当以下条件同时满足，才可以认为 Ralph Loop 融合完成：

1. 每个主要阶段都有 verifier
2. 每个主要阶段都能多轮优化
3. 每个阶段都有 max iteration / breaker / timeout
4. 每个阶段都能结构化给出失败原因
5. 每个阶段都能把 reason 注回下一轮执行
6. Gene / Capsule 能参与下一轮修复策略选择
7. 回归体系能识别：
   - 成功
   - 退化
   - 失败

---

## 十、参考资料

### Ralph Loop 相关文章

- Ralph Loop 中文解读文章：  
  https://blog.csdn.net/xingxuechao/article/details/156947713

### 文中参考的开源项目

- DeepAgents Ralph Mode：  
  https://github.com/langchain-ai/deepagents/tree/main/examples/ralph_mode

- Vercel Ralph Loop Agent：  
  https://github.com/vercel-labs/ralph-loop-agent

- Ralph Claude Code：  
  https://github.com/frankbria/ralph-claude-code

- Anthropic Claude Code Ralph Plugin：  
  https://github.com/anthropics/claude-code/blob/main/plugins/ralph-wiggum/README.md

- Ralph Wiggum Marketer：  
  https://github.com/muratcankoylan/ralph-wiggum-marketer

---

## 十一、一句话执行指令

> 后续开发一律按“保留现有主架构 + 引入 Ralph 外层完成循环 + 不直接迁入外部开源框架 + 优先把 verifier / baseline / fixtures / StageLoopRunner 做实”的原则推进。
