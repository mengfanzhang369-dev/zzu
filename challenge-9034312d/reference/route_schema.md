# Route evidence schema

```json
{
  "figure_type": "apparatus_route",
  "title": "Organoid drug-screen workflow",
  "caption": "Fig. 1 | Workflow from tumor tissue to quantified drug response.",
  "steps_per_row": 3,
  "steps": [
    {
      "id": "dissociate",
      "label": "Dissociation",
      "phase": "prep",
      "detail": "Minced tumor tissue; collagenase II, 37 °C, 30 min.",
      "source": {"page": 2, "quote": "..."},
      "edges": [{"to": "filter", "type": "flow"}]
    },
    {
      "id": "filter",
      "label": "Filtration",
      "phase": "prep",
      "detail": "70 µm cell strainer.",
      "source": {"page": 2, "quote": "..."},
      "edges": [{"to": "culture", "type": "flow"}]
    },
    {
      "id": "culture",
      "label": "3D culture",
      "phase": "process",
      "detail": "Matrigel dome, 5 d.",
      "source": {"page": 2, "quote": "..."},
      "edges": [
        {"to": "drug", "type": "flow"},
        {"to": "image", "type": "transport", "label": "control arm"}
      ]
    },
    {
      "id": "drug",
      "label": "Drug treatment",
      "phase": "process",
      "detail": "48 h, three doses.",
      "source": {"page": 3, "quote": "..."},
      "edges": [{"to": "image", "type": "flow"}]
    },
    {
      "id": "image",
      "label": "Imaging",
      "phase": "measure",
      "detail": "Confocal, 40x.",
      "source": {"page": 3, "quote": "..."},
      "edges": [{"to": "analyze", "type": "flow"}]
    },
    {
      "id": "analyze",
      "label": "Quantification",
      "phase": "output",
      "detail": "ImageJ; mean intensity.",
      "source": {"page": 3, "quote": "..."}
    }
  ]
}
```

## Step fields

- `id`: stable slug; referenced by edges.
- `label`: ≤ 4 words; the step title.
- `detail`: 1–3 lines of the key parameters exactly as in the source.
- `phase`: `input`, `prep`, `process`, `measure`, `output`; controls fill colour.
- `source`: `{page, quote}` or `{file, columns, rows}`.
- `edges`: optional list of `{to, type, from_side, to_side, label}`; overrides the default serpentine arrow for that target.
  - `type`: `flow`, `transport`, `feedback`.
  - `from_side`/`to_side`: `left`, `right`, `up`, `down`; `auto` by default.

Without `edges`, steps are connected in order in a serpentine layout.
