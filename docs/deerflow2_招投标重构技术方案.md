# 基于 DeerFlow 2.0 的招投标项目重构技术方案

## 1. 目标与结论

本方案的目标不是继续在现有 `parse -> framework -> slot_material` 基础上做局部补丁，而是：

1. 以 DeerFlow 2.0 作为新的运行时与状态管理底座；
2. 保留当前项目中与招投标业务强相关的规则、抽取经验和评估逻辑；
3. 重建上下文管理、节点建模、产物组织、调试留痕与后续生成链路；
4. 直接一次性替换现有分析架构，不采用双轨并行对照运行。

结论：

- 当前项目在代码层面的主要瓶颈，不是某个 prompt 或某个 stage 的小问题，而是：
  - 阶段间上下文断裂；
  - 数据模型缺少单一真相源；
  - LLM 判断与工程逻辑混杂；
  - 调试视角停留在阶段级，缺少节点级 trace。
- DeerFlow 2.0 适合作为新的底座，原因不在于它“懂招投标”，而在于它对 `thread state / workspace / artifacts / skills / execution trace` 的组织方式更成熟。
- 业务逻辑不能照搬 DeerFlow，必须在其底座上重建招投标领域模型。


## 2. 当前项目的核心问题

结合当前代码，问题主要集中在以下几类。

### 2.1 上下文在阶段间断裂

当前主流程见 [parse_pipeline.py](/Users/zhanghongbin/CodeBuddy/招投标项目/backend/app/services/parse_pipeline.py)：

1. `parse`
2. `framework`
3. `slot_material`

虽然前期已经做过“节点窗口透传”的改进，但本质上仍是三次独立理解：

- `parse` 先产出一批全局抽取结果；
- `framework` 再对目录做一次独立理解；
- `slot_material` 再按节点逐个调 `skill_11_template_slots` 做模板、空位、材料抽取。

这会导致：

- 同一段招标书内容被重复判断；
- 前一步只留下标题或窗口摘要，后一步再重新猜边界；
- 节点、模板、空位、材料之间难以严格一一对应。

### 2.2 数据模型分散，没有单一真相源

当前 [TenderAnalysis](/Users/zhanghongbin/CodeBuddy/招投标项目/backend/app/models/tender_analysis.py) 中同时维护了：

- `bid_directory_framework`
- `format_templates`
- `slot_list`
- `original_template_fragments`
- `scoring_table_detail`
- `tender_chapter_content`

而 `tender_chapter_content` 内又嵌套：

- `framework_stage`
- `slot_material_stage`
- `artifact_baseline`
- `workflow_trace`

这意味着：

- 一个章节的完整状态分散在多个 JSON 字段和多个产物里；
- 很难明确“哪一份才是最终可信结果”；
- 排查某个节点问题时需要跨多个文件和结构来回比对。

### 2.3 LLM 与工程逻辑边界不清

当前 [parse_tools.py](/Users/zhanghongbin/CodeBuddy/招投标项目/backend/app/services/parse_tools.py) 中：

- LLM 负责一部分抽取；
- 工程代码负责部分 fallback；
- 工程代码还负责 PDF 表格抽取、slot/material 聚合、ancestor 继承等逻辑。

这导致：

- 出问题时很难第一时间判断是 LLM 没答好，还是答好了但被截断，还是答好了但后处理覆盖掉了；
- fallback 往往把根因掩盖掉；
- 调试成本高。

### 2.4 可观测性不足

虽然当前已经有：

- `workflow_trace`
- `framework_evaluation`
- `slot_material_evaluation`
- runtime 导出

但这些主要还是阶段级视图。

系统仍缺少节点级可观测性：

- 每个节点的输入窗口；
- 每个节点的 prompt；
- 原始 LLM 返回；
- JSON 解析结果；
- fallback 原因；
- 最终落库结果。

这也是为什么类似“投标人基本情况表”这种问题，最后必须专门做单节点复现才能找到根因。


## 3. 重构原则

### 3.1 节点中心

系统内部的唯一核心对象改为 `TenderNode`，而不是 `framework_stage.json` 或 `slot_material_stage.json`。

每个节点统一承载：

- 目录信息；
- 原文锚点；
- 窗口上下文；
- 模板正文；
- 表格结构；
- 空位列表；
- 材料列表；
- evidence / warnings；
- 原始 LLM 输出；
- 校验状态；
- 评估结果。

### 3.2 一次理解，多次整理

不再让 `framework` 和 `slot_material` 成为两次独立的业务理解。

正确方向应为：

1. 一次统一理解“投标文件格式”章节；
2. 同时建立章节树与节点上下文；
3. 再以节点为单位补齐模板、空位、材料和表格结构；
4. 对外产物可以仍然保留 `framework_stage` 和 `slot_material_stage` 两层视图。

