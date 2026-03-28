# 说明

本文件已停用。

当前 `01_parse` 阶段不再向 LLM 提供任何工程候选工具结果，不再采用：

- `extract_parse_profile`
- `extract_requirements_from_text`
- `extract_structured_from_document`
- `locate_format_chapter`

这一步现在只使用：

- 招标书长文本窗口
- `SKILL.md`
- `parse_output_schema.json`
- `parse_output_examples.json`

如果后续继续精简代码，这个文件可以直接删除。
