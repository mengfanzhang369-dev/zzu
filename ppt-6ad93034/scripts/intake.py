#!/usr/bin/env python3
"""Case intake: read /input/case.json, inventory materials, extract source text.

Everything is written under /app/work so the agent can inspect the real files
rather than guessing from labels.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import subprocess
import zipfile
from pathlib import Path

TEXT_EXT = {".pdf", ".csv", ".tsv", ".txt", ".md", ".docx", ".pptx", ".xlsx", ".json", ".yaml", ".yml"}
IMG_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".svg", ".webp"}


def pdf_text(path: Path, max_pages: int = 60) -> list[str]:
    try:
        from pypdf import PdfReader
    except Exception:
        return ["[pypdf unavailable]"]
    try:
        reader = PdfReader(str(path))
        out = []
        for i, page in enumerate(reader.pages[:max_pages]):
            try:
                out.append(f"\n## {path.name} — page {i+1}\n" + (page.extract_text() or ""))
            except Exception as exc:  # noqa: BLE001
                out.append(f"\n## {path.name} — page {i+1}\n[text extraction failed: {exc}]")
        return out
    except Exception as exc:  # noqa: BLE001
        return [f"[PDF read failed: {exc}]"]


def docx_text(path: Path) -> str:
    try:
        import docx

        d = docx.Document(str(path))
        parts = [p.text for p in d.paragraphs if p.text.strip()]
        for ti, table in enumerate(d.tables):
            parts.append(f"[table {ti+1}]")
            for row in table.rows:
                parts.append(" | ".join(c.text.strip() for c in row.cells))
        return "\n".join(parts)
    except Exception as exc:  # noqa: BLE001
        return f"[docx read failed: {exc}]"


def pptx_text(path: Path) -> str:
    try:
        with zipfile.ZipFile(path) as z:
            slides = sorted([n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)],
                            key=lambda s: int(re.search(r"(\d+)", s).group(1)))
            out = []
            for s in slides:
                xml = z.read(s).decode("utf-8", "replace")
                texts = re.findall(r"<a:t>(.*?)</a:t>", xml, re.S)
                out.append(f"## slide {re.search(r'(\\d+)', s).group(1)}\n" + "\n".join(texts))
            return "\n\n".join(out)
    except Exception as exc:  # noqa: BLE001
        return f"[pptx read failed: {exc}]"


def xlsx_text(path: Path, max_rows: int = 40) -> str:
    try:
        import openpyxl

        wb = openpyxl.load_workbook(str(path), data_only=True, read_only=True)
        out = []
        for ws in wb.worksheets[:8]:
            out.append(f"## sheet: {ws.title} ({ws.max_row}x{ws.max_column})")
            for i, row in enumerate(ws.iter_rows(values_only=True)):
                if i >= max_rows:
                    out.append("...")
                    break
                out.append(" | ".join("" if v is None else str(v) for v in row))
        return "\n".join(out)
    except Exception as exc:  # noqa: BLE001
        return f"[xlsx read failed: {exc}]"


def csv_text(path: Path, max_rows: int = 40) -> str:
    try:
        with open(path, encoding="utf-8-sig", newline="", errors="replace") as f:
            sample = f.read(4096)
            f.seek(0)
            try:
                dialect = csv.Sniffer().sniff(sample)
            except Exception:  # noqa: BLE001
                dialect = csv.excel
            rows = list(csv.reader(f, dialect))
        out = [f"## {path.name}: {len(rows)} rows"]
        for r in rows[:max_rows]:
            out.append(" | ".join(r))
        if len(rows) > max_rows:
            out.append("...")
        return "\n".join(out)
    except Exception as exc:  # noqa: BLE001
        return f"[csv read failed: {exc}]"


def walk_paths(obj, base: Path) -> list[str]:
    found: list[str] = []

    def visit(v):
        if isinstance(v, str):
            if len(v) < 500 and re.search(r"\.(pdf|csv|tsv|txt|md|docx|pptx|xlsx|json|png|jpe?g|tiff?|svg)$", v, re.I):
                p = Path(v)
                if not p.is_absolute():
                    p = base / v
                if p.exists():
                    found.append(str(p))
        elif isinstance(v, dict):
            for x in v.values():
                visit(x)
        elif isinstance(v, list):
            for x in v:
                visit(x)

    visit(obj)
    return list(dict.fromkeys(found))


def template_info(path: Path, work: Path) -> dict:
    info = {"path": str(path), "colors": {}, "fonts": {}, "slide_size_in": None, "slide_count": None, "previews": []}
    try:
        with zipfile.ZipFile(path) as z:
            theme = z.read("ppt/theme/theme1.xml").decode("utf-8", "replace")
            for key in ("dk1", "lt1", "dk2", "lt2", "accent1", "accent2", "accent3", "accent4", "accent5", "accent6"):
                m = re.search(rf'<a:{key}>.*?<a:srgbClr val="([0-9A-Fa-f]{{6}})"', theme, re.S)
                if m:
                    info["colors"][key] = m.group(1).upper()
            m = re.search(r'<a:majorFont>.*?<a:latin typeface="([^"]+)"', theme, re.S)
            if m:
                info["fonts"]["latin"] = m.group(1)
            m = re.search(r'<a:majorFont>.*?<a:ea typeface="([^"]+)"', theme, re.S)
            if m:
                info["fonts"]["ea"] = m.group(1)
            pres = z.read("ppt/presentation.xml").decode("utf-8", "replace")
            m = re.search(r'<p:sldSz[^>]*cx="(\d+)"[^>]*cy="(\d+)"', pres)
            if m:
                info["slide_size_in"] = [int(m.group(1)) / 914400, int(m.group(2)) / 914400]
            info["slide_count"] = len([n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)])
    except Exception as exc:  # noqa: BLE001
        info["error"] = str(exc)
    try:
        out = work / "template_render"
        out.mkdir(exist_ok=True)
        subprocess.run(["soffice", f"-env:UserInstallation=file:///tmp/lo_{os.getpid()}", "--headless", "--convert-to", "pdf", "--outdir", str(out), str(path)],
                       capture_output=True, timeout=180)
        pdf = out / (path.stem + ".pdf")
        if pdf.exists():
            subprocess.run(["pdftoppm", "-f", "1", "-l", "4", "-r", "90", "-png", str(pdf), str(out / "tpl")],
                           capture_output=True, timeout=120)
            info["previews"] = sorted(str(p) for p in out.glob("tpl-*.png"))
    except Exception:  # noqa: BLE001
        pass
    (work / "template.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    return info


def render_pages(path: Path, work: Path, limit: int = 8) -> list[str]:
    prefix = work / f"page_{path.stem}"
    try:
        subprocess.run(
            ["pdftoppm", "-f", "1", "-l", str(limit), "-r", "110", "-png", str(path), str(prefix)],
            capture_output=True, timeout=120,
        )
        return sorted(str(p) for p in work.glob(f"page_{path.stem}-*.png"))
    except Exception:  # noqa: BLE001
        return []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()

    inp = Path(args.input)
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    case_path = inp / "case.json"
    case = {}
    if case_path.exists():
        try:
            case = json.loads(case_path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            case = {"_parse_error": str(exc), "_raw": case_path.read_text(encoding="utf-8", errors="replace")[:4000]}
    if not isinstance(case, dict):
        case = {"case_value": case}

    materials = []
    for p in sorted(inp.rglob("*")):
        if p.is_file() and p.name != "case.json":
            materials.append(p)
    linked = walk_paths(case, inp)
    for lp in linked:
        p = Path(lp)
        if p not in materials:
            materials.append(p)

    inventory = []
    text_chunks: list[str] = []
    for p in materials:
        ext = p.suffix.lower()
        item = {"path": str(p), "name": p.name, "ext": ext, "bytes": p.stat().st_size if p.exists() else None}
        if ext == ".pdf":
            chunks = pdf_text(p)
            text_chunks.extend(chunks)
            item["pages"] = len(chunks)
            item["previews"] = render_pages(p, work)
        elif ext == ".docx":
            text_chunks.append(f"\n## {p.name}\n" + docx_text(p))
        elif ext in (".pptx", ".potx"):
            text_chunks.append(f"\n## {p.name}\n" + pptx_text(p))
            item["template"] = template_info(p, work)
        elif ext == ".xlsx":
            text_chunks.append(f"\n## {p.name}\n" + xlsx_text(p))
        elif ext in (".csv", ".tsv"):
            text_chunks.append("\n" + csv_text(p))
        elif ext in (".txt", ".md"):
            text_chunks.append(f"\n## {p.name}\n" + p.read_text(encoding="utf-8", errors="replace")[:100000])
        elif ext in IMG_EXT:
            item["image"] = True
        inventory.append(item)

    # case metadata that matters to the contract
    contract = case.get("output_contract") or case.get("outputs") or case.get("deliverables")
    case_id = case.get("case_id") or case.get("id") or case.get("caseId")
    summary = {
        "case_id": case_id,
        "input_dir": str(inp),
        "work_dir": str(work),
        "materials": inventory,
        "output_contract": contract,
        "case_keys": sorted(case.keys()) if isinstance(case, dict) else [],
        "task_text": {k: case[k] for k in ("task", "instruction", "prompt", "question", "title") if isinstance(case, dict) and k in case},
    }
    (work / "intake.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    (work / "case.json").write_text(json.dumps(case, ensure_ascii=False, indent=2), encoding="utf-8")
    (work / "source_text.md").write_text("\n".join(text_chunks) or "[no extractable text materials]", encoding="utf-8")

    print(json.dumps({
        "case_id": case_id,
        "materials": [{"name": m["name"], "ext": m["ext"], "previews": len(m.get("previews", []))} for m in inventory],
        "contract": contract,
        "source_text_chars": sum(len(c) for c in text_chunks),
        "source_text": str(work / "source_text.md"),
        "intake": str(work / "intake.json"),
    }, ensure_ascii=False, indent=2)[:6000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
