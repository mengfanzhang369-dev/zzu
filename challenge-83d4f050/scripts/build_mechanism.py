#!/usr/bin/env python3
"""Mechanism/pathway builder: evidence -> compartmented typed-arrow diagram.

Extends build.py with mechanism-specific defaults:
  - gene nodes italic, protein nodes upright;
  - complexes/families drawn as one dashed node;
  - modify edges get a default P/Ub label;
  - ligand/receptor/kinase/TF get restrained fill colours by kind.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from build import build_spec  # noqa: E402

FILL = {
    "ligand": "#F7FAFD", "receptor": "#E8F0FA", "kinase": "#FDF0E6",
    "phosphatase": "#F4ECEC", "gtpase": "#EAF5E9", "adaptor": "#EEF1F4",
    "tf": "#F3ECF7", "gene": "#EAF5E9", "complex": "#EEF1F4",
    "family": "#F7F2E8", "organelle": "#F6F9FC", "cell": "#F6F9FC",
}

MOD_ALIASES = {
    "p": "P", "phos": "P", "phosphate": "P", "phosphorylated": "P", "phosphorylation": "P", "磷酸化": "P",
    "ub": "Ub", "ubiquitin": "Ub", "ubiquitinated": "Ub", "ubiquitination": "Ub", "泛素化": "Ub",
    "me": "Me", "methyl": "Me", "methylated": "Me", "methylation": "Me", "甲基化": "Me",
    "ac": "Ac", "acetyl": "Ac", "acetylated": "Ac", "acetylation": "Ac", "乙酰化": "Ac",
    "gly": "Gly", "glycosylated": "Gly", "glycosylation": "Gly", "糖基化": "Gly",
    "sumo": "SUMO", "sumoylated": "SUMO", "sumoylation": "SUMO",
}


def infer_kind(label: str) -> str:
    lab = str(label or "")
    low = lab.lower()
    if "complex" in low or "–" in lab or "—" in lab:
        return "complex"
    if "family" in low or "家族" in lab:
        return "family"
    return ""


def normalize_mod(m: str) -> str:
    key = str(m or "").strip().lower()
    return MOD_ALIASES.get(key, m or "P")


def decorate(spec: dict, ev: dict) -> dict:
    for e in spec.get("entities", []):
        kind = str(e.get("kind", "")).lower()
        if not kind:
            kind = infer_kind(e.get("label", ""))
            if kind:
                e["kind"] = kind
        if kind in FILL:
            e["fill"] = FILL[kind]
        if kind in ("complex", "family"):
            e["dash"] = True
        if kind == "gene":
            e["italic"] = True
    for r in spec.get("relations", []):
        if r.get("type") == "modify":
            r["modification"] = normalize_mod(r.get("modification") or "P")
            if not r.get("label"):
                r["label"] = r["modification"]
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
    spec = decorate(build_spec(ev), ev)
    spec_path = os.path.join(args.work, "spec.json")
    with open(spec_path, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False, indent=2)
    print(json.dumps({"spec": spec_path, "entities": len(spec["entities"]),
                      "relations": len(spec["relations"]),
                      "compartments": len(spec.get("compartments") or []),
                      "kinds": sorted({e.get("kind", "") for e in spec["entities"]})}, ensure_ascii=False))

    if args.case and os.path.exists(args.case):
        with open(args.case, encoding="utf-8") as f:
            case = json.load(f)
        with open(os.path.join(args.work, "case.json"), "w", encoding="utf-8") as f:
            json.dump(case, f, ensure_ascii=False, indent=2)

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
