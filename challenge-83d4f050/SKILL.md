---
name: mechanism-pathway
description: 从生物医学材料生成可编辑的机制/通路图。区分基因与蛋白、复合物与家族、区室与跨膜位置，按材料标注激活/抑制/结合/修饰/转运，保留并行分支与反馈环，输出可复核源文件与逐元素来源。
---

# Mechanism Pathway

## 本题工作单：生物机制图与通路图（biological_mechanism_pathway）

材料通常是通路描述、图注或结果段落。核心不是画得复杂，而是每个实体和每条边都能被逐条质疑。

## 快速路径（推荐）

```bash
# 1) 读 case 与材料
python3 /skills/weekly-skill/scripts/intake.py --input /input --work /app/work

# 2) 按 reference/mechanism_schema.md 写 evidence.json
#    每个实体/关系带 source: {page, quote}

# 3) 机制图专用构建：分带、基因斜体、复合物虚线框、modify 默认 P/Ub
python3 /skills/weekly-skill/scripts/build_mechanism.py \
  --evidence /app/work/evidence.json --work /app/work --outdir /app/output
```

`build_mechanism.py` 在 `build.py` 的基础上增加：

- `kind: gene` 自动斜体，蛋白保持正体；
- `kind: complex` / `family` 画成一个虚线框节点，不拆成成员；
- `type: modify` 未写 label 时用 `modification` 字段，缺省 `P`；
- 配体、受体、激酶、GTPase、转录因子、基因按类型给低饱和填充色；
- 胞外/膜/胞质/细胞器/核分带，带内按通路顺序排列，反馈边从行下方绕行。

跑完先看 `qa.json` 与 `result.json`；有 fail 改 `evidence.json` 重跑。

## 实体规则

- **基因 vs 蛋白。** 基因符号用 `kind: gene`（斜体），蛋白用 `kind: protein`/`kinase`/`receptor`（正体）。同一符号既是基因又是蛋白时，画两个节点并在 label 写清 `EGFR mRNA` / `EGFR protein`，不要混用。
- **复合物。** `GRB2–SOS complex` 是一个节点（`kind: complex`），不要把 GRB2 和 SOS 拆成两个盒子再用 bind 连起来；成员关系写在 `members` 或图注。
- **家族。** `kind: family` 用一个虚线节点，label 写 `RAS family`；材料明确到成员时才拆开。
- **区室。** 跨膜受体放 `membrane`；配体放 `extracellular`；可溶性激酶/adaptor 放 `cytoplasm`；转录因子放 `nucleus`；线粒体/ER/Golgi 放 `organelle`。没有依据不要换区室。
- **命名。** 用原文正式命名；不要用同义词替换，不要补家族成员或配体。

## 关系规则

| type | 画法 | 何时用 |
| --- | --- | --- |
| `activate` | 箭头 | 材料明确说激活、促进、招募、诱导 |
| `inhibit` | T 形端 | 抑制、阻遏、负反馈、减弱 |
| `bind` | 圆头 | 结合、组装、招募到复合物 |
| `modify` | 箭头 + `P`/`Ub`/`Ac` | 磷酸化、泛素化、乙酰化；`modification` 写具体基团 |
| `transport` | 虚线箭头 | 转运、分泌、内吞、跨膜 |
| `flow` | 箭头 | 信号/物料流向，不是分子事件 |

- 方向严格按材料；不能凭通路常识补方向。
- 并行分支、反馈环必须保留；`inhibit` 指向上游时，`build_mechanism.py` 会把它识别为反馈边并绕到行下方。
- 一条边只表达一个事件；`EGFR 磷酸化并激活 ERK` 要拆成 `EGFR modify EGFR`、`EGFR activate ERK` 两条，或按材料原句拆分。

## 手动 spec

字段见 `reference/mechanism_schema.md`；最小结构：

```json
{
  "figure_type": "schematic",
  "canvas": {"width_mm": 180, "height_mm": 130, "dpi": 600},
  "entities": [
    {"id": "egfr", "label": "EGFR", "kind": "receptor", "compartment": "membrane",
     "source": {"page": 3, "quote": "EGFR autophosphorylation at Y1068"}}
  ],
  "relations": [
    {"from": "egfr", "to": "grb2_sos", "type": "bind",
     "source": {"page": 3, "quote": "phosphorylated EGFR recruits GRB2-SOS"}}
  ],
  "caption": "Fig. 3 | EGFR–RAS–MAPK signalling."
}
```

需要手动坐标时再写 `x/y/w/h`；否则交给 `build_mechanism.py` 自动分带。

## 渲染与自检

```bash
python3 /skills/weekly-skill/scripts/render.py /app/work/spec.json --outdir /app/output
python3 /skills/weekly-skill/scripts/verify.py --outdir /app/output --spec /app/work/spec.json
python3 /skills/weekly-skill/scripts/finalize.py --work /app/work --outdir /app/output
```

重点检查：

- 基因是否斜体、蛋白是否正体；
- 复合物是否保持一个节点；
- `inhibit` 是否 T 形端、`bind` 是否圆头、`transport` 是否虚线；
- 反馈边是否保留，方向是否指回上游；
- 图例是否只列实际出现的类型；
- 文字是否仍在 SVG/PDF 文本层，PNG ≥300 dpi。

## 失败处理

| 情况 | 处置 |
| --- | --- |
| 材料只给通路名，没有实体/边 | 只画能确认的节点，`status: partial`，列缺口；不补家族成员。 |
| 基因/蛋白同名 | 分成两个节点，label 加 `mRNA`/`protein`；在 uncertainty 说明。 |
| 复合物成员不明 | 画一个 `A–B complex` 节点，不猜第三个成员。 |
| 关系方向不明 | 不画箭头；在 uncertainty 写“方向未标注”。 |
| 反馈环与主通路交叉 | 保留反馈边，`verify.py` 会报 text overlap；增大画布或缩短边标签。 |
| PDF 转换失败 | 保留 SVG/spec，`status: partial`；不伪造 PDF。 |

## 边界

本 Skill 不推断未写出的通路、不补配体/家族成员、不把相关当因果；它负责“材料→实体/关系→可编辑图→来源映射”。科学判断由作者/评审完成。
