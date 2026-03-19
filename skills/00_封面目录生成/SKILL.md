# 00_封面目录生成

## 元数据
- `name`: `封面与目录生成`
- `skill_id`: `00_cover_toc`
- `chapter_type`: `directory`
- `version`: `2.2`
- `fill_method`: `auto_generate`
- `trigger_keywords`: `封面`, `目录`, `投标文件组成`, `投标文件格式`, `目录框架`

## 适用范围
- 用于生成投标文件封面、目录、目录与正文章节映射关系。
- 用于“先出目录骨架，再驱动后续章节生成”的流程起点。

## 输入契约
- `project_info`（必需）：`project_name`, `project_number`, `tenderer`, `tender_no`。
- `company_info`（必需）：`bidder_name`。
- `bid_deadline`（可选）：投标截止时间。
- `bid_directory_framework`（可选但优先）：解析阶段产出的目录结构。
- `format_templates`（可选）：招标书提供的目录模板片段。

## 执行步骤（SOP）
### Step 1：抽取封面关键字段
1. 从 `project_info` 读取项目名称、项目编号、招标人。
2. 从 `company_info` 读取投标人名称。
3. 日期优先用 `bid_deadline` 的投标日规则；无值用当前日期。

### Step 2：确定目录来源优先级
1. 第一优先：`bid_directory_framework`。
2. 第二优先：`format_templates` 内明确目录段落。
3. 第三优先：按招标书解析结果提取一级章节。

### Step 3：生成目录结构
1. 一级目录标题必须与招标书原文一致，禁止同义改写。
2. 子目录若原文给出，按原文保留；若未给出且评分维度明确，可补增强子目录。
3. 目录编号需连续，无跳号，无“目录有正文无”的孤立条目。

### Step 4：构建目录-正文映射
1. 为每个目录项生成 `chapter_id` 与 `chapter_type`。
2. 明确“模板型章节”和“生成型章节”标记，供后续 Skill 选择。
3. 对疑似附件项打标 `material_required=true`。

### Step 5：一致性校验
1. 项目名、编号、投标人名称在封面与目录保持一致。
2. 目录章节顺序与正文生成顺序一致。
3. 输出前进行缺项检查：缺失字段标记为 `待补充`。

## 强约束
- 一级目录标题不可改写，不可合并，不可拆分。
- 不得擅自新增招标书未要求的主章节。
- 不得将说明性文字误当目录项写入目录。

## 禁止行为
- 禁止使用硬编码“通用目录”覆盖真实目录。
- 禁止修改招标书明确给出的章节顺序。
- 禁止封面字段与后续章节事实不一致。

## 输出规范
- 输出 JSON：`cover`, `toc`, `chapter_mapping`, `validation`。
- `cover` 字段：
  - `project_name`
  - `project_number`
  - `tenderer`
  - `bidder`
  - `date`
- `toc` 字段：
  - `chapter_id`
  - `title`
  - `type`
  - `sub_items`
  - `material_required`
- `validation` 字段：
  - `source`（目录来源）
  - `missing_fields`
  - `sequence_ok`

## 质检清单
- 封面四要素是否完整。
- 目录一级标题是否 100% 对齐原文。
- 子目录是否无跳号、无倒序。
- 目录与章节映射是否可用于后续生成。
