---
name: source-value-chart
description: 从 CSV/XLSX/论文表格生成可编辑、可追溯的科研数据图表。自动识别 x/数值/误差列，逐系列映射源文件与列，处理单位、图例、误差线和显著性标记，输出 SVG/PDF/PNG 与字段级来源。
---

# Source-Value Chart

## 本题工作单：源数据图表（source_value_chart）

固定案例提供 **实际源数据**（CSV/XLSX 或论文表格）。任务是忠实画图，不是重做统计。每个柱高、点位置、误差线都必须能回到源表的某一列、某一行。

## 快速路径（推荐）

```bash
# 1) 读 case 与材料
python3 /skills/weekly-skill/scripts/intake.py --input /input --work /app/work

# 2) 自动识别 x、数值列、误差列，生成 spec 并渲染
python3 /skills/weekly-skill/scripts/build_chart.py \
  --table /input/data.csv \
  --ylabel "Tumor volume (mm³)" \
  --caption "Tumor volume by genotype; error bars, SD." \
  --work /app/work --outdir /app/output
```

`build_chart.py` 会自动：

- 选第一个分类列作 x；全是数值时选第一列；
- 把数值列作 series，识别 `_sd`/`_sem`/`_se`/`_std`/`_err`/`_ci` 后缀为误差列；
- 从列名括号中提取单位（如 `Tumor volume (mm³)`）；
- 单系列用柱状图，多系列用分组柱，x 为数值且 ≥4 个不同值时用折线；
- 生成 spec，调用 `render.py`、`verify.py`、`finalize.py`，产出 `figure.svg/pdf/png`、`figure_spec.json`、`provenance.csv`、`result.json`。

需要精确控制时再传参：

```bash
python3 /skills/weekly-skill/scripts/build_chart.py \
  --table /input/data.csv --x genotype --y day14,day21 \
  --err day14_sd,day21_sd --kind grouped_bar \
  --ylabel "Tumor volume (mm³)" --error-type SD \
  --significance '[{"from":0,"to":1,"label":"**"}]' \
  --work /app/work --outdir /app/output
```

## 数据规则

- `series[].y` 逐值来自源文件；不手改、不取整、不补点、不按数值大小重排分类。
- 图例文字与源表列名/系列名一致；分组柱的系列顺序与表列顺序一致。
- 误差线只在源数据给出 SD/SEM/SE/CI 时画；`error_type` 写明是哪一种，图注也要写。
- 显著性标记只在原文给出检验与 p 值时画；`significance` 的 `from`/`to` 是 x 索引，`label` 用原文符号（`*`、`**`、`n.s.`）。
- 轴标签带单位与量级；没有单位就留空，不猜。
- 量级差异大时用对数轴并在轴标签写明 `log10`；不要静默改比例。
- 颜色只编码系列，不编码数值高低；同一系列在所有子图用同一颜色。

## 手动 spec

字段完整定义见 `reference/chart_schema.md`，最小结构：

```json
{
  "schema": "scifig/1.0",
  "figure_type": "data_chart",
  "canvas": {"width_mm": 140, "height_mm": 90, "dpi": 600},
  "chart": {
    "kind": "grouped_bar",
    "x": ["WT", "KO"],
    "xlabel": "Genotype",
    "ylabel": "Tumor volume (mm³)",
    "series": [
      {"label": "day14", "y": [120, 45], "yerr": [18, 9],
       "source": {"file": "data.csv", "columns": ["genotype", "day14", "day14_sd"], "rows": "2-3"}}
    ],
    "legend": true,
    "value_labels": false,
    "error_type": "SD"
  },
  "caption": "Tumor volume by genotype; error bars, SD."
}
```

也可以用 `chart_from_csv.py` 从表直接生成：

```bash
python3 /skills/weekly-skill/scripts/chart_from_csv.py \
  --table /input/data.csv --x genotype --y day14,day21 --err day14_sd,day21_sd \
  --kind grouped_bar --xlabel Genotype --ylabel "Tumor volume (mm³)" \
  --out /app/work/spec.json
```

## 渲染与自检

```bash
python3 /skills/weekly-skill/scripts/render.py /app/work/spec.json --outdir /app/output
python3 /skills/weekly-skill/scripts/verify.py --outdir /app/output --spec /app/work/spec.json
python3 /skills/weekly-skill/scripts/finalize.py --work /app/work --outdir /app/output
```

`verify.py` 检查：系列长度与 x 一致、文字仍在 SVG/PDF 文本层、字体嵌入、标签不重叠、PNG ≥300 dpi。有 fail 改 spec 重跑，最多 3 轮。

## 失败处理

| 情况 | 处置 |
| --- | --- |
| 表头有合并单元格/多行表头 | 先规整成一行列名；在 `uncertainty` 记录原始表头。 |
| 数值列含 `<LOD`、`n.d.`、`-` | 该点置 null，不按 0 处理；在图注说明漏测/检出限。 |
| 误差列含义不明 | 不画误差线；在 `uncertainty` 写“误差类型未标注”。 |
| 多组 n 不同 | 图注写每组 n；不把 n 当误差。 |
| 只有图没有表 | 从图注/正文找数值；找不到就只画能确认的点，`status: partial`。 |
| PDF 转换失败 | 保留 SVG 与 spec，`status: partial`；不伪造 PDF。 |

## 边界

本 Skill 不选统计检验、不重算 p 值、不做数据清洗以外的推断；它负责“源表→可编辑图→来源映射→合规导出”。数据正确性由输入表和原文约束，统计判断由作者/评审完成。
