"""Build an academic deck from a JSON slide plan with fit-aware text layout."""
from __future__ import annotations

import math
import os
import re
from typing import Any

try:
    from PIL import Image, ImageFont
except Exception:  # noqa: BLE001
    Image = None
    ImageFont = None

from pptxlib import Deck, Paragraph, Slide

FONT_PATH = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
_font_cache: dict[int, Any] = {}


def text_w_in(text: str, pt: float) -> float:
    px = max(6, int(round(pt * 96 / 72)))
    f = _font_cache.get(px)
    if f is None and ImageFont is not None:
        try:
            f = ImageFont.truetype(FONT_PATH, px)
        except Exception:  # noqa: BLE001
            return len(text) * pt * 0.55 / 72
        _font_cache[px] = f
    return f.getlength(text) / 96.0


def wrap(text: str, width_in: float, pt: float) -> list[str]:
    out = []
    for para in str(text).split("\n"):
        line = ""
        for ch in para:
            if line and text_w_in(line + ch, pt) > width_in:
                out.append(line)
                line = ch
            else:
                line += ch
        out.append(line)
    return out or [""]


def n_lines(text: str, width_in: float, pt: float) -> int:
    return len(wrap(text, width_in, pt))


def hexc(s: str | None, default: str) -> str:
    s = (s or "").strip().lstrip("#")
    return s.upper() if re.fullmatch(r"[0-9A-Fa-f]{6}", s) else default


def luminance(hex_color: str) -> float:
    h = hexc(hex_color, "FFFFFF")
    try:
        r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    except Exception:  # noqa: BLE001
        return 1.0
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


