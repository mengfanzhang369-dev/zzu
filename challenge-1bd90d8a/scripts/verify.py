#!/usr/bin/env python3
"""Mechanical QA for a rendered figure: text, overlaps, fonts, exports, provenance."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from figlib import MM_PER_PT, text_width_mm  # noqa: E402


def run(cmd: list[str], timeout: int = 120) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout + p.stderr
    except Exception as exc:  # noqa: BLE001
        return 1, str(exc)


def strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1]


def text_boxes(root: ET.Element) -> list[dict]:
    out = []
    for el in root.iter():
        if strip_ns(el.tag) != "text":
            continue
        s = "".join(el.itertext())
        if not s.strip():
            continue
        try:
            x = float(el.get("x", "0"))
            y = float(el.get("y", "0"))
            size = float(el.get("font-size", "3"))
        except ValueError:
            continue
        w = text_width_mm(s, size / MM_PER_PT)
        anchor = el.get("text-anchor", "start")
        x0 = x if anchor == "start" else (x - w / 2 if anchor == "middle" else x - w)
        out.append({"text": s, "x0": x0, "x1": x0 + w, "y0": y - size * 0.8, "y1": y + size * 0.25, "size": size})
    return out


def overlap(a: dict, b: dict) -> float:
    ix = max(0.0, min(a["x1"], b["x1"]) - max(a["x0"], b["x0"]))
    iy = max(0.0, min(a["y1"], b["y1"]) - max(a["y0"], b["y0"]))
    inter = ix * iy
    amin = (a["x1"] - a["x0"]) * (a["y1"] - a["y0"]) or 1e-9
    bmin = (b["x1"] - b["x0"]) * (b["y1"] - b["y0"]) or 1e-9
    return inter / min(amin, bmin)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--spec", default=None)
    ap.add_argument("--stem", default="figure")
    args = ap.parse_args()

    svg = os.path.join(args.outdir, f"{args.stem}.svg")
    pdf = os.path.join(args.outdir, f"{args.stem}.pdf")
    png = os.path.join(args.outdir, f"{args.stem}.png")
    spec_path = args.spec or os.path.join(args.outdir, f"{args.stem}_spec.json")
    qa: dict = {"ok": False, "fails": [], "warnings": [], "checks": {}}

    if not os.path.exists(svg):
        qa["fails"].append("SVG missing")
        print(json.dumps(qa, ensure_ascii=False, indent=2))
        return 1
    try:
        tree = ET.parse(svg)
        root = tree.getroot()
    except Exception as exc:  # noqa: BLE001
        qa["fails"].append(f"SVG not parseable: {exc}")
        print(json.dumps(qa, ensure_ascii=False, indent=2))
        return 1

    spec = json.load(open(spec_path, encoding="utf-8")) if os.path.exists(spec_path) else {}
    labels = [str(e.get("label", "")) for e in spec.get("entities", []) if e.get("label")]
    boxes = text_boxes(root)
    all_text = " ".join(b["text"] for b in boxes)
    all_text_compact = re.sub(r"\s+", "", all_text)

    missing = [lab for lab in labels if re.sub(r"\s+", "", lab) not in all_text_compact]
    qa["checks"]["labels_present"] = {"ok": not missing, "missing": missing}
    if missing:
        qa["fails"].append(f"labels missing from SVG text: {missing[:5]}")

    min_size = min([b["size"] for b in boxes], default=0)
    qa["checks"]["min_font_mm"] = round(min_size, 3)
    if min_size and min_size < 1.75:
        qa["warnings"].append(f"smallest text {min_size:.2f} mm is below 5 pt")

    try:
        W = float(root.get("width", "0").replace("mm", ""))
        H = float(root.get("height", "0").replace("mm", ""))
    except ValueError:
        W = H = 0
    out_of_canvas = []
    for e in spec.get("entities", []):
        try:
            x, y, w, h = float(e.get("x", 0)), float(e.get("y", 0)), float(e.get("w", 0) or 0), float(e.get("h", 0) or 0)
        except (TypeError, ValueError):
            continue
        if x < 0 or y < 0 or (W and x + w > W + 0.5) or (H and y + h > H + 0.5):
            out_of_canvas.append(e.get("id"))
    qa["checks"]["inside_canvas"] = {"ok": not out_of_canvas, "outside": out_of_canvas}
    if out_of_canvas:
        qa["warnings"].append(f"entities outside canvas: {out_of_canvas[:5]}")

    overlaps = []
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            ov = overlap(boxes[i], boxes[j])
            if ov > 0.35:
                overlaps.append({"a": boxes[i]["text"][:30], "b": boxes[j]["text"][:30], "fraction": round(ov, 2)})
    qa["checks"]["text_overlap"] = {"ok": not overlaps, "pairs": overlaps[:8]}
    if overlaps:
        qa["warnings"].append(f"{len(overlaps)} text pairs overlap; review layout")

    legend_types = {str(x.get("type")) for x in (spec.get("legend") or []) if x.get("type")}
    relation_types = {str(r.get("type", "activate")) for r in spec.get("relations", [])}
    missing_legend = sorted(relation_types - legend_types)
    qa["checks"]["legend_coverage"] = {"ok": not missing_legend, "relation_types": sorted(relation_types),
                                       "legend_types": sorted(legend_types), "missing": missing_legend}
    if missing_legend:
        qa["warnings"].append(f"relation types without legend entry: {missing_legend}")

    # every relation and entity should carry a source locator
    unsourced_relations = [f"{r.get('from')}->{r.get('to')}" for r in spec.get("relations", [])
                           if not (r.get("source") or {}).get("page") and not (r.get("source") or {}).get("quote")]
    unsourced_entities = [str(e.get("label", e.get("id"))) for e in spec.get("entities", [])
                          if not (e.get("source") or {}).get("page") and not (e.get("source") or {}).get("quote")]
    qa["checks"]["provenance"] = {"ok": not (unsourced_relations or unsourced_entities),
                                  "unsourced_relations": unsourced_relations, "unsourced_entities": unsourced_entities}
    if unsourced_relations:
        qa["fails"].append(f"relations without source locator: {unsourced_relations[:4]}")
    if unsourced_entities:
        qa["warnings"].append(f"entities without source locator: {unsourced_entities[:4]}")

    # mechanism/pathway rendering: gene italic, complex/family dashed, feedback preserved
    raw_svg = open(svg, encoding="utf-8").read()
    gene_entities = [e.get("id") for e in spec.get("entities", [])
                     if str(e.get("kind", "")).lower() == "gene" or e.get("italic")]
    complex_entities = [e.get("id") for e in spec.get("entities", [])
                        if str(e.get("kind", "")).lower() in ("complex", "family") or e.get("dash")]
    italic_missing = [g for g in gene_entities if f'id="entity-{g}"' in raw_svg and 'font-style="italic"' not in raw_svg[raw_svg.find(f'id="entity-{g}"'):raw_svg.find(f'id="entity-{g}"') + 1200]]
    dash_missing = [c for c in complex_entities if f'id="entity-{c}"' in raw_svg and "stroke-dasharray" not in raw_svg[raw_svg.find(f'id="entity-{c}"'):raw_svg.find(f'id="entity-{c}"') + 1200]]
    qa["checks"]["mechanism_rendering"] = {"ok": not italic_missing and not dash_missing,
                                           "gene_not_italic": italic_missing, "complex_not_dashed": dash_missing}
    if italic_missing:
        qa["warnings"].append(f"gene entities not italic: {italic_missing[:4]}")
    if dash_missing:
        qa["warnings"].append(f"complex/family entities not dashed: {dash_missing[:4]}")

    # apparatus / workflow route: step numbering, sources, details, dashed branch edges
    steps = spec.get("steps") or []
    if steps:
        unsourced_steps = [str(st.get("id", i + 1)) for i, st in enumerate(steps)
                           if not (st.get("source") or {}).get("page") and not (st.get("source") or {}).get("quote")
                           and not (st.get("source") or {}).get("file")]
        empty_detail = [str(st.get("id", i + 1)) for i, st in enumerate(steps) if not str(st.get("detail", "")).strip()]
        indices = [st.get("index", i + 1) for i, st in enumerate(steps)]
        seq_ok = indices == list(range(1, len(steps) + 1))
        explicit = [(st, j, e) for st in steps for j, e in enumerate(st.get("edges") or [])]
        missing_edges = [f"{st.get('id')}->{e.get('to')}" for st, j, e in explicit
                         if f'id="step-edge-{st.get("id", "")}-{j}"' not in raw_svg]
        missing_dash = [f"{st.get('id')}->{e.get('to')}" for st, j, e in explicit
                        if e.get("type") in ("transport", "feedback")
                        and f'id="step-edge-{st.get("id", "")}-{j}"' in raw_svg
                        and "stroke-dasharray" not in raw_svg[raw_svg.find(f'id="step-edge-{st.get("id", "")}-{j}"'):raw_svg.find(f'id="step-edge-{st.get("id", "")}-{j}"') + 1000]]
        qa["checks"]["route"] = {"ok": not (unsourced_steps or empty_detail or missing_dash or missing_edges) and seq_ok,
                                 "unsourced_steps": unsourced_steps, "empty_detail": empty_detail,
                                 "sequential": seq_ok, "dashed_branches_missing": missing_dash,
                                 "explicit_edges_missing": missing_edges}
        if unsourced_steps:
            qa["warnings"].append(f"route steps without source locator: {unsourced_steps[:5]}")
        if empty_detail:
            qa["warnings"].append(f"route steps without parameter detail: {empty_detail[:5]}")
        if not seq_ok:
            qa["warnings"].append(f"route step numbering not sequential 1..N: {indices}")
        if missing_dash:
            qa["warnings"].append(f"transport/feedback branches not rendered dashed: {missing_dash[:5]}")
        if missing_edges:
            qa["warnings"].append(f"explicit route edges missing from SVG: {missing_edges[:5]}")

    zones = spec.get("zones") or []
    if zones:
        required_text = []
        unsourced = []
        zone_roles = [str(z.get("role", "")) for z in zones]
        _order = ["question", "methods", "results", "conclusion"]
        present_order = [r for r in _order if r in zone_roles]
        order_ok = zone_roles == present_order
        empty_headings = [str(z.get("id", z.get("role"))) for z in zones if not str(z.get("heading", "")).strip()]
        for z in zones:
            zid = str(z.get("id", "zone"))
            if z.get("heading"):
                required_text.append(str(z["heading"]))
            zone_has_source = bool(z.get("source"))
            for b in z.get("bullets") or []:
                item = b if isinstance(b, dict) else {"text": str(b)}
                required_text.extend(str(item[k]) for k in ("title", "text") if item.get(k))
                zone_has_source = zone_has_source or bool(item.get("source"))
            for m in z.get("metrics") or []:
                required_text.extend(str(m[k]) for k in ("value", "label") if m.get(k) is not None)
                if not (m.get("source") or z.get("source")):
                    unsourced.append(f"{zid}: metric {m.get('value', '')}")
                zone_has_source = zone_has_source or bool(m.get("source"))
            chart = z.get("chart") or {}
            if chart:
                required_text.extend(str(v) for v in (chart.get("labels") or []) + (chart.get("values") or []))
                if not (chart.get("source") or z.get("source")):
                    unsourced.append(f"{zid}: mini chart")
                zone_has_source = zone_has_source or bool(chart.get("source"))
            if not zone_has_source:
                unsourced.append(f"{zid}: zone")
        missing_zone_text = [t for t in required_text if re.sub(r"\s+", "", t) not in all_text_compact]
        qa["checks"]["graphical_abstract"] = {"ok": not missing_zone_text and not unsourced and order_ok and not empty_headings,
                                               "missing_text": missing_zone_text[:8],
                                               "unsourced_items": unsourced,
                                               "zone_order_ok": order_ok, "zone_roles": zone_roles,
                                               "empty_headings": empty_headings}
        if missing_zone_text:
            qa["fails"].append(f"graphical abstract text missing: {missing_zone_text[:4]}")
        if unsourced:
            qa["warnings"].append(f"graphical abstract items without source: {unsourced[:5]}")
        if not order_ok:
            qa["warnings"].append(f"graphical abstract zone order should be question→methods→results→conclusion: {zone_roles}")
        if empty_headings:
            qa["warnings"].append(f"graphical abstract zones without heading: {empty_headings[:4]}")

    series = spec.get("series") or (spec.get("chart") or {}).get("series") or []
    chart_obj = spec.get("chart") or {}
    bad_series = []
    has_err = False
    for s in series:
        ys = s.get("y") or []
        xs = s.get("x") or chart_obj.get("x") or []
        if xs and len(xs) != len(ys):
            bad_series.append({"id": s.get("id", s.get("label")), "reason": f"x/y length {len(xs)}/{len(ys)}"})
        if any(isinstance(v, (int, float)) and (v != v or abs(v) == float("inf")) for v in ys):
            bad_series.append({"id": s.get("id", s.get("label")), "reason": "non-finite value"})
        if not (s.get("source") or {}).get("file") and not (s.get("source") or {}).get("table"):
            qa["warnings"].append(f"series {s.get('label', s.get('id'))} has no source file/table locator")
        if s.get("yerr"):
            has_err = True
    if has_err and not (chart_obj.get("error_type") or all(s.get("error_type") for s in series if s.get("yerr"))):
        qa["warnings"].append("error bars present but SD/SEM/CI type is not declared")
    qa["checks"]["error_type"] = {"ok": not has_err or bool(chart_obj.get("error_type") or any(s.get("error_type") for s in series)),
                                  "declared": chart_obj.get("error_type", "")}
    qa["checks"]["series"] = {"ok": not bad_series, "problems": bad_series}
    if bad_series:
        qa["fails"].append(f"invalid data series: {bad_series}")

    if os.path.exists(pdf):
        rc, out = run(["pdffonts", pdf])
        rows = [ln for ln in out.splitlines()[2:] if ln.strip()]
        not_embedded = [ln.split()[0] for ln in rows if len(ln.split()) > 3 and ln.split()[-5] != "yes"]
        qa["checks"]["pdf_fonts_embedded"] = {"ok": not not_embedded, "not_embedded": not_embedded}
        if not_embedded:
            qa["warnings"].append(f"fonts not embedded: {not_embedded[:3]}")
        rc, txt = run(["pdftotext", pdf, "-"])
        compact = re.sub(r"\s+", "", txt)
        missing_pdf = [lab for lab in labels if re.sub(r"\s+", "", lab) not in compact]
        qa["checks"]["pdf_text"] = {"ok": not missing_pdf, "missing": missing_pdf}
        if missing_pdf:
            qa["warnings"].append(f"text missing after PDF conversion: {missing_pdf[:3]}")
    else:
        qa["fails"].append("PDF missing")

    if os.path.exists(png):
        try:
            from PIL import Image

            im = Image.open(png)
            dpi = im.info.get("dpi", (0, 0))
            qa["checks"]["png"] = {"size": im.size, "dpi": dpi}
            if dpi and dpi[0] < 280:
                qa["warnings"].append(f"PNG dpi {dpi} below 300")
        except Exception as exc:  # noqa: BLE001
            qa["warnings"].append(f"PNG not readable: {exc}")
    else:
        qa["fails"].append("PNG missing")

    qa["ok"] = not qa["fails"]
    qa["summary"] = "pass" if qa["ok"] and not qa["warnings"] else ("pass_with_warnings" if qa["ok"] else "fail")
    with open(os.path.join(args.outdir, "qa.json"), "w", encoding="utf-8") as f:
        json.dump(qa, f, ensure_ascii=False, indent=2)
    print(json.dumps(qa, ensure_ascii=False, indent=2))
    return 0 if qa["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
