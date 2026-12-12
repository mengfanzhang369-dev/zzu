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


def _luminance(hex_color: str) -> float:
    h = (hex_color or "").strip().lstrip("#")
    if not re.fullmatch(r"[0-9A-Fa-f]{6}", h):
        return 1.0
    r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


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
    content_slides = sum(1 for sp in plan.get("slides", []) if sp.get("layout") in ("bullets", "figure", "two_col", "table", "summary", "evidence_map"))
    n_bullets = sum(len(sp.get("bullets") or []) for sp in plan.get("slides", [])
                    if sp.get("layout") in ("bullets", "figure", "two_col", "table", "summary"))
    qa["checks"]["provenance"] = {"ok": n_src > 0, "rows": n_src, "content_slides": content_slides, "content_bullets": n_bullets}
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
        for side in ("left", "right"):
            for b in (sp.get(side) or {}).get("bullets") or []:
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
        qa["checks"]["evidence_map"] = {"ok": 4 <= len(claims) <= 6 and not bad_strength,
                                         "claims": len(claims), "bad_strength": bad_strength}
        if not 4 <= len(claims) <= 6:
            qa["warnings"].append(f"evidence map has {len(claims)} claims (expected 4-6)")
        if bad_strength:
            qa["fails"].append(f"evidence map has invalid strengths: {bad_strength[:3]}")
    else:
        qa["checks"]["evidence_map"] = {"ok": False, "claims": 0, "bad_strength": []}

    # inference slides must be visibly marked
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
    very_small = []
    for i, sp in enumerate(plan.get("slides", []), 1):
        if sp.get("layout") in ("title", "section"):
            continue
        sz = float(sp.get("size", 17))
        if sz < 12:
            very_small.append(i)
        elif sz < 14:
            small.append(i)
    qa["checks"]["body_font"] = {"ok": not very_small, "below_12pt": very_small, "below_14pt": small}
    if very_small:
        qa["fails"].append(f"body text below 12 pt hard floor: {very_small}")
    if small:
        qa["warnings"].append(f"body text below 14 pt (target >=14): {small}")

    # ---- edit-instruction consistency ----
    change_log_path = os.path.join(args.work, "change_log.json")
    if os.path.exists(change_log_path):
        clog = json.load(open(change_log_path, encoding="utf-8"))
        pptx_text = "\n".join(texts)
        missing_new, missing_kept, stale_deleted, lingering_old = [], [], [], []
        for c in clog.get("changes", []):
            action = c.get("action")
            if action == "edit" and c.get("new") and str(c["new"]) not in pptx_text:
                missing_new.append(c.get("new"))
            if action == "add" and c.get("new") and str(c["new"]) not in pptx_text:
                missing_new.append(c.get("new"))
            if action == "delete" and c.get("old") and str(c["old"]) in pptx_text:
                stale_deleted.append(c.get("old"))
            if action == "edit" and c.get("old") and c.get("new"):
                old, new = str(c["old"]), str(c["new"])
                if old != new and old not in new and old in pptx_text:
                    lingering_old.append(old)
        for v in clog.get("unchanged", []):
            if str(v) not in pptx_text:
                missing_kept.append(v)
        qa["checks"]["edit_consistency"] = {
            "ok": not (missing_new or missing_kept or stale_deleted or lingering_old),
            "new_values_missing": missing_new, "unchanged_missing": missing_kept,
            "deleted_still_present": stale_deleted, "old_values_lingering": lingering_old,
        }
        if missing_new:
            qa["fails"].append(f"edited/added values missing from PPTX: {missing_new[:4]}")
        if missing_kept:
            qa["warnings"].append(f"unchanged values missing from PPTX: {missing_kept[:4]}")
        if stale_deleted:
            qa["warnings"].append(f"deleted page titles still present: {stale_deleted[:4]}")
        if lingering_old:
            qa["warnings"].append(f"edited old values still present in PPTX: {lingering_old[:4]}")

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

    # ---- theme inheritance / slide size / contrast (template adaptation) ----
    theme_path = os.path.join(args.work, "template_theme.json")
    if os.path.exists(theme_path):
        tinfo = json.load(open(theme_path, encoding="utf-8"))
        theme = tinfo.get("theme", {}) or {}
        tpl_colors = theme.get("colors", {}) or {}
        tpl_size = theme.get("slide_size_in")
        out_accent, out_size = None, None
        try:
            with zipfile.ZipFile(pptx) as z:
                xml = z.read("ppt/theme/theme1.xml").decode("utf-8", "replace")
                m = re.search(r'<a:accent1>.*?<a:srgbClr val="([0-9A-Fa-f]{6})"', xml, re.S)
                out_accent = m.group(1).upper() if m else None
                pres = z.read("ppt/presentation.xml").decode("utf-8", "replace")
                m = re.search(r'<p:sldSz[^>]*cx="(\d+)"[^>]*cy="(\d+)"', pres)
                out_size = [int(m.group(1)) / 914400, int(m.group(2)) / 914400] if m else None
        except Exception as exc:  # noqa: BLE001
            qa["warnings"].append(f"theme check failed: {exc}")
        inherit_ok = (not tpl_colors.get("accent1")) or (out_accent == tpl_colors.get("accent1"))
        size_ok = (not tpl_size) or (out_size and abs(out_size[0] - tpl_size[0]) / max(tpl_size[0], 1e-9) < 0.02)
        qa["checks"]["theme_inheritance"] = {"ok": inherit_ok, "template_accent1": tpl_colors.get("accent1"), "output_accent1": out_accent}
        qa["checks"]["slide_size"] = {"ok": size_ok, "template_size_in": tpl_size, "output_size_in": out_size}
        if not inherit_ok:
            qa["fails"].append(f"template accent1 not inherited: {out_accent} != {tpl_colors.get('accent1')}")
        if not size_ok:
            qa["warnings"].append(f"slide size differs from template: output {out_size} vs template {tpl_size}")
        # font inheritance: output theme major latin should match template latin
        tpl_font = (theme.get("fonts") or {}).get("latin")
        out_font = None
        try:
            with zipfile.ZipFile(pptx) as z:
                xml = z.read("ppt/theme/theme1.xml").decode("utf-8", "replace")
                fm = re.search(r'<a:majorFont>.*?<a:latin typeface="([^"]+)"', xml, re.S)
                out_font = fm.group(1) if fm else None
        except Exception:  # noqa: BLE001
            pass
        font_ok = (not tpl_font) or (out_font and out_font.lower() == tpl_font.lower())
        qa["checks"]["font_inheritance"] = {"ok": font_ok, "template_font": tpl_font, "output_font": out_font}
        if not font_ok:
            qa["warnings"].append(f"template font not inherited: {out_font} != {tpl_font}")
        # accent overuse: count accent1/accent2 filled shapes across slides
        accent_hits = 0
        try:
            with zipfile.ZipFile(pptx) as z:
                for n in sorted([n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)]):
                    xml = z.read(n).decode("utf-8", "replace")
                    for ac in (tpl_colors.get("accent1"), tpl_colors.get("accent2")):
                        if ac:
                            accent_hits += len(re.findall(re.escape(ac), xml, re.I))
        except Exception:  # noqa: BLE001
            pass
        accent_ok = accent_hits <= 2 * len(slides)
        qa["checks"]["accent_usage"] = {"ok": accent_ok, "accent_shape_hits": accent_hits}
        if not accent_ok:
            qa["warnings"].append(f"accent color used in {accent_hits} shapes; keep to 1-2 focal points per slide")
        dk1, lt1 = tpl_colors.get("dk1"), tpl_colors.get("lt1")
        if dk1 and lt1:
            diff = abs(_luminance(dk1) - _luminance(lt1))
            qa["checks"]["contrast"] = {"ok": diff >= 0.35, "dk1": dk1, "lt1": lt1, "delta_luminance": round(diff, 3)}
            if diff < 0.35:
                qa["warnings"].append(f"low template contrast: dk1 {dk1} vs lt1 {lt1}")
        else:
            qa["checks"]["contrast"] = {"ok": True, "dk1": dk1, "lt1": lt1}

    qa["ok"] = not qa["fails"]
    qa["summary"] = "pass" if qa["ok"] and not qa["warnings"] else ("pass_with_warnings" if qa["ok"] else "fail")
    with open(os.path.join(args.outdir, "qa.json"), "w", encoding="utf-8") as f:
        json.dump(qa, f, ensure_ascii=False, indent=2)
    print(json.dumps(qa, ensure_ascii=False, indent=2))
    return 0 if qa["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
