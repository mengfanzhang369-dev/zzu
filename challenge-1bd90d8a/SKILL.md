---
name: source-value-chart
description: 从 CSV/XLSX/表格材料生成可编辑、可追溯的科研数据图表。逐图元映射源数据字段，自动对齐图例、误差线与单位，输出 SVG/PDF/PNG 与字段级来源。
---

# Provenance Figure

## 本题工作单：源数据图表（source_value_chart）

固定案例提供 **实际源数据**（CSV/XLSX 或论文表格）。任务是画图，不是重新做统计分析。

如果数据是规整的 CSV/XLSX，先用脚本生成图表 spec，再按需补图注/来源：

```bash
python3 /skills/weekly-skill/scripts/chart_from_csv.py   --table /input/data.csv --x genotype --y day14,day21 --err day14_sd,day21_sd   --kind grouped_bar --xlabel Genotype --ylabel "Tumor volume (mm³)"   --out /app/work/spec.json
```

具体要求：

- `figure_type` 用 `data_chart`，在 `chart` 中写 `kind`（`bar`/`grouped_bar`/`line`/`scatter`）、`x`、`xlabel`、`ylabel`、`series[]`。
- `series[].y` 必须逐值来自源文件；不要手改、取整或补点。`series[].source` 写 `{file, columns, rows}`。
- 图例文字必须与源表列名/系列名一致；分组柱的系列顺序与表列顺序一致。
- 误差线只在源数据给出误差/标准差/SEM 时画，并在轴标签或图注写明是 SD 还是 SEM；显著性标记只在原文给出检验与 p 值时画。
- 轴标签带单位与量级（如 `Tumor volume (mm³)`）；分类轴顺序按源表，不按数值大小重排。
- 交付 `figure.svg`、`figure.pdf`、`figure.png` 和 `figure_spec.json`；`provenance.csv` 记录每个系列到文件/列/行。

常见扣分：图与源数据对不上；图例多一个少一个；误差线含义不明；把相关当因果重算统计。

## 用途

把 `/input/case.json` 指定的材料转成一张可直接进论文/答辩稿的图，并同时交付：

- `figure.svg`：可编辑源文件，文字仍是 `<text>`，实体/关系带稳定 id 与 `data-source-*`；
- `figure.pdf`：矢量导出，字体嵌入；
- `figure.png`：300 dpi 预览；
- `figure_spec.json`：图的显式设计（实体、关系、数据、坐标、来源）；
- `provenance.csv`：每个图元到原文页码/引文/数据列的映射；
- `result.json`：按 case 的 `output_contract` 逐字段回填，附 status、uncertainty、change_log。

适用条件：材料里能读到实体、关系、数值或步骤。材料不足时，输出诚实的 partial 结果，不补造基因名、浓度、时间点、单位或数值。

## 执行步骤

```bash
# 技能安装在 /skills/weekly-skill；下面直接用绝对路径，避免每个 shell 丢失变量
export SKILL=/skills/weekly-skill
```

所有中间文件放 `/app/work`，最终文件放 `/app/output`。

### 1. 读 case 与材料

```bash
python3 "/skills/weekly-skill/scripts/intake.py" --input /input --work /app/work
```

它写出：

- `/app/work/intake.json`：case_id、材料清单、`output_contract`；
- `/app/work/source_text.md`：PDF 逐页文本、CSV/XLSX 表头与样例行、DOCX/PPTX 文本；
- `/app/work/page_*.png`：PDF 页预览（有则看，确认图 3/表 2 等真实内容）。

先读 `intake.json` 的 `output_contract`，再读 `source_text.md` 里与任务相关的页。**以实际文件为准，不按文件名或领域标签猜内容。**

需要复用原文图版或做局部对照时，从 PDF 按页裁图（`box` 是页面的左/上/右/下比例）：

```bash
python3 "/skills/weekly-skill/scripts/crop.py" --pdf /input/paper.pdf --page 3 --box 0.08,0.12,0.92,0.55 --dpi 300 --out /app/work/fig3.png
```

### 2. 建图前先列证据

在 `/app/work/evidence.md` 写四张清单（可简短）：

1. 实体：名称、类型（基因/蛋白/复合物/细胞/区室/部件/步骤）、材料定位（页码+短引文，或表名+列名）。
2. 关系：from、to、类型（activate/inhibit/bind/modify/transport/flow/contain）、方向依据。
3. 数据：系列名、x、y、误差、单位、来源文件与列。
4. 图面约束：目标宽度、期刊/模板字号、必须出现的图例、子图编号、比例尺。

任何一条找不到依据，就不要画；在 `uncertainty` 里写明缺口。

### 3. 写 `/app/work/spec.json`

最小结构（字段完整定义见 `/skills/weekly-skill/reference/spec_schema.md`）：

```json
{
  "schema": "scifig/1.0",
  "figure_type": "schematic",
  "canvas": {"width_mm": 180, "height_mm": 110, "dpi": 600},
  "style": {"font_size_pt": 8, "font_family": "Noto Sans CJK SC"},
  "entities": [
    {"id": "egfr", "label": "EGFR", "kind": "receptor", "shape": "rounded",
     "x": 100, "y": 15, "w": 26, "h": 10,
     "source": {"page": 3, "quote": "EGFR autophosphorylation at Y1068"}}
  ],
  "relations": [
    {"id": "r1", "from": "egfr", "to": "ras", "type": "activate",
     "source": {"page": 3, "quote": "EGFR recruits GRB2-SOS to activate RAS"}}
  ],
  "legend": [{"label": "Activation", "type": "activate"}],
  "caption": "Fig. 3 | EGFR–RAS signalling."
}
```

