#!/usr/bin/env python3
"""Assemble result.json for a slide deliverable, mirroring the case output contract."""
from __future__ import annotations

import argparse
import json
import os
import shutil
from datetime import datetime, timezone


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return default


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--stem", default="deck")
    args = ap.parse_args()

    case = load(os.path.join(args.work, "case.json"), {}) or {}
    manifest = load(os.path.join(args.work, "render", "manifest.json"), {}) or {}
    qa = load(os.path.join(args.outdir, "qa.json"), {}) or {}
    plan = load(os.path.join(args.outdir, f"{args.stem}_plan.json"), {}) or {}
    change_log_file = load(os.path.join(args.work, "change_log.json"), {}) or {}
    template_info = load(os.path.join(args.work, "template_info.json"), {}) or {}
    edit_changes = change_log_file.get("changes") or []
    case_id = case.get("case_id") or case.get("id") or case.get("caseId") or "unknown"
    out = args.outdir
    files = {
        "pptx": os.path.join(out, f"{args.stem}.pptx"),
        "pdf": os.path.join(out, f"{args.stem}.pdf"),
        "previews": os.path.join(out, "previews"),
        "outline": os.path.join(out, "outline.md"),
        "sources": os.path.join(out, "slide_sources.csv"),
        "plan": os.path.join(out, f"{args.stem}_plan.json"),
    }

    def R(name: str):
        n = str(name).lower()
        if "pptx" in n or "editable" in n or "deck" in n or "presentation" in n or "slides" in n:
            return files["pptx"] if os.path.exists(files["pptx"]) else None
        if "pdf" in n or "export" in n:
            return files["pdf"] if os.path.exists(files["pdf"]) else None
        if "png" in n or "preview" in n or "image" in n or "thumb" in n:
            return files["previews"] if os.path.isdir(files["previews"]) else None
        if "outline" in n or "structure" in n or "agenda" in n:
            return files["outline"] if os.path.exists(files["outline"]) else None
        if "source" in n or "prov" in n or "evidence" in n or "mapping" in n:
            return files["sources"] if os.path.exists(files["sources"]) else None
        if "plan" in n or "spec" in n or "design" in n:
            return files["plan"] if os.path.exists(files["plan"]) else None
        if "slide_count" in n or "count" in n:
            return len(plan.get("slides", []))
        if "title" in n:
            return plan.get("meta", {}).get("title")
        if "status" in n:
            return "success" if manifest.get("status") == "success" and qa.get("ok", True) else "partial"
        if "uncertain" in n or "limitation" in n:
            return qa.get("warnings", [])
        if "change" in n or "log" in n:
            return edit_changes or manifest.get("steps", [])
        if "template" in n:
            return template_info.get("template") if template_info else None
        return None

    def fill(node, key_hint=""):
        if isinstance(node, dict):
            return {k: fill(v, k) for k, v in node.items()}
        if isinstance(node, list):
            if all(isinstance(x, str) for x in node):
                if key_hint.lower() in ("result_json", "result", "fields", "required_fields", "output_contract_fields"):
                    return {x: R(x) for x in node}
                return [R(x) if x.lower() in ("pptx", "pdf", "png", "json", "csv", "md") else x for x in node]
            return [fill(x, key_hint) for x in node]
        if isinstance(node, str):
            hint = key_hint.lower()
            semantic = ("caption", "title", "status", "uncertainty", "limitation", "limitations",
                        "change_log", "changelog", "log")
            artifact_hints = ("pptx", "deck", "presentation", "slide", "slides", "editable", "source_file",
                              "pdf", "export", "png", "preview", "previews", "image", "outline",
                              "provenance", "sources", "source", "slide_sources", "spec", "plan", "design")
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
        "slide_count": len(plan.get("slides", [])),
        "rendered_pages": len(manifest.get("previews", [])),
        "sources": manifest.get("slide_sources", []),
        "uncertainty": qa.get("warnings", []),
        "qa": qa,
        "change_log": edit_changes or manifest.get("steps", []),
        "template": template_info,
        "unresolved_contract_fields": sorted(set(unresolved)),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "generator": "provenance-slides/1.0",
    })
    if unresolved:
        result["status"] = "partial"
        result["uncertainty"] = list(result["uncertainty"]) + [
            "Unmatched output_contract fields reported as null: " + ", ".join(sorted(set(unresolved))[:10])
        ]
    with open(os.path.join(out, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    lines = [f"# Slide deliverable — case {case_id}", "", f"Status: **{result['status']}**", "", "## Files"]
    for k, v in result["artifacts"].items():
        lines.append(f"- `{os.path.basename(v)}` ({k})")
    lines += ["", "## Method",
              "1. Case intake extracted the paper text and page previews.",
              "2. A structured slide plan (audience, storyline, per-slide evidence) was written.",
              "3. The plan was rendered to an editable PPTX, then to vector PDF and PNG previews.",
              "4. Mechanical QA checked slide count, text presence, embedded fonts and preview coverage.",
              "", "## Limits"]
    for w in result["uncertainty"] or ["No mechanical warnings."]:
        lines.append(f"- {w}")
    lines += ["", "The editable deck is `deck.pptx`; the design intent is `deck_plan.json`; evidence locators are in `slide_sources.csv`."]
    with open(os.path.join(out, "README.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    if os.path.exists(os.path.join(args.work, "case.json")):
        shutil.copyfile(os.path.join(args.work, "case.json"), os.path.join(out, "case_snapshot.json"))
    print(json.dumps({"result": os.path.join(out, "result.json"), "status": result["status"],
                      "unresolved": result["unresolved_contract_fields"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
