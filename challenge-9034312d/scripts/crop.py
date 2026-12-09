#!/usr/bin/env python3
"""Crop a figure panel from a PDF page at print resolution."""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--page", type=int, required=True, help="1-based page number")
    ap.add_argument("--box", default="0,0,1,1", help="left,top,right,bottom as fractions of the page")
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    try:
        l, t, r, b = [float(x) for x in args.box.split(",")]
    except Exception:
        print("box must be left,top,right,bottom fractions, e.g. 0.08,0.12,0.92,0.55", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory() as td:
        prefix = os.path.join(td, "page")
        cmd = ["pdftoppm", "-f", str(args.page), "-l", str(args.page), "-r", str(args.dpi), "-png", "-singlefile", args.pdf, prefix]
        p = subprocess.run(cmd, capture_output=True, text=True)
        src = prefix + ".png"
        if p.returncode != 0 or not os.path.exists(src):
            print(json_error(p.stderr[-500:]))
            return 1
        try:
            from PIL import Image
        except Exception as exc:  # noqa: BLE001
            print(json_error(f"Pillow unavailable: {exc}"))
            return 1
        im = Image.open(src)
        W, H = im.size
        box = (max(0, int(l * W)), max(0, int(t * H)), min(W, int(r * W)), min(H, int(b * H)))
        if box[2] <= box[0] or box[3] <= box[1]:
            print(json_error("empty crop box"))
            return 1
        crop = im.crop(box)
        os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
        crop.save(args.out)
        print(f'{{"out": "{args.out}", "width": {crop.width}, "height": {crop.height}, "dpi": {args.dpi}, "page": {args.page}, "box": "{args.box}"}}')
    return 0


def json_error(msg: str) -> str:
    import json

    return json.dumps({"error": msg}, ensure_ascii=False)


if __name__ == "__main__":
    raise SystemExit(main())
