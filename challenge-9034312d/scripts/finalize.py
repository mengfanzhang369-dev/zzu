#!/usr/bin/env python3
"""Assemble /app/output/result.json from the case contract, render manifest and QA."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timezone


def load(path: str, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return default


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--stem", default="figure")
    args = ap.parse_args()

    case = load(os.path.join(args.work, "case.json"), {}) or {}
    manifest = load(os.path.join(args.work, "render", "manifest.json"), {}) or {}
    qa = load(os.path.join(args.outdir, "qa.json"), {}) or {}
    spec = load(os.path.join(args.outdir, f"{args.stem}_spec.json"), {}) or {}

    case_id = case.get("case_id") or case.get("id") or case.get("caseId") or "unknown"
    out = args.outdir
    files = {
        "svg": os.path.join(out, f"{args.stem}.svg"),
        "pdf": os.path.join(out, f"{args.stem}.pdf"),
        "png": os.path.join(out, f"{args.stem}.png"),
        "spec": os.path.join(out, f"{args.stem}_spec.json"),
        "provenance": os.path.join(out, "provenance.csv"),
    }

    def R(name: str):
        n = str(name).lower()
        if "editable" in n or "svg" in n or "vector" in n:
            return files["svg"] if os.path.exists(files["svg"]) else None
        if "pdf" in n:
            return files["pdf"] if os.path.exists(files["pdf"]) else None
        if "png" in n or "preview" in n or "raster" in n or "image" in n:
            return files["png"] if os.path.exists(files["png"]) else None
        if "spec" in n or "design" in n or "parameter" in n:
            return files["spec"] if os.path.exists(files["spec"]) else None
        if "prov" in n or "mapping" in n or "element" in n or "evidence" in n or "source" in n:
            return files["provenance"] if os.path.exists(files["provenance"]) else None
        if "caption" in n:
            return spec.get("caption")
        if "title" in n:
            return spec.get("title")
        if "status" in n:
            return "success" if manifest.get("status") == "success" and qa.get("ok", True) else "partial"
        if "artifact" in n or "output" in n or "figure" in n or "deliverable" in n:
            return {k: v for k, v in files.items() if os.path.exists(v)}
        if "uncertain" in n or "limitation" in n:
            return qa.get("warnings", [])
        if "change" in n or "log" in n:
            return manifest.get("steps", [])
        return None

    def fill(node, key_hint: str = ""):
        if isinstance(node, dict):
            return {k: fill(v, k) for k, v in node.items()}
        if isinstance(node, list):
            if all(isinstance(x, str) for x in node):
                if key_hint.lower() in ("result_json", "result", "fields", "required_fields", "output_contract_fields"):
                    return {x: R(x) for x in node}
                return [R(x) if x.lower() in ("svg", "pdf", "png", "json", "csv") else x for x in node]
            return [fill(x, key_hint) for x in node]
        if isinstance(node, str):
            hint = key_hint.lower()
            semantic = ("caption", "title", "status", "uncertainty", "limitation", "limitations",
                        "change_log", "changelog", "log")
            artifact_hints = ("pptx", "deck", "presentation", "slide", "slides", "editable", "source_file",
                              "pdf", "export", "png", "preview", "previews", "image", "outline",
                              "provenance", "sources", "source", "spec", "plan", "design")
            if hint in semantic or hint in artifact_hints:
                resolved = R(hint)
                if resolved is not None:
                    return resolved
            if node.lower() in ("svg", "pdf", "png", "json", "csv", "md", "pptx"):
                return R(node)
            return node
        return node

    contract = case.get("output_contract") or case.get("outputs") or case.get("deliverables")
    filled = fill(contract) if contract is not None else {}

    unresolved = []

    def scan(node, path=""):
        if isinstance(node, dict):
            for k, v in node.items():
                scan(v, f"{path}.{k}" if path else k)
        elif node is None and path:
            unresolved.append(path)

    scan(filled)

    ok = (manifest.get("status") == "success" or (not manifest and qa.get("ok"))) and qa.get("ok", True)
    result = {"case_id": case_id}
    result.update(filled)
    result.update({
        "status": "success" if ok else "partial",
        "contract": filled,
        "artifacts": {k: v for k, v in files.items() if os.path.exists(v)},
        "dimensions_mm": {"width": manifest.get("width_mm"), "height": manifest.get("height_mm")},
        "entities": manifest.get("entities"),
        "relations": manifest.get("relations"),
        "sources": manifest.get("provenance", []),
        "uncertainty": list(qa.get("warnings", [])) + list(spec.get("warnings", [])),
        "qa": qa,
        "change_log": manifest.get("steps", []),
        "unresolved_contract_fields": sorted(set(unresolved)),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "generator": "provenance-figure/1.0",
    })
    if unresolved:
        result["status"] = "partial"
        result["uncertainty"] = list(result["uncertainty"]) + [
            "Some output_contract fields had no matching artifact and are reported as null: " + ", ".join(sorted(set(unresolved))[:10])
        ]

    with open(os.path.join(out, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    # human-readable method and limits
    lines = [
        f"# Figure deliverable — case {case_id}",
        "",
        f"Status: **{result['status']}**",
        "",
        "## Files",
    ]
    for k, v in result["artifacts"].items():
        lines.append(f"- `{os.path.basename(v)}` ({k})")
    lines += [
        "",
        "## Method",
        "1. Case intake inventoried the supplied materials and extracted source text/page previews.",
        "2. The figure was encoded as an explicit spec (entities, relations, data series, source locators).",
        "3. The spec was rendered to editable SVG, then converted to vector PDF and 300 dpi PNG.",
        "4. Mechanical QA checked labels, text overlap, fonts, export text and provenance coverage.",
        "",
        "## Limits",
    ]
    for w in result["uncertainty"] or ["No mechanical warnings."]:
        lines.append(f"- {w}")
    lines += ["", "Element-level source locators are in `provenance.csv`; the editable design is `figure_spec.json` + `figure.svg`."]
    with open(os.path.join(out, "README.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    # keep the case snapshot with the deliverables for auditability
    if os.path.exists(os.path.join(args.work, "case.json")):
        shutil.copyfile(os.path.join(args.work, "case.json"), os.path.join(out, "case_snapshot.json"))

    print(json.dumps({"result": os.path.join(out, "result.json"), "status": result["status"],
                      "unresolved": result["unresolved_contract_fields"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
