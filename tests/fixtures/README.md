# Fixtures 样本库说明

本目录用于存放真实招投标样本的回归索引与基线元信息。

## 设计原则

1. 样本必须覆盖多个行业与不同招标书写法
2. 每个样本必须包含“期望事实”，而不是只放原始文件
3. 每个样本应尽量分阶段给出验收锚点

## 建议结构

```text
tests/fixtures/
  index.json
  sample_road_01/
    meta.json
    expected_parse.json
    expected_framework.json
    expected_templates.json
```

## 当前状态

- 已初始化索引文件
- 后续需要逐步把真实样本补齐进来