### 3.3 LLM 负责理解，工程代码负责组织

新的职责边界：

- LLM：
  - 章节识别；
  - 模板边界判断；
  - 空位抽取；
  - 材料要求抽取；
  - 表格语义结构恢复。

- 工程代码：
  - 文档读取；
  - 上下文切窗；
  - 批量调度；
  - JSON 校验；
  - 节点聚合；
  - Artifact 落盘；
  - 评估；
  - 调试 trace 管理。

### 3.4 节点级调试优先

调试时，不再主要依赖阶段级 JSON，而应支持直接查看单节点：

- 输入窗口；
- prompt；
- 模型原始输出；
- 解析结果；
- 最终节点结果；
- fallback / retry 原因。


## 4. 为什么选择 DeerFlow 2.0 作为新底座

DeerFlow 2.0 适合作为底座的原因，在于它已经成熟解决了通用 agent 系统中的这些问题：

1. `ThreadState` 完整  
   每个线程天然承载：
   - artifacts
   - uploaded_files
   - workspace
   - sandbox
   - 运行中间状态

2. 工作区清晰  
   每个线程自带 workspace，适合承载：
   - 原始招标文件
   - 中间文本
   - 节点 JSON
   - prompt / raw output / parsed output

3. Skills 体系成熟  
   DeerFlow 原生支持 `skills` 体系，适合迁入：
   - 目录抽取
   - 节点抽取
   - 填充生成
   - 质量校验

4. Artifact 与 Gateway 完整  
   便于统一：
   - 文件上传
   - 任务线程
   - 中间产物查看
   - 对话与人工干预

DeerFlow 不会自动解决招投标业务建模问题，但会明显改善运行时组织、上下文管理和调试留痕问题。


## 5. 总体架构

新架构分为三层。

### 5.1 DeerFlow Runtime 层

直接采用 DeerFlow 2.0 提供的能力：

- Thread / ThreadState
- Workspace
- Artifact
- Skills
- Gateway API
- Uploads
- Sandbox
- Memory（可选）

### 5.2 Tender Domain 层

在 DeerFlow 底座上新增招投标领域模块，负责：

- 招标书解析；
- 投标文件格式定位；
- 节点建模；
- 模板 / 空位 / 材料抽取；
- 表格语义结构保真；
- 填充、格式和质检。

### 5.3 Presentation / API 层

前端可以先保留现有页面体系，逐步切到新 API。

短期目标：

- 先让后端数据模型和运行时稳定；
- 再逐步改前端查看方式；
- 最终提供节点级调试界面。


## 6. 新的领域数据模型

### 6.1 TenderAnalysisRun

一个项目的一次分析过程，映射 DeerFlow thread。

建议字段：

- `run_id`
- `project_id`
- `thread_id`
- `status`
- `started_at`
- `ended_at`
- `model_name`
- `config_snapshot`

### 6.2 TenderNode

系统内部唯一核心对象。

建议字段：

- `node_id`
- `parent_id`
- `level`
- `title`
- `node_type`
- `chapter_type`
- `source_heading`
- `source_text`
- `anchor_hint`
- `window_text`
- `template_content`
- `table_rows`
- `table_html`
- `visual_fidelity`
- `slots`
- `material_items`
- `evidence`
- `warnings`
- `llm_raw_output_ref`
- `validation_status`
- `parse_status`

### 6.3 Slot

建议字段：

- `slot_id`
- `node_id`
- `label`
- `type`
- `required`
- `description`
- `material_link_ids`

### 6.4 MaterialItem

建议字段：

- `material_id`
- `node_id`
- `category`
- `name`
- `description`
- `is_required`
- `material_type`
- `status`
- `source_evidence`

### 6.5 NodeDebugTrace

建议字段：

- `trace_id`
- `run_id`
- `node_id`
- `skill_id`
- `prompt_path`
- `raw_output_path`
- `parsed_output_path`
- `finish_reason`
- `token_usage`
- `fallback_used`
- `retry_count`
- `error_message`


## 7. 新的目录结构建议

建议在 DeerFlow backend 中增加领域模块：

```text
backend/packages/harness/deerflow/domain/tender/
  models/
    analysis_run.py
    node.py
    slot.py
    material.py
    trace.py
  extractors/
    document_reader.py
    format_locator.py
    node_window_builder.py
    table_semantics.py
  skills/
    tender_parse/
    tender_directory_extract/
    tender_node_extract/
    tender_fill/
    tender_quality/
  services/
    run_service.py
    artifact_service.py
    evaluation_service.py
    persistence_service.py
  workflows/
    tender_analysis_graph.py
    tender_fill_graph.py
```


