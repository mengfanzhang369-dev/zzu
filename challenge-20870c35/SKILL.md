---
name: evidence-deck
description: 组织一场每个主张都可回查的学术汇报：逐条 bullet 带出处，主张按 fact/inference/uncertain 分级，附 Claim|Evidence|Strength 证据地图，输出可编辑 PPTX 与逐主张来源表。
---

# Evidence-Driven Presentation

## 本题工作单：证据驱动的学术汇报（evidence_based_presentation）

评分核心是“每个主张都有出处”，并区分事实、推断与未知/矛盾，而不是页数或动画。

## 快速路径

```bash
# 1) 读 case、PDF 正文与页预览
python3 /skills/weekly-skill/scripts/intake.py --input /input --work /app/work

# 2) 按 reference/evidence_map_schema.md 写 evidence.json：
#    slides[] 每条 bullet 带 source + grade；claims[] 列出证据地图

# 3) 生成 deck，注入证据地图并执行主张级校验
python3 /skills/weekly-skill/scripts/build_evidence.py \
  --evidence /app/work/evidence.json --work /app/work --outdir /app/output
```

`build_evidence.py` 自动把 `claims[]` 变成一页三列证据地图（Claim | Evidence | Strength），插入结论页之前，并检查：每条内容 bullet 是否有出处、主张分级是否合法、证据地图是否 4–6 条且强度合法、地图主张与正文是否对得上、带“显著”的句子是否附了 p/CI/样本量。

## 主张分级

每个内容页用 `grade` 标级，渲染为页角标记：

| grade | 含义 | 页角 |
| --- | --- | --- |
| `fact` | 原文直接支持 | FACT（绿） |
| `inference` | 多条证据推出 | INFERENCE（琥珀） |
| `uncertain` | 未知/矛盾 | UNCERTAIN（红） |

每条 bullet 也可写 `grade`，写入 `slide_sources.csv` 的 `grade` 列。推断页必须在标题或页角写明 `INFERENCE`，不要写成已证实事实。

## 证据地图

`claims[]` 4–6 条核心主张，每条 `claim / evidence / strength / source`。`strength` 取值：

- `direct`：原文直接给出该数值/结论；
- `indirect`：由多条证据推导；
- `conflicting`：原文存在矛盾结果。

强度列按 direct=绿 / indirect=琥珀 / conflicting=红 着色。地图上的每条主张必须能在正文里找到对应 bullet，否则会列为 warning。

## 数值纪律

- 结果页数字、样本量、误差、p 值逐项对照原文；来源写 `p.4 ¶2`、`Fig. 2c`、`Table 1`。
- 不用“显著”描述没有检验的数字；写“显著”就必须附 p 值、置信区间或检验名称。
- 结论页只写被前文证据支持的主张；局限单独一页，不隐瞒矛盾结果。

## 自检

`verify.py` 除 PPTX 可解包、标题在文本层、PDF 页数一致、字体嵌入、预览齐全外，新增：

- `per_claim_sources`：每条内容 bullet 必须有 source/page/quote，否则 fail；
- `evidence_map`：地图存在、4–6 条、strength 合法；
- 其余来源、占位、模板检查同 deck 基线。

有 fail 回到 `evidence.json` 补出处/改分级，而不是放宽检查。

## 失败处理

| 情况 | 处置 |
| --- | --- |
| 某条主张原文没有出处 | 删除该条，或在 uncertainty 中写“未确认”；不编页码。 |
| 结论是作者推测 | 页级标 `inference` 或 `uncertain`，不写成事实。 |
| 地图主张与正文对不上 | 改地图的 claim 措辞，或补正文 bullet；保持一一对应。 |
| 矛盾结果 | 在证据地图标 `conflicting`，并在正文列出双方数据。 |

## 边界

这是 Skill，不是某道固定题的答案。不要预置答案、隐藏测试或伪造评分。`slide_sources.csv`（每条主张一行，含 grade）与 `evidence map` 是复核入口。

字段定义见 `reference/evidence_map_schema.md`，最小示例见 `reference/example_evidence_map.json`。
