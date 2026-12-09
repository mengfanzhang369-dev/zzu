# Figure spec schema (scifig/1.0)

All lengths are millimetres, origin at top-left. Coordinates are optional; when omitted the renderer assigns layers from the relation graph.

## Top level

| Field | Type | Required | Meaning |
| --- | --- | --- | --- |
| `schema` | string | no | `scifig/1.0` |
| `figure_type` | string | yes | `schematic`, `relationship_schematic`, `biological_mechanism_pathway`, `data_chart`, `apparatus_route`, `workflow`, `technical_route`, `graphical_abstract` |
| `title` | string | no | internal title, not drawn |
| `caption` | string | no | figure caption; copied to result metadata |
| `canvas` | object | no | `width_mm` (180), `height_mm` (110), `dpi` (600), `margin_mm` (5), `background` |
| `style` | object | no | `font_size_pt` (8), `title_size_pt`, `font_family`, `stroke_width_pt`, `palette`, `h_gap_mm`, `v_gap_mm`, `node_max_text_mm` |
| `compartments` | array | no | `{id, label, y0, y1, fill, stroke}` bands |
| `entities` | array | for node/edge figures | see below |
| `relations` | array | for node/edge figures | see below |
| `steps` | array | for workflow figures | `{id, index, label, detail, source, fill}` |
| `chart` | object | for data charts | `{kind, x, xlabel, ylabel, series[], value_labels, legend, tick_format}` |
| `series` | array | alternative to `chart.series` | `{id, label, x, y, yerr, color, source}` |
| `zones` | array | for graphical abstracts | `{id, heading, bullets[], big, color, fill}` |
| `legend` | array | no | `{label, type, color, glyph}`; auto-generated from relation types if omitted |
| `annotations` | array | no | reserved for brackets/asterisks |

## Entity

| Field | Type | Meaning |
| --- | --- | --- |
| `id` | string | stable id used by relations and provenance |
| `label` | string | exact name from the source; `\n` for a manual break |
| `kind` | string | `gene`, `protein`, `receptor`, `complex`, `cell`, `compartment`, `chemical`, `step`, `part`, `organelle` |
| `shape` | string | `rounded` (default), `rect`, `ellipse`, `diamond` |
| `x`, `y`, `w`, `h` | number | optional box; `w/h` auto-sized from the label |
| `fill`, `stroke` | hex | optional styling |
| `compartment` | string | id of a compartment band |
| `layer` | int | optional explicit layer for auto-layout |
| `source` | object | `{page, figure, quote, file, table}`; at least one locator |

## Relation

| Field | Type | Meaning |
| --- | --- | --- |
| `id` | string | stable id |
| `from`, `to` | string | entity ids |
| `type` | string | `activate`, `inhibit`, `bind`, `modify`, `transport`, `flow`, `promote`, `translate`, `contain` |
| `label` | string | short edge label (e.g. `GEF`, `P`) |
| `route` | string | reserved; routing is automatic |
| `source` | object | same locators as entity |

## Chart

| Field | Type | Meaning |
| --- | --- | --- |
| `kind` | string | `bar`, `grouped_bar`, `line`, `scatter` |
| `x` | array | category labels or numeric x |
| `xlabel`, `ylabel` | string | axis titles, with units |
| `series[].label` | string | legend text; must match the source table column |
| `series[].y` | array | values exactly as read from the source |
| `series[].yerr` | array | error magnitudes (not ranges) |
| `series[].source` | object | `{file, columns, rows}` |
| `value_labels` | bool | print values above bars |

## Provenance conventions

- `source.page` is the PDF page number as printed by `intake.py`.
- `source.quote` is a short verbatim fragment (≤120 chars) from that page.
- `source.figure` is the original panel label (`Fig. 3c`).
- For data, use `source.file`, `source.columns`, `source.rows` instead of a page.
- `provenance.csv` is generated automatically from these fields.
