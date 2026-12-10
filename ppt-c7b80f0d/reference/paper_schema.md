# Paper evidence schema

The agent reads the paper and writes this evidence file. `build_deck.py` turns it into a storyline plan and then an editable deck.

```json
{
  "title": "Therapy selects a pre-existing resistant clone",
  "authors": "Zhang et al.",
  "venue": "Lab group meeting",
  "audience": "同领域课题组",
  "minutes": 12,
  "max_slides": 12,
  "question": {
    "title": "The origin of therapeutic resistance is unresolved",
    "bullets": [
      {"text": "Patients relapse after an initial response", "source": "p.1 ¶2"},
      {"text": "Two models: acquired vs pre-existing resistance", "source": "p.1 ¶3"}
    ]
  },
  "methods": [
    {"title": "Paired single-cell profiling tracks clones over therapy",
     "bullets": [
       {"text": "12 paired tumors before/after therapy", "source": "p.2 Methods"},
       {"text": "scRNA-seq plus lineage tracing", "source": "p.2 Methods"}
     ]}
  ],
  "results": [
    {"title": "Clone C expands from 4% to 61% under therapy",
     "figure": "fig2.png",
     "caption": "Fig. 2 | Clone C expands under therapy",
     "source": "Fig. 2c",
     "bullets": [
       {"text": "Median expansion 15.3-fold (n=12)", "source": "p.4, Fig. 2c"},
       {"text": "Detected in all 12 baseline samples", "source": "p.4 ¶1"}
     ]},
    {"title": "Resistant cells show MET exon 14 skipping",
     "figure": "fig3.png",
     "source": "Fig. 3b",
     "bullets": [{"text": "MET exon 14 skip in 9/12 relapsed tumors", "source": "p.5, Fig. 3b"}]}
  ],
  "conclusion": {
    "title": "Therapy selects, rather than induces, resistance",
    "cards": [
      {"heading": "Selection", "text": "Clone C pre-exists and expands under therapy"},
      {"heading": "Implication", "text": "Baseline clone frequency may guide monitoring"}
    ],
    "source": "p.6 Conclusion"
  },
  "limitations": {
    "title": "Generalizability is limited by cohort and follow-up",
    "bullets": [
      {"text": "Retrospective cohort of 12 patients", "source": "p.6 Limitations"},
      {"text": "Lineage tracing only in one model", "source": "p.6 Limitations"}
    ]
  }
}
```

## Fields

- `question`: one slide object with claim title and sourced bullets.
- `methods`: list of 1–2 slide objects.
- `results`: list of slide objects; `figure` selects the figure layout. Every number needs a source.
- `conclusion`: slide object; use `cards` (heading + text) for a summary layout.
- `limitations`: slide object; do not hide unfavorable results.
- `max_slides`: budget from the case; builder warns if exceeded.
- `theme`: optional `primary`, `accent`, `accent2`, `light`, `text`, `font`, `body_size`, `title_size`.
- `template`, `template_mode`: optional template path and `replace`/`append` mode.

Slide objects accept `title`, `bullets`, `figure`, `caption`, `source`, `takeaway`, `kicker`, `size`, `left`/`right`, `table`, `cards`. Bullets are strings or `{text, source, level, bold}`.
