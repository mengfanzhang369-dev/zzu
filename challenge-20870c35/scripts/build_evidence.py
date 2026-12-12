#!/usr/bin/env python3
"""Evidence-driven deck builder: grade claims, inject an evidence map, verify sourcing.

Reads an evidence file with graded slides and a claim list, injects the
Claim|Evidence|Strength evidence-map page, validates that every content bullet has
a source and every claim strength is well-formed, then delegates to render.py,
verify.py and finalize.py.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

GRADES = {"fact", "inference", "uncertain"}
STRENGTHS = {"direct", "indirect", "conflicting"}


def _bullets(items):
    out = []
    for b in items or []:
        if isinstance(b, str):
            out.append({"text": b})
        else:
            out.append({k: v for k, v in b.items() if v not in (None, "")})
    return out


def _slide(sp: dict, layout: str = "bullets") -> dict:
    out = {"layout": str(sp.get("layout", layout)), "title": str(sp.get("title", ""))}
    for k in ("kicker", "takeaway", "caption", "size", "source", "grade"):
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


def body_text(slides: list[dict]) -> str:
    parts = []
    for sp in slides:
        parts.append(str(sp.get("title", "")))
        parts.append(str(sp.get("takeaway", "")))
        parts.append(str(sp.get("caption", "")))
        for b in sp.get("bullets", []) or []:
            if isinstance(b, dict):
                parts.append(str(b.get("text", "")))
                parts.append(str(b.get("source", "")))
            else:
                parts.append(str(b))
        for c in sp.get("cards", []) or []:
            parts.append(str(c.get("heading", "")) + " " + str(c.get("text", "")))
    return " ".join(parts)


def validate(ev: dict, slides: list[dict], claims: list[dict], warnings: list[str]) -> None:
    content_layouts = ("bullets", "figure", "two_col", "table", "summary", "evidence_map")
    unsourced = []
    bad_grade = []
    sig_warn = []
    sig_pat = re.compile(r"(significant|significantly|显著)", re.I)
    ev_pat = re.compile(r"(p\s*[<=>]\s*0?\.\d+|CI|95%|置信|n\s*=|样本量|OR\s*=|HR\s*=)", re.I)
    missing_grade = []
    for i, sp in enumerate(slides, 1):
        if sp.get("layout") not in content_layouts:
            continue
        if sp.get("layout") == "evidence_map":
            continue
        if sp.get("grade") and sp["grade"] not in GRADES:
            bad_grade.append({"slide": i, "grade": sp["grade"]})
        if not sp.get("grade") and sp.get("layout") in ("bullets", "figure", "two_col", "table"):
            missing_grade.append({"slide": i, "title": str(sp.get("title", ""))[:40]})
        for b in sp.get("bullets", []) or []:
            if not isinstance(b, dict):
                unsourced.append({"slide": i, "text": str(b)[:40]})
                continue
            has_src = bool(b.get("source") or b.get("page") or b.get("quote"))
            if not has_src:
                unsourced.append({"slide": i, "text": str(b.get("text", ""))[:40]})
            if b.get("grade") and b["grade"] not in GRADES:
                bad_grade.append({"slide": i, "grade": b["grade"]})
            if sig_pat.search(str(b.get("text", ""))) and not ev_pat.search(str(b.get("text", "")) + " " + str(b.get("source", ""))):
                sig_warn.append({"slide": i, "text": str(b.get("text", ""))[:50]})
    if unsourced:
        warnings.append(f"{len(unsourced)} content bullet(s) lack a source locator")
    if bad_grade:
        warnings.append(f"invalid grade values: {[g['grade'] for g in bad_grade][:5]}")
    if missing_grade:
        warnings.append(f"content slides without a fact/inference/uncertain grade: {[g['title'] for g in missing_grade][:5]}")
    if sig_warn:
        warnings.append(f"significance wording without p/CI/n: {[s['text'] for s in sig_warn][:3]}")
    if not 4 <= len(claims) <= 6:
        warnings.append(f"evidence map has {len(claims)} claims; expected 4-6")
    for c in claims:
        if c.get("strength") not in STRENGTHS:
            warnings.append(f"claim {c.get('claim', '')[:30]!r} has invalid strength {c.get('strength')!r}")
        if c.get("source") and c["source"] not in body_text(slides) and c.get("claim", "") not in body_text(slides):
            warnings.append(f"evidence-map claim not found in body: {c.get('claim', '')[:40]!r}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--evidence", required=True)
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--stem", default="deck")
    args = ap.parse_args()

    os.makedirs(args.work, exist_ok=True)
    os.makedirs(args.outdir, exist_ok=True)
    with open(args.evidence, encoding="utf-8") as f:
        ev = json.load(f)

    warnings: list[str] = []
    slides = [_slide(s) for s in (ev.get("slides") or [])]
    claims = ev.get("claims") or []
    validate(ev, slides, claims, warnings)

    evidence_map = {"layout": "evidence_map", "title": ev.get("evidence_map_title", "Evidence map"),
                    "claims": claims}
    pos = ev.get("evidence_map_position", "before_conclusion")
    inserted = False
    for i, sp in enumerate(slides):
        if pos == "before_conclusion" and sp.get("layout") == "summary":
            slides.insert(i, evidence_map)
            inserted = True
            break
    if not inserted:
        slides.append(evidence_map)

    plan = {
        "schema": "deckplan/1.0",
        "meta": {"title": ev.get("title", ""), "authors": ev.get("authors", ""), "venue": ev.get("venue", "")},
        "theme": ev.get("theme") or {},
        "canvas": ev.get("canvas") or {"width_in": 13.333, "height_in": 7.5},
        "slides": slides,
    }
    if ev.get("template"):
        plan["template"] = ev["template"]
        plan["template_mode"] = ev.get("template_mode", "replace")

    plan_path = os.path.join(args.work, "plan.json")
    with open(plan_path, "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)
    with open(os.path.join(args.work, "claims.json"), "w", encoding="utf-8") as f:
        json.dump({"claims": claims, "warnings": warnings}, f, ensure_ascii=False, indent=2)
    print(json.dumps({"plan": plan_path, "slides": len(plan["slides"]), "claims": len(claims),
                      "warnings": warnings}, ensure_ascii=False))

    commands = [
        [sys.executable, os.path.join(HERE, "render.py"), plan_path, "--outdir", args.outdir, "--stem", args.stem],
        [sys.executable, os.path.join(HERE, "verify.py"), "--outdir", args.outdir, "--plan", plan_path, "--work", args.work, "--stem", args.stem],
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
