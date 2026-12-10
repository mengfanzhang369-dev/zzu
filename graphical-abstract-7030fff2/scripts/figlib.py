"""Deterministic, dependency-light scientific figure renderer.

Coordinates are millimetres in a top-left origin.  The output SVG keeps text as
real text and groups every entity/relation with stable ids and data-source
attributes, so it stays editable after import into Illustrator/Inkscape.
"""
from __future__ import annotations

import csv
import json
import math
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from typing import Any

try:
    from PIL import ImageFont
except Exception:  # noqa: BLE001
    ImageFont = None

MM_PER_PT = 25.4 / 72.0
PX_PER_MM = 96.0 / 25.4

FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJKsc-Regular.otf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
]


def find_font() -> str | None:
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            return p
    return None


_FONT_PATH = find_font()
_font_cache: dict[int, ImageFont.FreeTypeFont] = {}


def _font(pt: float):
    if not _FONT_PATH or ImageFont is None:
        return None
    px = max(6, int(round(pt * (96.0 / 72.0) * 10)))  # 10x for precision
    if px not in _font_cache:
        try:
            _font_cache[px] = ImageFont.truetype(_FONT_PATH, px)
        except Exception:
            return None
    return _font_cache[px]


def text_width_mm(text: str, pt: float) -> float:
    f = _font(pt)
    if f is not None:
        return f.getlength(text) / 10.0 / PX_PER_MM
    # conservative fallback: CJK = 1 em, latin = 0.55 em
    w = 0.0
    for ch in text:
        w += 1.0 if ord(ch) > 0x2E80 else 0.55
    return w * pt * MM_PER_PT


def _is_cjk(ch: str) -> bool:
    return ord(ch) > 0x2E80


def wrap_text(text: str, max_w_mm: float, pt: float) -> list[str]:
    """Greedy wrap that treats CJK characters as individual break opportunities."""
    out: list[str] = []
    for para in str(text).split("\n"):
        if not para:
            out.append("")
            continue
        line = ""
        i = 0
        while i < len(para):
            ch = para[i]
            trial = line + ch
            if line and text_width_mm(trial, pt) > max_w_mm:
                # prefer breaking at the last space for latin text
                if " " in line and not _is_cjk(ch):
                    cut = line.rfind(" ")
                    out.append(line[:cut].rstrip())
                    line = line[cut + 1 :] + ch
                else:
                    out.append(line.rstrip())
                    line = ch
            else:
                line = trial
            i += 1
        out.append(line.rstrip())
    return [ln for ln in out] if out else [""]


def esc(s: Any) -> str:
    s = "" if s is None else str(s)
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def num(x: float, nd: int = 3) -> str:
    return f"{x:.{nd}f}".rstrip("0").rstrip(".")


@dataclass
class Node:
    id: str
    label: str
    kind: str = "entity"
    shape: str = "rounded"
    x: float = 0.0
    y: float = 0.0
    w: float = 24.0
    h: float = 12.0
    fill: str = "#EAF1FB"
    stroke: str = "#2F4B6E"
    compartment: str | None = None
    italic: bool = False
    dash: bool = False
    layer: int | None = None
    source: dict[str, Any] = field(default_factory=dict)
    lines: list[str] = field(default_factory=list)

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2

    def box(self) -> tuple[float, float, float, float]:
        return self.x, self.y, self.w, self.h


@dataclass
class Edge:
    id: str
    src: str
    dst: str
    type: str = "activate"
    label: str = ""
    source: dict[str, Any] = field(default_factory=dict)
    route: str = "auto"


