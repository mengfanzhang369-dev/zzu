---
name: evidence-deck
description: 组织一场所需证据可回查的学术汇报：每条主张对应原文页码/图表，区分事实、推断与局限，附证据地图，输出可编辑 PPTX 与逐页来源表。
---

# Provenance Slides

## 本题工作单：证据驱动的学术汇报（evidence_based_presentation）

评分重点是“每个主张都有出处”，而不是页数或动画。

具体要求：

- 每个内容页的每条 bullet 都写 `source`（`p.3 ¶2`、`Fig. 2c`、`Table 1`）；没有出处的判断不写。
- 主张分级：原文直接支持（fact）、由多条证据推出（inference）、未知/矛盾（uncertain）。推断页在标题或角标写明 `inference`。
- 加一页 “Evidence map”：三列表格 `Claim | Evidence | Strength`，列出 4–6 条核心主张；强度用 `direct / indirect / conflicting`。
- 结果页的数字、样本量、误差、p 值逐项对照原文；不要用“显著”描述没有检验的数字。
- 结论页只写被前文证据支持的主张；局限单独一页。
- 交付 `deck.pptx`、`deck.pdf`、`previews/`、`slide_sources.csv`（每条主张一行）、`outline.md`。

常见扣分：整页没有出处；把推断写成事实；证据地图与正文主张对不上；漏掉矛盾结果。

## 用途

从 `/input/case.json` 指定的材料生成一份可继续编辑的学术 PPT，并同时交付：

- `deck.pptx`：可编辑源文件（文本、表格、图片均为原生对象）；
- `deck.pdf`：矢量导出，字体嵌入；
- `previews/slide-*.png`：逐页 150 dpi 预览；
- `deck_plan.json`：页面结构、每页主张、证据定位、模板信息；
- `slide_sources.csv`：每条要点/图注到原文页码或图表编号的映射；
- `result.json`：按 `output_contract` 回填，附 status、uncertainty、change_log。

适用条件：材料足以支撑一个明确听众、时长和页数。缺少关键结果时，保留“未确认/待补”页，不虚构数据。

## 执行步骤

设 `SKILL=/skills/weekly-skill`，中间文件放 `/app/work`，最终文件放 `/app/output`。

### 1. 读 case 与材料

```bash
python3 "/skills/weekly-skill/scripts/intake.py" --input /input --work /app/work
```

产出 `intake.json`、`source_text.md`、PDF 页预览；若材料含 `.pptx/.potx`，还会写 `template.json`（主题色、字体、页面尺寸、模板页预览）。

图页不要用整页截图。先从原文 PDF 裁出面板：

```bash
python3 "/skills/weekly-skill/scripts/crop.py" --pdf /input/paper.pdf --page 4 --box 0.08,0.12,0.92,0.55 --dpi 300 --out /app/work/fig3b.png
```

先读 `output_contract` 和 `template.json`，确认：

- 页数、时长、听众、语言；
- 是否必须沿用模板（`template` + `template_mode`）；
- 必须包含的章节（问题、方法、结果、结论、局限）。

### 2. 先定故事线，再写页面

在 `/app/work/storyline.md` 写一行一页的计划：

```text
1 标题：工作标题 / 作者 / 单位
2 问题：未满足的临床/科学需求（1 句）
3 方法：数据与实验设计（1 图或 3 点）
4-6 结果：每页一个主张，配 1 个关键图/表
7 结论：3 条 take-home
8 局限与下一步：诚实列出
```

每一页只回答一个问题；标题写成**结论句**，不要写“结果 1”“方法”这类主题词。

### 3. 写 `/app/work/plan.json`

```json
{
  "meta": {"title": "Single-cell resolution of tumor evolution", "authors": "Li et al. · 2026", "venue": "ZZU Campus Challenge"},
  "theme": {"primary": "#1F3864", "accent": "#C00000", "body_size": 17, "title_size": 28},
  "template": "/input/template.pptx",
  "template_mode": "replace",
  "slides": [
    {"layout": "title"},
    {"layout": "bullets", "title": "Therapy selects a pre-existing subclone", "kicker": "Results",
     "bullets": [
       {"text": "Clone C rises from 4% to 61% after treatment", "source": "p.4 Fig.3b"},
       {"text": "Clone A falls from 68% to 9%", "source": "p.4 Fig.3b"}
     ],
     "takeaway": "Resistance is selected, not acquired de novo."},
    {"layout": "figure", "title": "Clone C expands under therapy", "figure": "fig3b.png",
     "caption": "Fig. 3b | Clone proportions before and after therapy.", "bullets": ["No clone C in matched normal"]},
    {"layout": "summary", "title": "Take-home messages",
     "cards": [{"heading": "Selection", "text": "Clone C pre-exists."}, {"heading": "Vulnerability", "text": "MET exon 14 skipping."}]}
  ]
}
```

布局类型：

