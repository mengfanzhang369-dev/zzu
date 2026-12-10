---
name: graphical-abstract
description: 将论文的问题、方法、关键结果和结论组织为一页可编辑图形摘要。结果支持原文数值指标卡与源数据迷你图，逐区/逐项保留出处，输出 SVG、矢量 PDF、300 dpi PNG 与语义 QA。
---

# Graphical Abstract

## 本题工作单：Graphical Abstract（graphical_abstract）

一页图回答“研究什么问题、如何研究、得到什么关键结果、说明什么”。图形摘要应能脱离正文独立阅读，但每个数值和方向性结论都必须能回到材料。

## 快速路径

```bash
# 1) 读取 case、PDF 正文、图注与页预览
python3 /skills/weekly-skill/scripts/intake.py --input /input --work /app/work

# 2) 按 reference/ga_schema.md 编写 evidence.json

# 3) 生成 spec，渲染并执行文本、重叠、来源、字体和分辨率检查
python3 /skills/weekly-skill/scripts/build_ga.py \
  --evidence /app/work/evidence.json --work /app/work --outdir /app/output
```

支持 `question`、`methods`、`results`、`conclusion` 简写，也支持显式 `zones`。构建器自动分配非等宽版面和叙事箭头，结果区可放 1–4 个 `metrics` 与一张 `chart`。

## 证据优先

先读摘要、主要结果段、核心图注和结论，再写 `evidence.json`。不得根据题目、文件名或常见机制补造数值。

- `question.lead`：一个明确的问题或知识缺口，不写背景综述。
- `methods.bullets`：2–3 个决定研究设计的步骤；每项含短标题和关键样本/技术/时间点。
- `results.metrics`：1–4 个原文关键数值，优先效应量、组间变化、样本量和置信区间；`value` 保留原文精度与单位。
- `results.chart`：只有材料提供可比较的成组数值时使用；`labels`、`values` 与原文逐项一致，不重算、不插值。
- `conclusion.lead`：材料直接支持的结论；推断或假设必须在文字中标记，不能写成已证实事实。
- 每个 zone、bullet、metric 和 chart 尽量提供 `source: {page, figure, quote}`。来源不足时保留缺口并写 `uncertainty`，不补引文。

## 版式规则

- 默认横向 190 × 112 mm，四段宽度按信息量分配，不强制等宽；问题与结论短，方法与结果宽。
- 标题是论文级短标题，不是宣传口号；正文不小于 7 pt，保证缩小后仍可读。
- 每段一个主张；方法最多 3 项，结论最多 2 条支撑句。删除不影响理解的背景、文献编号和装饰。
- 结果指标卡用于强调关键数值，迷你图用于显示比较关系；同一数值可在两处出现，但不得显示不同精度或单位。
- 颜色区分叙事区，不表示未提供的上下调或显著性；箭头只表示阅读/研究流程，不自动表示因果。
- 不使用与数据无关的烧瓶、DNA、细胞等剪贴画。只有材料支持时才画机制实体。

## 自检与修正

`verify.py` 额外检查摘要标题/指标/图标签是否完整进入 SVG 文本层，以及 zone、bullet、metric、chart 是否有来源。渲染器对面板溢出给出 warning。

有 fail 或 warning 时按顺序处理：

1. 缩短非关键文字，保留样本量、比较对象、时间和单位；
2. 增大画布高度或减少方法条目，不把字号降到 7 pt 以下；
3. 检查 PDF 字体与文本层，确认中文未变成方框；
4. 重新执行 `build_ga.py`，最多迭代 3 轮。

## 交付

`/app/output` 至少包含 `figure.svg`、`figure.pdf`、`figure.png`、`figure_spec.json`、`provenance.csv`、`qa.json`、`result.json`。SVG 中 zone、bullet、metric 和迷你图均有稳定 id；`provenance.csv` 将各叙事项映射回页码/图号/引文。

## 失败处理

| 情况 | 处置 |
| --- | --- |
| 论文没有定量主要结果 | 使用定性结果，不写“显著提高”；不生成虚拟柱图。 |
| 只有百分比，没有原始计数 | 只画百分比，图注注明指标；不反推样本量。 |
| 多组结果无法压缩 | 选择与结论直接相关的 1 个主比较，其余列入 uncertainty；不任意挑选有利方向。 |
| 结论为作者推测 | 明确写 “suggests” / “may”，不与直接结果混写。 |
| PDF/PNG 转换失败 | 保留 SVG、spec 和 QA，`status: partial`；不伪造导出件。 |

## 边界

本 Skill 负责组织证据、生成可编辑版面和执行导出检查，不替代统计复核，不创造新的科学结论。完整字段见 `reference/ga_schema.md`，最小示例见 `reference/example_ga.json`。
