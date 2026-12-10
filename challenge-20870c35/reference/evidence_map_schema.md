# Evidence-deck schema

The agent reads the paper and writes this evidence file. `build_evidence.py` injects the evidence map, validates sourcing and grading, then renders the editable deck.

```json
{
  "title": "Therapy selects a pre-existing resistant clone",
  "authors": "Zhang et al. · 2026",
  "venue": "Journal club",
  "evidence_map_title": "Evidence map",
  "evidence_map_position": "before_conclusion",
  "slides": [
    {"layout": "title"},
    {"layout": "bullets", "title": "Resistance originates from a pre-existing clone", "grade": "inference",
     "bullets": [
       {"text": "Clone C rises from 4% to 61% after therapy", "source": "p.4 Fig.3b", "grade": "fact"},
       {"text": "Clone C is detectable in all baseline samples", "source": "p.4 ¶2", "grade": "fact"}
     ]},
    {"layout": "bullets", "title": "MET exon 14 skipping marks resistant cells", "grade": "fact",
     "bullets": [
       {"text": "MET exon 14 skipping in 9/12 relapsed tumors", "source": "p.5 Fig.3c", "grade": "fact"},
       {"text": "Baseline clone frequency may guide monitoring", "source": "p.6 Discussion", "grade": "inference"}
     ]},
    {"layout": "bullets", "title": "Causal role remains unproven", "grade": "uncertain",
     "bullets": [
       {"text": "Lineage tracing was available in only one model", "source": "p.6 Limitations", "grade": "uncertain"}
     ]},
    {"layout": "summary", "title": "Take-home messages", "grade": "fact",
     "cards": [{"heading": "Selection", "text": "Clone C pre-exists before therapy"}]}
  ],
  "claims": [
    {"claim": "Clone C is selected, not induced", "evidence": "4% -> 61% after therapy (Fig. 3b)", "strength": "direct", "source": "p.4 Fig.3b"},
    {"claim": "MET exon 14 skipping is enriched in relapse", "evidence": "9/12 relapsed tumors", "strength": "direct", "source": "p.5 Fig.3c"},
    {"claim": "Resistance is pre-existing", "evidence": "clone C in all baseline samples", "strength": "indirect", "source": "p.4 ¶2"},
    {"claim": "MET skipping drives resistance", "evidence": "association only, no causal test", "strength": "conflicting", "source": "p.6 Limitations"}
  ]
}
```

## Fields

- `slides`: target deck. Each slide accepts `layout`, `title`, `grade`, `bullets`, `figure`, `caption`, `takeaway`, `cards`, `table`, `source`, `kicker`.
- `grade` on a slide or bullet: `fact` | `inference` | `uncertain`.
- every content bullet must have `source` (or `page`/`quote`).
- `claims`: 4–6 evidence-map entries with `claim`, `evidence`, `strength` (`direct` | `indirect` | `conflicting`), `source`.
- `evidence_map_position`: `before_conclusion` (default) or `end`.

`build_evidence.py` warns when a bullet has no source, a grade or strength is invalid, the claim count is outside 4–6, an evidence-map claim is missing from the body, or a significance claim lacks p/CI/n.
