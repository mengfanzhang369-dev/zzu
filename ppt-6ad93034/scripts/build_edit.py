#!/usr/bin/env python3
"""Edit an editable deck from an instruction spec: keep/replace/update/add/delete.

Reads a deck-edit instruction file that states which pages to keep, which fields
to change (old -> new + source), which pages to add or drop, and which values must
NOT change. It validates the operations against the source deck text and the
target plan, writes plan.json and a structured change_log.json, records the
template identity, then delegates to render.py, verify.py and finalize.py.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))


def resolve(base: str, p: str) -> str | None:
    if not p:
        return None
    q = p if os.path.isabs(p) else os.path.join(base, p)
    return q if os.path.exists(q) else None


def pptx_slide_texts(path: str) -> list[str]:
    out: list[str] = []
    with zipfile.ZipFile(path) as z:
        slides = sorted([n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)],
                        key=lambda s: int(re.search(r"(\d+)", s).group(1)))
        for s in slides:
            xml = z.read(s).decode("utf-8", "replace")
            out.append(" ".join(re.findall(r"<a:t>(.*?)</a:t>", xml, re.S)))
    return out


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


def plan_text(plan: dict) -> str:
    parts = [str(plan.get("meta", {}).get("title", ""))]
    for sp in plan.get("slides", []):
        parts.append(str(sp.get("title", "")))
        parts.append(str(sp.get("caption", "")))
        parts.append(str(sp.get("takeaway", "")))
        for b in sp.get("bullets", []) or []:
            parts.append(str(b.get("text", b)) if isinstance(b, dict) else str(b))
        for c in sp.get("cards", []) or []:
            parts.append(str(c.get("heading", "")) + " " + str(c.get("text", "")))
        for row in (sp.get("table") or {}).get("rows", []) or []:
            parts.extend(str(c) for c in row)
    return " ".join(parts)


def build_change_log(edits: list[dict]) -> list[dict]:
    log = []
    for e in edits:
        action = str(e.get("action", ""))
        if action == "edit":
            log.append({"page": e.get("page"), "action": "edit", "field": e.get("field", ""),
                        "old": e.get("from", ""), "new": e.get("to", ""), "source": e.get("source", "")})
        elif action == "keep":
            log.append({"page": e.get("page"), "action": "keep", "field": "", "old": "", "new": "", "source": ""})
        elif action == "add":
            log.append({"page": e.get("page"), "action": "add", "field": "slide",
                        "old": "", "new": e.get("title", ""), "source": e.get("source", "")})
        elif action == "delete":
            log.append({"page": e.get("page"), "action": "delete", "field": "slide",
                        "old": e.get("title", ""), "new": "", "source": ""})
    return log


def validate(ev: dict, source_texts: list[str], plan: dict, warnings: list[str]) -> None:
    src_all = "\n".join(source_texts)
    target = plan_text(plan)
    edits = ev.get("edits") or []
    if edits and not source_texts:
        warnings.append("edit instructions were provided but the source deck could not be read")
    # map edit page -> which source slide (1-based) it refers to
    kept_titles = []
    for e in edits:
        action = str(e.get("action", ""))
        page = int(e.get("page") or 0)
        if action in ("edit", "keep", "delete") and not 1 <= page <= len(source_texts):
            warnings.append(f"{action} page {page} is outside the source deck (1-{len(source_texts)})")
        if action == "edit":
            old, new = str(e.get("from", "")), str(e.get("to", ""))
            if old and old not in src_all:
                warnings.append(f"edit on page {e.get('page')}: old value {old!r} not found in source deck")
            if new and new not in target:
                warnings.append(f"edit on page {e.get('page')}: new value {new!r} not present in final plan")
            if old and new and old != new and not e.get("source"):
                warnings.append(f"edit on page {e.get('page')}: value change {old!r}->{new!r} has no source locator")
        elif action == "keep":
            idx = int(e.get("page") or 0) - 1
            title = str(e.get("title", ""))
            kept_titles.append(title)
            if 0 <= idx < len(source_texts) and title and title not in source_texts[idx] and title not in src_all:
                warnings.append(f"kept page {e.get('page')} title {title!r} not found in source deck")
        elif action == "add":
            if e.get("title") and str(e["title"]) not in target:
                warnings.append(f"added page title {e.get('title')!r} not present in final plan")
            if not e.get("source"):
                warnings.append(f"added page {e.get('title')!r} has no evidence source")
        elif action == "delete":
            title = str(e.get("title", ""))
            if title and title in target:
                warnings.append(f"deleted page {e.get('page')} title {title!r} still present in final plan")
            if title and title not in src_all:
                warnings.append(f"deleted page {e.get('page')} title {title!r} not found in source deck")
    for val in ev.get("unchanged") or []:
        if source_texts and str(val) not in src_all:
            warnings.append(f"unchanged value {val!r} was not found in the source deck")
        if str(val) not in target:
            warnings.append(f"unchanged value {val!r} missing from final plan")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--evidence", required=True)
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--stem", default="deck")
    args = ap.parse_args()

    os.makedirs(args.work, exist_ok=True)
    os.makedirs(args.outdir, exist_ok=True)
    ev_path = os.path.abspath(args.evidence)
    base = os.path.dirname(ev_path)
    with open(ev_path, encoding="utf-8") as f:
        ev = json.load(f)

    warnings: list[str] = []
    template = resolve(base, ev.get("template") or ev.get("source_deck") or "")
    source_deck = resolve(base, ev.get("source_deck") or ev.get("template") or "")
    source_texts = pptx_slide_texts(source_deck) if source_deck else []

    plan = {
        "schema": "deckplan/1.0",
        "meta": {
            "title": ev.get("title", ""),
            "authors": ev.get("authors", ""),
            "venue": ev.get("venue", ""),
        },
        "theme": ev.get("theme") or {},
        "canvas": ev.get("canvas") or {"width_in": 13.333, "height_in": 7.5},
        "slides": [_slide(s) for s in (ev.get("slides") or [])],
    }
    if template:
        plan["template"] = template
        plan["template_mode"] = ev.get("template_mode", "replace")
    if not plan["slides"]:
        warnings.append("no target slides provided")
        plan["slides"] = [{"layout": "title"}]

    change_log = build_change_log(ev.get("edits") or [])
    validate(ev, source_texts, plan, warnings)

    plan_path = os.path.join(args.work, "plan.json")
    with open(plan_path, "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)
    with open(os.path.join(args.work, "change_log.json"), "w", encoding="utf-8") as f:
        json.dump({"changes": change_log, "unchanged": ev.get("unchanged") or [], "warnings": warnings}, f, ensure_ascii=False, indent=2)
    with open(os.path.join(args.work, "template_info.json"), "w", encoding="utf-8") as f:
        json.dump({"template": template, "mode": ev.get("template_mode", "replace"),
                   "source_deck": source_deck, "source_slides": len(source_texts)}, f, ensure_ascii=False, indent=2)

    # copy case snapshot for finalize
    case = os.path.join(args.work, "case.json")
    if os.path.exists(case):
        pass
    print(json.dumps({"plan": plan_path, "slides": len(plan["slides"]), "edits": len(change_log),
                      "source_slides": len(source_texts), "warnings": warnings}, ensure_ascii=False))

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
