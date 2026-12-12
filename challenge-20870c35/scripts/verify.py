#!/usr/bin/env python3
"""Mechanical QA for a generated deck: package integrity, text, fonts, previews."""
from __future__ import annotations

import argparse
import html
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
    ap.add_argument("--work", default="/app/work")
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
                texts.append(" ".join(html.unescape(t) for t in re.findall(r"<a:t>(.*?)</a:t>", xml, re.S)))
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
    content_slides = sum(1 for sp in plan.get("slides", []) if sp.get("layout") in ("bullets", "figure", "two_col", "table", "summary", "evidence_map"))
    n_bullets = sum(len(sp.get("bullets") or []) for sp in plan.get("slides", [])
                    if sp.get("layout") in ("bullets", "figure", "two_col", "table", "summary"))
    qa["checks"]["provenance"] = {"ok": n_src > 0 and n_src >= n_bullets,
                                   "rows": n_src, "content_slides": content_slides, "content_bullets": n_bullets}
    if content_slides and n_src == 0:
        qa["warnings"].append("no slide-level source locators were recorded")
    if n_bullets and n_src < n_bullets:
        qa["warnings"].append(f"slide_sources.csv has {n_src} rows for {n_bullets} content bullets")

    unsourced = []
    for i, sp in enumerate(plan.get("slides", []), 1):
        if sp.get("layout") not in ("bullets", "figure", "two_col", "table", "summary"):
            continue
        has_src = bool(sp.get("source"))
        for b in sp.get("bullets") or []:
            if isinstance(b, dict) and (b.get("source") or b.get("page") or b.get("quote")):
                has_src = True
        for c in sp.get("cards") or []:
            if isinstance(c, dict) and (c.get("source") or c.get("page") or c.get("quote")):
                has_src = True
        if not has_src:
            unsourced.append({"slide": i, "title": str(sp.get("title", ""))[:40]})
    qa["checks"]["slide_sources"] = {"ok": not unsourced, "unsourced_slides": unsourced}
    if unsourced:
        qa["warnings"].append(f"content slides without any source locator: {[u['slide'] for u in unsourced]}")

    # ---- per-claim sourcing (evidence-driven decks) ----
    per_bullet_unsourced = []
    for i, sp in enumerate(plan.get("slides", []), 1):
        if sp.get("layout") not in ("bullets", "figure", "two_col", "table", "summary"):
            continue
        for b in sp.get("bullets") or []:
            if isinstance(b, dict) and not (b.get("source") or b.get("page") or b.get("quote")):
                per_bullet_unsourced.append({"slide": i, "text": str(b.get("text", ""))[:40]})
            elif not isinstance(b, dict):
                per_bullet_unsourced.append({"slide": i, "text": str(b)[:40]})
    qa["checks"]["per_claim_sources"] = {"ok": not per_bullet_unsourced, "unsourced_claims": per_bullet_unsourced}
    if per_bullet_unsourced:
        qa["fails"].append(f"content bullets without a source locator: {per_bullet_unsourced[:3]}")

    # ---- evidence map ----
    map_slides = [sp for sp in plan.get("slides", []) if sp.get("layout") == "evidence_map"]
    if map_slides:
        claims = map_slides[0].get("claims") or []
        bad_strength = [c for c in claims if str(c.get("strength", "")).lower() not in ("direct", "indirect", "conflicting")]
        map_plan_index = next(i for i, sp in enumerate(plan.get("slides", [])) if sp.get("layout") == "evidence_map")
        map_text = texts[map_plan_index] if map_plan_index < len(texts) else ""
        missing_rows = [str(c.get("claim", ""))[:40] for c in claims
                        if str(c.get("claim", "")) not in map_text or str(c.get("evidence", "")) not in map_text]
        qa["checks"]["evidence_map"] = {"ok": 4 <= len(claims) <= 6 and not bad_strength and not missing_rows,
                                         "claims": len(claims), "bad_strength": bad_strength,
                                         "missing_rows": missing_rows}
        if not 4 <= len(claims) <= 6:
            qa["warnings"].append(f"evidence map has {len(claims)} claims (expected 4-6)")
        if bad_strength:
            qa["fails"].append(f"evidence map has invalid strengths: {bad_strength[:3]}")
        if missing_rows:
            qa["fails"].append(f"evidence-map rows missing from PPTX text: {missing_rows[:3]}")
    else:
        qa["checks"]["evidence_map"] = {"ok": False, "claims": 0, "bad_strength": []}

    inference_unmarked = []
    for i, sp in enumerate(plan.get("slides", []), 1):
        if str(sp.get("grade", "")).lower() != "inference":
            continue
        slide_text = texts[i - 1] if i - 1 < len(texts) else ""
        if not re.search(r"inference|推断", slide_text, re.I):
            inference_unmarked.append(i)
    qa["checks"]["inference_marked"] = {"ok": not inference_unmarked, "unmarked": inference_unmarked}
    if inference_unmarked:
        qa["warnings"].append(f"inference slides not visibly marked: {inference_unmarked[:5]}")

    small = []
    for i, sp in enumerate(plan.get("slides", []), 1):
        if float(sp.get("size", 17)) < 12:
            small.append(i)
    if small:
        qa["warnings"].append(f"slides with body text below 12 pt: {small}")

    # ---- edit-instruction consistency ----
    change_log_path = os.path.join(args.work, "change_log.json")
    if os.path.exists(change_log_path):
        clog = json.load(open(change_log_path, encoding="utf-8"))
        pptx_text = "\n".join(texts)
        missing_new, missing_kept, stale_deleted = [], [], []
        for c in clog.get("changes", []):
            action = c.get("action")
            if action == "edit" and c.get("new") and str(c["new"]) not in pptx_text:
                missing_new.append(c.get("new"))
            if action == "add" and c.get("new") and str(c["new"]) not in pptx_text:
                missing_new.append(c.get("new"))
            if action == "delete" and c.get("old") and str(c["old"]) in pptx_text:
                stale_deleted.append(c.get("old"))
        for v in clog.get("unchanged", []):
            if str(v) not in pptx_text:
                missing_kept.append(v)
        qa["checks"]["edit_consistency"] = {
            "ok": not (missing_new or missing_kept or stale_deleted),
            "new_values_missing": missing_new, "unchanged_missing": missing_kept,
            "deleted_still_present": stale_deleted,
        }
        if missing_new:
            qa["fails"].append(f"edited/added values missing from PPTX: {missing_new[:4]}")
        if missing_kept:
            qa["warnings"].append(f"unchanged values missing from PPTX: {missing_kept[:4]}")
        if stale_deleted:
            qa["warnings"].append(f"deleted page titles still present: {stale_deleted[:4]}")

    # ---- stale placeholder detection ----
    placeholder_pat = re.compile(r"(TODO|TBD|Lorem ipsum|Click to add|点击此处|待补|占位|XXX+|FIXME)", re.I)
    stale_hits = []
    for t in texts:
        for m in placeholder_pat.finditer(t):
            stale_hits.append(m.group(0))
    qa["checks"]["stale_placeholders"] = {"ok": not stale_hits, "hits": list(dict.fromkeys(stale_hits))[:6]}
    if stale_hits:
        qa["fails"].append(f"stale placeholder text in deck: {list(dict.fromkeys(stale_hits))[:4]}")

    # ---- template identity ----
    tpl_path = os.path.join(args.work, "template_info.json")
    if os.path.exists(tpl_path):
        tinfo = json.load(open(tpl_path, encoding="utf-8"))
        qa["checks"]["template"] = {"ok": True, "template": tinfo.get("template"),
                                     "mode": tinfo.get("mode"), "source_slides": tinfo.get("source_slides")}
    else:
        qa["checks"]["template"] = {"ok": True, "template": None, "mode": "builtin"}

    qa["ok"] = not qa["fails"]
    qa["summary"] = "pass" if qa["ok"] and not qa["warnings"] else ("pass_with_warnings" if qa["ok"] else "fail")
    with open(os.path.join(args.outdir, "qa.json"), "w", encoding="utf-8") as f:
        json.dump(qa, f, ensure_ascii=False, indent=2)
    print(json.dumps(qa, ensure_ascii=False, indent=2))
    return 0 if qa["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
