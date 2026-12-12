#!/usr/bin/env python3
"""Paper evidence -> storyline plan -> editable PPTX/PDF/previews.

The agent reads the paper and writes a compact evidence file; this script builds
the storyline (title, question, methods, results, conclusion, limitations),
enforces claim-style titles and per-slide source locators, then delegates to
render.py, verify.py and finalize.py.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# bare topic words are not claim-style titles
CLAIM_TITLE_BLACKLIST = {
    "introduction", "intro", "background", "overview", "question", "methods", "method",
    "results", "result", "conclusion", "conclusions", "discussion", "limitations",
    "limitation", "summary", "take-home", "take home", "next steps", "future work",
    "abstract", "acknowledgments", "references", "致谢", "摘要", "结论", "方法", "结果", "背景", "引言",
}


def _bullets(items):
    out = []
    for b in items or []:
        if isinstance(b, str):
            out.append({"text": b})
        else:
            out.append({k: v for k, v in b.items() if v not in (None, "")})
    return out


def _slide(sp: dict, layout: str = "bullets") -> dict:
    out = {"layout": layout, "title": str(sp.get("title", ""))}
    for k in ("kicker", "takeaway", "caption", "size", "source"):
        if sp.get(k) not in (None, ""):
            out[k] = sp[k]
    if sp.get("figure"):
        out["figure"] = sp["figure"]
    if sp.get("left") or sp.get("right"):
        out["left"], out["right"] = sp.get("left"), sp.get("right")
    if sp.get("table"):
        out["table"] = sp["table"]
    if sp.get("cards"):
        out["cards"] = sp["cards"]
    if sp.get("bullets") is not None:
        out["bullets"] = _bullets(sp.get("bullets"))
    return out


def build_plan(ev: dict, work: str) -> tuple[dict, list[str]]:
    warnings = []
    slides = [{"layout": "title"}]

    def add(sp, layout="bullets"):
        s = _slide(sp, layout)
        if layout != "title":
            if not s["title"]:
                warnings.append("content slide without a title was skipped")
                return
            if len(s["title"]) > 110:
                warnings.append(f"title too long, consider a shorter claim: {s['title'][:60]}")
            if s["title"].strip().lower() in CLAIM_TITLE_BLACKLIST:
                warnings.append(f"title is a topic word, not a claim: '{s['title']}'")
            has_src = bool(s.get("source")) or any(b.get("source") or b.get("page") or b.get("quote") for b in s.get("bullets", []))
            if layout in ("bullets", "figure", "two_col", "table", "summary") and not has_src:
                warnings.append(f"slide '{s['title'][:40]}' has no source locator")
            n_bullets = len(s.get("bullets") or [])
            if n_bullets > 6:
                warnings.append(f"slide '{s['title'][:40]}' has {n_bullets} bullets (target <=6)")
        slides.append(s)

    if ev.get("question"):
        add(ev["question"])
    for m in ev.get("methods") or []:
        add(m)
    results = ev.get("results") or []
    if results and int(ev.get("max_slides") or 0) >= 8 and not 3 <= len(results) <= 4:
        warnings.append(f"storyline has {len(results)} result slides; target 3-4, one claim per slide")
    for r in results:
        if not r.get("figure") and not r.get("table"):
            warnings.append(f"result slide '{str(r.get('title', ''))[:40]}' has no figure or table")
        if r.get("figure") and not str(r.get("caption", "")).strip():
            warnings.append(f"result figure '{str(r.get('title', ''))[:40]}' needs a 'Fig. X | claim' caption")
        add(r, "figure" if r.get("figure") else "bullets")
    if ev.get("conclusion"):
        add(ev["conclusion"], "summary" if ev["conclusion"].get("cards") else "bullets")
    else:
        warnings.append("no conclusion slide provided")
    if ev.get("limitations"):
        add(ev["limitations"])

    budget = int(ev.get("max_slides") or 0)
    if budget and len(slides) > budget:
        warnings.append(f"{len(slides)} slides exceed the requested budget {budget}")

    meta = {
        "title": ev.get("title", ""),
        "authors": ev.get("authors", ""),
        "venue": ev.get("venue") or ev.get("audience", ""),
    }
    theme = ev.get("theme") or {}
    plan = {
        "schema": "deckplan/1.0",
        "meta": meta,
        "theme": {"body_size": float(theme.get("body_size", 17)), "title_size": float(theme.get("title_size", 28)),
                  **{k: theme[k] for k in ("primary", "accent", "accent2", "light", "text", "font") if theme.get(k)}},
        "canvas": ev.get("canvas") or {"width_in": 13.333, "height_in": 7.5},
        "slides": slides,
    }
    if ev.get("template"):
        plan["template"] = ev["template"]
        plan["template_mode"] = ev.get("template_mode", "replace")
    return plan, warnings


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--evidence", required=True)
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--stem", default="deck")
    args = ap.parse_args()

    os.makedirs(args.work, exist_ok=True)
    os.makedirs(args.outdir, exist_ok=True)
    with open(args.evidence, encoding="utf-8") as f:
        ev = json.load(f)
    plan, warnings = build_plan(ev, args.work)
    plan_path = os.path.join(args.work, "plan.json")
    with open(plan_path, "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)
    print(json.dumps({"plan": plan_path, "slides": len(plan["slides"]), "warnings": warnings}, ensure_ascii=False))

    if args.case and os.path.exists(args.case):
        with open(args.case, encoding="utf-8") as f:
            case = json.load(f)
        with open(os.path.join(args.work, "case.json"), "w", encoding="utf-8") as f:
            json.dump(case, f, ensure_ascii=False, indent=2)

    commands = [
        [sys.executable, os.path.join(HERE, "render.py"), plan_path, "--outdir", args.outdir, "--stem", args.stem],
        [sys.executable, os.path.join(HERE, "verify.py"), "--outdir", args.outdir, "--plan", plan_path, "--stem", args.stem],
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
