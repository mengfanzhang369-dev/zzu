#!/usr/bin/env python3
"""One-command table -> chart spec -> SVG/PDF/PNG + QA + result.json.

Auto-detects the x column, value columns and error columns, then delegates to
render.py, verify.py and finalize.py.

  python3 build_chart.py --table /input/data.csv --work /app/work --outdir /app/output
  python3 build_chart.py --table data.xlsx --x genotype --y day14,day21 \
      --kind grouped_bar --ylabel "Tumor volume (mm3)" --work /app/work --outdir /app/output
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from chart_from_csv import num, read_table  # noqa: E402

ERR_RE = re.compile(r"(^|_)(sd|sem|se|std|err|error|ci)(_|$)|\(?\s*(sd|sem|se|std|err|error|ci)\s*\)?$", re.I)

ERR_TYPE = {
    "sd": "SD", "std": "SD", "err": "SD", "error": "SD",
    "sem": "SEM", "se": "SEM",
    "ci": "CI",
}


def numeric_ratio(values: list[str]) -> float:
    vals = [v for v in values if str(v).strip() != ""]
    if not vals:
        return 0.0
    return sum(1 for v in vals if num(v) is not None) / len(vals)


def unit_of(name: str) -> str:
    m = re.search(r"[\(\[]([^\)\]]+)[\)\]]", name)
    return m.group(1).strip() if m else ""


def strip_unit(name: str) -> str:
    return re.sub(r"\s*[\(\[]([^\)\]]+)[\)\]]\s*$", "", name).strip()


def is_err(name: str) -> bool:
    return bool(ERR_RE.search(name))


def err_type_of(name: str) -> str:
    m = re.search(r"(^|_)(sd|sem|se|std|err|error|ci)(_|$)|\(?\s*(sd|sem|se|std|err|error|ci)\s*\)?$", str(name), re.I)
    if not m:
        return ""
    key = (m.group(2) or m.group(4) or "").lower()
    return ERR_TYPE.get(key, "")


def build_spec(header, rows, args) -> dict:
    idx = {h.strip(): i for i, h in enumerate(header)}
    cols = [h.strip() for h in header]
    ratios = {c: numeric_ratio([r[idx[c]] if idx[c] < len(r) else "" for r in rows]) for c in cols}
    numeric = [c for c in cols if ratios[c] >= 0.6]
    if not numeric:
        raise ValueError(f"no numeric columns found in {cols}")

    x = args.x or next((c for c in cols if ratios[c] < 0.6), numeric[0])
    if x not in idx:
        raise ValueError(f"x column {x} not in {cols}")

    err_cols = [c for c in numeric if is_err(c)]
    if args.err:
        err_cols = [c.strip() for c in args.err.split(",") if c.strip()]
    y_cols = [c.strip() for c in args.y.split(",") if c.strip()] if args.y else [
        c for c in numeric if c != x and c not in err_cols
    ]
    if not y_cols:
        raise ValueError("no value columns left after excluding x and error columns")
    for c in y_cols + err_cols:
        if c not in idx:
            raise ValueError(f"column {c} not in {cols}")

    xvals = [r[idx[x]].strip() if idx[x] < len(r) else "" for r in rows]
    series = []
    for k, col in enumerate(y_cols):
        y = [num(r[idx[col]]) if idx[col] < len(r) else None for r in rows]
        s = {
            "id": f"s{k+1}",
            "label": strip_unit(col),
            "x": xvals,
            "y": y,
            "source": {"file": os.path.basename(args.table), "columns": [x, col], "rows": f"2-{len(rows)+1}"},
        }
        ecol = None
        if k < len(err_cols) and args.err:
            ecol = err_cols[k]
        else:
            base = strip_unit(col)
            candidates = []
            for suffix in ("_sd", "_sem", "_se", "_std", "_err", "_ci",
                           " (sd)", " (sem)", " (se)", " (std)", " (ci)", " (err)",
                           f"_{col}_sd", f"_{col}_sem", f"_{col}_err"):
                candidates.append(f"{base}{suffix}")
            candidates += [f"{base} (SD)", f"{base} (SEM)", f"{base} (SE)", f"{base} (CI)"]
            for cand in candidates:
                if cand in idx:
                    ecol = cand
                    break
        if ecol:
            s["yerr"] = [num(r[idx[ecol]]) if idx[ecol] < len(r) else None for r in rows]
            if ecol not in s["source"]["columns"]:
                s["source"]["columns"].append(ecol)
            s["error_type"] = err_type_of(ecol)
        series.append(s)

    units = sorted({unit_of(c) for c in y_cols if unit_of(c)})
    ylabel = args.ylabel or (units[0] if len(units) == 1 else "")
    kind = args.kind
    if not kind:
        x_numeric = ratios[x] >= 0.6 and len(set(xvals)) >= 3
        kind = "line" if x_numeric else ("grouped_bar" if len(series) > 1 else "bar")

    width = args.width or (170 if len(xvals) > 8 else 140)
    height = args.height or (100 if len(series) > 3 else 90)
    chart = {
        "kind": kind,
        "x": xvals,
        "xlabel": args.xlabel or x,
        "ylabel": ylabel,
        "series": series,
        "legend": len(series) > 1,
        "value_labels": len(series) == 1 and len(xvals) <= 10,
    }
    if args.error_type:
        chart["error_type"] = args.error_type
    else:
        detected = {s.get("error_type") for s in series if s.get("error_type")}
        if len(detected) == 1:
            chart["error_type"] = detected.pop()
        elif detected:
            chart["error_type"] = "/".join(sorted(detected))
    if args.significance:
        chart["significance"] = json.loads(args.significance)
    caption = args.caption
    if not caption:
        caption = f"{ylabel or 'Value'} by {args.xlabel or x}"
        if chart.get("error_type"):
            caption += f"; error bars, {chart['error_type']}"
    return {
        "schema": "scifig/1.0",
        "figure_type": "data_chart",
        "canvas": {"width_mm": width, "height_mm": height, "dpi": int(args.dpi)},
        "style": {"font_size_pt": float(args.font_size), "font_family": "Noto Sans CJK SC"},
        "chart": chart,
        "title": args.title or "",
        "caption": caption,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", required=True)
    ap.add_argument("--sheet", default="", help="XLSX worksheet name or 1-based index")
    ap.add_argument("--x", default="")
    ap.add_argument("--y", default="")
    ap.add_argument("--err", default="")
    ap.add_argument("--kind", default="", choices=["", "bar", "grouped_bar", "line", "scatter"])
    ap.add_argument("--xlabel", default="")
    ap.add_argument("--ylabel", default="")
    ap.add_argument("--title", default="")
    ap.add_argument("--caption", default="")
    ap.add_argument("--error-type", default="", choices=["", "SD", "SEM", "SE", "CI"])
    ap.add_argument("--significance", default="", help='JSON list, e.g. [{"from":0,"to":1,"label":"**"}]')
    ap.add_argument("--width", type=float, default=0)
    ap.add_argument("--height", type=float, default=0)
    ap.add_argument("--font-size", type=float, default=8)
    ap.add_argument("--dpi", type=int, default=600)
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--stem", default="figure")
    ap.add_argument("--no-render", action="store_true")
    args = ap.parse_args()

    os.makedirs(args.work, exist_ok=True)
    os.makedirs(args.outdir, exist_ok=True)
    header, rows = read_table(args.table, args.sheet)
    spec = build_spec(header, rows, args)
    missing = []
    for s in spec["chart"]["series"]:
        for i, v in enumerate(s.get("y") or []):
            if v is None:
                missing.append(f"{s.get('label')}: row {i + 2}")
    if missing:
        spec["warnings"] = [f"missing or non-numeric values left empty: {', '.join(missing[:12])}"]
    spec_path = os.path.join(args.work, "spec.json")
    with open(spec_path, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False, indent=2)
    print(json.dumps({"spec": spec_path, "rows": len(rows), "kind": spec["chart"]["kind"],
                      "x": spec["chart"]["xlabel"], "series": [s["label"] for s in spec["chart"]["series"]],
                      "errors": [bool(s.get("yerr")) for s in spec["chart"]["series"]]}, ensure_ascii=False))
    if args.no_render:
        return 0

    if args.case and os.path.exists(args.case):
        with open(args.case, encoding="utf-8") as f:
            case = json.load(f)
        with open(os.path.join(args.work, "case.json"), "w", encoding="utf-8") as f:
            json.dump(case, f, ensure_ascii=False, indent=2)

    steps = [
        [sys.executable, os.path.join(HERE, "render.py"), spec_path, "--outdir", args.outdir, "--stem", args.stem],
        [sys.executable, os.path.join(HERE, "verify.py"), "--outdir", args.outdir, "--spec", spec_path],
        [sys.executable, os.path.join(HERE, "finalize.py"), "--work", args.work, "--outdir", args.outdir, "--stem", args.stem],
    ]
    for cmd in steps:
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
