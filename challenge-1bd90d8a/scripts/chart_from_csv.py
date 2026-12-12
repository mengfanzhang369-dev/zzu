#!/usr/bin/env python3
"""Build a chart spec directly from a CSV/TSV/XLSX table.

Example:
  python3 chart_from_csv.py --table data.csv --x genotype \
      --y day14,day21 --err day14_sd,day21_sd --ylabel "Tumor volume (mm3)" \
      --out /app/work/spec.json
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys


def read_table(path: str, sheet: str = "") -> tuple[list[str], list[list[str]]]:
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        import openpyxl

        wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
        if sheet:
            if sheet in wb.sheetnames:
                ws = wb[sheet]
            elif sheet.isdigit() and 1 <= int(sheet) <= len(wb.worksheets):
                ws = wb.worksheets[int(sheet) - 1]
            else:
                raise ValueError(f"worksheet {sheet!r} not found; available: {wb.sheetnames}")
        else:
            ws = wb.worksheets[0]
        rows = [[("" if v is None else str(v)) for v in r] for r in ws.iter_rows(values_only=True)]
        rows = [r for r in rows if any(str(v).strip() for v in r)]
        if not rows:
            raise ValueError(f"worksheet {ws.title!r} is empty")
        return rows[0], rows[1:]
    if sheet:
        raise ValueError("--sheet is only valid for XLSX/XLSM workbooks")
    with open(path, encoding="utf-8-sig", newline="", errors="replace") as f:
        sample = f.read(4096)
        f.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample)
        except Exception:  # noqa: BLE001
            dialect = csv.excel
        rows = list(csv.reader(f, dialect))
    return rows[0], rows[1:]


def num(v):
    text = str(v).strip()
    if re.fullmatch(r"[-+]?\d{1,3}(?:,\d{3})+(?:\.\d+)?", text):
        text = text.replace(",", "")
    try:
        x = float(text)
        return x if x == x and abs(x) != float("inf") else None
    except Exception:  # noqa: BLE001
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", required=True)
    ap.add_argument("--sheet", default="", help="XLSX worksheet name or 1-based index")
    ap.add_argument("--x", required=True)
    ap.add_argument("--y", required=True, help="comma-separated value columns")
    ap.add_argument("--err", default="", help="comma-separated error columns, same order as --y")
    ap.add_argument("--kind", default="bar", choices=["bar", "grouped_bar", "line", "scatter"])
    ap.add_argument("--xlabel", default="")
    ap.add_argument("--ylabel", default="")
    ap.add_argument("--out", default="/app/work/spec.json")
    args = ap.parse_args()

    header, rows = read_table(args.table, args.sheet)
    idx = {h.strip(): i for i, h in enumerate(header)}
    if args.x not in idx:
        print(json.dumps({"error": f"x column {args.x} not in {header}"}, ensure_ascii=False))
        return 2
    ys = [c.strip() for c in args.y.split(",") if c.strip()]
    es = [c.strip() for c in args.err.split(",") if c.strip()] if args.err else []
    for c in ys + es:
        if c not in idx:
            print(json.dumps({"error": f"column {c} not in {header}"}, ensure_ascii=False))
            return 2

    xvals = [r[idx[args.x]].strip() if idx[args.x] < len(r) else "" for r in rows]
    series = []
    for k, col in enumerate(ys):
        y = [num(r[idx[col]]) if idx[col] < len(r) else None for r in rows]
        s = {"id": f"s{k+1}", "label": col, "x": xvals, "y": y,
             "source": {"file": os.path.basename(args.table), "columns": [args.x, col], "rows": f"2-{len(rows)+1}"}}
        if k < len(es) and es[k]:
            s["yerr"] = [num(r[idx[es[k]]]) if idx[es[k]] < len(r) else None for r in rows]
            s["source"]["columns"].append(es[k])
        series.append(s)
    spec = {
        "schema": "scifig/1.0",
        "figure_type": "data_chart",
        "canvas": {"width_mm": 140, "height_mm": 90, "dpi": 600},
        "style": {"font_size_pt": 8},
        "chart": {
            "kind": args.kind,
            "x": xvals,
            "xlabel": args.xlabel or args.x,
            "ylabel": args.ylabel,
            "series": series,
            "value_labels": len(rows) <= 12,
            "legend": len(series) > 1,
        },
        "caption": "",
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False, indent=2)
    print(json.dumps({"spec": args.out, "rows": len(rows), "series": [s["label"] for s in series],
                      "x": xvals[:8], "y_head": [s["y"][:5] for s in series]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