## 8. 新的分析主流程

将当前 `01_parse -> 02_framework -> 03_slot_material` 重构为 DeerFlow 中一个统一的 `tender_analysis_graph`。

### 8.1 ingest_document

职责：

- 读取 PDF / DOCX；
- 提取全文；
- 写入 workspace；
- 生成：
  - `original.pdf`
  - `raw_text.txt`

### 8.2 locate_format_section

职责：

- 定位“投标文件格式”章节；
- 输出：
  - `format_section.txt`
  - `format_section_artifact.json`

### 8.3 extract_directory_tree

职责：

- 抽取目录树；
- 同时为每个节点保存：
  - `source_text`
  - `anchor_hint`
  - `window_text`

### 8.4 extract_node_payloads

职责：

- 针对每个节点抽取：
  - `template_content`
  - `table_rows`
  - `table_html`
  - `slot_list`
  - `material_items`
  - `evidence`
  - `warnings`

### 8.5 normalize_and_validate

职责：

- 做统一字段归一化；
- 做节点关系校验；
- 做空位 / 材料 / 表格完整性校验；
- 产出节点级 `validation_result`。

### 8.6 publish_analysis_artifacts

职责：

- 将统一节点模型整理成对外产物：
  - `framework_stage.json`
  - `slot_material_stage.json`
- 对外兼容旧系统所需结构。


## 9. 需要保留并迁移的现有业务逻辑

当前项目中以下逻辑值得保留，但要迁移到新 Tender Domain 层。

### 9.1 文档读取与文本提取

来自 [parse_tools.py](/Users/zhanghongbin/CodeBuddy/招投标项目/backend/app/services/parse_tools.py)：

- `_extract_text_from_file`

### 9.2 格式章节定位

保留并重构：

- `_find_bid_format_section`
- `_extract_section_by_heading`

### 9.3 节点窗口切取

保留并重构：

- `_extract_node_window_text`

### 9.4 表格清洗与 HTML 构造

保留并重构：

- `_clean_table_rows`
- `_table_rows_to_html`

### 9.5 评估器思路

保留方向，但从阶段级评估升级为：

- 节点级评估
- 运行级评估
- 产物级评估


## 10. 需要废弃或重写的部分

以下内容不建议原样迁入新架构。

### 10.1 现有 parse_pipeline 多阶段拼装方式

[parse_pipeline.py](/Users/zhanghongbin/CodeBuddy/招投标项目/backend/app/services/parse_pipeline.py) 当前负责过多职责：

- 调度；
- fallback；
- artifact 组装；
- DB 写回；
- checklist 同步；
- rerun。

应拆分为：

- Workflow graph
- Persistence service
- Artifact publisher
- Evaluation service

### 10.2 TenderAnalysis 的大 JSON 集中存储模式

[TenderAnalysis](/Users/zhanghongbin/CodeBuddy/招投标项目/backend/app/models/tender_analysis.py) 当前承载太多并列 JSON，不利于演进和调试。

新架构应拆表，并以节点表为核心。

### 10.3 当前 framework / slot_material 的分散聚合模型

不再以：

- `chapter_nodes`
- `template_records`
- `slot_list`
- `material_items`

四套并列结构作为内部真相源。

内部只保留 `TenderNode` 及其关联对象，对外再生成兼容产物。


## 11. 新的 Skill 设计

建议重建为以下 5 个 Domain Skills。

### 11.1 tender_parse

职责：

- 抽取项目级基础信息；
- 识别格式章节位置；
- 形成项目级 parse profile。

### 11.2 tender_directory_extract

职责：

- 从格式章节中抽取目录树；
- 输出节点锚点信息与窗口信息。

### 11.3 tender_node_extract

职责：

- 单节点抽取：
  - 模板正文
  - 空位
  - 材料
  - 表格结构
  - evidence
  - warnings

必须内置：

- compact retry
- 长输出截断检测
- 失败原因显式留痕

### 11.4 tender_fill

职责：

- 基于节点与 slot/material 进行章节级填充；
- 产出章节草稿与填充痕迹。

### 11.5 tender_quality

职责：

- 检查章节完整性；
- 检查必填项与材料响应情况；
- 产出质检结果。


## 12. 调试与留痕设计

新的调试体系必须从“阶段级”升级到“节点级”。

每个节点都应形成一个 Debug Bundle：

- `input.json`
- `prompt.txt`
- `raw_output.txt`
- `parsed_output.json`
- `final_node.json`
- `validation.json`

推荐 workspace 组织方式：

