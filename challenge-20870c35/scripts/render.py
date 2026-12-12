#!/usr/bin/env python3
"""Build a PPTX from a slide plan, render a vector PDF and per-slide PNG previews."""
from __future__ import annotations

import argparse
import csv
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from decklib import DeckPlan  # noqa: E402


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run(cmd: list[str], timeout: int = 240) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr)[-4000:]
    except Exception as exc:  # noqa: BLE001
        return 1, str(exc)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--stem", default="deck")
    args = ap.parse_args()

    os.makedirs(args.outdir, exist_ok=True)
    work = os.path.join(os.path.dirname(os.path.abspath(args.plan)), "render")
    os.makedirs(work, exist_ok=True)
    plan = json.load(open(args.plan, encoding="utf-8"))
    shutil.copyfile(args.plan, os.path.join(args.outdir, f"{args.stem}_plan.json"))

    slides = plan.get("slides") or []
    problems = []
    if not slides:
        problems.append("plan has no slides")
    for i, sp in enumerate(slides, 1):
        if sp.get("layout", "bullets") not in ("title", "section", "bullets", "figure", "two_col", "table", "summary", "evidence_map"):
            sp["layout"] = "bullets"
        if sp.get("layout") not in ("title", "section") and not sp.get("title"):
            problems.append(f"slide {i}: missing title")
    if problems:
        print(json.dumps({"status": "invalid_plan", "errors": problems}, ensure_ascii=False, indent=2))
        return 1

    pptx = os.path.join(args.outdir, f"{args.stem}.pptx")
    info = DeckPlan(plan, os.path.dirname(os.path.abspath(args.plan))).build(pptx)
    manifest = {
        "status": "partial",
        "pptx": pptx,
        "pdf": None,
        "slides": info["slides"],
        "slide_log": info["log"],
        "warnings": info["warnings"],
        "width_in": info["width_in"],
        "height_in": info["height_in"],
        "template_used": info["template_used"],
        "previews": [],
        "steps": ["pptx: generated"],
    }

    pdf = os.path.join(args.outdir, f"{args.stem}.pdf")
    rc, log = run(["soffice", f"-env:UserInstallation=file:///tmp/lo_{os.getpid()}", "--headless", "--convert-to", "pdf", "--outdir", work, pptx])
    produced = os.path.join(work, f"{args.stem}.pdf")
    if rc == 0 and os.path.exists(produced):
        shutil.copyfile(produced, pdf)
        manifest["pdf"] = pdf
        manifest["steps"].append("pdf: soffice pptx->pdf")
    else:
        manifest["warnings"].append(f"PDF conversion failed: {log[-300:]}")
        manifest["steps"].append("pdf: failed")

    preview_dir = os.path.join(args.outdir, "previews")
    if manifest["pdf"]:
        os.makedirs(preview_dir, exist_ok=True)
        prefix = os.path.join(preview_dir, "slide")
        rc, log = run(["pdftoppm", "-r", "150", "-png", pdf, prefix])
        if rc == 0:
            manifest["previews"] = sorted(glob.glob(os.path.join(preview_dir, "slide-*.png")))
            manifest["steps"].append(f"png: {len(manifest['previews'])} page previews at 150 dpi")
        else:
            manifest["warnings"].append(f"preview render failed: {log[-300:]}")
        rc, log = run(["pdffonts", pdf])
        manifest["pdf_fonts"] = [ln for ln in log.splitlines()[2:] if ln.strip()]

    # outline + per-slide provenance
    outline = [f"# {plan.get('meta', {}).get('title', 'Presentation')}", ""]
    sources = []
    for i, sp in enumerate(plan.get("slides", []), 1):
        title = sp.get("title", "Title" if sp.get("layout") == "title" else "")
        outline.append(f"{i}. [{sp.get('layout', 'bullets')}] {title}")
        for b in sp.get("bullets", []) or []:
            if isinstance(b, dict):
                for k in ("source", "page", "quote"):
                    if b.get(k):
                        sources.append({"slide": i, "text": str(b.get("text", ""))[:120], "source": b[k],
                                        "grade": b.get("grade", "")})
        for side in ("left", "right"):
            for b in (sp.get(side) or {}).get("bullets", []) or []:
                if isinstance(b, dict):
                    for k in ("source", "page", "quote"):
                        if b.get(k):
                            sources.append({"slide": i, "text": str(b.get("text", ""))[:120], "source": b[k],
                                            "grade": b.get("grade", "")})
        for c in sp.get("cards", []) or []:
            if isinstance(c, dict):
                for k in ("source", "page", "quote"):
                    if c.get(k):
                        sources.append({"slide": i, "text": str(c.get("heading", "")) + " " + str(c.get("text", ""))[:100],
                                        "source": c[k], "grade": c.get("grade", "")})
        if sp.get("source"):
            sources.append({"slide": i, "text": title, "source": sp["source"], "grade": sp.get("grade", "")})
        if sp.get("layout") == "evidence_map":
            for c in sp.get("claims", []) or []:
                sources.append({"slide": i, "text": f"{c.get('claim', '')} — {c.get('evidence', '')}"[:120],
                                "source": c.get("source", ""), "grade": c.get("strength", "")})
    with open(os.path.join(args.outdir, "outline.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(outline) + "\n")
    with open(os.path.join(args.outdir, "slide_sources.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["slide", "text", "source", "grade"])
        w.writeheader()
        w.writerows(sources)
    manifest["slide_sources"] = sources

    for k in ("pptx", "pdf"):
        p = manifest.get(k)
        if p and os.path.exists(p):
            manifest[f"{k}_bytes"] = os.path.getsize(p)
            manifest[f"{k}_sha256"] = sha256(p)
    if manifest["pptx"] and manifest["pdf"] and manifest["previews"]:
        manifest["status"] = "success"
    manifest["generated_at"] = datetime.now(timezone.utc).isoformat()
    with open(os.path.join(work, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(json.dumps({k: manifest[k] for k in ("status", "pptx", "pdf", "slides", "previews", "warnings")}, ensure_ascii=False, indent=2)[:4000])
    return 0 if manifest["status"] == "success" else 2


if __name__ == "__main__":
    raise SystemExit(main())
