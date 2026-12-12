#!/usr/bin/env python3
"""Adapt content to a template deck: inherit theme, check contrast and layout.

Reads a template-adaptation evidence file, extracts the template theme (colors,
fonts, slide size), validates title length, layout variety and text/background
contrast, writes plan.json plus template_theme.json, then delegates to
render.py, verify.py and finalize.py.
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
sys.path.insert(0, HERE)
from decklib import luminance  # noqa: E402


def resolve(base: str, p: str) -> str | None:
    if not p:
        return None
    q = p if os.path.isabs(p) else os.path.join(base, p)
    return q if os.path.exists(q) else None


def extract_theme(path: str) -> dict:
    out = {"colors": {}, "fonts": {}, "slide_size_in": None, "slide_count": None}
    try:
        with zipfile.ZipFile(path) as z:
            theme = z.read("ppt/theme/theme1.xml").decode("utf-8", "replace")
            for key in ("dk1", "lt1", "dk2", "lt2", "accent1", "accent2", "accent3", "accent4", "accent5", "accent6"):
                m = re.search(rf'<a:{key}>.*?<a:srgbClr val="([0-9A-Fa-f]{{6}})"', theme, re.S)
                if m:
                    out["colors"][key] = m.group(1).upper()
            fm = re.search(r'<a:majorFont>.*?<a:latin typeface="([^"]+)"', theme, re.S)
            if fm:
                out["fonts"]["latin"] = fm.group(1)
            fe = re.search(r'<a:majorFont>.*?<a:ea typeface="([^"]+)"', theme, re.S)
            if fe and fe.group(1):
                out["fonts"]["ea"] = fe.group(1)
            pres = z.read("ppt/presentation.xml").decode("utf-8", "replace")
            m = re.search(r'<p:sldSz[^>]*cx="(\d+)"[^>]*cy="(\d+)"', pres)
            if m:
                out["slide_size_in"] = [int(m.group(1)) / 914400, int(m.group(2)) / 914400]
            out["slide_count"] = len([n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)])
    except Exception as exc:  # noqa: BLE001
        out["error"] = str(exc)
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


def validate(ev: dict, slides: list[dict], theme: dict, warnings: list[str]) -> None:
    content_layouts = ("bullets", "figure", "two_col", "table", "summary", "section")
    used = [sp.get("layout") for sp in slides if sp.get("layout") in content_layouts]
    if used and len(set(used)) == 1:
        warnings.append(f"all content slides use one layout ({used[0]}); vary by content type")
    for i, sp in enumerate(slides, 1):
        title = str(sp.get("title", ""))
        n_words = len(re.findall(r"\S+", title))
        if sp.get("layout") not in ("title", "section") and (n_words > 12 or len(title) > 90):
            warnings.append(f"slide {i} title has {n_words} words / {len(title)} chars; rewrite to <=12 words")
        if sp.get("layout") not in ("title", "section"):
            if float(sp.get("size") or 17) < 14:
                warnings.append(f"slide {i} body font is below 14 pt")
            if not any(sp.get(k) for k in ("bullets", "cards", "table", "figure", "left", "right")):
                warnings.append(f"slide {i} has no body content")
    # contrast between theme text (dk1) and background (lt1)
    dk1 = theme.get("colors", {}).get("dk1")
    lt1 = theme.get("colors", {}).get("lt1")
    if dk1 and lt1 and abs(luminance(dk1) - luminance(lt1)) < 0.35:
        warnings.append(f"low contrast: dk1 {dk1} vs lt1 {lt1}")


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
    template = resolve(base, ev.get("template") or "")
    mode = ev.get("template_mode", "replace")
    if ev.get("template") and not template:
        warnings.append(f"template file not found: {ev.get('template')}")
    theme = extract_theme(template) if template else {}
    slides = [_slide(s) for s in (ev.get("slides") or [])]
    for i, sp in enumerate(slides, 1):
        if sp.get("figure") and not resolve(base, str(sp["figure"])):
            warnings.append(f"slide {i} figure file not found: {sp['figure']}")
    validate(ev, slides, theme, warnings)

    tpl_size = theme.get("slide_size_in")
    canvas = ev.get("canvas") or ({"width_in": tpl_size[0], "height_in": tpl_size[1]} if tpl_size else {"width_in": 13.333, "height_in": 7.5})
    plan = {
        "schema": "deckplan/1.0",
        "meta": {"title": ev.get("title", ""), "authors": ev.get("authors", ""), "venue": ev.get("venue", "")},
        "theme": ev.get("theme") or {},
        "canvas": canvas,
        "slides": slides or [{"layout": "title"}],
    }
    if template:
        plan["template"] = template
        plan["template_mode"] = mode

    plan_path = os.path.join(args.work, "plan.json")
    with open(plan_path, "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)
    with open(os.path.join(args.work, "template_theme.json"), "w", encoding="utf-8") as f:
        json.dump({"template": template, "mode": mode, "theme": theme, "warnings": warnings}, f, ensure_ascii=False, indent=2)
    print(json.dumps({"plan": plan_path, "slides": len(plan["slides"]), "template": template,
                      "mode": mode, "theme_colors": len(theme.get("colors", {})), "warnings": warnings}, ensure_ascii=False))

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
