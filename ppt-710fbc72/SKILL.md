---
name: template-adaptation
description: 把内容适配到指定学术 PPT 模板/母版：继承主题色、字体与页面尺寸，检查对比度、长标题、图表比例与版式多样性，输出可编辑 PPTX/PDF/逐页预览。
---

# Template & Layout Adaptation

## 本题工作单：模板与版式适配（template_layout_adaptation）

固定案例给一份真实模板/母版（可能还有起始 deck），要求内容按模板版式重排，而不是另起一套视觉。

## 快速路径

```bash
# 1) 读 case、模板主题与页预览
python3 /skills/weekly-skill/scripts/intake.py --input /input --work /app/work
#    产出 template.json：colors / fonts / slide_size_in / slide_count / previews

# 2) 打开模板预览，按 reference/template_schema.md 写 evidence.json：
#    指定 template、template_mode，按内容选版式

# 3) 生成 deck，渲染并执行主题继承/尺寸/对比度自检
python3 /skills/weekly-skill/scripts/build_template.py \
  --evidence /app/work/evidence.json --work /app/work --outdir /app/output
```

`build_template.py` 从模板提取主题色/字体/尺寸，校验标题是否超 12 词、版式是否单一、正文与背景对比度，并把主题快照写入 `template_theme.json`。

## 模板继承

- `template_mode: "replace"`：模板是已有内容 deck 需改版，沿用其主题色、字体、页面尺寸，输出干净新 deck，旧内容页不残留。
- `template_mode: "append"`：模板是母版/空白模板，保留母版并追加新页。
- 渲染器把模板背景色 `lt1` 应用到每页背景，把 `dk1` 用作正文色，二者成对继承；深色模板自动改用浅色页脚。

`verify.py` 校验：输出 PPTX 的 `accent1` 与模板一致、`sldSz` 与模板尺寸一致（容差 2%）、`dk1` 与 `lt1` 亮度差 ≥ 0.35（避免低对比度）。

## 版式规则

- 按内容选版式：封面 / 章节 / 单栏要点 / 左文右图 / 图表 / 总结，不要所有页同一种布局。
- 长标题改写为 ≤12 词或自动缩到 19 pt；正文 ≥14 pt；图表保持纵横比，不拉伸。
- 模板强调色只用于 1–2 处重点，不超过 3 个主色；页码与页脚统一。

## 自检

`verify.py` 除 PPTX 可解包、标题在文本层、PDF 页数一致、字体嵌入、预览齐全外，新增 `theme_inheritance`、`slide_size`、`contrast`。有 fail 回到 `evidence.json` 或模板处理，不靠缩到 9 pt 硬塞。

## 失败处理

| 情况 | 处置 |
| --- | --- |
| 模板 4:3 被拉成 16:9 | 渲染器读模板 `sldSz` 自动适配；`slide_size` 检查会报尺寸不一致。 |
| 模板强调色对比不足 | 换用 `dk1`/`lt1` 组合或深色底浅色字；`contrast` 检查会告警。 |
| 图片变形 | 图保持纵横比居中裁切，不拉伸；确认 `figure` 指向真实图。 |
| 标题溢出到正文 | 改写为短主张或启用 19 pt 自动缩字。 |

## 边界

这是 Skill，不是某道固定题的答案。不要预置模板答案、隐藏测试或伪造评分。`deck_plan.json` 与 `result.json` 记录模板路径与 `template_mode`。

字段定义见 `reference/template_schema.md`，最小示例见 `reference/example_template.json`。