`figure_type` 取值：

- `schematic` / `relationship_schematic` / `biological_mechanism_pathway`：实体—关系图；
- `data_chart`：`chart` 里放 `kind`（bar/grouped_bar/line/scatter）、`x`、`series`；
- `apparatus_route` / `workflow` / `technical_route`：`steps` 顺序列表；
- `graphical_abstract`：`zones`（问题/方法/结果/结论）。

坐标单位 mm，原点左上。省略 `x/y` 时按关系自动分层布局；有明确空间约束（膜上、胞内、左→右流程）时手写坐标更可靠。

### 4. 渲染

```bash
python3 "/skills/weekly-skill/scripts/render.py" /app/work/spec.json --outdir /app/output
```

得到 SVG/PDF/PNG、`provenance.csv`、`figure_spec.json`，manifest 在 `/app/work/render/manifest.json`。

### 5. 机械自检并修正

```bash
python3 "/skills/weekly-skill/scripts/verify.py" --outdir /app/output --spec /app/work/spec.json
```

重点看：

- `labels_present` / `pdf_text`：文字是否真的进了 SVG/PDF（中文不能被转成方框或路径）；
- `text_overlap`：实体标签、图例、边标签是否互相遮挡；
- `inside_canvas`：节点是否越界；
- `pdf_fonts_embedded`：字体是否嵌入；
- `png.dpi`：是否 ≥300。

有 fail 就改 spec 重跑；最多迭代 3 轮，避免耗尽 900 秒预算。布局拥挤时优先增大画布高度、减少同层节点、缩短标签，而不是缩字号到 6 pt 以下。

### 6. 组装结果

```bash
python3 "/skills/weekly-skill/scripts/finalize.py" --work /app/work --outdir /app/output
```

`result.json` 会镜像 case 的 `output_contract`；无法匹配的字段置 null 并列入 `unresolved_contract_fields`，状态降为 partial。不要为了填满字段编造路径或数值。

## 科学表达规则

- **方向即论断。** `activate` 是箭头，`inhibit` 是 T 形端，`bind` 是圆头/短线，`transport` 是虚线箭头，`modify` 可在箭头上加 “P”。方向必须来自材料，不能凭通路常识补。
- **实体消歧。** 基因名斜体、蛋白正体；同名基因/蛋白在 `label` 与 `kind` 里区分；复合物写成 “A–B complex”，不把家族成员画成一个盒子。
- **区室与膜。** 胞外、膜、胞质、核、细胞器用 `compartments` 的 y 带表达；跨膜受体画在膜带上，不要漂在胞外。
- **数据图。** 柱高/点位置/误差线必须来自 `series.y/yerr`；图例项与系列一一对应；轴标签带单位；不要手动改数。量级差异大时用对数轴并在轴标签写明。
- **图形摘要。** 四段式：问题（1 句）→ 方法（2–3 个关键手段）→ 结果（带关键数值）→ 结论（1 句）。每段只放一个主张。
- **装置/路线。** 步骤编号与材料顺序一致；部件名称、接口、流向逐项对照；缺参数的部件不要补尺寸。

## 失败处理

| 情况 | 处置 |
| --- | --- |
| 找不到 PDF 文本层 | 看 `page_*.png`，用 OCR/视觉读图；仍读不到就在 `uncertainty` 标注，只画能确认的部分。 |
| 材料只给了一段描述 | 只画描述中明确出现的实体/关系，`status: partial`，列出缺失项。 |
| 数据列缺失或长度不一致 | 停止画该系列，`verify.py` 会报 `series` fail；在 `uncertainty` 说明。 |
| 标签太长/重叠 | 增大画布、换行、缩短为材料中的正式缩写；不要删掉关键限定词。 |
| PDF 转换失败 | 保留 SVG 与 manifest，`status: partial`；不要伪造 PDF。 |
| 时间不足 | 先渲染当前 spec，跑 verify，finalize 一个诚实的 partial 结果，再迭代。 |

## 设计说明：新增能力与边界

- **结构化中间表示。** 图不是直接由一句话生成的位图，而是先落成 `figure_spec.json`：实体、关系类型、数据系列、区室、图例、来源定位。这样同一份 spec 可以重复渲染、局部修改、做版本 diff。
- **来源锚定到图元。** 每个 `<g id="entity-…">` / `<g id="relation-…">` 带 `data-source-page/quote/figure`，`provenance.csv` 可逐行回查；这是普通绘图库和通用 Agent 不会稳定产出的。
- **导出前机械检查。** `verify.py` 检查文字是否仍在文本层、字体是否嵌入、标签是否重叠、数据系列长度是否一致、PNG 是否 300 dpi；失败会给出可操作的修复项，而不是只给一张图。
- **与通用绘图工具的边界。** 本 Skill 不选择统计方法、不计算显著性、不做艺术插画；它负责“材料→结构化图稿→合规导出”的链路。数据正确性由输入表和原文约束，科学判断仍由作者/评审完成。
- **可复用资产。** `reference/spec_schema.md`、`example_spec.json`、`checklist.md` 可直接用于新题；配色、字号、导出参数集中在 `style`/`canvas`，便于团队统一规范。

## 交付边界

这是 Skill，不是某道固定题的答案。不要预置案例答案、隐藏测试或伪造分数。`figure_spec.json` 和 `provenance.csv` 是复核入口：评审应能据此逐项回到原文。

参考：`/skills/weekly-skill/reference/spec_schema.md`（完整字段）、`/skills/weekly-skill/reference/example_spec.json`（最小示例）。
