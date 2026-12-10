---
name: apparatus-route
description: 从实验方案、装置清单或方法段落生成可编辑的装置图/技术路线图。步骤按材料顺序编号，分支/回流显式建模，部件与流向逐项对照原文，输出 SVG/PDF/PNG 与逐步骤来源。
---

# Apparatus & Workflow Route

## 本题工作单：实验装置与技术路线图（apparatus_and_technical_route）

材料是装置/工艺描述或方法段落。评分点是“连接与顺序正确”，不是画得像照片。

## 快速路径（推荐）

```bash
# 1) 读 case 与材料
python3 /skills/weekly-skill/scripts/intake.py --input /input --work /app/work

# 2) 按 reference/route_schema.md 写 evidence.json：steps[] 按材料顺序，
#    分支/回流写进每个 step 的 edges: [{to, type, from_side, to_side, label}]

# 3) 一次完成布局、渲染、QA、result.json
python3 /skills/weekly-skill/scripts/build_route.py \
  --evidence /app/work/evidence.json --work /app/work --outdir /app/output
```

`build_route.py` 会：

- 按材料顺序编号步骤，serpentine（蛇形）自动连箭头；
- 显式 `edges` 决定分支与回流，不再被自动箭头覆盖；
- `phase: input/prep/process/measure/output` 给步骤底色；
- `type: transport/feedback` 画虚线；调用 `render.py`、`verify.py`、`finalize.py`。

## 步骤规则

- 每步一个动作：`label` ≤ 4 词，`detail` ≤ 3 行，写清关键参数（时间、温度、试剂、孔径），参数必须来自材料，不补不猜。
- 顺序与正文一致，编号从 1 开始连续；不要合并两个不同条件的步骤。
- 并行分支（同一上游到多个下游）写 `edges: [{to: B}, {to: C}]`；回流/反馈写 `type: "feedback"`，箭头会指回上游。
- 需要绕过默认蛇形连接时，用 `from_side`/`to_side`（`left/right/up/down`）指定连接口。

## 装置图（部件 + 流向）

装置图仍用实体/关系模型：部件为 `entities`（`kind: part`），管路/信号/物料为 `relations`（`type: flow` 或 `transport`）。要点：

- 部件名称、数量、接口逐项对照材料；缺参数的部件不补尺寸、流速、温度。
- 流向从上游到下游；多分支与回流保留，不简化成单线。
- 输入/输出端用 `shape: ellipse` 节点标注（如 `Sample in`、`Waste`）。

## 交付与自检

```bash
python3 /skills/weekly-skill/scripts/render.py /app/work/spec.json --outdir /app/output
python3 /skills/weekly-skill/scripts/verify.py --outdir /app/output --spec /app/work/spec.json
python3 /skills/weekly-skill/scripts/finalize.py --work /app/work --outdir /app/output
```

重点检查：

- 步骤编号与正文顺序一致；
- 分支/回流是否保留，箭头方向是否正确；
- 参数是否都能在材料中找到出处；
- 文字仍在文本层、字体嵌入、PNG ≥300 dpi。

## 失败处理

| 情况 | 处置 |
| --- | --- |
| 材料步骤含糊（“随后处理”） | 写 `detail: 原文短句`，`status: partial`，不发明条件。 |
| 分支条件不明 | 只画材料明确的分支；uncertainty 说明。 |
| 装置只有外观描述 | 只画有接口关系的部件；不补管路。 |
| PDF 转换失败 | 保留 SVG/spec，`status: partial`；不伪造 PDF。 |

## 边界

本 Skill 不推断未写出的步骤、不补实验参数、不改工艺顺序；它负责“材料→步骤/部件→可编辑图→来源映射”。科学判断由作者/评审完成。
