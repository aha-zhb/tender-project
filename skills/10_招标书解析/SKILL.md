---
name: 招标书解析
description: 用于 01_parse 阶段的正式解析 skill。适用于根据招标书长文本窗口、字段定义和 JSON schema，直接输出项目基本信息、关键要求和评分关键信息。
---

# 招标书解析

本 skill 只用于 `01_parse`。

## 目标

- 输入：招标书文本窗口、字段定义、JSON schema。
- 输出：结构化的 `parse_profile`、`key_requirements`、`scoring_criteria`。
- 不负责：目录框架、模板继承、空位抽取、原始模板片段。

## 工作原则

1. 先理解字段含义，再从招标书中找证据。
2. 严禁虚构；没有证据就留空。
3. 优先保证项目基本信息和投标文件组成信息正确。
4. 只输出合法 JSON，不要解释，不要 markdown。

## 长文本处理

你收到的不是整份招标书原文，而是 3 个文本窗口：

- `head`：文档前部，通常包含封面、公告、目录、前附表开头
- `middle`：文档中部，通常包含规则正文、评标办法、合同条款等
- `tail`：文档尾部，通常包含投标文件格式、表格、附件等

你必须综合这 3 个窗口判断字段，不能只看其中一个窗口。

## 输出范围

### 必须输出

- `project_name`
- `budget`
- `key_requirements`
- `scoring_criteria`
- `parse_profile`

### 不在本阶段输出

- `bid_directory_framework`
- `format_templates`
- `slot_list`
- `original_template_fragments`
- `scoring_table_detail`

这些属于后续阶段，不得在本阶段展开生成。

## 字段规则

### `project_name`

- 含义：
  本次被招标的项目、工程、采购或服务事项的正式名称。
- 不是：
  招标人名称、代理机构名称、章节标题、目录项。
- 要求：
  若多处出现，选择最完整、最正式、最像项目主体名称的一项。

### `bid_deadline`

- 含义：
  投标文件最晚递交时间。
- 不是：
  报名截止、文件获取截止、开标时间。

### `format_chapter_location`

- 含义：
  后续目录和模板继承应主要参考的“投标文件格式/投标文件组成”章节位置。
- 不是：
  凭经验猜测的章号。

### `has_bid_directory_or_chapter_template`

- 含义：
  招标书中是否明确存在投标文件格式、章节模板、目录模板。
- 要求：
  必须明确返回 `true` 或 `false`，不要留空。

### `rejection_conditions`

- 含义：
  会导致投标被否决、无效、被拒绝或不予受理的条件。
- 不是：
  章节标题、前附表标题、目录项、项目概况、招标人信息。

## 关键优先级

以下字段优先级最高，必须优先保证：

1. `project_basic_info.project_name`
2. `project_basic_info.bid_deadline`
3. `bid_document_composition.has_bid_directory_or_chapter_template`
4. `bid_document_composition.format_chapter_location`

如果这 4 个字段证据很强，不能留空。

## 输出要求

- `full_scan` 必须满足 `references/parse_output_schema.json`
- 可参考 `references/parse_output_examples.json`
- 所有 `value/evidence` 字段必须保持对象结构
- 数组字段为空时返回 `[]`
