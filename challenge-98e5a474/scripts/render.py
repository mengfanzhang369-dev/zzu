#!/usr/bin/env python3
"""Render a figure spec to SVG, PDF and PNG, with a machine-readable manifest."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from figlib import render_file  # noqa: E402


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run(cmd: list[str], timeout: int = 180) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr)[-4000:]
    except Exception as exc:  # noqa: BLE001
        return 1, str(exc)


def validate(spec: dict) -> list[str]:
    errs = []
    if not isinstance(spec, dict):
        return ["spec must be a JSON object"]
    if not (spec.get("entities") or spec.get("series") or spec.get("steps") or spec.get("zones") or (spec.get("chart") or {}).get("series")):
        errs.append("spec has no entities/series/steps/zones; nothing to draw")
    ids = [str(e.get("id")) for e in (spec.get("entities") or [])]
    if len(ids) != len(set(ids)):
        errs.append("duplicate entity ids")
    for i, r in enumerate(spec.get("relations") or []):
        if str(r.get("from")) not in ids or str(r.get("to")) not in ids:
            errs.append(f"relation {i} references an unknown entity: {r.get('from')}->{r.get('to')}")
    series = spec.get("series") or (spec.get("chart") or {}).get("series") or []
    xs = (spec.get("chart") or {}).get("x")
    for i, se in enumerate(series):
        y = se.get("y") or []
        if not isinstance(y, list) or not y:
            errs.append(f"series {i} has no y values")
        if xs and len(xs) != len(y):
            errs.append(f"series {i}: x length {len(xs)} != y length {len(y)}")
    return errs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--stem", default="figure")
    args = ap.parse_args()

    os.makedirs(args.outdir, exist_ok=True)
    work = os.path.join(os.path.dirname(os.path.abspath(args.spec)), "render")
    os.makedirs(work, exist_ok=True)

    spec_obj = json.load(open(args.spec, encoding="utf-8"))
    problems = validate(spec_obj)
    if problems:
        print(json.dumps({"status": "invalid_spec", "errors": problems}, ensure_ascii=False, indent=2))
        return 1

    svg_path = os.path.join(args.outdir, f"{args.stem}.svg")
    info = render_file(args.spec, svg_path)
    manifest = {
        "status": "partial",
        "svg": svg_path,
        "pdf": None,
        "png": None,
        "width_mm": info["width_mm"],
        "height_mm": info["height_mm"],
        "entities": info["entities"],
        "relations": info["relations"],
        "warnings": info["warnings"],
        "provenance": info["provenance"],
        "steps": [],
    }

    pdf_path = os.path.join(args.outdir, f"{args.stem}.pdf")
    rc, log = run(["soffice", f"-env:UserInstallation=file:///tmp/lo_{os.getpid()}", "--headless", "--convert-to", "pdf", "--outdir", work, svg_path])
    produced = os.path.join(work, f"{args.stem}.pdf")
    if rc == 0 and os.path.exists(produced):
        shutil.copyfile(produced, pdf_path)
        manifest["pdf"] = pdf_path
        manifest["steps"].append("pdf: soffice svg->pdf")
    else:
        manifest["warnings"].append(f"PDF conversion failed: {log[-300:]}")
        manifest["steps"].append("pdf: failed")

    if manifest["pdf"]:
        png_path = os.path.join(args.outdir, f"{args.stem}.png")
        prefix = os.path.join(work, f"{args.stem}_png")
        rc, log = run(["pdftoppm", "-r", "300", "-png", "-singlefile", pdf_path, prefix])
        produced_png = prefix + ".png"
        if rc == 0 and os.path.exists(produced_png):
            shutil.copyfile(produced_png, png_path)
            manifest["png"] = png_path
            manifest["steps"].append("png: pdftoppm 300 dpi")
        else:
            manifest["warnings"].append(f"PNG conversion failed: {log[-300:]}")
            manifest["steps"].append("png: failed")

    # provenance sidecar
    prov_csv = os.path.join(args.outdir, "provenance.csv")
    fields = ["element", "element_type", "label", "kind", "source_page", "source_figure", "source_quote", "source_file", "source_table"]
    with open(prov_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for row in manifest["provenance"]:
            w.writerow(row)
    manifest["provenance_csv"] = prov_csv

    # copy the spec next to the deliverables
    shutil.copyfile(args.spec, os.path.join(args.outdir, f"{args.stem}_spec.json"))

    for k in ("svg", "pdf", "png"):
        p = manifest.get(k)
        if p and os.path.exists(p):
            manifest[f"{k}_bytes"] = os.path.getsize(p)
            manifest[f"{k}_sha256"] = sha256(p)

    if manifest["svg"] and manifest["pdf"] and manifest["png"]:
        manifest["status"] = "success"
    manifest["generated_at"] = __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()
    with open(os.path.join(work, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(json.dumps({k: manifest[k] for k in ("status", "svg", "pdf", "png", "entities", "relations", "warnings")}, ensure_ascii=False, indent=2))
    return 0 if manifest["status"] == "success" else 2


if __name__ == "__main__":
    raise SystemExit(main())
