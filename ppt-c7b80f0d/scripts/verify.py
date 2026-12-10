#!/usr/bin/env python3
"""Mechanical QA for a generated deck: package integrity, text, fonts, previews."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import zipfile


def run(cmd, timeout=120):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout + p.stderr
    except Exception as exc:  # noqa: BLE001
        return 1, str(exc)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--plan", default=None)
    ap.add_argument("--stem", default="deck")
    args = ap.parse_args()

    qa = {"ok": False, "fails": [], "warnings": [], "checks": {}}
    pptx = os.path.join(args.outdir, f"{args.stem}.pptx")
    pdf = os.path.join(args.outdir, f"{args.stem}.pdf")
    plan_path = args.plan or os.path.join(args.outdir, f"{args.stem}_plan.json")
    plan = json.load(open(plan_path, encoding="utf-8")) if os.path.exists(plan_path) else {}

    if not os.path.exists(pptx):
        qa["fails"].append("PPTX missing")
        print(json.dumps(qa, ensure_ascii=False, indent=2)); return 1

    try:
        with zipfile.ZipFile(pptx) as z:
            bad = z.testzip()
            names = z.namelist()
            slides = sorted([n for n in names if re.match(r"ppt/slides/slide\d+\.xml$", n)],
                            key=lambda s: int(re.search(r"(\d+)", s).group(1)))
            texts = []
            for s in slides:
                xml = z.read(s).decode("utf-8", "replace")
                texts.append(" ".join(re.findall(r"<a:t>(.*?)</a:t>", xml, re.S)))
            media = [n for n in names if n.startswith("ppt/media/")]
            qa["checks"]["package"] = {"ok": bad is None, "parts": len(names), "slides": len(slides), "media": len(media), "bad_member": bad}
            if bad:
                qa["fails"].append(f"corrupt zip member: {bad}")
    except Exception as exc:  # noqa: BLE001
        qa["fails"].append(f"PPTX not readable: {exc}")
        print(json.dumps(qa, ensure_ascii=False, indent=2)); return 1

    expected = [str(sp.get("title", "")) for sp in plan.get("slides", []) if sp.get("layout") not in ("title", "section")]
    missing = []
    joined = "\n".join(texts)
    for t in expected:
        if t and t not in joined:
            missing.append(t[:50])
    qa["checks"]["titles_present"] = {"ok": not missing, "missing": missing}
    if missing:
        qa["fails"].append(f"slide titles missing from PPTX text: {missing[:3]}")

    if os.path.exists(pdf):
        rc, out = run(["pdfinfo", pdf])
        m = re.search(r"Pages:\s+(\d+)", out)
        pages = int(m.group(1)) if m else 0
        qa["checks"]["pdf_pages"] = {"ok": pages == len(slides), "pages": pages, "slides": len(slides)}
        if pages != len(slides):
            qa["warnings"].append(f"PDF pages {pages} != slides {len(slides)}")
        rc, fonts = run(["pdffonts", pdf])
        rows = [ln for ln in fonts.splitlines()[2:] if ln.strip()]
        not_embedded = [ln.split()[0] for ln in rows if len(ln.split()) > 3 and ln.split()[-5] != "yes"]
        qa["checks"]["fonts_embedded"] = {"ok": not not_embedded, "not_embedded": not_embedded}
        if not_embedded:
            qa["warnings"].append(f"fonts not embedded: {not_embedded[:3]}")
    else:
        qa["fails"].append("PDF missing")

    previews = []
    pdir = os.path.join(args.outdir, "previews")
    if os.path.isdir(pdir):
        previews = [p for p in sorted(os.listdir(pdir)) if p.endswith(".png")]
    qa["checks"]["previews"] = {"ok": len(previews) == len(slides), "count": len(previews)}
    if len(previews) != len(slides):
        qa["warnings"].append(f"preview count {len(previews)} != slides {len(slides)}")

    src_csv = os.path.join(args.outdir, "slide_sources.csv")
    n_src = 0
    if os.path.exists(src_csv):
        with open(src_csv, encoding="utf-8") as f:
            n_src = max(0, sum(1 for _ in f) - 1)
    content_slides = sum(1 for sp in plan.get("slides", []) if sp.get("layout") in ("bullets", "figure", "two_col", "table", "summary"))
    qa["checks"]["provenance"] = {"ok": n_src > 0, "rows": n_src, "content_slides": content_slides}
    if content_slides and n_src == 0:
        qa["warnings"].append("no slide-level source locators were recorded")

    unsourced = []
    for i, sp in enumerate(plan.get("slides", []), 1):
        if sp.get("layout") not in ("bullets", "figure", "two_col", "table", "summary"):
            continue
        has_src = bool(sp.get("source"))
        for b in sp.get("bullets") or []:
            if isinstance(b, dict) and (b.get("source") or b.get("page") or b.get("quote")):
                has_src = True
        if not has_src:
            unsourced.append({"slide": i, "title": str(sp.get("title", ""))[:40]})
    qa["checks"]["slide_sources"] = {"ok": not unsourced, "unsourced_slides": unsourced}
    if unsourced:
        qa["warnings"].append(f"content slides without any source locator: {[u['slide'] for u in unsourced]}")

    small = []
    for i, sp in enumerate(plan.get("slides", []), 1):
        if float(sp.get("size", 17)) < 12:
            small.append(i)
    if small:
        qa["warnings"].append(f"slides with body text below 12 pt: {small}")

    qa["ok"] = not qa["fails"]
    qa["summary"] = "pass" if qa["ok"] and not qa["warnings"] else ("pass_with_warnings" if qa["ok"] else "fail")
    with open(os.path.join(args.outdir, "qa.json"), "w", encoding="utf-8") as f:
        json.dump(qa, f, ensure_ascii=False, indent=2)
    print(json.dumps(qa, ensure_ascii=False, indent=2))
    return 0 if qa["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