class Figure:
    def __init__(self, spec: dict[str, Any]):
        self.spec = spec
        self.style = spec.get("style", {}) or {}
        self.pt = float(self.style.get("font_size_pt", 8))
        self.title_pt = float(self.style.get("title_size_pt", 10))
        self.lw = float(self.style.get("stroke_width_pt", 0.8))
        self.font = self.style.get("font_family", "Noto Sans CJK SC")
        self.palette = self.style.get("palette") or [
            "#2F4B6E", "#C0504D", "#4F81BD", "#9BBB59", "#8064A2", "#4BACC6", "#F79646",
        ]
        canvas = spec.get("canvas", {}) or {}
        self.W = float(canvas.get("width_mm", 180))
        self.H = float(canvas.get("height_mm", 120))
        self.margin = float(canvas.get("margin_mm", 5))
        self.dpi = int(canvas.get("dpi", 600))
        self.bg = canvas.get("background", "#FFFFFF")
        self.nodes: dict[str, Node] = {}
        self.edges: list[Edge] = []
        self.parts: list[str] = []
        self.edge_labels: list[str] = []
        self.back_edges: set[int] = set()
        self.warnings: list[str] = []
        self._parse()

    # ---------- parsing ----------
    def _parse(self) -> None:
        for e in self.spec.get("entities", []) or []:
            n = Node(
                id=str(e.get("id") or f"e{len(self.nodes)+1}"),
                label=str(e.get("label", "")),
                kind=str(e.get("kind", "entity")),
                shape=str(e.get("shape", "rounded")),
                x=float(e.get("x", -1)),
                y=float(e.get("y", -1)),
                w=float(e.get("w", 0) or 0),
                h=float(e.get("h", 0) or 0),
                fill=str(e.get("fill") or self.style.get("entity_fill", "#EAF1FB")),
                stroke=str(e.get("stroke") or self.style.get("entity_stroke", "#2F4B6E")),
                compartment=e.get("compartment"),
                italic=bool(e.get("italic")) or str(e.get("kind", "")).lower() == "gene",
                dash=bool(e.get("dash")),
                layer=(int(e["layer"]) if e.get("layer") is not None else None),
                source=e.get("source", {}) or {},
            )
            self.nodes[n.id] = n
        for i, r in enumerate(self.spec.get("relations", []) or []):
            a, b = str(r.get("from", "")), str(r.get("to", ""))
            if a not in self.nodes or b not in self.nodes:
                self.warnings.append(f"relation {i} references missing entity: {a}->{b}")
                continue
            etype = str(r.get("type", "activate"))
            elabel = str(r.get("label") or r.get("modification") or ("P" if etype == "modify" else ""))
            self.edges.append(
                Edge(
                    id=str(r.get("id") or f"r{i+1}"),
                    src=a,
                    dst=b,
                    type=etype,
                    label=elabel,
                    source=r.get("source", {}) or {},
                    route=str(r.get("route", "auto")),
                )
            )

    # ---------- layout ----------
    def layout(self) -> None:
        if not self.nodes:
            return
        explicit = all(n.x >= 0 and n.y >= 0 for n in self.nodes.values())
        if explicit:
            for n in self.nodes.values():
                self._size_node(n)
            self.H = max(self.H, max(n.y + n.h for n in self.nodes.values()) + self.margin + 12)
            return
        if any(n.compartment for n in self.nodes.values()) and self.spec.get("compartments"):
            self._layout_compartmented()
            return
        layers = self._assign_layers()
        by_layer: dict[int, list[Node]] = {}
        for n in self.nodes.values():
            by_layer.setdefault(layers[n.id], []).append(n)
        # compartment bands (optional)
        comps = {c.get("id"): c for c in (self.spec.get("compartments") or [])}
        top = self.margin
        legend_h = 10 if (self.spec.get("legend") or self.edges) else 0
        max_y = top
        for li in sorted(by_layer):
            row = by_layer[li]
            for n in row:
                self._size_node(n)
            gap = float(self.style.get("h_gap_mm", 8))
            total = sum(n.w for n in row) + gap * (len(row) - 1)
            x = max(self.margin, (self.W - total) / 2)
            # vertical position: compartments override
            if comps and all(n.compartment in comps for n in row):
                cid = row[0].compartment
                c = comps[cid]
                y = float(c.get("y0", top)) + 6 + (li - min(layers[n.id] for n in self.nodes.values() if n.compartment == cid)) * float(
                    self.style.get("v_gap_mm", 16)
                )
            else:
                y = top + li * float(self.style.get("v_gap_mm", 18))
            for n in row:
                n.x, n.y = x, y
                x += n.w + gap
            max_y = max(max_y, y + max(n.h for n in row))
        need_h = max_y + legend_h + self.margin
        if need_h > self.H:
            self.warnings.append(f"auto canvas height increased {self.H:.0f}->{need_h:.0f} mm")
            self.H = need_h
        elif self.H - need_h > 30:
            self.H = need_h

    def _layout_compartmented(self) -> None:
        """Place nodes inside their compartment band, ordered by pathway layer.

        Compartments give the vertical anatomy (extracellular -> membrane ->
        cytoplasm -> nucleus); the relation graph gives the left-to-right order
        inside each band.  Rows wrap instead of shrinking the font.
        """
        layers = self._assign_layers()
        for n in self.nodes.values():
            self._size_node(n)
        gap = float(self.style.get("h_gap_mm", 8))
        row_gap = float(self.style.get("row_gap_mm", 4))
        comps = self.spec.get("compartments") or []
        placed: set[str] = set()
        last_bottom = self.margin
        for c in comps:
            cid = c.get("id")
            band = [n for n in self.nodes.values() if n.compartment == cid]
            if not band:
                continue
            band.sort(key=lambda n: (layers.get(n.id, 0), n.label))
            avail = self.W - 2 * self.margin - 2
            rows: list[list[Node]] = []
            cur: list[Node] = []
            cur_w = 0.0
            for n in band:
                add = n.w if not cur else gap + n.w
                if cur and cur_w + add > avail:
                    rows.append(cur)
                    cur = [n]
                    cur_w = n.w
                else:
                    cur.append(n)
                    cur_w += add
            if cur:
                rows.append(cur)
            y0 = float(c.get("y0", self.margin))
            y1 = float(c.get("y1", y0 + 20))
            row_h = max(n.h for n in band)
            total_h = len(rows) * row_h + (len(rows) - 1) * row_gap
            y = y0 + max(9.0, (y1 - y0 - total_h) / 2)
            for row in rows:
                row_w = sum(n.w for n in row) + gap * (len(row) - 1)
                x = max(self.margin + 2, (self.W - row_w) / 2)
                for n in row:
                    n.x, n.y = x, y
                    x += n.w + gap
                    placed.add(n.id)
                y += row_h + row_gap
            last_bottom = max(last_bottom, y1)
        rest = [n for n in self.nodes.values() if n.id not in placed]
        if rest:
            rest.sort(key=lambda n: (layers.get(n.id, 0), n.label))
            y = last_bottom + 6
            x = self.margin + 2
            for n in rest:
                if x + n.w > self.W - self.margin:
                    x = self.margin + 2
                    y += max(n.h for n in rest) + row_gap
                n.x, n.y = x, y
                x += n.w + gap
            last_bottom = y + max(n.h for n in rest)
        need_h = last_bottom + self.margin + 6
        if need_h > self.H:
            self.warnings.append(f"auto canvas height increased {self.H:.0f}->{need_h:.0f} mm")
            self.H = need_h

    def _size_node(self, n: Node) -> None:
        max_text_w = float(self.style.get("node_max_text_mm", 34))
        if n.w <= 0:
            n.w = max(18.0, min(48.0, text_width_mm(n.label, self.pt) + 8))
        n.lines = wrap_text(n.label, min(max_text_w, n.w - 5), self.pt)
        lh = self.pt * MM_PER_PT * 1.25
        if n.h <= 0:
            n.h = max(10.0, len(n.lines) * lh + 6)

    def _assign_layers(self) -> dict[str, int]:
        """Longest-path layering on the acyclic part of the graph.

        Feedback edges (for example ERK -| SOS) are detected as DFS back edges
        and ignored for layering; otherwise the target is pushed to the far
        right and the main pathway order collapses.
        """
        ids = list(self.nodes)
        layer = {i: 0 for i in ids}
        for n in self.nodes.values():
            if n.layer is not None:
                layer[n.id] = n.layer

        adj: dict[str, list[int]] = {i: [] for i in ids}
        for idx, e in enumerate(self.edges):
            if e.type in ("contain", "part_of"):
                continue
            if e.src in adj:
                adj[e.src].append(idx)
        color: dict[str, int] = {}
        back: set[int] = set()

        def dfs(u: str) -> None:
            color[u] = 1
            for idx in adj.get(u, []):
                v = self.edges[idx].dst
                state = color.get(v, 0)
                if state == 1:
                    back.add(idx)
                elif state == 0:
                    dfs(v)
            color[u] = 2

        for i in ids:
            if color.get(i, 0) == 0:
                dfs(i)

        self.back_edges = set(back)
        for _ in range(len(ids) + 1):
            changed = False
            for idx, e in enumerate(self.edges):
                if idx in back or e.type in ("contain", "part_of"):
                    continue
                cand = layer[e.src] + 1
                if cand > layer[e.dst]:
                    layer[e.dst] = cand
                    changed = True
            if not changed:
                break
        return layer

    # ---------- svg primitives ----------
    def add(self, s: str) -> None:
        self.parts.append(s)

    def rect(self, x, y, w, h, fill="none", stroke="none", sw=None, rx=0, extra="") -> str:
        r = f' rx="{num(rx)}"' if rx else ""
        return (
            f'<rect x="{num(x)}" y="{num(y)}" width="{num(w)}" height="{num(h)}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="{num(sw if sw is not None else self.lw)}"{r}{extra}/>'
        )

    def text(self, x, y, s, size=None, fill="#111111", anchor="middle", weight="normal", extra="") -> str:
        size = self.pt if size is None else size
        return (
            f'<text x="{num(x)}" y="{num(y)}" font-family="{esc(self.font)}" '
            f'font-size="{num(size*MM_PER_PT, 3)}" fill="{fill}" text-anchor="{anchor}" '
            f'font-weight="{weight}"{extra}>{esc(s)}</text>'
        )

    def line(self, x1, y1, x2, y2, color="#2F4B6E", sw=None, dash=None, extra="") -> str:
        d = f' stroke-dasharray="{dash}"' if dash else ""
        return (
            f'<line x1="{num(x1)}" y1="{num(y1)}" x2="{num(x2)}" y2="{num(y2)}" '
            f'stroke="{color}" stroke-width="{num(sw if sw is not None else self.lw)}"{d}{extra}/>'
        )

    def path(self, d, color="#2F4B6E", sw=None, fill="none", dash=None, extra="") -> str:
        da = f' stroke-dasharray="{dash}"' if dash else ""
        return (
            f'<path d="{d}" fill="{fill}" stroke="{color}" '
            f'stroke-width="{num(sw if sw is not None else self.lw)}"{da}{extra}/>'
        )

    # ---------- render ----------
    def render(self) -> str:
        self.layout()
        ftype = str(self.spec.get("figure_type", "schematic")).lower()
        if ftype not in ("data_chart", "graphical_abstract", "apparatus_route", "workflow", "technical_route") and self.spec.get("chart"):
            ftype = "data_chart"
        if ftype not in ("data_chart", "graphical_abstract") and self.spec.get("zones"):
            ftype = "graphical_abstract"
        if ftype not in ("data_chart", "graphical_abstract") and self.spec.get("steps"):
            ftype = "apparatus_route"
        body: list[str] = []
        if ftype in ("data_chart", "chart", "bar_chart", "line_chart", "scatter"):
            body = self.render_chart()
        elif ftype in ("graphical_abstract", "graphical-abstract", "ga"):
            body = self.render_graphical_abstract()
        elif ftype in ("apparatus_route", "workflow", "technical_route", "route", "flow") or self.spec.get("steps"):
            body = self.render_steps()
        else:
            body = self.render_graph()
        header = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{num(self.W)}mm" height="{num(self.H)}mm" '
            f'viewBox="0 0 {num(self.W)} {num(self.H)}" version="1.1">\n'
            f'<title>{esc(self.spec.get("title") or "Scientific figure")}</title>\n'
            f'<desc>{esc(self.spec.get("caption") or "")}</desc>\n'
        )
        bg = self.rect(0, 0, self.W, self.H, fill=self.bg)
        return header + bg + "\n" + "\n".join(body) + "\n</svg>\n"

    def render_graph(self) -> list[str]:
        out: list[str] = []
        comps = self.spec.get("compartments") or []
        if comps:
            out.append('<g id="compartments">')
            for c in comps:
                y0 = float(c.get("y0", 0))
                y1 = float(c.get("y1", self.H))
                out.append(
                    f'<g id="compartment-{esc(c.get("id"))}" data-label="{esc(c.get("label"))}">'
                    + self.rect(
                        self.margin, y0, self.W - 2 * self.margin, y1 - y0,
                        fill=c.get("fill", "#F7FAFD"), stroke=c.get("stroke", "#D9E2EC"),
                        rx=2,
                    )
                    + self.text(self.margin + 2, y0 + 4.2, c.get("label", ""), size=self.pt - 0.5,
                                fill="#5A6B7B", anchor="start", weight="bold")
                    + "</g>"
                )
            out.append("</g>")
        out.append('<g id="relations">')
        pair_count: dict[tuple[str, str], int] = {}
        for i, e in enumerate(self.edges):
            key = tuple(sorted((e.src, e.dst)))
            lane = pair_count.get(key, 0)
            pair_count[key] = lane + 1
            out.append(self._edge_svg(e, i, lane))
        out.append("</g>")
        out.append('<g id="entities">')
        for n in self.nodes.values():
            out.append(self._node_svg(n))
        out.append("</g>")
        if self.edge_labels:
            out.append('<g id="edge-labels">')
            out.extend(self.edge_labels)
            out.append("</g>")
        out.extend(self._legend_svg())
        return out

    def _node_svg(self, n: Node) -> str:
        src = n.source or {}
        attrs = f' id="entity-{esc(n.id)}" data-kind="{esc(n.kind)}"'
        for k in ("page", "figure", "quote", "file", "table"):
            if src.get(k) not in (None, ""):
                attrs += f' data-source-{k}="{esc(src.get(k))}"'
        if self.style.get("entity_shadow"):
            attrs += ' filter="url(#soft)"'
        rx = 2.5 if n.shape == "rounded" else 0
        dash = ' stroke-dasharray="2,1.5"' if n.dash else ""
        s = f"<g{attrs}>"
        if n.shape == "ellipse":
            s += (
                f'<ellipse cx="{num(n.cx)}" cy="{num(n.cy)}" rx="{num(n.w/2)}" ry="{num(n.h/2)}" '
                f'fill="{n.fill}" stroke="{n.stroke}" stroke-width="{num(self.lw)}"{dash}/>'
            )
        elif n.shape == "diamond":
            pts = f"{num(n.cx)},{num(n.y)} {num(n.x+n.w)},{num(n.cy)} {num(n.cx)},{num(n.y+n.h)} {num(n.x)},{num(n.cy)}"
            s += f'<polygon points="{pts}" fill="{n.fill}" stroke="{n.stroke}" stroke-width="{num(self.lw)}"{dash}/>'
        else:
            s += self.rect(n.x, n.y, n.w, n.h, fill=n.fill, stroke=n.stroke, rx=rx, extra=dash)
        lh = self.pt * MM_PER_PT * 1.25
        total = len(n.lines) * lh
        ty = n.cy - total / 2 + lh * 0.78
        for ln in n.lines:
            s += self.text(n.cx, ty, ln, size=self.pt, fill=self.style.get("text_color", "#111111"),
                           extra=' font-style="italic"' if n.italic else "")
            ty += lh
        s += "</g>"
        return s

    def _anchor(self, n: Node, tx: float, ty: float) -> tuple[float, float, str]:
        dx, dy = tx - n.cx, ty - n.cy
        if dx == 0 and dy == 0:
            return n.cx, n.y, "up"
        # choose side by dominant direction, then intersect rectangle
        if abs(dx) * n.h >= abs(dy) * n.w:
            if dx > 0:
                t = (n.w / 2) / abs(dx)
                return n.x + n.w, n.cy + dy * t, "right"
            t = (n.w / 2) / abs(dx)
            return n.x, n.cy + dy * t, "left"
        if dy > 0:
            t = (n.h / 2) / abs(dy)
            return n.cx + dx * t, n.y + n.h, "down"
        t = (n.h / 2) / abs(dy)
        return n.cx + dx * t, n.y, "up"

    def _edge_svg(self, e: Edge, idx: int, lane: int = 0) -> str:
        a, b = self.nodes[e.src], self.nodes[e.dst]
        if idx in self.back_edges and e.src != e.dst:
            color = self._edge_color(e)
            ybase = max(a.y + a.h, b.y + b.h) + 7
            x1, y1 = a.cx, a.y + a.h
            x2, y2 = b.cx, b.y + b.h
            d = f"M {num(x1)} {num(y1)} L {num(x1)} {num(ybase)} L {num(x2)} {num(ybase)} L {num(x2)} {num(y2)}"
            s = self.path(d, color=color)
            s += self._head(x2, y2, -90, 1, e.type, color)
            if e.label:
                self._edge_label_svg(e.label, (x2, ybase + 2), color, [(x1, ybase), (x2, ybase)])
            src = e.source or {}
            attrs = f' id="relation-{esc(e.id)}" data-type="{esc(e.type)}" data-from="{esc(e.src)}" data-to="{esc(e.dst)}" data-feedback="true"'
            for k in ("page", "figure", "quote", "file", "table"):
                if src.get(k) not in (None, ""):
                    attrs += f' data-source-{k}="{esc(src.get(k))}"'
            return f"<g{attrs}>{s}</g>"
        if e.type in ("contain", "part_of"):
            x1, y1, _ = self._anchor(a, b.cx, b.cy)
            x2, y2, _ = self._anchor(b, a.cx, a.cy)
            d = f"M {num(x1)} {num(y1)} L {num(x2)} {num(y2)}"
            return f'<g id="relation-{esc(e.id)}" data-type="{esc(e.type)}">{self.path(d, color="#8899AA", dash="1.5,1.5")}</g>'
        if e.src == e.dst:
            x, y = a.cx, a.y
            r = max(8.0, a.w / 4)
            color = self._edge_color(e)
            d = f"M {num(x-2)} {num(y)} C {num(x-2)} {num(y-r)} {num(x+2)} {num(y-r)} {num(x+2)} {num(y)}"
            s = self.path(d, color=color)
            s += self._head(x + 2, y, 0, 1, e.type, color)
            if e.label:
                self._edge_label_svg(e.label, (x, y - r - 2), color, [(x, y), (x, y - r)])
            src = e.source or {}
            attrs = f' id="relation-{esc(e.id)}" data-type="{esc(e.type)}" data-from="{esc(e.src)}" data-to="{esc(e.dst)}" data-self="true"'
            for k in ("page", "figure", "quote", "file", "table"):
                if src.get(k) not in (None, ""):
                    attrs += f' data-source-{k}="{esc(src.get(k))}"'
            return f"<g{attrs}>{s}</g>"
        x1, y1, s1 = self._anchor(a, b.cx, b.cy)
        x2, y2, s2 = self._anchor(b, a.cx, a.cy)
        color = self._edge_color(e)
        off = 2.4 * lane
        curve = None
        pts: list[tuple[float, float]]
        if s1 in ("left", "right") and s2 in ("left", "right") and s1 != s2:
            # horizontal opposites: cubic with horizontal tangents at both ends
            k = 0.42 * (x2 - x1)
            curve = ((x1 + k, y1 + off), (x2 - k, y2 + off))
            pts = [(x1, y1), (x2, y2)]
        elif s1 in ("up", "down") and s2 in ("up", "down") and s1 != s2:
            k = 0.42 * (y2 - y1)
            curve = ((x1 + off, y1 + k), (x2 + off, y2 - k))
            pts = [(x1, y1), (x2, y2)]
        elif s1 in ("left", "right") and s2 in ("left", "right"):
            mx = (max(x1, x2) + 6 + off) if s1 == "right" else (min(x1, x2) - 6 - off)
            pts = [(x1, y1), (mx, y1), (mx, y2), (x2, y2)]
        elif s1 in ("up", "down") and s2 in ("up", "down"):
            my = (max(y1, y2) + 6 + off) if s1 == "down" else (min(y1, y2) - 6 - off)
            pts = [(x1, y1), (x1, my), (x2, my), (x2, y2)]
        elif s1 in ("up", "down"):
            pts = [(x1, y1), (x1, y2), (x2, y2)]
        else:
            pts = [(x1, y1), (x2, y1), (x2, y2)]
        if curve:
            c1, c2 = curve
            d = f"M {num(x1)} {num(y1)} C {num(c1[0])} {num(c1[1])} {num(c2[0])} {num(c2[1])} {num(x2)} {num(y2)}"
            hx, hy = x2, y2
            ang = math.degrees(math.atan2(y2 - c2[1], x2 - c2[0]))
            label_pt = (
                (x1 + 3 * c1[0] + 3 * c2[0] + x2) / 8,
                (y1 + 3 * c1[1] + 3 * c2[1] + y2) / 8,
            )
        else:
            clean = [pts[0]]
            for p in pts[1:]:
                if abs(p[0] - clean[-1][0]) > 0.05 or abs(p[1] - clean[-1][1]) > 0.05:
                    clean.append(p)
            d = "M " + " L ".join(f"{num(x)} {num(y)}" for x, y in clean)
            hx, hy = clean[-1]
            px, py = clean[-2] if len(clean) > 1 else (hx - 1, hy)
            ang = math.degrees(math.atan2(hy - py, hx - px))
            label_pt = ((x1 + x2) / 2, (y1 + y2) / 2)
        dash = "2,1.6" if e.type in ("transport", "secretion", "flow_dashed") else None
        s = self.path(d, color=color, dash=dash)
        s += self._head(hx, hy, ang, 1, e.type, color)
        if e.label:
            self._edge_label_svg(e.label, label_pt, color, pts)
        src = e.source or {}
        attrs = f' id="relation-{esc(e.id)}" data-type="{esc(e.type)}" data-from="{esc(e.src)}" data-to="{esc(e.dst)}"'
        for k in ("page", "figure", "quote", "file", "table"):
            if src.get(k) not in (None, ""):
                attrs += f' data-source-{k}="{esc(src.get(k))}"'
        return f"<g{attrs}>{s}</g>"

    def _label_clear(self, x: float, y: float, w: float, h: float) -> bool:
        if x < self.margin or y < self.margin or x + w > self.W - self.margin or y + h > self.H - self.margin:
            return False
        for n in self.nodes.values():
            if x < n.x + n.w + 1 and x + w > n.x - 1 and y < n.y + n.h + 1 and y + h > n.y - 1:
                return False
        return True

    def _edge_label_svg(self, text: str, pt: tuple[float, float], color: str, pts: list[tuple[float, float]]) -> None:
        """Place an edge label on the first candidate point that clears nodes."""
        w = text_width_mm(text, self.pt - 0.8) + 2
        h = 4.2
        cands: list[tuple[float, float]] = []
        base = []
        for dy in (6, 10, 14, 18, -6, -10, -14, -18):
            for dx in (0, -10, 10, -20, 20):
                base.append((pt[0] + dx, pt[1] + dy))
        base.append((pt[0], pt[1]))
        for frac in (0.3, 0.5, 0.7):
            if len(pts) >= 2:
                (x1, y1), (x2, y2) = pts[0], pts[-1]
                mx, my = x1 + (x2 - x1) * frac, y1 + (y2 - y1) * frac
                for dy in (6, 10, 14, -6, -10, -14):
                    base.append((mx, my + dy))
        for x, y in base + cands:
            if self._label_clear(x - w / 2, y - 2.2, w, h):
                self.edge_labels.append(
                    self.rect(x - w / 2, y - 2.2, w, h, fill="#FFFFFF", stroke="none", sw=0)
                    + self.text(x, y + 1.1, text, size=self.pt - 0.8, fill=color)
                )
                return
        x, y = pt
        self.warnings.append(f"edge label '{text}' had no clear placement; used edge midpoint")
        self.edge_labels.append(
            self.rect(x - w / 2, y - 2.2, w, h, fill="#FFFFFF", stroke="none", sw=0)
            + self.text(x, y + 1.1, text, size=self.pt - 0.8, fill=color)
        )

    def _edge_color(self, e: Edge) -> str:
        colors = {
            "activate": self.palette[0], "inhibit": self.palette[1], "bind": self.palette[2],
            "modify": self.palette[4], "transport": self.palette[5], "flow": self.palette[0],
            "promote": self.palette[3], "translate": self.palette[6],
        }
        return colors.get(e.type, "#2F4B6E")

    def _head(self, x: float, y: float, ang_deg: float, direction: int, etype: str, color: str) -> str:
        L, Wd = 2.4, 1.7
        a = math.radians(ang_deg)
        # base point behind the tip
        bx, by = x - L * math.cos(a) * direction, y - L * math.sin(a) * direction
        nx, ny = -math.sin(a), math.cos(a)
        if etype in ("inhibit", "repress"):
            return self.line(bx - nx * Wd, by - ny * Wd, bx + nx * Wd, by + ny * Wd, color=color, sw=self.lw * 1.4)
        if etype in ("bind", "association"):
            return f'<circle cx="{num(x)}" cy="{num(y)}" r="{num(Wd*0.55)}" fill="{color}"/>'
        p1 = f"{num(x)},{num(y)}"
        p2 = f"{num(bx + nx * Wd)},{num(by + ny * Wd)}"
        p3 = f"{num(bx - nx * Wd)},{num(by - ny * Wd)}"
        return f'<polygon points="{p1} {p2} {p3}" fill="{color}" stroke="none"/>'

    def _legend_svg(self) -> list[str]:
        entries = self.spec.get("legend")
        if not entries:
            seen, entries = set(), []
            names = {
                "activate": "Activation", "inhibit": "Inhibition", "bind": "Binding",
                "modify": "Modification", "transport": "Transport", "flow": "Flow",
                "promote": "Promotion", "translate": "Translation",
            }
            for e in self.edges:
                if e.type in names and e.type not in seen:
                    seen.add(e.type)
                    entries.append({"label": names[e.type], "type": e.type})
        if not entries:
            return []
        y = self.H - 6
        x = self.margin
        out = ['<g id="legend">']
        for en in entries:
            t = en.get("type", "activate")
            color = en.get("color") or self._edge_color(Edge("", "", "", t))
            if en.get("glyph") == "swatch" or en.get("color") and not en.get("type"):
                out.append(self.rect(x, y - 2.4, 4, 3, fill=color, stroke="none"))
                x += 5.5
            else:
                out.append(self.line(x, y - 1, x + 6, y - 1, color=color))
                out.append(self._head(x + 6, y - 1, 0, 1, t, color))
                x += 7.5
            label = str(en.get("label", ""))
            out.append(self.text(x, y, label, size=self.pt - 1, anchor="start", fill="#333333"))
            x += text_width_mm(label, self.pt - 1) + 6
        out.append("</g>")
        return out

    # ---------- steps / route ----------
    def render_steps(self) -> list[str]:
        steps = self.spec.get("steps") or []
        out: list[str] = ['<g id="steps">']
        if not steps:
            return self.render_graph()
        n = len(steps)
        cols = int(self.spec.get("steps_per_row", min(4, max(1, n))))
        rows = math.ceil(n / cols)
        gap = 8.0
        box_w = (self.W - 2 * self.margin - gap * (cols - 1)) / cols
        box_h = float(self.style.get("step_height_mm", 24))
        top = self.margin + 2

        def step_rect(i: int) -> tuple[float, float, float, float]:
            r, c = divmod(i, cols)
            if r % 2 == 1:
                c = cols - 1 - c
            return (self.margin + c * (box_w + gap), top + r * (box_h + 12), box_w, box_h)

        # name -> step index for edge routing
        name2idx: dict[str, int] = {}
        for i, st in enumerate(steps):
            if st.get("id") is not None:
                name2idx[str(st["id"])] = i
            if st.get("label"):
                name2idx.setdefault(str(st.get("label")), i)

        CLEAR = 4.0

        def auto_sides(i: int, j: int) -> tuple[str, str]:
            x1, y1, w1, h1 = step_rect(i)
            x2, y2, w2, h2 = step_rect(j)
            dx = (x2 + w2 / 2) - (x1 + w1 / 2)
            dy = (y2 + h2 / 2) - (y1 + h1 / 2)
            if abs(dy) < h1 * 0.6:
                return ("right", "left") if dx > 0 else ("left", "right")
            if abs(dx) < w1 * 0.6:
                return ("down", "up") if dy > 0 else ("up", "down")
            return ("down", "up") if dy > 0 else ("up", "down")

        def side_pt(x, y, w, h, side):
            return {
                "right": (x + w, y + h / 2), "left": (x, y + h / 2),
                "down": (x + w / 2, y + h), "up": (x + w / 2, y),
            }[side]

        def edge_path(i: int, j: int, from_side: str, to_side: str) -> tuple[str, float, float, float]:
            """Orthogonal route that only travels through row/column gutters."""
            x1, y1, w1, h1 = step_rect(i)
            x2, y2, w2, h2 = step_rect(j)
            p1 = side_pt(x1, y1, w1, h1, from_side)
            p2 = side_pt(x2, y2, w2, h2, to_side)
            if from_side in ("left", "right") and to_side in ("left", "right"):
                if abs(p1[1] - p2[1]) < 0.1:
                    pts = [p1, p2]
                else:
                    xg = p1[0] + CLEAR if from_side == "right" else p1[0] - CLEAR
                    pts = [p1, (xg, p1[1]), (xg, p2[1]), p2]
            elif from_side in ("down", "up") and to_side in ("down", "up"):
                if abs(p1[0] - p2[0]) < 0.1:
                    pts = [p1, p2]
                else:
                    gy = y1 + h1 + CLEAR if from_side == "down" else y1 - CLEAR
                    pts = [p1, (p1[0], gy), (p2[0], gy), p2]
            elif from_side in ("down", "up"):
                gy = y1 + h1 + CLEAR if from_side == "down" else y1 - CLEAR
                xg = x2 - CLEAR if to_side == "left" else x2 + w2 + CLEAR
                pts = [p1, (p1[0], gy), (xg, gy), (xg, p2[1]), p2]
            else:
                xg = x1 + w1 + CLEAR if from_side == "right" else x1 - CLEAR
                gy = y2 - CLEAR if to_side == "up" else y2 + h2 + CLEAR
                pts = [p1, (xg, p1[1]), (xg, gy), (p2[0], gy), p2]
            clean = [pts[0]]
            for pt in pts[1:]:
                if abs(pt[0] - clean[-1][0]) > 0.05 or abs(pt[1] - clean[-1][1]) > 0.05:
                    clean.append(pt)
            d = "M " + " L ".join(f"{num(x)} {num(y)}" for x, y in clean)
            hx, hy = clean[-1]
            px, py = clean[-2] if len(clean) > 1 else (hx - 1, hy)
            ang = math.degrees(math.atan2(hy - py, hx - px))
            return d, hx, hy, ang

        for i, st in enumerate(steps):
            x, y, bw, bh = step_rect(i)
            r, c = divmod(i, cols)
            if r % 2 == 1:
                c = cols - 1 - c
            s = st.get("source", {}) or {}
            attrs = f' id="step-{esc(st.get("id", i+1))}"'
            for k2 in ("page", "quote", "figure"):
                if s.get(k2):
                    attrs += f' data-source-{k2}="{esc(s.get(k2))}"'
            fill = st.get("fill")
            if not fill:
                phase = str(st.get("phase", "")).lower()
                fills = {"input": "#F7FAFD", "prep": "#EEF3F9", "process": "#F2F6FB",
                         "measure": "#FDF0E6", "output": "#EAF5E9"}
                fill = fills.get(phase, "#F2F6FB")
            out.append(f"<g{attrs}>")
            out.append(self.rect(x, y, bw, bh, fill=fill, stroke="#5B7894", rx=2))
            out.append(f'<circle cx="{num(x+6)}" cy="{num(y+6)}" r="3.4" fill="{self.palette[0]}"/>')
            out.append(self.text(x + 6, y + 7.2, str(st.get("index", i + 1)), size=self.pt, fill="#FFFFFF", weight="bold"))
            out.append(self.text(x + 11.5, y + 7.2, st.get("label", ""), size=self.pt, anchor="start", weight="bold"))
            detail = st.get("detail", "")
            lines = wrap_text(detail, bw - 5, self.pt - 1)[:6]
            ty = y + 13.5
            for ln in lines:
                out.append(self.text(x + 3, ty, ln, size=self.pt - 1, anchor="start", fill="#333333"))
                ty += (self.pt - 1) * MM_PER_PT * 1.3
            out.append("</g>")
            # explicit edges first
            done_edges = set()
            for j, e in enumerate(st.get("edges", []) or []):
                tgt = e.get("to")
                k = name2idx.get(str(tgt)) if tgt is not None else None
                if k is None or k == i:
                    continue
                fs = str(e.get("from_side", "auto"))
                ts = str(e.get("to_side", "auto"))
                if fs == "auto" or ts == "auto":
                    afs, ats = auto_sides(i, k)
                    fs = afs if fs == "auto" else fs
                    ts = ats if ts == "auto" else ts
                d, hx, hy, ang = edge_path(i, k, fs, ts)
                x1_, y1_, w1_, h1_ = step_rect(i)
                p1 = side_pt(x1_, y1_, w1_, h1_, fs)
                color = self._edge_color(Edge("", "", "", str(e.get("type", "flow"))))
                dash = "2,1.6" if e.get("type") in ("transport", "feedback") else None
                out.append(f'<g id="step-edge-{esc(st.get("id", i+1))}-{j}" data-type="{esc(str(e.get("type", "flow")))}">'
                           + self.path(d, color=color, dash=dash)
                           + self._head(hx, hy, ang, 1, str(e.get("type", "flow")), color) + "</g>")
                if e.get("label"):
                    mx, my = (p1[0] + hx) / 2, (p1[1] + hy) / 2
                    self._edge_label_svg(str(e["label"]), (mx, my), color, [p1, (hx, hy)])
                done_edges.add((i, k))
            # default serpentine arrow
            if i < n - 1:
                k = i + 1
                if (i, k) in done_edges:
                    continue
                fs, ts = auto_sides(i, k)
                d, hx, hy, ang = edge_path(i, k, fs, ts)
                out.append(self.path(d))
                out.append(self._head(hx, hy, ang, 1, "flow", self.palette[0]))
        out.append("</g>")
        if self.edge_labels:
            out.append('<g id="edge-labels">')
            out.extend(self.edge_labels)
            out.append("</g>")
        out.extend(self._legend_svg())
        self.H = max(self.H, top + rows * (box_h + 12) + 8)
        return out

    # ---------- charts ----------
    def render_chart(self) -> list[str]:
        chart = self.spec.get("chart") or {}
        series = chart.get("series") or self.spec.get("series") or []
        out: list[str] = ['<g id="chart">']
        if not series:
            out.append(self.text(self.W / 2, self.H / 2, "No data series supplied", size=self.pt + 2, fill="#B00020"))
            return out
        kind = str(chart.get("kind", self.spec.get("chart_kind", "bar")))
        left, right = self.margin + 18, self.W - self.margin - 4
        top, bottom = self.margin + 6, self.H - self.margin - 18
        if chart.get("legend", True):
            top += 6
        # value range
        vals = [float(v) for s in series for v in (s.get("y") or []) if v is not None]
        errs = [abs(float(e)) for s in series for e in (s.get("yerr") or []) if e is not None]
        if not vals:
            out.append(self.text(self.W / 2, self.H / 2, "Empty data series", size=self.pt + 2, fill="#B00020"))
            return out
        lo = min(0.0, min(vals)) if kind in ("bar", "grouped_bar") else min(vals)
        hi = max(vals)
        for s in series:
            ys = s.get("y") or []
            es = s.get("yerr") or []
            for i, v in enumerate(ys):
                if v is not None and i < len(es) and es[i] is not None:
                    hi = max(hi, float(v) + abs(float(es[i])))
        span = hi - lo or 1.0
        hi += span * 0.08
        if kind not in ("bar", "grouped_bar"):
            lo -= span * 0.05
        span = hi - lo
        raw = span / 4.0
        mag = 10 ** math.floor(math.log10(raw)) if raw > 0 else 1.0
        step = min((m * mag for m in (1, 2, 5, 10) if m * mag >= raw), default=mag * 10)
        lo = math.floor(lo / step) * step
        hi = math.ceil(hi / step) * step
        span = hi - lo or 1.0
        def Y(v):
            return bottom - (float(v) - lo) / span * (bottom - top)
        labels = chart.get("x") or (series[0].get("x") if series else []) or []
        ncat = len(labels) or max(len(s.get("y") or []) for s in series)
        # grid + y axis
        nticks = max(2, int(round(span / step)))
        for k in range(nticks + 1):
            v = lo + step * k
            y = Y(v)
            out.append(self.line(left, y, right, y, color="#E3E8EE", sw=0.4))
            out.append(self.text(left - 2, y + 1, chart.get("tick_format", "{:.3g}").format(v), size=self.pt - 1, anchor="end", fill="#444444"))
        out.append(self.line(left, top, left, bottom, color="#333333", sw=0.8))
        out.append(self.line(left, bottom, right, bottom, color="#333333", sw=0.8))
        ylabel = chart.get("ylabel") or self.spec.get("ylabel") or ""
        if ylabel:
            out.append(
                f'<g transform="translate({num(self.margin+2)},{num((top+bottom)/2)}) rotate(-90)">'
                + self.text(0, 0, ylabel, size=self.pt, fill="#222222") + "</g>"
            )
        xlabel = chart.get("xlabel") or self.spec.get("xlabel") or ""
        if xlabel:
            out.append(self.text((left + right) / 2, self.H - 4, xlabel, size=self.pt, fill="#222222"))
        palette = chart.get("colors") or self.palette
        band = (right - left) / max(1, ncat)
        if kind in ("bar", "grouped_bar"):
            ng = len(series)
            bw = band * 0.7 / ng
            for si, s in enumerate(series):
                for i, v in enumerate(s.get("y") or []):
                    if v is None:
                        continue
                    x = left + band * (i + 0.5) - band * 0.35 + si * bw
                    y = Y(v)
                    out.append(self.rect(x, y, bw * 0.9, Y(lo) - y, fill=s.get("color", palette[si % len(palette)]), stroke="#00000022", sw=0.2))
                    if s.get("yerr") and i < len(s["yerr"]) and s["yerr"][i] is not None:
                        e = abs(float(s["yerr"][i]))
                        xc = x + bw * 0.45
                        out.append(self.line(xc, Y(v - e), xc, Y(v + e), color="#222222", sw=0.7))
                        out.append(self.line(xc - 1, Y(v + e), xc + 1, Y(v + e), color="#222222", sw=0.7))
                        out.append(self.line(xc - 1, Y(v - e), xc + 1, Y(v - e), color="#222222", sw=0.7))
                    if chart.get("value_labels") and (ng == 1 or bw >= 7):
                        out.append(self.text(x + bw * 0.45, y - 1.2, f"{v:g}", size=self.pt - 1.5, fill="#222222"))
        elif kind in ("line", "scatter"):
            for si, s in enumerate(series):
                ys = s.get("y") or []
                pts = [(left + band * (i + 0.5), Y(v)) for i, v in enumerate(ys) if v is not None]
                color = s.get("color", palette[si % len(palette)])
                if kind == "line" and len(pts) > 1:
                    d = "M " + " L ".join(f"{num(x)} {num(y)}" for x, y in pts)
                    out.append(self.path(d, color=color, sw=self.lw * 1.6))
                for x, y in pts:
                    out.append(f'<circle cx="{num(x)}" cy="{num(y)}" r="1.3" fill="{color}"/>')
                if s.get("yerr"):
                    for i, v in enumerate(ys):
                        if v is None or i >= len(s["yerr"]) or s["yerr"][i] is None:
                            continue
                        e = abs(float(s["yerr"][i]))
                        x = left + band * (i + 0.5)
                        out.append(self.line(x, Y(v - e), x, Y(v + e), color=color, sw=0.7))
        # category labels
        for i, lab in enumerate(labels):
            x = left + band * (i + 0.5)
            out.append(self.text(x, bottom + 4.2, str(lab), size=self.pt - 1, fill="#222222"))
        # significance brackets: [{from: 0, to: 1, label: "**", y: 250}]
        for sig in chart.get("significance") or []:
            try:
                i, j = int(sig.get("from")), int(sig.get("to"))
            except Exception:
                continue
            if not (0 <= i < ncat and 0 <= j < ncat) or i == j:
                continue
            yv = sig.get("y")
            y = Y(yv) if yv is not None else top + 4
            y = max(top + 2, min(bottom - 2, y))
            x1, x2 = left + band * (i + 0.5), left + band * (j + 0.5)
            out.append(self.line(x1, y, x2, y, color="#222222", sw=0.7))
            out.append(self.line(x1, y, x1, y + 2.2, color="#222222", sw=0.7))
            out.append(self.line(x2, y, x2, y + 2.2, color="#222222", sw=0.7))
            if sig.get("label"):
                out.append(self.text((x1 + x2) / 2, y - 1.2, str(sig["label"]), size=self.pt - 0.8, fill="#222222"))

        # legend
        if chart.get("legend", True) and len(series) > 1:
            widths = [text_width_mm(str(s.get("label", f"Series {i+1}")), self.pt - 1) + 8
                      for i, s in enumerate(series)]
            lx = max(left, right - sum(widths))
            for si, s in enumerate(series):
                lab = str(s.get("label", f"Series {si+1}"))
                out.append(self.rect(lx, top - 4, 3, 2.6, fill=s.get("color", palette[si % len(palette)]), stroke="none"))
                out.append(self.text(lx + 4, top - 2, lab, size=self.pt - 1, anchor="start", fill="#222222"))
                lx += widths[si]
        out.append("</g>")
        return out

    # ---------- graphical abstract ----------
    def render_graphical_abstract(self) -> list[str]:
        zones = self.spec.get("zones") or []
        out: list[str] = ['<g id="graphical-abstract">']
        if not zones:
            return out
        n = len(zones)
        title = str(self.spec.get("title") or "")
        top = self.margin + (13 if title else 2)
        if title:
            out.append(self.text(self.margin, self.margin + 4.8, title, size=self.title_pt + 1,
                                 anchor="start", weight="bold", fill="#172B3A"))
            out.append(self.line(self.margin, self.margin + 8, self.W - self.margin,
                                 self.margin + 8, color="#D6E0E8", sw=0.6))
        h = self.H - top - self.margin - 2
        gap = float(self.style.get("zone_gap_mm", 5.0))
        weights = [float(z.get("width", 1)) for z in zones]
        total_weight = sum(weights) or n
        widths = [(self.W - 2 * self.margin - gap * (n - 1)) * w / total_weight for w in weights]
        x = self.margin
        for i, z in enumerate(zones):
            w = widths[i]
            color = z.get("color", self.palette[i % len(self.palette)])
            src = z.get("source", {}) or {}
            attrs = f' id="zone-{esc(z.get("id", i+1))}" data-role="{esc(z.get("role", ""))}"'
            for k in ("page", "figure", "quote", "file", "table"):
                if src.get(k) not in (None, ""):
                    attrs += f' data-source-{k}="{esc(src.get(k))}"'
            out.append(f"<g{attrs}>")
            out.append(self.rect(x, top, w, h, fill=z.get("fill", "#F8FAFC"), stroke="#D8E1E8", sw=0.6, rx=2.5))
            out.append(self.rect(x, top, w, 9, fill=color, stroke="none", sw=0, rx=2.5))
            out.append(self.text(x + 3, top + 6.1, z.get("heading", ""), size=self.pt + 0.8,
                                 fill="#FFFFFF", anchor="start", weight="bold"))
            ty = top + 15
            if z.get("big"):
                out.append(self.text(x + 3, ty + 2, str(z["big"]), size=self.pt + 8,
                                     fill=color, weight="bold", anchor="start"))
                ty += 12
            if z.get("lead"):
                for ln in wrap_text(str(z["lead"]), w - 6, self.pt + 0.2):
                    out.append(self.text(x + 3, ty, ln, size=self.pt + 0.2, anchor="start",
                                         fill="#172B3A", weight="bold"))
                    ty += (self.pt + 0.2) * MM_PER_PT * 1.35
                ty += 1.5
            for bi, b in enumerate(z.get("bullets") or []):
                item = b if isinstance(b, dict) else {"text": str(b)}
                bsrc = item.get("source", {}) or {}
                battrs = f' id="zone-{esc(z.get("id", i+1))}-bullet-{bi+1}"'
                for k in ("page", "figure", "quote", "file", "table"):
                    if bsrc.get(k) not in (None, ""):
                        battrs += f' data-source-{k}="{esc(bsrc.get(k))}"'
                out.append(f"<g{battrs}>")
                out.append(f'<circle cx="{num(x+3.8)}" cy="{num(ty-1.1)}" r="0.8" fill="{color}"/>')
                head = str(item.get("title") or "")
                body = str(item.get("text") or item.get("detail") or "")
                if head:
                    out.append(self.text(x + 6, ty, head, size=self.pt - 0.1, anchor="start",
                                         fill="#172B3A", weight="bold"))
                    ty += self.pt * MM_PER_PT * 1.3
                for ln in wrap_text(body, w - 9, self.pt - 0.35):
                    out.append(self.text(x + 6, ty, ln, size=self.pt - 0.35, anchor="start", fill="#2B3A46"))
                    ty += (self.pt - 0.35) * MM_PER_PT * 1.3
                out.append("</g>")
                ty += 1.5
            metrics = z.get("metrics") or []
            if metrics:
                cols = min(2, len(metrics))
                cell_w = (w - 6 - 2 * (cols - 1)) / cols
                cell_h = 18.0
                for mi, m in enumerate(metrics):
                    row, col = divmod(mi, cols)
                    mx = x + 3 + col * (cell_w + 2)
                    my = ty + row * (cell_h + 2)
                    msrc = m.get("source", {}) or {}
                    mattrs = f' id="metric-{esc(z.get("id", i+1))}-{mi+1}"'
                    for k in ("page", "figure", "quote", "file", "table"):
                        if msrc.get(k) not in (None, ""):
                            mattrs += f' data-source-{k}="{esc(msrc.get(k))}"'
                    out.append(f"<g{mattrs}>")
                    out.append(self.rect(mx, my, cell_w, cell_h, fill="#FFFFFF", stroke="#D8E1E8", sw=0.45, rx=1.5))
                    out.append(self.text(mx + cell_w / 2, my + 7.2, str(m.get("value", "")),
                                         size=self.pt + 4.5, fill=color, weight="bold"))
                    for li, ln in enumerate(wrap_text(str(m.get("label", "")), cell_w - 2, self.pt - 1.0)[:2]):
                        out.append(self.text(mx + cell_w / 2, my + 12.0 + li * 2.7, ln,
                                             size=self.pt - 1.0, fill="#3D4C59"))
                    out.append("</g>")
                ty += ((len(metrics) + cols - 1) // cols) * (cell_h + 2) + 1
            chart = z.get("chart") or {}
            labels = chart.get("labels") or []
            values = chart.get("values") or []
            if labels and values and len(labels) == len(values):
                ch = min(31.0, max(22.0, top + h - ty - 4))
                cx0, cx1 = x + 6, x + w - 4
                base = ty + ch - 5
                ctop = ty + 5
                vmax = max(abs(float(v)) for v in values) or 1.0
                out.append(f'<g id="mini-chart-{esc(z.get("id", i+1))}">')
                out.append(self.line(cx0, base, cx1, base, color="#93A4B2", sw=0.55))
                bw = min(9.0, (cx1 - cx0) / (len(values) * 2.2))
                csrc = chart.get("source", {}) or {}
                for ci, (lab, val) in enumerate(zip(labels, values)):
                    xc = cx0 + (cx1 - cx0) * (ci + 0.5) / len(values)
                    bh = max(0.8, (base - ctop) * abs(float(val)) / vmax)
                    cfill = (chart.get("colors") or ["#9AA9B5", color])[ci % len(chart.get("colors") or ["#9AA9B5", color])]
                    out.append(f'<g id="mini-bar-{ci+1}" data-value="{esc(val)}"'
                               + (f' data-source-page="{esc(csrc.get("page"))}"' if csrc.get("page") not in (None, "") else "")
                               + '>')
                    out.append(self.rect(xc - bw / 2, base - bh, bw, bh, fill=cfill, stroke="none", sw=0, rx=0.7))
                    out.append(self.text(xc, base - bh - 1.2, str(val), size=self.pt - 0.8, fill="#263746"))
                    out.append(self.text(xc, base + 3.4, str(lab), size=self.pt - 1.0, fill="#3D4C59"))
                    out.append("</g>")
                out.append("</g>")
                ty = base + 6
            if ty > top + h - 1:
                self.warnings.append(f"zone {z.get('id', i+1)} content exceeds panel by {ty-(top+h):.1f} mm")
            out.append("</g>")
            if i < n - 1:
                ay = top + h / 2
                out.append(self.path(f"M {num(x+w+0.8)} {num(ay)} H {num(x+w+gap-0.8)}", color="#6D7E8C", sw=0.8))
                out.append(self._head(x + w + gap - 0.8, ay, 0, 1, "flow", "#6D7E8C"))
            x += w + gap
        out.append("</g>")
        return out


def load_spec(path: str) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def render_file(spec_path: str, out_svg: str) -> dict[str, Any]:
    spec = load_spec(spec_path)
    fig = Figure(spec)
    svg = fig.render()
    os.makedirs(os.path.dirname(out_svg) or ".", exist_ok=True)
    with open(out_svg, "w", encoding="utf-8") as f:
        f.write(svg)
    prov = []
    for n in fig.nodes.values():
        prov.append({"element": n.id, "element_type": "entity", "label": n.label, "kind": n.kind, **{f"source_{k}": v for k, v in (n.source or {}).items() if v not in (None, "")}})
    for e in fig.edges:
        prov.append({"element": e.id, "element_type": "relation", "label": f"{e.src}->{e.dst} ({e.type})", "kind": e.type, **{f"source_{k}": v for k, v in (e.source or {}).items() if v not in (None, "")}})
    for i, st in enumerate(fig.spec.get("steps") or []):
        prov.append({"element": str(st.get("id", i + 1)), "element_type": "step", "label": st.get("label", ""), "kind": st.get("phase", "step"),
                     **{f"source_{k}": v for k, v in (st.get("source") or {}).items() if v not in (None, "")}})
    for s in (fig.spec.get("series") or []):
        prov.append({"element": s.get("id", ""), "element_type": "series", "label": s.get("label", ""), "kind": s.get("chart", "bar"), **{f"source_{k}": v for k, v in (s.get("source") or {}).items() if v not in (None, "")}})
    for zi, z in enumerate(fig.spec.get("zones") or []):
        zid = str(z.get("id", zi + 1))
        role = str(z.get("role", "zone"))
        prov.append({"element": zid, "element_type": "zone", "label": z.get("heading", ""), "kind": role,
                     **{f"source_{k}": v for k, v in (z.get("source") or {}).items() if v not in (None, "")}})
        for bi, b in enumerate(z.get("bullets") or []):
            item = b if isinstance(b, dict) else {"text": str(b)}
            label = " — ".join(str(item.get(k)) for k in ("title", "text") if item.get(k))
            prov.append({"element": f"{zid}-bullet-{bi+1}", "element_type": "zone_bullet", "label": label, "kind": role,
                         **{f"source_{k}": v for k, v in (item.get("source") or {}).items() if v not in (None, "")}})
        for mi, m in enumerate(z.get("metrics") or []):
            prov.append({"element": f"{zid}-metric-{mi+1}", "element_type": "metric",
                         "label": f"{m.get('value', '')} {m.get('label', '')}".strip(), "kind": role,
                         **{f"source_{k}": v for k, v in (m.get("source") or {}).items() if v not in (None, "")}})
        chart = z.get("chart") or {}
        if chart:
            prov.append({"element": f"{zid}-chart", "element_type": "mini_chart",
                         "label": "; ".join(f"{a}={b}" for a, b in zip(chart.get("labels") or [], chart.get("values") or [])),
                         "kind": role,
                         **{f"source_{k}": v for k, v in (chart.get("source") or {}).items() if v not in (None, "")}})
    return {"svg": out_svg, "width_mm": fig.W, "height_mm": fig.H, "entities": len(fig.nodes), "relations": len(fig.edges), "warnings": fig.warnings, "provenance": prov}
