# 11_模板空位抽取

## 元数据
- `name`: `模板空位抽取`
- `skill_id`: `11_template_slots`
- `chapter_type`: `template_slot_extract`
- `version`: `2.0`
- `fill_method`: `analyze`
- `trigger_keywords`: `模板继承`, `空位识别`, `占位符`, `模板抽取`, `材料提取`, `表格保真`

## 核心目标
- 面向单个目录节点，在一次理解动作中同时完成：
- 模板正文继承
- 空位识别
- 待补材料抽取
- 表格结构与样式保真
- 章节归属与证据绑定

## 设计原则
1. 本 skill 是 `slot_material_stage` 的主提取器，优先由 LLM 完成判断，不依赖工程代码再次“回猜”模板。
2. 同一目录节点的模板、空位、材料必须来源于同一个正文窗口，禁止跨节点拼接。
3. 表格类节点不仅要抽取纯文本模板，还要尽量保留表格结构，至少输出字段行列关系。
4. 若表格视觉结构无法完全恢复，也必须输出可信的 `table_rows`，禁止返回明显不相关的其他表。
5. 宁可返回空结构并附带 `warnings`，也不要返回错误章节的模板或表格。

## 输入要求
- `chapter_node`（必需）
- `node_window_text`（必需）
- `format_section_text`（必需）
- `chapter_type_suggestion`（可选）
- `requirements_text`（可选）
- `upstream_framework_context`（可选）
- `upstream_parse_context`（可选）

## 输出目标
必须输出一个合法 JSON，对应一个目录节点的完整提取结果，核心包括：
- `template_record`
- `slot_list`
- `material_items`
- `evidence`
- `warnings`

表格类节点还必须尽量输出：
- `template_record.table_rows`
- `template_record.table_html`
- `template_record.visual_fidelity`

## SOP (标准作业程序)
### Step 1: 锁定当前节点正文边界
1. 只允许在当前 `chapter_node` 对应的 `node_window_text` 内判断。
2. 若 `node_window_text` 同时包含上下相邻章节，必须先切出当前节点正文，再继续提取。
3. 若当前节点是父节点/组节点且无正文模板，可返回空模板，但不得把子节点正文误归给父节点。
4. 必须记录正文命中的标题、起止依据、关键证据。

### Step 2: 判断节点类型与提取策略
1. `table`：优先保字段布局、表头、行列关系、备注。
2. `declaration/agreement/certificate`：优先保固定文本、落款、签章位、日期位。
3. `response/technical/service/material`：优先保层级、条目、说明与材料要求。
4. 若无明确模板，但该节点后续应由生成阶段创作，可返回空模板并给出 `llm_generate` 型空位。

### Step 3: 严格继承模板正文
1. 模板正文尽量完整保留原文，不摘要、不改写、不压缩。
2. 禁止把说明性文字误当模板正文，除非它本身就是模板的一部分。
3. 模板中若存在“注”“备注”“附”之类要求，必须保留，因为这些内容通常对应材料要求。
4. 模板正文必须与当前节点标题语义一致，若不一致，返回空并给出 `warnings`。

### Step 4: 表格保真
1. 表格类节点必须同时输出：
- `content`：可读文本版模板
- `table_rows`：二维数组，尽量保留原始字段布局
- `table_html`：基于 `table_rows` 生成的结构化 HTML
2. `table_rows` 至少要体现：
- 行顺序
- 列顺序
- 左右字段对照关系
- 备注区
3. 若合并单元格无法完全恢复，可用重复字段名或空单元格保留结构轮廓。
4. 禁止因为难以恢复样式而直接丢弃表格结构，只保留纯文本。
5. 若窗口内看不清表格结构，也不要猜测 unrelated 表格；此时返回空 `table_rows` 并写明原因。

### Step 5: 识别空位
1. 识别显式占位：
- `[字段]`
- `{字段}`
- `____`
- `（   ）`
- `〔   〕`
- `【   】`
2. 识别隐式占位：
- 表格中的空白输入格
- 说明中明确要求填写但模板中未写出占位符的字段
3. 每个空位必须带：
- `slot_id`
- `chapter_uid`
- `chapter`
- `label`
- `type`
- `required`
- `description`
4. 对表格类节点，空位标签要尽量使用真实字段名，而不是笼统写“空白1/空白2”。

### Step 6: 抽取待补材料
1. 若模板备注、注释、附注中出现“应附”“须附”“扫描件”“证明材料”“证书”“合同”“身份证”等要求，必须抽成 `material_items`。
2. 材料项必须包含：
- `category`
- `name`
- `description`
- `is_required`
- `material_type`
- `status`
- `source_evidence`
3. 材料和空位应尽量建立自然关联；若无法精确对应，也要至少保持同章节归属。

### Step 7: 输出证据与风险
1. `evidence` 必须简述：
- 当前节点标题证据
- 模板命中证据
- 关键空位证据
- 材料要求证据
2. `warnings` 用于表达：
- 正文窗口不完整
- 表格结构恢复不充分
- 节点边界可能受上下文干扰
3. 若存在不确定性，必须显式写出，不允许静默猜测。

## 禁止行为
- 禁止跨节点串模板。
- 禁止把父节点说明误当叶子模板。
- 禁止把本节点标题后的其他章节正文并入当前节点。
- 禁止只输出摘要化模板正文。
- 禁止表格类节点只给纯文本、不尝试结构保真。
- 禁止返回与当前节点标题明显不相关的表格结构。
- 禁止为了凑满字段而臆造不存在的空位或材料。

## 输出规范
- 仅输出合法 JSON，不要解释，不要 Markdown，不要代码块。
- 建议输出结构如下：

```json
{
  "template_record": {
    "template_id": "template_node_xxx",
    "chapter_uid": "node_xxx",
    "chapter": "（二）投标人基本情况表；",
    "title": "（二）投标人基本情况表；",
    "content": "完整模板正文",
    "table_rows": [
      ["投标人名称", ""],
      ["注册地址", "", "邮政编码", ""]
    ],
    "table_html": "<table>...</table>",
    "visual_fidelity": "high|medium|low",
    "source_span": {
      "anchor_title": "（二）投标人基本情况表；",
      "strategy": "skill_11_template_slots"
    }
  },
  "slot_list": [
    {
      "slot_id": "slot_001",
      "chapter_uid": "node_xxx",
      "chapter": "（二）投标人基本情况表；",
      "label": "投标人名称",
      "type": "placeholder",
      "required": true,
      "description": "填写投标人全称"
    }
  ],
  "material_items": [
    {
      "category": "（二）投标人基本情况表；",
      "name": "企业法人营业执照副本扫描件",
      "description": "来源于备注要求",
      "is_required": true,
      "material_type": "attachment",
      "status": "pending",
      "source_evidence": "本表后应附企业法人营业执照副本..."
    }
  ],
  "evidence": {
    "template_hit": "命中当前节点标题后的表格模板正文",
    "slot_basis": "表格字段名与备注中的填写要求",
    "material_basis": "备注中的“应附”要求"
  },
  "warnings": []
}
```

## 执行检查清单
- 模板正文是否与当前节点标题一致。
- 表格类节点是否输出了 `table_rows` 或给出明确缺失原因。
- 空位是否都挂接到了当前章节。
- 材料是否来自当前章节备注或说明，而非其他章节。
- 若不确定，是否已通过 `warnings` 显式说明。
