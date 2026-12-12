#!/usr/bin/env python3
"""Build an editable graphical abstract from sourced narrative evidence.

Accepts either explicit `zones` or shorthand question/methods/results/conclusion.
The result zone can contain metric cards and a source-bound mini bar chart.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

ZONE_ORDER = ("question", "methods", "results", "conclusion")
HEADINGS = {"question": "Question", "methods": "Methods", "results": "Key results", "conclusion": "Conclusion"}
COLORS = {"question": "#315A78", "methods": "#397E8C", "results": "#B44D55", "conclusion": "#4F7B55"}
WIDTHS = {"question": 0.95, "methods": 1.18, "results": 1.34, "conclusion": 1.03}
KNOWN_ROLES = {"question", "methods", "results", "conclusion"}


def normalize_zones(ev: dict) -> list[dict]:
    raw = ev.get("zones")
    if raw:
        items = []
        for i, z in enumerate(raw):
            role = str(z.get("role") or (ZONE_ORDER[i] if i < len(ZONE_ORDER) else f"zone{i+1}"))
            item = dict(z)
            item.setdefault("id", role)
            item.setdefault("heading", HEADINGS.get(role, role.replace("_", " ").title()))
            item["role"] = role
            items.append(item)
    else:
        items = []
        for role in ZONE_ORDER:
            if role not in ev:
                continue
            item = dict(ev[role] or {})
            item.update({"id": role, "role": role, "heading": item.get("heading") or HEADINGS[role]})
            items.append(item)
    if not items:
        raise ValueError("provide zones or at least one of question/methods/results/conclusion")
    warnings: list[str] = []
    for z in items:
        role = z["role"]
        if role not in KNOWN_ROLES:
            warnings.append(f"zone role '{role}' is not one of {sorted(KNOWN_ROLES)}")
        z.setdefault("color", COLORS.get(role, "#315A78"))
        z.setdefault("width", WIDTHS.get(role, 1.0))
        z.setdefault("fill", "#F8FAFC")
        z.setdefault("source", {})
        z.setdefault("bullets", [])
        has_content = bool(z.get("lead") or z.get("big") or z.get("bullets") or z.get("metrics") or z.get("chart"))
        if not has_content:
            warnings.append(f"zone '{role}' has no lead, bullets, metrics or chart")
        for b in z.get("bullets") or []:
            item = b if isinstance(b, dict) else {"text": str(b)}
            if not str(item.get("text") or item.get("title") or "").strip():
                warnings.append(f"zone '{role}' has a bullet without text")
        if z.get("metrics"):
            for m in z["metrics"]:
                if "value" not in m or "label" not in m:
                    raise ValueError(f"{role}: each metric needs value and label")
                m.setdefault("source", {})
        chart = z.get("chart")
        if chart:
            labels, values = chart.get("labels") or [], chart.get("values") or []
            if len(labels) != len(values) or not values:
                raise ValueError(f"{role}: mini chart labels/values must have the same nonzero length")
            colors = chart.get("colors") or []
            if colors and len(colors) != len(labels):
                warnings.append(f"zone '{role}' mini chart has {len(colors)} colors for {len(labels)} bars")
            try:
                for value in values:
                    float(value)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{role}: mini chart values must be numeric") from exc
            chart.setdefault("source", {})
    return items, list(dict.fromkeys(warnings))


def build_spec(ev: dict) -> dict:
    zones, warnings = normalize_zones(ev)
    spec = {
        "schema": "scifig/1.0",
        "figure_type": "graphical_abstract",
        "title": ev.get("title", ""),
        "caption": ev.get("caption", ""),
        "canvas": {"width_mm": float(ev.get("width_mm") or 190),
                   "height_mm": float(ev.get("height_mm") or 112),
                   "dpi": int(ev.get("dpi") or 600)},
        "style": {"font_size_pt": float(ev.get("font_size_pt") or 7.6),
                  "title_size_pt": float(ev.get("title_size_pt") or 10.5),
                  "font_family": ev.get("font_family") or "Noto Sans CJK SC",
                  "zone_gap_mm": float(ev.get("zone_gap_mm") or 5.0)},
        "zones": zones,
    }
    if warnings:
        spec["warnings"] = warnings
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
    spec = build_spec(ev)
    spec_path = os.path.join(args.work, "spec.json")
    with open(spec_path, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False, indent=2)
    metrics = sum(len(z.get("metrics") or []) for z in spec["zones"])
    charts = sum(bool(z.get("chart")) for z in spec["zones"])
    print(json.dumps({"spec": spec_path, "zones": [z["role"] for z in spec["zones"]],
                      "metrics": metrics, "mini_charts": charts}, ensure_ascii=False))
    if args.case and os.path.exists(args.case):
        with open(args.case, encoding="utf-8") as f:
            case = json.load(f)
        with open(os.path.join(args.work, "case.json"), "w", encoding="utf-8") as f:
            json.dump(case, f, ensure_ascii=False, indent=2)
    commands = [
        [sys.executable, os.path.join(HERE, "render.py"), spec_path, "--outdir", args.outdir, "--stem", args.stem],
        [sys.executable, os.path.join(HERE, "verify.py"), "--outdir", args.outdir, "--spec", spec_path],
        [sys.executable, os.path.join(HERE, "finalize.py"), "--work", args.work, "--outdir", args.outdir, "--stem", args.stem],
    ]
    for cmd in commands:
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