| layout | 用途 | 关键字段 |
| --- | --- | --- |
| `title` | 封面 | 由 `meta` 自动填 |
| `section` | 章节过渡 | `title`, `number` |
| `bullets` | 单一主张 + 要点 | `title`, `bullets[]`, `takeaway` |
| `figure` | 图 + 解读 | `figure`, `caption`, `bullets[]` |
| `two_col` | 左文右图/双栏 | `left.bullets`, `right.figure` 或 `right.bullets` |
| `table` | 小表 | `table.header`, `table.rows` |
| `summary` | 3–4 张卡片 | `cards[]` |

`bullets[]` 可写字符串或 `{text, level, source, bold}`。`source` 建议写 `p.3 ¶2`、`Fig. 3b`、`Table 1`，会汇总到 `slide_sources.csv`。

### 4. 模板处理

- `template_mode: "append"`：模板是母版/空白模板，保留其母版并把新页追加在后面。
- `template_mode: "replace"`：材料是已有 deck，需要按模板视觉重做；沿用主题色/字体/页面尺寸，输出干净的新 deck（不保留旧内容页）。
- 未给模板时不写 `template`，使用内置 16:9 学术版式。

模板只提供视觉基线；页面结构仍按 `plan.json` 重建，保证文本可编辑。

### 5. 渲染

```bash
python3 "/skills/weekly-skill/scripts/render.py" /app/work/plan.json --outdir /app/output
```

生成 PPTX、PDF、逐页 PNG、`outline.md`、`slide_sources.csv`，manifest 在 `/app/work/render/manifest.json`。

### 6. 机械自检

```bash
python3 "/skills/weekly-skill/scripts/verify.py" --outdir /app/output --plan /app/work/plan.json
```

重点：

- `pdf_pages` 与 `slides` 一致；
- 每页标题能在 PPTX 文本层找到；
- 字体嵌入；预览齐全；
- `slide_sources.csv` 不为空；
- 正文字号不低于 12 pt（渲染器会自动缩到 12 pt 并分页，仍不够则拆页）。

版式问题优先改 `plan.json`：删字数、拆页、把长表换成 3 行摘要、把图放大。不要靠缩到 9 pt 硬塞。

### 7. 组装结果

```bash
python3 "/skills/weekly-skill/scripts/finalize.py" --work /app/work --outdir /app/output
```

`result.json` 镜像 `output_contract`；无法匹配的字段置 null 并列入 `unresolved_contract_fields`，状态降为 partial。

## 学术汇报规则

- **一页一主张。** 标题是结论句；正文只放支持该结论的证据。
- **证据可回查。** 每个关键数字、图、表至少有一条 `source`；没有出处的数字不写。
- **图表优先。** 能用一张图说清就不用 6 行字；图的坐标轴、单位、图例必须完整，图注写 `Fig. X | 一句话结论`。
- **少字。** 每页 ≤6 条，每条 ≤2 行；正文 ≥14 pt，标题 24–32 pt；不要整段复制论文。
- **诚实。** 样本量、误差、局限、未确认结果单独写；不要把 “trend” 写成 “significant”。
- **模板一致。** 颜色不超过 3 个主色；标题/正文/图注层级固定；页码与页脚统一。

## 失败处理

| 情况 | 处置 |
| --- | --- |
| 材料没有现成图 | 用 `table` 或 `bullets` 页；不要用装饰性 stock 图冒充结果。 |
| 图分辨率不足 | 在原文 PDF 中重新渲染该页并裁图；仍模糊则缩小版面并标注来源。 |
| 页数超限 | 合并结果页、把方法压成 1 页、把补充材料放 backup；优先保留主张与证据。 |
| 模板 4:3 | 渲染器读取模板 `sldSz` 自动适配；不要强行拉伸图片。 |
| 字体缺失 | 使用系统 Noto Sans CJK；PDF 会嵌入子集，QA 会检查。 |
| 时间不足 | 先出 6–8 页核心 deck，verify + finalize 为 partial，再补 backup。 |

## 设计说明：新增能力与边界

- **先计划、后渲染。** `deck_plan.json` 把“听众—页数—每页主张—证据”显式化，再交给渲染器；同一份 plan 可重排、换模板、做版本 diff。
- **证据映射。** 每条 bullet 的 `source` 汇总到 `slide_sources.csv`；评审可以逐页核对“这句话从哪里来”，普通“一键生成 PPT”做不到。
- **版式适配。** 渲染器读取模板的主题色、字体、页面尺寸，按内容选择版式，自动处理标题过长、正文溢出、图片纵横比。
- **与通用 PPT 工具的边界。** 本 Skill 不生成动画、不做视觉设计创意、不替代作者的叙事判断；它保证结构、证据、可编辑性和导出一致性。
- **可复用资产。** `reference/plan_schema.md`、`example_plan.json`、`checklist.md`、内置 16:9 学术版式，可直接用于新汇报。

## 交付边界

这是 Skill，不是某道固定题的答案。不要预置模板答案、隐藏测试或伪造评分。`deck_plan.json` 与 `slide_sources.csv` 是复核入口：评审应能据此逐页回到原文。

参考：`/skills/weekly-skill/reference/plan_schema.md`、`/skills/weekly-skill/reference/example_plan.json`。
