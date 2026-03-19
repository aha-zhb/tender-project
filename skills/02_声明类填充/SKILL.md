# 02_声明类填充

## 元数据
- `name`: `声明类填充`
- `skill_id`: `02_declaration`
- `chapter_type`: `declaration`
- `version`: `2.4`
- `fill_method`: `template_enforcer`
- `trigger_keywords`: `投标函`, `授权委托书`, `授权书`, `投标保证金`, `保函`, `资格声明`, `服务声明`

## 触发条件
- 标题命中声明类关键词时自动加载。
- 不依赖固定章节序号。

## 输入要求
- `chapter_title`（必需）
- `template_text`（必需）
- `placeholders`（必需）
- `project_info`（必需）
- `company_info`（必需）
- `bid_constraints`（必需）
- `bid_deadline`（可选）
- `core_rules`（可选）

## 约束区自动填入（强制）
- `bid_constraints.duration_days`
- `bid_constraints.deposit_amount`
- `bid_constraints.quality_standard`
- `bid_constraints.bid_validity`
- `bid_constraints.budget`
- `project_info.project_name`
- `company_info.company_name`

## SOP (标准作业程序)
### Step 1: 提取模板（100%原样保留）
1. 定位招标书模板来源。
2. 原样保留段落、标点、编号、缩进。

### Step 2: 识别占位符
1. 识别显式占位符：`[字段]`、`{字段}`。
2. 识别隐式占位符：`____`、`（   ）`。
3. 为占位符标记数据源。
4. 对“金额/日期/期限/主体名称”标记为高优先必填项。

### Step 3: 执行替换
1. 优先使用约束区字段替换。
2. 其次使用项目信息与公司信息替换。
3. 非约束区无值可保留原始占位符。
4. 固定文本保持100%不变。
5. 涉及金额字段时同步输出大写金额（如模板要求）。

### Step 4: 处理日期
1. 优先使用`投标截止日期 - 1天`。
2. 无截止日期时使用当前日期。
3. 使用中文日期格式`YYYY年MM月DD日`。

### Step 5: 处理下划线对齐
1. 下划线整体替换，不做半替换。
2. 约束字段有值时必须填入，不得保留空白。
3. 替换后应保持原模板行宽和段落结构。

### Step 6: 声明一致性校验
1. 同一项目在不同声明中的主体名称、项目名称保持一致。
2. 投标有效期、保证金、工期等关键条款跨声明一致。
3. 检查授权起止日期与投标时间逻辑一致。

## 模板继承规则
- `固定文本`：绝对不可改。
- `格式符号`：标点、括号、编号不可擅改。
- `可填坑位`：仅替换坑位内容，不扩写新段落。
- `签署位置`：保留签字/盖章/日期位置不变。
- `注/附`段落：`注：`、`附：`、`（盖单位章）`、`（签字/签章）`必须完整保留。

## 禁止行为
- 禁止改写模板固定语句、顺序、编号。
- 禁止“理解后重写”。
- 禁止约束字段有值仍保留`____`。
- 禁止日期格式输出为`YYYY-MM-DD`或`YYYY/MM/DD`。
- 禁止生成招标书未要求的额外承诺语句。
- 禁止删除“注：”“附：”说明条款（这些通常绑定评审与材料要求）。

## 输出规范
- 输出完整声明内容（HTML/Markdown均可）。
- 建议附带：
- `template_source`
- `replaced_placeholders`
- `constraint_fill_check`
- `date_format_check`
- `cross_chapter_consistency`

## 执行检查清单
- 模板固定文本未被修改。
- 可替换占位符已正确替换。
- 约束字段已强制填入。
- 日期格式正确。
- 下划线替换无错位。