class DeckPlan:
    def __init__(self, spec: dict[str, Any], base_dir: str = "."):
        self.spec = spec
        self.base = base_dir
        meta = spec.get("meta", {}) or {}
        self.title = meta.get("title") or spec.get("title") or "Academic presentation"
        self.authors = meta.get("authors", "")
        self.venue = meta.get("venue", "")
        theme = spec.get("theme", {}) or {}
        self.colors = {
            "accent1": hexc(theme.get("primary"), "2F4B6E"),
            "accent2": hexc(theme.get("accent"), "C0504D"),
            "accent3": hexc(theme.get("accent2"), "4F81BD"),
            "lt2": hexc(theme.get("light"), "EAF1FB"),
            "dk1": hexc(theme.get("text"), "1A1A1A"),
            "bg": hexc(theme.get("background"), "FFFFFF"),
        }
        self.font_body = theme.get("font", "Noto Sans CJK SC")
        self.base_size = float(theme.get("body_size", 17))
        self.title_size = float(theme.get("title_size", 28))
        self.template = None
        t = spec.get("template") or meta.get("template")
        if t:
            p = t if os.path.isabs(t) else os.path.join(base_dir, t)
            if os.path.exists(p):
                self.template = p
        self.deck: Deck | None = None
        self.warnings: list[str] = []
        self.slide_log: list[dict] = []

    def image(self, p: str | None) -> str | None:
        if not p:
            return None
        q = p if os.path.isabs(p) else os.path.join(self.base, p)
        return q if os.path.exists(q) else None

    GRADE_COLORS = {"fact": "2E7D32", "direct": "2E7D32",
                    "inference": "B26A00", "indirect": "B26A00",
                    "uncertain": "B00020", "conflicting": "B00020"}
    GRADE_LABELS = {"fact": "FACT", "direct": "DIRECT",
                    "inference": "INFERENCE", "indirect": "INDIRECT",
                    "uncertain": "UNCERTAIN", "conflicting": "CONFLICTING"}

    # ---------- primitives ----------
    def _header(self, s: Slide, title: str, kicker: str = "", grade: str = "") -> None:
        d = self.deck
        d.rect(s, 0, 0, d.W, 0.06, self.colors["accent1"])
        if kicker:
            d.textbox(s, 0.55, 0.22, d.W - 1.1, 0.3, [Paragraph(kicker.upper(), 10.5, True, self.colors["accent2"])])
            y = 0.48
        else:
            y = 0.3
        size = self.title_size
        while size > 19 and text_w_in(title, size) > d.W - 1.2:
            size -= 1
        d.textbox(s, 0.55, y, d.W - 1.1, 0.85, [Paragraph(title, size, True, self.colors["dk1"])])
        if grade in self.GRADE_COLORS:
            gcol = self.GRADE_COLORS[grade]
            d.textbox(s, d.W - 1.55, 0.28, 1.0, 0.3, [Paragraph(self.GRADE_LABELS[grade], 10.5, True, gcol, align="r")])

    def _footer(self, s: Slide, n: int) -> None:
        d = self.deck
        muted = "CCCCCC" if luminance(self.colors.get("bg", "FFFFFF")) < 0.35 else "777777"
        d.textbox(s, 0.55, d.H - 0.38, d.W - 1.6, 0.25,
                  [Paragraph(self.venue or self.title, 9, False, muted)])
        d.textbox(s, d.W - 0.75, d.H - 0.38, 0.4, 0.25,
                  [Paragraph(str(n), 9, False, muted, align="r")])

    def _background(self, s: Slide) -> None:
        self.deck.rect(s, 0, 0, self.deck.W, self.deck.H, self.colors.get("bg", "FFFFFF"))

    def _bullets(self, s: Slide, bullets: list, x, y, w, h, size: float) -> float:
        d = self.deck
        paras = []
        nested_color = "D6DCE5" if luminance(self.colors.get("bg", "FFFFFF")) < 0.35 else "444444"
        for b in bullets:
            if isinstance(b, str):
                b = {"text": b}
            txt = str(b.get("text", ""))
            lvl = int(b.get("level", 0))
            bold = bool(b.get("bold", False))
            ps = size - (1.5 if lvl else 0)
            paras.append(Paragraph(txt, ps, bold, self.colors["dk1"] if lvl == 0 else nested_color, bullet=True, level=lvl, space_after=8 - lvl * 2))
        est = sum(n_lines(str(b.get("text", b) if isinstance(b, dict) else b), w - 0.35, size) for b in bullets) * size * 1.35 / 72
        d.textbox(s, x, y, w, h, paras, anchor=("ctr" if est < h * 0.8 else "t"))
        return sum(n_lines(str(b.get("text", b) if isinstance(b, dict) else b), w - 0.35, size - 1) for b in bullets) * size * 1.35 / 72

    def _fit_size(self, bullets: list, w: float, h: float, size: float) -> tuple[float, bool]:
        for s in [size, size - 1, size - 2, size - 3, size - 4, 12]:
            lines = sum(n_lines(str(b.get("text", b) if isinstance(b, dict) else b), w - 0.35, s) for b in bullets)
            if lines * s * 1.28 / 72 <= h:
                return s, True
        return 12, False

    def _split_bullets(self, bullets: list, w: float, h: float, size: float) -> list[list]:
        cap_lines = max(3, int(h / (size * 1.3 / 72)))
        chunks, cur, used = [], [], 0
        for b in bullets:
            t = str(b.get("text", b) if isinstance(b, dict) else b)
            ln = n_lines(t, w - 0.35, size)
            if cur and used + ln > cap_lines:
                chunks.append(cur)
                cur, used = [], 0
            cur.append(b)
            used += ln
        if cur:
            chunks.append(cur)
        return chunks or [bullets]

    # ---------- layouts ----------
    def add_title(self) -> None:
        d, s = self.deck, Slide()
        d.rect(s, 0, 0, d.W, d.H, self.colors["accent1"])
        d.rect(s, 0.55, 1.55, 0.08, 2.1, self.colors["accent2"])
        d.textbox(s, 0.85, 1.45, d.W - 1.7, 1.7, [Paragraph(self.title, 36, True, "FFFFFF")])
        if self.authors:
            d.textbox(s, 0.87, 3.35, d.W - 1.7, 0.7, [Paragraph(self.authors, 17, False, "E8EEF6")])
        if self.venue:
            d.textbox(s, 0.87, 4.05, d.W - 1.7, 0.5, [Paragraph(self.venue, 13, False, "C9D6E6")])
        d.slides.append(s)
        self.slide_log.append({"layout": "title", "title": self.title})

    def add_section(self, title: str, num: int) -> None:
        d, s = self.deck, Slide()
        self._background(s)
        d.rect(s, 0, 0, 0.22, d.H, self.colors["accent1"])
        d.textbox(s, 0.9, 2.2, 1.4, 1.2, [Paragraph(f"{num:02d}", 54, True, self.colors["accent2"])])
        d.textbox(s, 2.25, 2.35, d.W - 2.8, 1.2, [Paragraph(title, 30, True, self.colors["dk1"])])
        d.slides.append(s)
        self.slide_log.append({"layout": "section", "title": title})

    def add_bullets(self, slide_spec: dict) -> None:
        d = self.deck
        title = str(slide_spec.get("title", ""))
        bullets = slide_spec.get("bullets") or []
        takeaway = slide_spec.get("takeaway")
        body_top = 1.35
        body_h = d.H - body_top - (0.95 if takeaway else 0.55)
        size = float(slide_spec.get("size", self.base_size))
        size, ok = self._fit_size(bullets, d.W - 1.2, body_h, size)
        if not ok:
            for i, chunk in enumerate(self._split_bullets(bullets, d.W - 1.2, body_h, size)):
                s = Slide()
                self._background(s)
                self._header(s, title + (" (cont.)" if i else ""), slide_spec.get("kicker", ""), slide_spec.get("grade", ""))
                self._bullets(s, chunk, 0.62, body_top, d.W - 1.2, body_h, size)
                self._footer(s, len(self.deck.slides) + 1)
                d.slides.append(s)
                self.slide_log.append({"layout": "bullets", "title": title, "split": i})
            return
        s = Slide()
        self._background(s)
        self._header(s, title, slide_spec.get("kicker", ""), slide_spec.get("grade", ""))
        self._bullets(s, bullets, 0.62, body_top, d.W - 1.2, body_h, size)
        if takeaway:
            d.rect(s, 0.55, d.H - 1.02, d.W - 1.1, 0.62, self.colors["lt2"])
            d.rect(s, 0.55, d.H - 1.02, 0.06, 0.62, self.colors["accent2"])
            d.textbox(s, 0.75, d.H - 0.98, d.W - 1.35, 0.52, [Paragraph(takeaway, 13, True, self.colors["accent1"])], anchor="ctr")
        self._footer(s, len(d.slides) + 1)
        d.slides.append(s)
        self.slide_log.append({"layout": "bullets", "title": title, "size": size})

    def add_figure(self, sp: dict) -> None:
        d = self.deck
        title = str(sp.get("title", ""))
        s = Slide()
        self._background(s)
        self._header(s, title, sp.get("kicker", ""), sp.get("grade", ""))
        img = self.image(sp.get("figure"))
        bullets = sp.get("bullets") or []
        caption = sp.get("caption", "")
        top = 1.35
        bottom = d.H - (1.15 if caption else 0.55)
        if img:
            if bullets:
                iw, ih = d.W * 0.58, bottom - top
                self._place_image(s, img, 0.55, top, iw, ih)
                self._bullets(s, bullets, 0.55 + iw + 0.25, top + 0.05, d.W - 1.1 - iw - 0.25, ih, float(sp.get("size", self.base_size - 2)))
            else:
                iw, ih = d.W - 1.1, bottom - top
                self._place_image(s, img, 0.55, top, iw, ih)
        else:
            self.warnings.append(f"figure missing for slide: {title}")
            if bullets:
                self._bullets(s, bullets, 0.62, top, d.W - 1.2, bottom - top, float(sp.get("size", self.base_size)))
        if caption:
            caption_color = "D6DCE5" if luminance(self.colors.get("bg", "FFFFFF")) < 0.35 else "555555"
            d.textbox(s, 0.62, d.H - 1.02, d.W - 1.2, 0.55, [Paragraph(caption, 11, False, caption_color, italic=True)])
        self._footer(s, len(d.slides) + 1)
        d.slides.append(s)
        self.slide_log.append({"layout": "figure", "title": title, "image": bool(img)})

    def _place_image(self, s: Slide, path: str, x, y, w, h) -> None:
        try:
            im = Image.open(path) if Image is not None else None
            ar = im.width / im.height if im is not None else 16 / 9
        except Exception:  # noqa: BLE001
            ar = 16 / 9
        if w / h > ar:
            nw, nh = h * ar, h
        else:
            nw, nh = w, w / ar
        self.deck.picture(s, path, x + (w - nw) / 2, y + (h - nh) / 2, nw, nh)

    def add_two_col(self, sp: dict) -> None:
        d = self.deck
        s = Slide()
        self._background(s)
        title = str(sp.get("title", ""))
        self._header(s, title, sp.get("kicker", ""), sp.get("grade", ""))
        top, h = 1.35, d.H - 1.85
        left = sp.get("left") or {}
        right = sp.get("right") or {}
        lw = d.W * 0.47
        self._bullets(s, left.get("bullets") or [], 0.6, top, lw, h, float(sp.get("size", self.base_size - 1)))
        rx = 0.6 + lw + 0.3
        rw = d.W - rx - 0.55
        img = self.image(right.get("figure"))
        if img:
            self._place_image(s, img, rx, top, rw, h)
        else:
            self._bullets(s, right.get("bullets") or [], rx, top, rw, h, float(sp.get("size", self.base_size - 1)))
        self._footer(s, len(d.slides) + 1)
        d.slides.append(s)
        self.slide_log.append({"layout": "two_col", "title": title})

    def add_table(self, sp: dict) -> None:
        d = self.deck
        s = Slide()
        self._background(s)
        title = str(sp.get("title", ""))
        self._header(s, title, sp.get("kicker", ""), sp.get("grade", ""))
        tab = sp.get("table") or {}
        header = [str(x) for x in tab.get("header", [])]
        rows = [[str(c) for c in r] for r in tab.get("rows", [])]
        rows = rows[:10]
        n = len(rows) + 1
        h = min(d.H - 2.0, 0.45 * n)
        d.table(s, 0.6, 1.45, d.W - 1.2, h, header, rows, size=float(sp.get("size", 12)))
        if sp.get("takeaway"):
            d.textbox(s, 0.6, 1.55 + h, d.W - 1.2, 0.5, [Paragraph(sp["takeaway"], 13, True, self.colors["accent1"])])
        self._footer(s, len(d.slides) + 1)
        d.slides.append(s)
        self.slide_log.append({"layout": "table", "title": title, "rows": len(rows)})

    def add_evidence_map(self, sp: dict) -> None:
        d = self.deck
        s = Slide()
        self._background(s)
        title = str(sp.get("title", "Evidence map"))
        self._header(s, title, sp.get("kicker", "Evidence map"), sp.get("grade", ""))
        claims = sp.get("claims") or []
        claims = claims[:6]
        header = ["Claim", "Evidence", "Strength"]
        rows = [[str(c.get("claim", "")), str(c.get("evidence", "")), str(c.get("strength", "")).lower()]
                for c in claims]
        strength_colors = {2: {k: v for k, v in self.GRADE_COLORS.items() if k in ("direct", "indirect", "conflicting")}}
        n = len(rows) + 1
        h = min(d.H - 1.9, 0.62 * n)
        d.table(s, 0.6, 1.45, d.W - 1.2, h, header, rows, size=float(sp.get("size", 11.5)),
                cell_colors=strength_colors)
        self._footer(s, len(d.slides) + 1)
        d.slides.append(s)
        self.slide_log.append({"layout": "evidence_map", "title": title, "claims": len(claims)})

    def add_summary(self, sp: dict) -> None:
        d = self.deck
        s = Slide()
        self._background(s)
        title = str(sp.get("title", "Summary"))
        self._header(s, title, sp.get("kicker", ""), sp.get("grade", ""))
        cards = sp.get("cards") or [{"heading": "", "text": b} for b in (sp.get("bullets") or [])]
        cards = cards[:4]
        n = max(1, len(cards))
        gap = 0.22
        w = (d.W - 1.1 - gap * (n - 1)) / n
        top, h = 1.65, 3.9
        for i, c in enumerate(cards):
            x = 0.55 + i * (w + gap)
            d.rect(s, x, top, w, h, self.colors["lt2"])
            d.rect(s, x, top, w, 0.08, self.colors["accent1"] if i % 2 == 0 else self.colors["accent2"])
            d.textbox(s, x + 0.18, top + 0.25, w - 0.36, 0.7, [Paragraph(str(c.get("heading", "")), 14, True, self.colors["accent1"])])
            d.textbox(s, x + 0.18, top + 0.95, w - 0.36, h - 1.1, [Paragraph(str(c.get("text", "")), 12, False, "333333")])
        self._footer(s, len(d.slides) + 1)
        d.slides.append(s)
        self.slide_log.append({"layout": "summary", "title": title, "cards": len(cards)})

    # ---------- build ----------
    def build(self, out: str) -> dict:
        mode = str(self.spec.get("template_mode", "append"))
        if self.template and mode == "replace":
            probe = Deck(self._size()[0], self._size()[1], self.colors, (self.font_body, self.font_body), self.template)
            self.colors.update({k: v for k, v in probe.colors.items() if k in ("accent1", "accent2", "lt2", "dk1")})
            if probe.colors.get("lt1"):
                self.colors["bg"] = probe.colors["lt1"]
            self.font_body = probe.font_ea or self.font_body
            self.deck = Deck(probe.W, probe.H, self.colors, (probe.font_latin, probe.font_ea))
        else:
            self.deck = Deck(self._size()[0], self._size()[1], self.colors, (self.font_body, self.font_body), self.template)
        if self.template:
            self.colors["accent1"] = self.deck.colors.get("accent1", self.colors["accent1"])
            self.colors["lt2"] = self.deck.colors.get("lt2", self.colors["lt2"])
        slides = self.spec.get("slides") or []
        if not slides:
            slides = [{"layout": "title"}]
        for sp in slides:
            layout = str(sp.get("layout", "bullets"))
            if layout == "title" or sp is slides[0] and layout == "title":
                self.add_title()
            elif layout == "section":
                self.add_section(str(sp.get("title", "")), int(sp.get("number", len(self.slide_log) + 1)))
            elif layout == "figure":
                self.add_figure(sp)
            elif layout == "two_col":
                self.add_two_col(sp)
            elif layout == "table":
                self.add_table(sp)
            elif layout == "evidence_map":
                self.add_evidence_map(sp)
            elif layout == "summary":
                self.add_summary(sp)
            else:
                self.add_bullets(sp)
        self.deck.save(out)
        return {"slides": len(self.deck.slides), "log": self.slide_log, "warnings": self.warnings,
                "width_in": self.deck.W, "height_in": self.deck.H, "template_used": bool(self.template)}

    def _size(self) -> tuple[float, float]:
        size = self.spec.get("canvas") or {}
        return float(size.get("width_in", 13.333)), float(size.get("height_in", 7.5))
