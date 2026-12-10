# Template-adaptation schema

The agent reads the template and content and writes this evidence file. `build_template.py` extracts the template theme, validates layout/contrast, and renders the editable deck.

```json
{
  "title": "Single-cell resolution of tumor evolution",
  "authors": "Li et al. · 2026",
  "venue": "Lab group meeting",
  "template": "template.pptx",
  "template_mode": "replace",
  "slides": [
    {"layout": "title"},
    {"layout": "bullets", "title": "Resistance originates from a pre-existing clone",
     "bullets": [
       {"text": "Clone C rises from 4% to 61% after therapy", "source": "p.4 Fig.3b"}
     ]},
    {"layout": "figure", "title": "Clone C expands under therapy", "figure": "fig3b.png",
     "caption": "Fig. 3b | Clone proportions before and after therapy."},
    {"layout": "two_col", "title": "Methods at a glance",
     "left": {"bullets": [{"text": "12 paired tumors", "source": "p.2"}]},
     "right": {"figure": "workflow.png"}},
    {"layout": "summary", "title": "Take-home messages",
     "cards": [{"heading": "Selection", "text": "Clone C pre-exists before therapy"}]}
  ]
}
```

## Fields

- `template`: starting deck or master template; `template_mode`: `replace` or `append`.
- `slides`: target deck. Choose layouts by content — `title`, `section`, `bullets`, `figure`, `two_col`, `table`, `summary` — and avoid using one layout for every page.
- Each slide accepts `title`, `bullets`, `figure`, `caption`, `takeaway`, `left`/`right`, `table`, `cards`, `source`, `kicker`.

## Validation

`build_template.py` warns when: titles exceed 12 words or 90 characters, all content slides share one layout, or the template's text (`dk1`) vs background (`lt1`) luminance difference is below 0.35. `verify.py` additionally checks that the output PPTX inherits the template `accent1` and slide size, and records the contrast delta.
