# Slide plan schema (provenance-slides/1.0)

## Top level

| Field | Type | Meaning |
| --- | --- | --- |
| `meta.title` | string | deck title (cover) |
| `meta.authors` | string | author line |
| `meta.venue` | string | event / affiliation footer |
| `theme.primary` | hex | title bars, accents |
| `theme.accent` | hex | secondary accent |
| `theme.body_size` | number | base body pt (default 17) |
| `theme.title_size` | number | slide title pt (default 28) |
| `theme.font` | string | font family (default Noto Sans CJK SC) |
| `template` | path | optional `.pptx/.potx` template |
| `template_mode` | string | `append` (master) or `replace` (adapt existing deck) |
| `canvas.width_in/height_in` | number | only when no template |
| `slides[]` | array | ordered slide specs |

## Slide layouts

- `title` — cover; uses `meta`.
- `section` — `{title, number}`.
- `bullets` — `{title, kicker, bullets[], takeaway, size}`.
- `figure` — `{title, figure, caption, bullets[], size}`.
- `two_col` — `{title, left:{bullets[]}, right:{figure|bullets[]}}`.
- `table` — `{title, table:{header[], rows[][]}, takeaway}`.
- `summary` — `{title, cards:[{heading, text}]}`.

## Bullet object

`{text, level (0/1), source, bold}` or a plain string. `source` is a human-readable locator (`p.4 Fig.3b`, `Table 1`, `Methods 2.3`) and is exported to `slide_sources.csv`.

## Fit rules applied by the renderer

- Title shrinks from 28 pt to 19 pt to fit one line.
- Body shrinks to 12 pt; if still too long, the slide is split at bullet boundaries with `(cont.)`.
- Tables are capped at 10 data rows; put full tables in backup.
- Images preserve aspect ratio and are centered in their box.