```text
threads/{thread_id}/user-data/workspace/
  source/
    original.pdf
    raw_text.txt
    format_section.txt
  nodes/
    nodes.jsonl
    node_001.json
    node_001_002.json
  llm/
    node_001_002.prompt.txt
    node_001_002.raw.txt
    node_001_002.parsed.json
  artifacts/
    framework_stage.json
    slot_material_stage.json
  evaluations/
    framework_evaluation.json
    slot_material_evaluation.json
```


## 13. 与当前前端的衔接

重构初期不建议同步重做前端。

推荐方式：

1. 后端先完成 DeerFlow 化改造；
2. 保留旧页面基础功能；
3. 新增节点级查看 API；
4. 前端逐步切换到：
   - analysis run 维度；
   - node debug 维度；
   - artifact 维度。

这样能让底层先稳定，再逐步改善交互。


## 14. 落地策略

本项目采用：

**一次性彻底替换现有分析架构，不采用双轨并行对照。**

原因：

1. 当前旧架构的核心问题已经是结构性问题，继续并行保留只会延长维护成本；
2. 旧模型与新模型差异较大，双轨并行会额外引入映射、同步和对齐复杂度；
3. 本次重构的目标是彻底替换运行时、状态管理和节点模型，不是局部优化。

因此策略上应明确：

- 选定一个切换版本；
- 在新架构内先打通分析链路；
- 完成核心验收后直接切换；
- 旧架构冻结，仅保留历史数据读取兼容能力；
- 不再继续演进旧链路。


## 15. 分阶段实施计划

### Phase 1：DeerFlow 底座接入

目标：

- 拉起 DeerFlow 运行时；
- 建立 thread / workspace / artifact 基础；
- 跑通文档上传与 workspace 存储。

交付：

- 招标文件可进入 DeerFlow thread；
- 原始文档与全文文本可保存到 workspace。

### Phase 2：Tender Domain 数据模型

目标：

- 定义 `TenderAnalysisRun / TenderNode / Slot / MaterialItem / NodeDebugTrace`；
- 完成数据库与 artifact 结构设计；
- 实现节点中心存储。

交付：

- 节点中心模型可落库；
- 节点与 trace 可查询。

### Phase 3：分析链路重建

目标：

- 实现 `tender_analysis_graph`；
- 实现：
  - format locator
  - directory extract
  - node extract
  - normalize / validate
  - publish artifacts

交付：

- 新架构可完整跑出：
  - `framework_stage`
  - `slot_material_stage`

### Phase 4：调试与评估体系

目标：

- 建立节点级 debug bundle；
- 建立运行级 evaluation；
- 建立人工排障视图所需 API。

交付：

- 任意节点都可查看：
  - prompt
  - raw output
  - parsed output
  - final node

### Phase 5：填充 / 格式 / 质检迁移

目标：

- 将后续 `fill / format / quality` 迁到 DeerFlow Domain Skills 与 Workflow 中；
- 建立完整投标书生成链路。

交付：

- 全链路完成新架构切换。


## 16. 风险与约束

### 16.1 重构周期较长

这不是一次小修复，而是运行时、模型、存储和调试方式的重构。

### 16.2 旧数据兼容需要适配层

虽然不采用双轨并行运行，但仍需提供旧数据读取兼容：

- 旧 `TenderAnalysis` 结果展示；
- 历史项目查看；
- 必要时的导出转换。

### 16.3 团队需要接受新调试方式

从“看一个阶段 JSON”切换到：

- 看 run
- 看 node
- 看 trace
- 看 artifact

这需要统一约定和培训。


## 17. 首批开发任务清单

建议第一批直接做以下事项：

1. 在新 DeerFlow 项目中创建 `domain/tender` 模块；
2. 定义 `TenderNode` 与 `NodeDebugTrace` 模型；
3. 迁移：
   - `_extract_text_from_file`
   - `_find_bid_format_section`
   - `_extract_section_by_heading`
   - `_extract_node_window_text`
4. 重建 `tender_directory_extract` skill；
5. 重建 `tender_node_extract` skill；
6. 设计新的 artifact workspace 目录；
7. 提供节点级 debug API；
8. 实现新 `framework_stage` 与 `slot_material_stage` 发布器；
9. 迁移评估器为节点中心版本；
10. 完成一个样本项目的端到端跑通。


## 18. 最终建议

本次重构建议采用：

- DeerFlow 2.0 作为统一运行时底座；
- 招投标业务逻辑作为独立 Domain 层重建；
- 节点中心模型替换当前多 JSON 分散模型；
- 直接一次性切换，不做双轨并行；
- 先完成分析链路，再迁移后续填充与生成链路。

这是一次中等规模但必要的重构。  
如果继续在当前架构上做局部补丁，短期也许还能修个别问题，但整体效果、稳定性与调试成本很难根本改善。
