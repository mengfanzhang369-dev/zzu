---
name: deck-edit
description: 按编辑指令改写可编辑学术 PPT：保留指定页、替换标题/要点、更新数字、增删页面，继承模板主题色/字体/页面尺寸，输出 PPTX/PDF/逐页预览、结构化 change_log 与逐页来源。
---

# Editable Presentation Edit

## 本题工作单：学术 PPT 生成与编辑（editable_presentation_edit）

固定案例通常给一份起始 deck 或模板 + 编辑指令，要求改现有的内容，而不是从零另做一份。得分点是“按指令改、不该改的不动、模板视觉一致、改动可追溯”。

## 快速路径

```bash
# 1) 读 case、起始 deck 正文、模板信息
python3 /skills/weekly-skill/scripts/intake.py --input /input --work /app/work
#    产出 template.json：主题色 / 字体 / 页面尺寸 / 页数 / 模板预览

# 2) 打开起始 deck，按 reference/edit_schema.md 写 evidence.json
#    明确：保留哪些页、替换哪些字段（old→new+出处）、增删哪些页、哪些值不得改动

# 3) 生成目标 deck，渲染并执行编辑一致性自检
python3 /skills/weekly-skill/scripts/build_edit.py \
  --evidence /app/work/evidence.json --work /app/work --outdir /app/output
```

## 编辑操作模型

`evidence.json` 的 `edits[]` 每项一种动作：

| action | 含义 | 必填字段 |
| --- | --- | --- |
| `keep` | 原页保持不变 | `page`, `title` |
| `edit` | 替换标题或要点里的旧值 | `page`, `field`, `from`, `to`, `source` |
| `add` | 追加新页 | `layout`, `title`, 内容字段, `source` |
| `delete` | 删除原页 | `page`, `title` |

`unchanged[]` 列出不允许改动的数值/结论（如样本量、组间方向、图号）。构建器会核对：`edit.from` 必须能在起始 deck 文本中找到，`edit.to` 必须出现在最终计划里，`delete` 的标题不得残留，`unchanged` 值不得丢失。

`build_edit.py` 生成结构化 `change_log.json`：每行 `page / action / field / old / new / source`，并作为 `result.json` 的 `change_log`，不再把“pptx: generated”这类渲染步骤冒充内容改动记录。

## 模板处理

- 起始 deck 有内容需改版：`template_mode: "replace"`，沿用其主题色、字体、页面尺寸，输出干净的新 deck，旧内容页不残留。
- 母版/空白模板：`template_mode: "append"`，保留母版并追加新页。
- 无模板时省略 `template`，使用内置 16:9 学术版式。
- 模板路径与 mode 写入 `result.json` 的 `template` 字段；构建器同时记录 `source_slides`（起始页数）。

模板只提供视觉基线；目标页结构仍按 `slides[]` 重建，保证文本/表格/图片均为原生可编辑对象。

## 每页规则

- 一页一主张，标题写结论句。
- 新增页每条要点写 `source`；修改页在 `edits[]` 里写 `old→new + source`。
- 结果页数字、样本量、误差、p 值逐项对照原文；没有出处的新数字不写。
- 图保持纵横比，图注写 `Fig. X | 一句话结论`。

## 自检

`verify.py` 除 PPTX 可解包、标题在文本层、PDF 页数一致、字体嵌入、预览齐全外，新增：

- `edit_consistency`：改后新值、新增页标题进入 PPTX；删除页标题不残留；`unchanged` 值仍在。
- `stale_placeholders`：TODO / 待补 / 占位 / Lorem ipsum 等残留占位文字。
- `template`：记录模板路径、mode、起始页数。

有 fail 优先回 `evidence.json` 补改，而不是放宽检查。

## 失败处理

| 情况 | 处置 |
| --- | --- |
| 指令里的旧值在起始 deck 找不到 | 用 `crop.py` 重看对应页，确认页码与原文；确实是新值则改 `action: add`。 |
| 删除页标题仍残留 | 检查 `slides[]` 是否误保留该页；移除后重跑。 |
| 模板 4:3 | 渲染器读模板 `sldSz` 自动适配；不要拉伸图片。 |
| 未给模板 | 用内置 16:9，`template` 字段记 `null`。 |

## 边界

这是 Skill，不是某道固定题的答案。不要预置模板答案、隐藏测试或伪造评分。`deck_plan.json`、`slide_sources.csv`、`change_log.json` 是复核入口：评审应能据此逐页回到原文并还原每次改动。

字段定义见 `reference/edit_schema.md`，最小示例见 `reference/example_edit.json`。
