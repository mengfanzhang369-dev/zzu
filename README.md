# ZZU Campus Challenge · Period 2 Skills

Nine reusable Skill packages for the Bohrium Campus Challenge, Zhengzhou University station, period 2 (scientific figures and academic slides). Each directory is a self-contained skill: `SKILL.md`, runtime scripts, reference schemas, and a `GITHUB_URL.txt` pointing at that directory.

The skills read `/input/case.json` and the supplied materials at runtime. They contain no prepared case answers, no hidden tests, and no credentials.

## Packages

| Directory | Challenge | What it does |
| --- | --- | --- |
| `challenge-98e5a474` | Creating and Editing Scientific Diagrams | Entity–relation schematics: typed arrows, compartments, editable SVG/PDF/PNG, element-level provenance. |
| `challenge-1bd90d8a` | A Skill for Creating and Editing Scientific Data Figures | Source table → chart spec → exact values, units, error bars, legend alignment, provenance by column. |
| `challenge-83d4f050` | A Skill for Creating Biological Mechanism and Pathway Diagrams | Gene/protein/complex disambiguation, pathway direction, activation/inhibition/binding/modification semantics. |
| `challenge-9034312d` | Experimental Setup and Research Workflow Diagrams | Ordered steps and component-flow graphs; numbering, ports and flow direction checked against the method text. |
| `graphical-abstract-7030fff2` | Creating Editable Graphical Abstracts | Four-zone question/method/result/conclusion layout with key numbers and per-zone sources. |
| `ppt-c7b80f0d` | From Research Paper to Academic Presentation | Audience/time/slide budget, claim-first storyline, figure pages with captions and source locators. |
| `ppt-6ad93034` | Academic Presentation Generation and Editing | Template theme inheritance, replace/append modes, per-slide edit log, no leftover placeholders. |
| `challenge-20870c35` | A Skill for Organizing Evidence-Based Academic Presentations | Claim–evidence map, fact/inference/uncertain grading, per-bullet source column. |
| `ppt-710fbc72` | Academic Presentation Template and Layout Adaptation | Theme colors/fonts/slide size extracted from the template, layout selection, overflow and contrast checks. |

## Runtime

Both engines are dependency-light Python:

- `intake.py` — parse `case.json`, extract PDF/DOCX/PPTX/XLSX/CSV text, render page previews.
- `crop.py` — crop a figure panel from a PDF page at print resolution.
- Figure engine — `figlib.py` + `render.py` → editable SVG, vector PDF, 300 dpi PNG, `provenance.csv`.
- Deck engine — `pptxlib.py` + `decklib.py` + `render.py` → editable PPTX, vector PDF, per-slide PNG, `slide_sources.csv`.
- `verify.py` — mechanical QA for labels, overlap, fonts, page count, DPI and source coverage.
- `finalize.py` — mirror the case `output_contract` into `result.json`, with honest status and unresolved fields.

Office conversion uses LibreOffice (`soffice`); PDF rendering uses Poppler (`pdftoppm`). If a converter is unavailable, the skill keeps the editable source and reports a partial result instead of fabricating exports.

## Reuse

Copy one directory into a skill root, keep `SKILL.md` and `scripts/` together, and set the working paths as described in that `SKILL.md`. The reference schemas (`reference/spec_schema.md`, `reference/plan_schema.md`) and checklists are intended to be reused for new cases.
