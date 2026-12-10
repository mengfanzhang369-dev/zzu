# Chart spec schema

```json
{
  "schema": "scifig/1.0",
  "figure_type": "data_chart",
  "canvas": {"width_mm": 140, "height_mm": 90, "dpi": 600},
  "style": {"font_size_pt": 8},
  "chart": {
    "kind": "bar | grouped_bar | line | scatter",
    "x": ["WT", "KO"],
    "xlabel": "Genotype",
    "ylabel": "Tumor volume (mm³)",
    "series": [
      {
        "id": "s1",
        "label": "day14",
        "x": ["WT", "KO"],
        "y": [120, 45],
        "yerr": [18, 9],
        "color": "#2F4B6E",
        "source": {"file": "data.csv", "columns": ["genotype", "day14", "day14_sd"], "rows": "2-3"}
      }
    ],
    "legend": true,
    "value_labels": false,
    "error_type": "SD",
    "significance": [{"from": 0, "to": 1, "label": "**", "y": 260}]
  },
  "caption": "Tumor volume by genotype; error bars, SD."
}
```

## Rules

- `chart.x` length must equal every `series.y` length; `verify.py` fails otherwise.
- `series.y` values are exact source values. Use `null` for missing/undetected points, not 0.
- `series.yerr` is absolute error (SD/SEM/CI half-width), not variance.
- `chart.error_type` is `SD`, `SEM`, `SE`, or `CI`; put the same wording in `caption`.
- `chart.significance[].from/to` are zero-based x indices; `y` is in data units and is optional.
- `chart.kind`:
  - `bar`: one series, categorical x;
  - `grouped_bar`: multiple series, categorical x;
  - `line`: numeric/time x, points connected;
  - `scatter`: numeric x, points only.
- `chart.value_labels` only when one series and few categories; grouped bars skip labels automatically when bars are too narrow.
- `source.columns` lists every column used for that series, including the x column and error column.
