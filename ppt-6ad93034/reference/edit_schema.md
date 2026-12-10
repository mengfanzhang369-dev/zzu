# Deck-edit instruction schema

The agent opens the starting deck, reads the edit instructions, and writes this evidence file. `build_edit.py` validates it against the source deck text and the target plan, then renders the editable deck.

```json
{
  "title": "Single-cell resolution of tumor evolution",
  "authors": "Li et al. · 2026",
  "venue": "Lab group meeting",
  "template": "starting.pptx",
  "template_mode": "replace",
  "source_deck": "starting.pptx",
  "slides": [
    {"layout": "title"},
    {"layout": "bullets", "title": "Resistance originates from a pre-existing clone",
     "bullets": [
       {"text": "Clone C rises from 4% to 58% after therapy", "source": "p.5 Fig.3c"},
       {"text": "Clone A falls from 68% to 9%", "source": "p.5 Fig.3c"}
     ]},
    {"layout": "figure", "title": "Clone C expands under therapy", "figure": "fig3c.png",
     "caption": "Fig. 3c | Clone proportions before and after therapy."}
  ],
  "edits": [
    {"page": 1, "action": "keep", "title": "Single-cell resolution of tumor evolution"},
    {"page": 2, "action": "edit", "field": "title",
     "from": "The origin of resistance is unclear",
     "to": "Resistance originates from a pre-existing clone", "source": "p.1 ¶2"},
    {"page": 2, "action": "edit", "field": "bullet",
     "from": "61%", "to": "58%", "source": "p.5 Fig.3c"},
    {"page": 3, "action": "add", "layout": "summary",
     "title": "Take-home messages",
     "cards": [{"heading": "Selection", "text": "Clone C pre-exists before therapy"}],
     "source": "p.6 Conclusion"},
    {"page": 4, "action": "delete", "title": "Supplementary methods"}
  ],
  "unchanged": ["n=12", "MET exon 14"]
}
```

## Fields

- `template`: starting deck or master template used for theme/color/font/size inheritance.
- `template_mode`: `replace` (rework an existing content deck) or `append` (add pages to a blank master).
- `source_deck`: deck whose slide text the edits are checked against; defaults to `template`.
- `slides`: the full target deck in the same shape as `plan.json` slides.
- `edits[]`: operations — `keep`, `edit` (page/field/from/to/source), `add`, `delete`.
- `unchanged[]`: values that must not be altered; each must still appear in the final plan.

`build_edit.py` verifies: every `edit.from` exists in the source deck text, every `edit.to` exists in the final plan, deleted page titles are gone, added page titles are present, and every `unchanged` value survives. Violations are emitted as warnings and surfaced in `qa.json` and `result.json` `uncertainty`.
