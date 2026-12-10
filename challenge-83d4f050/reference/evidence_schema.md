# Evidence schema (one-command path)

`build.py` accepts a compact evidence file and handles layout, export and QA. Coordinates are optional; omit them.

```json
{
  "figure_type": "schematic",
  "title": "EGFR-RAS-MAPK signalling",
  "caption": "Fig. 3 | ...",
  "width_mm": 180,
  "entities": [
    {
      "id": "egfr",
      "label": "EGFR",
      "kind": "receptor",
      "compartment": "membrane",
      "source": {"page": 3, "quote": "EGFR autophosphorylation at Y1068"}
    }
  ],
  "relations": [
    {
      "from": "egfr",
      "to": "grb2",
      "type": "bind",
      "source": {"page": 3, "quote": "phosphorylated EGFR recruits GRB2"}
    }
  ]
}
```

## Fields

- `figure_type`: `schematic`, `data_chart`, `apparatus_route`, `workflow`, `technical_route`, `graphical_abstract`.
- `entities[].id`: stable slug; referenced by relations.
- `entities[].label`: exact name from the source; gene symbols can be italicised later in the SVG editor.
- `entities[].kind`: `ligand`, `receptor`, `kinase`, `phosphatase`, `gtpase`, `adaptor`, `tf`, `gene`, `complex`, `organelle`, `cell`, `part`, `step`.
- `entities[].compartment`: `extracellular`, `membrane`, `cytoplasm`, `nucleus`, `organelle`. Omit it and `build.py` infers from `kind`.
- `relations[].type`: `activate`, `inhibit`, `bind`, `modify`, `transport`, `flow`, `contain`, `part_of`. Chinese synonyms are normalized.
- `source`: `{page, figure, quote}` or `{file, columns, rows}`; one locator per entity and relation.

## Compartments

If any entity has a compartment and you do not pass `compartments`, `build.py` creates four bands (extracellular, plasma membrane, cytoplasm, nucleus) and places entities inside them. Pass explicit bands only when the source gives different anatomy:

```json
"compartments": [
  {"id": "extracellular", "label": "Extracellular", "y0": 12, "y1": 34},
  {"id": "membrane", "label": "Plasma membrane", "y0": 34, "y1": 52},
  {"id": "cytoplasm", "label": "Cytoplasm", "y0": 52, "y1": 92},
  {"id": "nucleus", "label": "Nucleus", "y0": 92, "y1": 118}
]
```

Within each band, nodes are ordered by pathway layer (left to right) and wrap to a new row instead of shrinking the font. Feedback edges are detected as DFS back edges and do not push their target to the far right.
