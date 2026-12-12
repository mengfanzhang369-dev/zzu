#!/usr/bin/env python3
"""One-command evidence -> figure pipeline.

The agent only extracts evidence from the paper; this script turns it into a
layout-aware spec, renders SVG/PDF/PNG, runs QA and assembles result.json.

Evidence format (JSON):
{
  "figure_type": "schematic",
  "title": "EGFR-RAS signalling",
  "caption": "Fig. 3 | ...",
  "entities": [
    {"id": "egfr", "label": "EGFR", "kind": "receptor",
     "compartment": "membrane", "source": {"page": 3, "quote": "..."}}
  ],
  "relations": [
    {"from": "egfr", "to": "ras", "type": "activate",
     "source": {"page": 3, "quote": "..."}}
  ]
}
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

TYPE_ALIASES = {
    "activates": "activate", "activation": "activate", "促进": "activate", "激活": "activate",
    "upregulates": "activate", "up-regulates": "activate", "upregulation": "activate", "上调": "activate",
    "induces": "activate", "promotes": "activate", "recruits": "activate", "stimulates": "activate",
    "inhibits": "inhibit", "inhibition": "inhibit", "represses": "inhibit", "抑制": "inhibit",
    "downregulates": "inhibit", "down-regulates": "inhibit", "downregulation": "inhibit", "下调": "inhibit",
    "blocks": "inhibit", "suppresses": "inhibit", "antagonizes": "inhibit", "阻断": "inhibit",
    "binds": "bind", "binding": "bind", "结合": "bind", "interacts": "bind", "interacts with": "bind",
    "associates": "bind", "association": "bind",
    "modifies": "modify", "phosphorylates": "modify", "修饰": "modify", "磷酸化": "modify",
    "ubiquitinates": "modify", "methylates": "modify", "acetylates": "modify", "glycosylates": "modify",
    "dephosphorylates": "modify", "cleaves": "modify", "hydrolyzes": "modify",
    "transports": "transport", "transport": "transport", "转运": "transport", "translocates": "transport",
    "converts": "modify", "conversion": "modify", "催化": "modify", "catalyzes": "modify",
    "flow": "flow", "requires": "require", "mediates": "activate",
}

KNOWN_TYPES = {"activate", "inhibit", "bind", "modify", "transport", "flow", "contain", "part_of",
               "promote", "translate", "require", "secretion", "flow_dashed"}

DEFAULT_BANDS = [
    ("extracellular", "Extracellular", 12, 34, "#F7FAFD"),
    ("membrane", "Plasma membrane", 34, 52, "#EEF3F9"),
    ("cytoplasm", "Cytoplasm", 52, 86, "#FBFCFE"),
    ("organelle", "Organelle", 86, 104, "#F6F9FC"),
    ("nucleus", "Nucleus", 104, 126, "#F4F7FB"),
]


def slug(s: str) -> str:
    s = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "-", str(s)).strip("-").lower()
    return s or "entity"


def load(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def infer_compartment(kind: str, label: str) -> str:
    k = (kind or "").lower()
    l = (label or "").lower()
    if any(t in k for t in ("ligand", "secreted", "extracellular")):
        return "extracellular"
    if any(t in k for t in ("receptor", "channel", "transporter", "membrane")):
        return "membrane"
    if any(t in k for t in ("tf", "transcription", "nuclear")):
        return "nucleus"
    if any(t in k for t in ("mitochond", "er", "golgi", "lysosome", "organelle")):
        return "organelle"
    if "nucleus" in l or "nuclear" in l:
        return "nucleus"
    return "cytoplasm"


def normalize(ev: dict) -> dict:
    ents = []
    seen = set()
    for i, e in enumerate(ev.get("entities") or []):
        label = str(e.get("label") or e.get("name") or "").strip()
        if not label:
            continue
        eid = str(e.get("id") or slug(label))
        base = eid
        n = 2
        while eid in seen:
            eid = f"{base}-{n}"
            n += 1
        seen.add(eid)
        kind = str(e.get("kind") or "protein")
        ents.append({
            "id": eid,
            "label": label,
            "kind": kind,
            "shape": e.get("shape") or ("rounded" if kind not in ("cell", "organelle") else "ellipse"),
            "compartment": e.get("compartment") or infer_compartment(kind, label),
            "source": e.get("source") or {},
            "italic": bool(e.get("italic")),
            "dash": bool(e.get("dash")),
            **({"x": e["x"], "y": e["y"]} if "x" in e and "y" in e else {}),
            **({"w": e["w"], "h": e["h"]} if "w" in e and "h" in e else {}),
        })
    ids = {e["id"] for e in ents}
    rels = []
    warnings = []
    for r in ev.get("relations") or []:
        a, b = str(r.get("from") or ""), str(r.get("to") or "")
        if a not in ids or b not in ids:
            warnings.append(f"relation {a}->{b} dropped: unknown entity id")
            continue
        t = str(r.get("type") or "activate").strip()
        t = TYPE_ALIASES.get(t.lower(), t)
        if t not in KNOWN_TYPES:
            warnings.append(f"relation {a}->{b} has unrecognized type {t!r}")
        if not (r.get("source") or {}).get("page") and not (r.get("source") or {}).get("quote"):
            warnings.append(f"relation {a}->{b} lacks a source locator")
        rels.append({"id": r.get("id") or f"r{len(rels)+1}", "from": a, "to": b,
                     "type": t, "label": r.get("label", ""), "modification": r.get("modification", ""),
                     "source": r.get("source") or {}})
    for e in ents:
        if not (e.get("source") or {}).get("page") and not (e.get("source") or {}).get("quote"):
            warnings.append(f"entity {e.get('label', e.get('id'))} lacks a source locator")
    return {"entities": ents, "relations": rels, "warnings": warnings}


def build_spec(ev: dict) -> dict:
    norm = normalize(ev)
    ents, rels = norm["entities"], norm["relations"]
    warnings = norm.get("warnings", [])
    ftype = str(ev.get("figure_type") or "schematic")
    width = float(ev.get("width_mm") or 180)
    height = float(ev.get("height_mm") or (134 if any(e.get("compartment") for e in ents) else 110))
    spec = {
        "schema": "scifig/1.0",
        "figure_type": ftype,
        "title": ev.get("title") or "",
        "caption": ev.get("caption") or "",
        "canvas": {"width_mm": width, "height_mm": height, "dpi": int(ev.get("dpi") or 600)},
        "style": {"font_size_pt": float(ev.get("font_size_pt") or 8), "title_size_pt": 10,
                  "font_family": ev.get("font_family") or "Noto Sans CJK SC"},
        "entities": ents,
        "relations": rels,
        "legend": ev.get("legend") or [],
        "warnings": warnings,
    }
    comps = ev.get("compartments")
    if comps:
        spec["compartments"] = comps
    elif any(e.get("compartment") for e in ents):
        has_organelle = any(e.get("compartment") == "organelle" for e in ents)
        has_nucleus = any(e.get("compartment") == "nucleus" for e in ents)
        bands = []
        for cid, label, y0, y1, fill in DEFAULT_BANDS:
            if cid == "organelle" and not has_organelle:
                continue
            if cid == "nucleus" and not has_nucleus:
                continue
            if cid == "nucleus" and not has_organelle:
                y0, y1 = 86, 112  # pull the nucleus up when there is no organelle band
            if any(e.get("compartment") == cid for e in ents):
                bands.append({"id": cid, "label": label, "y0": y0, "y1": y1, "fill": fill})
        spec["compartments"] = bands
    if not spec["legend"]:
        seen = []
        for r in rels:
            if r["type"] not in seen:
                seen.append(r["type"])
        spec["legend"] = [{"type": t, "label": t.capitalize()} for t in seen]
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
    ev = load(args.evidence)
    spec = build_spec(ev)
    spec_path = os.path.join(args.work, "spec.json")
    with open(spec_path, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False, indent=2)
    print(json.dumps({"spec": spec_path, "entities": len(spec["entities"]),
                      "relations": len(spec["relations"]), "compartments": len(spec.get("compartments") or []),
                      "warnings": spec.get("warnings", [])}, ensure_ascii=False))

    steps = [
        [sys.executable, os.path.join(HERE, "render.py"), spec_path, "--outdir", args.outdir, "--stem", args.stem],
        [sys.executable, os.path.join(HERE, "verify.py"), "--outdir", args.outdir, "--spec", spec_path],
        [sys.executable, os.path.join(HERE, "finalize.py"), "--work", args.work, "--outdir", args.outdir, "--stem", args.stem],
    ]
    for cmd in steps:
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
