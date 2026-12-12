#!/usr/bin/env python3
"""Apparatus / workflow builder: ordered steps + typed edges -> figure.

Input evidence.json:

{
  "figure_type": "apparatus_route",
  "title": "Tumor organoid workflow",
  "caption": "Fig. 1 | ...",
  "steps": [
    {"id": "dissociate", "label": "Dissociation", "phase": "prep",
     "detail": "Minced tumor tissue, collagenase II, 37 °C, 30 min.",
     "source": {"page": 2, "quote": "..."},
     "edges": [{"to": "filter", "type": "flow"}]},
    {"id": "filter", "label": "Filtration", "detail": "70 µm strainer.",
     "source": {"page": 2, "quote": "..."},
     "edges": [{"to": "culture", "type": "flow"}]},
    {"id": "culture", "label": "3D culture", "phase": "process",
     "detail": "Matrigel dome, 5 d.",
     "source": {"page": 2, "quote": "..."},
     "edges": [{"to": "drug", "type": "flow"}, {"to": "image", "type": "transport"}]},
    {"id": "drug", "label": "Drug treatment", "phase": "process", "detail": "48 h.",
     "source": {"page": 3, "quote": "..."}, "edges": [{"to": "image", "type": "flow"}]},
    {"id": "image", "label": "Imaging", "phase": "measure", "detail": "Confocal, 40x.",
     "source": {"page": 3, "quote": "..."}, "edges": [{"to": "analyze", "type": "flow"}]},
    {"id": "analyze", "label": "Quantification", "phase": "output", "detail": "ImageJ.",
     "source": {"page": 3, "quote": "..."}}
  ]
}
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

PHASE_FILLS = {"input": "#F7FAFD", "prep": "#EEF3F9", "process": "#F2F6FB",
               "measure": "#FDF0E6", "output": "#EAF5E9"}


def decorate(spec: dict, ev: dict) -> dict:
    steps = spec.get("steps") or []
    warnings = []
    ids = {str(st.get("id")) for st in steps if st.get("id") is not None}
    raw_ids = [str(st.get("id")) for st in steps if st.get("id") is not None]
    duplicates = sorted({x for x in raw_ids if raw_ids.count(x) > 1})
    if duplicates:
        warnings.append(f"duplicate step ids make branch targets ambiguous: {duplicates}")
    for i, st in enumerate(steps):
        st.setdefault("index", i + 1)
        if st.get("phase") in PHASE_FILLS and not st.get("fill"):
            st["fill"] = PHASE_FILLS[st["phase"]]
        if not st.get("id"):
            warnings.append(f"step {i + 1} has no id; branches cannot target it")
        for e in st.get("edges") or []:
            tgt = e.get("to")
            if tgt is None:
                warnings.append(f"step {st.get('id', i + 1)} has an edge without 'to'")
            elif str(tgt) not in ids:
                warnings.append(f"step {st.get('id', i + 1)} edge target '{tgt}' is not a known step id")
        if st.get("phase") not in PHASE_FILLS:
            warnings.append(f"step {st.get('id', i + 1)} phase '{st.get('phase')}' not in {sorted(PHASE_FILLS)}")
    if warnings:
        spec["warnings"] = list(dict.fromkeys(warnings))
    if not spec.get("caption") and ev.get("caption"):
        spec["caption"] = ev["caption"]
    return spec


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--evidence", required=True)
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--stem", default="figure")
    args = ap.parse_args()

    os.makedirs(args.work, exist_ok=True)
    os.makedirs(args.outdir, exist_ok=True)
    with open(args.evidence, encoding="utf-8") as f:
        ev = json.load(f)
    steps = ev.get("steps") or []
    n = len(steps)
    cols = int(ev.get("steps_per_row") or min(4, max(1, n)))
    spec = {
        "schema": "scifig/1.0",
        "figure_type": "apparatus_route",
        "title": ev.get("title", ""),
        "caption": ev.get("caption", ""),
        "canvas": {"width_mm": float(ev.get("width_mm") or 180),
                   "height_mm": float(ev.get("height_mm") or max(70, 40 + ((n + cols - 1) // cols) * 36)),
                   "dpi": int(ev.get("dpi") or 600)},
        "style": {"font_size_pt": float(ev.get("font_size_pt") or 8), "title_size_pt": 10,
                  "font_family": ev.get("font_family") or "Noto Sans CJK SC",
                  "step_height_mm": float(ev.get("step_height_mm") or 24)},
        "steps": steps,
        "steps_per_row": cols,
    }
    spec = decorate(spec, ev)
    spec_path = os.path.join(args.work, "spec.json")
    with open(spec_path, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False, indent=2)
    nedges = sum(len(st.get("edges") or []) for st in steps)
    print(json.dumps({"spec": spec_path, "steps": n, "explicit_edges": nedges,
                      "cols": cols}, ensure_ascii=False))

    if args.case and os.path.exists(args.case):
        with open(args.case, encoding="utf-8") as f:
            case = json.load(f)
        with open(os.path.join(args.work, "case.json"), "w", encoding="utf-8") as f:
            json.dump(case, f, ensure_ascii=False, indent=2)

    steps_cmds = [
        [sys.executable, os.path.join(HERE, "render.py"), spec_path, "--outdir", args.outdir, "--stem", args.stem],
        [sys.executable, os.path.join(HERE, "verify.py"), "--outdir", args.outdir, "--spec", spec_path],
        [sys.executable, os.path.join(HERE, "finalize.py"), "--work", args.work, "--outdir", args.outdir, "--stem", args.stem],
    ]
    for cmd in steps_cmds:
        p = subprocess.run(cmd, capture_output=True, text=True)
        if p.returncode != 0:
            print(p.stdout[-3000:])
            print(p.stderr[-3000:], file=sys.stderr)
            if "render.py" in cmd[1]:
                return p.returncode
    print(json.dumps({"outdir": args.outdir, "result": os.path.join(args.outdir, "result.json")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
