# Graphical abstract evidence schema

Use either the four shorthand keys or explicit `zones`. All numerical values are transcribed, not calculated.

```json
{
  "title": "Therapy selects a pre-existing resistant clone",
  "caption": "Graphical abstract | Paired single-cell analysis links clonal expansion to therapeutic resistance.",
  "width_mm": 190,
  "height_mm": 112,
  "question": {
    "lead": "Does clone C pre-exist before therapy?",
    "bullets": [
      {"text": "Relapse despite an initial response", "source": {"page": 1, "quote": "..."}}
    ],
    "source": {"page": 1, "quote": "..."}
  },
  "methods": {
    "bullets": [
      {"title": "Paired sampling", "text": "12 tumors before/after therapy",
       "source": {"page": 2, "quote": "..."}},
      {"title": "Single-cell profiling", "text": "scRNA-seq and lineage tracing",
       "source": {"page": 2, "quote": "..."}}
    ]
  },
  "results": {
    "metrics": [
      {"value": "61%", "label": "clone C after therapy",
       "source": {"page": 4, "figure": "Fig. 2c", "quote": "..."}},
      {"value": "15.3×", "label": "median expansion",
       "source": {"page": 4, "figure": "Fig. 2c", "quote": "..."}}
    ],
    "chart": {
      "labels": ["Before", "After"],
      "values": [4, 61],
      "colors": ["#9AA9B5", "#B44D55"],
      "source": {"page": 4, "figure": "Fig. 2c", "quote": "..."}
    }
  },
  "conclusion": {
    "lead": "Resistance is selected, not acquired.",
    "bullets": [
      {"text": "Baseline clone frequency may inform monitoring.",
       "source": {"page": 6, "quote": "..."}}
    ],
    "source": {"page": 6, "quote": "..."}
  }
}
```

## Zone fields

- `role`: `question`, `methods`, `results`, or `conclusion`.
- `heading`: short panel heading.
- `lead`: the zone's single main statement.
- `big`: optional large text; use sparingly.
- `bullets`: strings or objects with `title`, `text`, and `source`.
- `metrics`: objects with `value`, `label`, and `source`.
- `chart`: `labels`, numeric `values`, optional `colors`, and `source`.
- `width`: relative panel width; the builder supplies role-specific defaults.
- `source`: source shared by the zone; item-level sources take precedence in provenance.

The mini chart is intentionally simple: no fitted lines, no inferred error bars, and no significance marks. Values must be directly present in the material.
