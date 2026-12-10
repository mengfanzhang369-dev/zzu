# Mechanism evidence schema

```json
{
  "figure_type": "schematic",
  "title": "EGFR-RAS-MAPK signalling",
  "caption": "Fig. 3 | EGFR autophosphorylation recruits GRB2-SOS and activates the RAS-MAPK cascade.",
  "entities": [
    {"id": "egf", "label": "EGF", "kind": "ligand", "compartment": "extracellular",
     "source": {"page": 1, "quote": "EGF binds the extracellular domain of EGFR"}},
    {"id": "egfr", "label": "EGFR", "kind": "receptor", "compartment": "membrane",
     "source": {"page": 1, "quote": "EGFR autophosphorylation at Y1068"}},
    {"id": "grb2_sos", "label": "GRB2–SOS complex", "kind": "complex", "compartment": "cytoplasm",
     "source": {"page": 1, "quote": "phosphorylated EGFR recruits the GRB2-SOS complex"}},
    {"id": "ras", "label": "RAS", "kind": "gtpase", "compartment": "membrane",
     "source": {"page": 1, "quote": "SOS promotes RAS-GTP loading"}},
    {"id": "erk", "label": "ERK", "kind": "kinase", "compartment": "cytoplasm",
     "source": {"page": 1, "quote": "MEK phosphorylates ERK"}},
    {"id": "elk1", "label": "ELK1", "kind": "tf", "compartment": "nucleus",
     "source": {"page": 1, "quote": "ERK phosphorylates ELK1"}},
    {"id": "myc", "label": "MYC", "kind": "gene", "compartment": "nucleus",
     "source": {"page": 1, "quote": "ELK1 drives MYC transcription"}}
  ],
  "relations": [
    {"from": "egf", "to": "egfr", "type": "bind",
     "source": {"page": 1, "quote": "EGF binds EGFR"}},
    {"from": "egfr", "to": "egfr", "type": "modify", "modification": "P",
     "source": {"page": 1, "quote": "EGFR autophosphorylation at Y1068"}},
    {"from": "egfr", "to": "grb2_sos", "type": "bind",
     "source": {"page": 1, "quote": "phosphorylated EGFR recruits GRB2-SOS"}},
    {"from": "grb2_sos", "to": "ras", "type": "activate",
     "source": {"page": 1, "quote": "SOS promotes RAS-GTP loading"}},
    {"from": "ras", "to": "erk", "type": "activate",
     "source": {"page": 1, "quote": "RAS activates the RAF-MEK-ERK cascade"}},
    {"from": "erk", "to": "elk1", "type": "activate",
     "source": {"page": 1, "quote": "ERK phosphorylates ELK1"}},
    {"from": "elk1", "to": "myc", "type": "activate",
     "source": {"page": 1, "quote": "ELK1 drives MYC transcription"}},
    {"from": "erk", "to": "grb2_sos", "type": "inhibit", "label": "negative feedback",
     "source": {"page": 2, "quote": "ERK phosphorylates SOS and attenuates RAS activation"}}
  ]
}
```

## Entity kinds

`ligand`, `receptor`, `kinase`, `phosphatase`, `gtpase`, `adaptor`, `tf`, `gene`, `protein`, `complex`, `family`, `organelle`, `cell`.

- `gene` is rendered italic.
- `complex` and `family` are rendered as one dashed node.
- `compartment` is inferred from kind when omitted: ligand → extracellular, receptor → membrane, tf → nucleus, others → cytoplasm.

## Relation types

`activate`, `inhibit`, `bind`, `modify`, `transport`, `flow`.

- `modify` uses `modification` (`P`, `Ub`, `Ac`, `Me`) as its edge label; default `P`.
- `inhibit` renders a T bar; `bind` a circle; `transport` a dashed arrow.
- Feedback edges (target earlier in the pathway) are detected automatically and routed below the row.
