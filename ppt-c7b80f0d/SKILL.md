---
name: paper-to-deck
description: 将论文转换为可编辑的学术汇报 PPT。按听众、时长和页数组织“问题—方法—结果—结论”，每页标题写结论句，逐条保留页码/图号来源，输出 PPTX、矢量 PDF、逐页预览与来源表。
---

# Paper to Academic Presentation

## 本题工作单：论文转学术 PPT（paper_to_presentation）

材料是一篇论文；输出是在给定听众、时长、页数约束下的汇报 deck。不是把论文段落贴到幻灯片上，而是把论文的证据链压缩成口头叙事后，再将每句话锚定回原文。

## 快速路径（推荐）

```bash
# 1) 读 case、PDF 正文、图注与页预览
python3 /skills/weekly-skill/scripts/intake.py --input /input --work /app/work

# 2) 需要引用原图时按页裁切，保持纵横比
python3 /skills/weekly-skill/scripts/crop.py --pdf /input/paper.pdf --page 4 \
  --box 0.08,0.12,0.92,0.55 --dpi 300 --out /app/work/fig2.png

# 3) 按 reference/paper_schema.md 写 evidence.json，一次生成 deck
python3 /skills/weekly-skill/scripts/build_deck.py \
  --evidence /app/work/evidence.json --work /app/work --outdir /app/output
```

`build_deck.py` 自动组装故事线：封面 → 研究问题 → 方法（1–2 页）→ 结果（每个主比较一页，有图走 figure 版式）→ 结论 → 局限，并检查标题是否为空、标题过长、内容页是否缺来源。

## 叙事规则

- **先定约束。** 从 `case.json`/`task.md` 读听众、时长、页数；没有写明时按同领域课题组 12 分钟、10–12 页处理，并在 uncertainty 中说明这是假设。
- **每页一个主张。** 标题写结论句（“Clone C expands under therapy”），不写栏目名（“Results 1”）。标题过长时优先改写为短主张，而不是无限缩小字号。
- **结果优先。** 结果页占全篇一半左右；一页只讲一个主比较，配图 + 1–2 条解读 + 关键数值。图注写 `Fig. X | 一句话结论`。
- **正文 ≤6 条、每条 ≤2 行。** 超出时删除背景信息，不复制论文长段。
- **来源必须可回查。** 每条 bullet 的 `source` 写页码/图号/表号，如 `p.4, Fig. 2c`；图页写 `sp.source`。没有出处的推断不要写成事实。
- **结论与局限分开。** 结论只写被前文证据支持的主张；局限单独一页，不隐瞒相反结果或样本量限制。

## 版式与编辑

- 无模板时使用内置 16:9 学术版式；有模板时读取主题色、字体与页面尺寸，设置 `template_mode: replace`（改版）或 `append`（空白母版追加）。
- 图表保持纵横比，不拉伸；图页用 figure 版式，左图右解读。
- 交付 `deck.pptx`（原生文本/表格/图片）、`deck.pdf`、`previews/`、`deck_plan.json`、`outline.md`、`slide_sources.csv`、`qa.json`、`result.json`。

## 自检

`verify.py` 检查 PPTX 可解包、标题是否全部进入文本层、PDF 页数与幻灯片数一致、字体嵌入、预览数量、来源行数，以及每个内容页是否至少有一条来源。存在未标注来源的内容页会列为 warning，应回到 `evidence.json` 补齐，而不是忽略。

## 失败处理

| 情况 | 处置 |
| --- | --- |
| 找不到原图 | 结果页改 bullets 版式，在 uncertainty 说明缺图；不伪造图。 |
| 数值未在正文出现 | 不写该数值，或明确标为推测；不编造效应量。 |
| 页数超预算 | 优先压缩方法与背景，保留结果和结论；说明取舍。 |
| PDF 转换失败 | 保留 PPTX、plan、outline，`status: partial`。 |

## 边界

本 Skill 负责“论文证据→叙事计划→可编辑 deck→来源映射→导出检查”，不替代作者的科学判断，不重算统计量，不把推断写成事实。字段定义见 `reference/paper_schema.md`，最小示例见 `reference/example_paper.json`。
