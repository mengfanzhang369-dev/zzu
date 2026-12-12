"""Minimal OOXML (PPTX) writer without python-pptx.

Builds a 16:9 deck whose text is real editable text, images are embedded, and
optionally reuses an existing .pptx template's theme, slide size and blank
layout so the output inherits the organizer's master.
"""
from __future__ import annotations

import os
import re
import shutil
import zipfile
from dataclasses import dataclass, field
from xml.sax.saxutils import escape

EMU_IN = 914400
NS_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def emu(inches: float) -> int:
    return int(round(inches * EMU_IN))


def esc(s) -> str:
    return escape(str(s), {'"': "&quot;"})


@dataclass
class Paragraph:
    text: str
    size: float = 16
    bold: bool = False
    color: str = "222222"
    align: str = "l"
    bullet: bool = False
    level: int = 0
    space_after: float = 6
    italic: bool = False


@dataclass
class Slide:
    shapes: list[str] = field(default_factory=list)
    images: list[tuple[str, str]] = field(default_factory=list)  # (path, rId)
    notes: str = ""


class Deck:
    def __init__(self, width_in: float = 13.333, height_in: float = 7.5,
                 colors: dict | None = None, fonts: tuple[str, str] = ("Noto Sans", "Noto Sans CJK SC"),
                 template: str | None = None):
        self.W, self.H = width_in, height_in
        self.colors = colors or {
            "dk1": "1A1A1A", "lt1": "FFFFFF", "dk2": "2F4B6E", "lt2": "EAF1FB",
            "accent1": "2F4B6E", "accent2": "C0504D", "accent3": "4F81BD",
            "accent4": "9BBB59", "accent5": "8064A2", "accent6": "4BACC6",
        }
        self.font_latin, self.font_ea = fonts
        self.slides: list[Slide] = []
        self.template = template if template and os.path.exists(template) else None
        self.template_parts: dict[str, bytes] = {}
        self.template_layout = "ppt/slideLayouts/slideLayout3.xml"
        if self.template:
            self._read_template()

    # ---------- template ----------
    def _read_template(self) -> None:
        try:
            with zipfile.ZipFile(self.template) as z:
                self.template_parts = {n: z.read(n) for n in z.namelist()}
            pres = self.template_parts.get("ppt/presentation.xml", b"").decode("utf-8", "replace")
            m = re.search(r'<p:sldSz[^>]*cx="(\d+)"[^>]*cy="(\d+)"', pres)
            if m:
                self.W, self.H = int(m.group(1)) / EMU_IN, int(m.group(2)) / EMU_IN
            theme = self.template_parts.get("ppt/theme/theme1.xml", b"").decode("utf-8", "replace")
            for key in ("dk1", "lt1", "dk2", "lt2", "accent1", "accent2", "accent3", "accent4", "accent5", "accent6"):
                mm = re.search(rf'<a:{key}>.*?<a:srgbClr val="([0-9A-Fa-f]{{6}})"', theme, re.S)
                if mm:
                    self.colors[key] = mm.group(1).upper()
            fm = re.search(r'<a:majorFont>.*?<a:latin typeface="([^"]+)"', theme, re.S)
            if fm:
                self.font_latin = fm.group(1)
            fe = re.search(r'<a:majorFont>.*?<a:ea typeface="([^"]+)"', theme, re.S)
            if fe and fe.group(1):
                self.font_ea = fe.group(1)
            # prefer the layout with no placeholders (usually blank)
            layouts = sorted([n for n in self.template_parts if re.match(r"ppt/slideLayouts/slideLayout\d+\.xml$", n)])
            best = None
            for lay in layouts:
                xml = self.template_parts[lay].decode("utf-8", "replace")
                n_ph = len(re.findall(r"<p:ph\b", xml))
                if n_ph == 0:
                    best = lay
                    break
                if best is None or n_ph < best[1]:
                    best = (lay, n_ph)
            if isinstance(best, str):
                self.template_layout = best
            elif best:
                self.template_layout = best[0]
        except Exception:  # noqa: BLE001
            self.template = None
            self.template_parts = {}

    def layout_rid(self, pres_rels: str) -> str:
        if not self.template:
            return "rId1"
        target = "/" + self.template_layout
        for m in re.finditer(r'<Relationship[^>]*Id="([^"]+)"[^>]*Target="([^"]+)"', pres_rels):
            if m.group(2).lstrip("/") == self.template_layout.lstrip("/") or m.group(2).endswith(os.path.basename(self.template_layout)):
                return m.group(1)
        return "rId1"

    # ---------- shapes ----------
    def textbox(self, slide: Slide, x, y, w, h, paras: list[Paragraph], fill: str | None = None,
                line: str | None = None, anchor: str = "t", wrap: bool = True, name: str = "Text") -> None:
        sid = len(slide.shapes) + 2
        body = []
        for p in paras:
            ppr = f'<a:pPr algn="{p.align}" marL="{emu(0.0) if not p.bullet else emu(0.22)}" indent="{0 if not p.bullet else -emu(0.18)}">'
            ppr += f'<a:spcAft><a:spcPts val="{int(p.space_after*100)}"/></a:spcAft>'
            ppr += f'<a:buFont typeface="Arial"/><a:buChar char="•"/>' if p.bullet else '<a:buNone/>'
            ppr += "</a:pPr>"
            runs = []
            for chunk in str(p.text).split("\n"):
                if chunk is not p.text.split("\n")[0]:
                    runs.append('<a:br/>')
                runs.append(
                    f'<a:r><a:rPr lang="zh-CN" sz="{int(p.size*100)}" b="{1 if p.bold else 0}" i="{1 if p.italic else 0}" dirty="0">'
                    f'<a:solidFill><a:srgbClr val="{p.color}"/></a:solidFill>'
                    f'<a:latin typeface="{esc(self.font_latin)}"/><a:ea typeface="{esc(self.font_ea)}"/></a:rPr>'
                    f'<a:t>{esc(chunk)}</a:t></a:r>'
                )
            body.append(f"<a:p>{ppr}{''.join(runs)}</a:p>")
        fill_xml = f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill>' if fill else "<a:noFill/>"
        line_xml = f'<a:ln w="12700"><a:solidFill><a:srgbClr val="{line}"/></a:solidFill></a:ln>' if line else "<a:ln><a:noFill/></a:ln>"
        sp = (
            f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}" name="{esc(name)} {sid}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{emu(x)}" y="{emu(y)}"/><a:ext cx="{emu(w)}" cy="{emu(h)}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>{fill_xml}{line_xml}</p:spPr>'
            f'<p:txBody><a:bodyPr wrap="{"square" if wrap else "none"}" anchor="{anchor}" lIns="{emu(0.05)}" tIns="{emu(0.03)}" rIns="{emu(0.05)}" bIns="{emu(0.03)}"/>'
            f'<a:lstStyle/>{"".join(body)}</p:txBody></p:sp>'
        )
        slide.shapes.append(sp)

    def rect(self, slide: Slide, x, y, w, h, fill: str, line: str | None = None, radius: bool = False, name: str = "Shape") -> None:
        sid = len(slide.shapes) + 2
        geom = "roundRect" if radius else "rect"
        line_xml = f'<a:ln w="12700"><a:solidFill><a:srgbClr val="{line}"/></a:solidFill></a:ln>' if line else "<a:ln><a:noFill/></a:ln>"
        sp = (
            f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}" name="{esc(name)} {sid}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{emu(x)}" y="{emu(y)}"/><a:ext cx="{emu(w)}" cy="{emu(h)}"/></a:xfrm>'
            f'<a:prstGeom prst="{geom}"><a:avLst/></a:prstGeom>'
            f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill>{line_xml}</p:spPr></p:sp>'
        )
        slide.shapes.append(sp)

    def picture(self, slide: Slide, path: str, x, y, w, h, name: str = "Picture") -> None:
        sid = len(slide.shapes) + 2
        rid = f"rId{len(slide.images) + 2}"
        slide.images.append((path, rid))
        sp = (
            f'<p:pic><p:nvPicPr><p:cNvPr id="{sid}" name="{esc(name)} {sid}"/>'
            f'<p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>'
            f'<p:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
            f'<p:spPr><a:xfrm><a:off x="{emu(x)}" y="{emu(y)}"/><a:ext cx="{emu(w)}" cy="{emu(h)}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>'
        )
        slide.shapes.append(sp)

    def table(self, slide: Slide, x, y, w, h, header: list[str], rows: list[list[str]],
              size: float = 12, header_fill: str | None = None,
              cell_colors: dict[int, dict[str, str]] | None = None,
              col_widths: list[float] | None = None) -> None:
        sid = len(slide.shapes) + 2
        ncol = max(1, len(header) or max((len(r) for r in rows), default=1))
        if col_widths and len(col_widths) == ncol and sum(col_widths) > 0:
            total = sum(col_widths)
            widths = [w * value / total for value in col_widths]
        else:
            widths = [w / ncol] * ncol
        header_fill = header_fill or self.colors.get("accent1", "2F4B6E")
        cell_colors = cell_colors or {}
        trs = []

        def cell(text, bold=False, fill=None, color="222222", j=None):
            if j is not None:
                color = cell_colors.get(j, {}).get(str(text), color)
            fill_xml = f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill>' if fill else "<a:noFill/>"
            return (
                f'<a:tc><a:txBody><a:bodyPr/><a:lstStyle/><a:p><a:pPr algn="l"/>'
                f'<a:r><a:rPr lang="zh-CN" sz="{int(size*100)}" b="{1 if bold else 0}" dirty="0">'
                f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'
                f'<a:latin typeface="{esc(self.font_latin)}"/><a:ea typeface="{esc(self.font_ea)}"/></a:rPr>'
                f'<a:t>{esc(text)}</a:t></a:r></a:p></a:txBody>'
                f'<a:tcPr marL="{emu(0.06)}" marR="{emu(0.06)}">{fill_xml}</a:tcPr></a:tc>'
            )

        trs.append(f'<a:tr h="{emu(h/max(1,len(rows)+1))}">' + "".join(cell(c, True, header_fill, "FFFFFF") for c in header) + "</a:tr>")
        for i, r in enumerate(rows):
            fill = "F3F6FA" if i % 2 == 0 else None
            trs.append(f'<a:tr h="{emu(h/max(1,len(rows)+1))}">' + "".join(cell(str(c), False, fill, j=j) for j, c in enumerate(r)) + "</a:tr>")
        grid = "".join(f'<a:gridCol w="{emu(colw)}"/>' for colw in widths)
        sp = (
            f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="{sid}" name="Table {sid}"/>'
            f'<p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr>'
            f'<p:xfrm><a:off x="{emu(x)}" y="{emu(y)}"/><a:ext cx="{emu(w)}" cy="{emu(h)}"/></p:xfrm>'
            f'<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table">'
            f'<a:tbl><a:tblPr firstRow="1" bandRow="1"/><a:tblGrid>{grid}</a:tblGrid>{"".join(trs)}</a:tbl>'
            f'</a:graphicData></a:graphic></p:graphicFrame>'
        )
        slide.shapes.append(sp)

    # ---------- save ----------
    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        if self.template:
            self._save_from_template(path)
        else:
            self._save_fresh(path)

    def _slide_xml(self, slide: Slide) -> str:
        return (
            f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<p:sld xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}">'
            f'<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            f'<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            + "".join(slide.shapes)
            + "</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>"
        )

    def _save_fresh(self, path: str) -> None:
        ct = [
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
            '<Default Extension="xml" ContentType="application/xml"/>',
            '<Default Extension="png" ContentType="image/png"/>',
            '<Default Extension="jpeg" ContentType="image/jpeg"/>',
            '<Default Extension="jpg" ContentType="image/jpeg"/>',
            '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>',
            '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>',
            '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>',
            '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>',
            '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>',
        ]
        for i in range(len(self.slides)):
            ct.append(f'<Override PartName="/ppt/slides/slide{i+1}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>')
        for i in range(3):
            ct.append(f'<Override PartName="/ppt/slideLayouts/slideLayout{i+1}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>')
        ct.append("</Types>")

        rels = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
            '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
            "</Relationships>"
        )
        pres_rels = [
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">',
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>',
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="theme/theme1.xml"/>',
        ]
        for i in range(len(self.slides)):
            pres_rels.append(f'<Relationship Id="rId{100+i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{i+1}.xml"/>')
        pres_rels.append("</Relationships>")
        sld_ids = "".join(f'<p:sldId id="{256+i}" r:id="rId{100+i}"/>' for i in range(len(self.slides)))
        pres = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<p:presentation xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}">'
            '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
            f'<p:sldIdLst>{sld_ids}</p:sldIdLst>'
            f'<p:sldSz cx="{emu(self.W)}" cy="{emu(self.H)}" type="screen16x9"/>'
            '<p:notesSz cx="6858000" cy="9144000"/></p:presentation>'
        )
        master = self._master_xml()
        master_rels = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout2.xml"/>'
            '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout3.xml"/>'
            '<Relationship Id="rId4" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>'
            "</Relationships>"
        )
        theme = self._theme_xml()
        core = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            '<dc:title>Academic presentation</dc:title><dc:creator>provenance-slides</dc:creator>'
            '<dcterms:created xsi:type="dcterms:W3CDTF">2026-01-01T00:00:00Z</dcterms:created>'
            '</cp:coreProperties>'
        )
        app = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
            'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
            '<Application>provenance-slides</Application></Properties>'
        )
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", "".join(ct))
            z.writestr("_rels/.rels", rels)
            z.writestr("docProps/core.xml", core)
            z.writestr("docProps/app.xml", app)
            z.writestr("ppt/presentation.xml", pres)
            z.writestr("ppt/_rels/presentation.xml.rels", "".join(pres_rels))
            z.writestr("ppt/slideMasters/slideMaster1.xml", master)
            z.writestr("ppt/slideMasters/_rels/slideMaster1.xml.rels", master_rels)
            z.writestr("ppt/theme/theme1.xml", theme)
            for i in range(3):
                z.writestr(f"ppt/slideLayouts/slideLayout{i+1}.xml", self._layout_xml(i))
                z.writestr(f"ppt/slideLayouts/_rels/slideLayout{i+1}.xml.rels",
                           '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                           '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                           f'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>'
                           "</Relationships>")
            for i, s in enumerate(self.slides):
                z.writestr(f"ppt/slides/slide{i+1}.xml", self._slide_xml(s))
                rel = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
                       '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">',
                       '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout3.xml"/>']
                for j, (img, rid) in enumerate(s.images):
                    rel.append(f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/image{i+1}_{j+1}{os.path.splitext(img)[1]}"/>')
                rel.append("</Relationships>")
                z.writestr(f"ppt/slides/_rels/slide{i+1}.xml.rels", "".join(rel))
                for j, (img, _) in enumerate(s.images):
                    z.writestr(f"ppt/media/image{i+1}_{j+1}{os.path.splitext(img)[1]}", open(img, "rb").read())

    def _save_from_template(self, path: str) -> None:
        # Read the template, append slides, keep master/theme/layouts intact.
        parts = dict(self.template_parts)
        pres = parts.get("ppt/presentation.xml", b"").decode("utf-8", "replace")
        pres_rels = parts.get("ppt/_rels/presentation.xml.rels", b"").decode("utf-8", "replace")
        layout_rid = self.layout_rid(pres_rels)
        existing = len(re.findall(r"<p:sldId\b", pres))
        max_rid = max([int(x) for x in re.findall(r'Id="rId(\d+)"', pres_rels)] or [0])
        next_id = 256 + existing
        ids, rels, ctypes = [], [], []
        for i, s in enumerate(self.slides):
            n = existing + i + 1
            part = f"ppt/slides/slide{n}.xml"
            parts[part] = self._slide_xml(s).encode("utf-8")
            rid = f"rId{max_rid + i + 1}"
            rels.append(f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{n}.xml"/>')
            ids.append(f'<p:sldId id="{next_id + i}" r:id="{rid}"/>')
            ctypes.append(f'<Override PartName="/{part}" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>')
            slide_rel = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
                         '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">',
                         f'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/{os.path.basename(self.template_layout)}"/>']
            for j, (img, img_rid) in enumerate(s.images):
                slide_rel.append(f'<Relationship Id="{img_rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/image{n}_{j+1}{os.path.splitext(img)[1]}"/>')
            slide_rel.append("</Relationships>")
            parts[f"ppt/slides/_rels/slide{n}.xml.rels"] = "".join(slide_rel).encode("utf-8")
            for j, (img, _) in enumerate(s.images):
                parts[f"ppt/media/image{n}_{j+1}{os.path.splitext(img)[1]}"] = open(img, "rb").read()

        pres = pres.replace("</p:sldIdLst>", "".join(ids) + "</p:sldIdLst>") if "</p:sldIdLst>" in pres else pres
        pres_rels = pres_rels.replace("</Relationships>", "".join(rels) + "</Relationships>")
        ct = parts.get("[Content_Types].xml", b"").decode("utf-8", "replace")
        ct = ct.replace("</Types>", "".join(ctypes) + "</Types>")
        parts["ppt/presentation.xml"] = pres.encode("utf-8")
        parts["ppt/_rels/presentation.xml.rels"] = pres_rels.encode("utf-8")
        parts["[Content_Types].xml"] = ct.encode("utf-8")
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for n, data in parts.items():
                z.writestr(n, data)

    def _theme_xml(self) -> str:
        c = self.colors
        return (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<a:theme xmlns:a="{NS_A}" name="ProvenanceTheme"><a:themeElements>'
            f'<a:clrScheme name="Provenance">'
            f'<a:dk1><a:srgbClr val="{c.get("dk1","1A1A1A")}"/></a:dk1><a:lt1><a:srgbClr val="{c.get("lt1","FFFFFF")}"/></a:lt1>'
            f'<a:dk2><a:srgbClr val="{c.get("dk2","2F4B6E")}"/></a:dk2><a:lt2><a:srgbClr val="{c.get("lt2","EAF1FB")}"/></a:lt2>'
            f'<a:accent1><a:srgbClr val="{c.get("accent1","2F4B6E")}"/></a:accent1>'
            f'<a:accent2><a:srgbClr val="{c.get("accent2","C0504D")}"/></a:accent2>'
            f'<a:accent3><a:srgbClr val="{c.get("accent3","4F81BD")}"/></a:accent3>'
            f'<a:accent4><a:srgbClr val="{c.get("accent4","9BBB59")}"/></a:accent4>'
            f'<a:accent5><a:srgbClr val="{c.get("accent5","8064A2")}"/></a:accent5>'
            f'<a:accent6><a:srgbClr val="{c.get("accent6","4BACC6")}"/></a:accent6>'
            f'<a:hlink><a:srgbClr val="0563C1"/></a:hlink><a:folHlink><a:srgbClr val="954F72"/></a:folHlink></a:clrScheme>'
            f'<a:fontScheme name="Provenance"><a:majorFont><a:latin typeface="{esc(self.font_latin)}"/><a:ea typeface="{esc(self.font_ea)}"/><a:cs typeface=""/></a:majorFont>'
            f'<a:minorFont><a:latin typeface="{esc(self.font_latin)}"/><a:ea typeface="{esc(self.font_ea)}"/><a:cs typeface=""/></a:minorFont></a:fontScheme>'
            '<a:fmtScheme name="Provenance">'
            '<a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst>'
            '<a:lnStyleLst><a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln><a:ln w="12700"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln><a:ln w="19050"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst>'
            '<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>'
            '<a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst>'
            '</a:fmtScheme></a:themeElements></a:theme>'
        )

    def _master_xml(self) -> str:
        return (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<p:sldMaster xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}">'
            '<p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'
            '<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            '</p:spTree></p:cSld>'
            '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
            '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/><p:sldLayoutId id="2147483650" r:id="rId2"/><p:sldLayoutId id="2147483651" r:id="rId3"/></p:sldLayoutIdLst>'
            '<p:txStyles><p:titleStyle><a:lvl1pPr algn="l"><a:defRPr sz="3200" b="1"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill><a:latin typeface="+mj-lt"/><a:ea typeface="+mj-ea"/></a:defRPr></a:lvl1pPr></p:titleStyle>'
            '<p:bodyStyle><a:lvl1pPr algn="l"><a:defRPr sz="1600"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill><a:latin typeface="+mn-lt"/><a:ea typeface="+mn-ea"/></a:defRPr></a:lvl1pPr></p:bodyStyle>'
            '<p:otherStyle><a:lvl1pPr algn="l"><a:defRPr sz="1400"/></a:lvl1pPr></p:otherStyle></p:txStyles>'
            '</p:sldMaster>'
        )

    def _layout_xml(self, idx: int) -> str:
        titles = ["Title Slide", "Title and Content", "Blank"]
        ph = ""
        if idx == 0:
            ph = ('<p:sp><p:nvSpPr><p:cNvPr id="2" name="Title 1"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>'
                  '<p:spPr><a:xfrm><a:off x="914400" y="1828800"/><a:ext cx="10363200" cy="1600200"/></a:xfrm></p:spPr>'
                  '<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="zh-CN"/><a:t>Title</a:t></a:r></a:p></p:txBody></p:sp>'
                  '<p:sp><p:nvSpPr><p:cNvPr id="3" name="Subtitle 2"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="subTitle" idx="1"/></p:nvPr></p:nvSpPr>'
                  '<p:spPr><a:xfrm><a:off x="914400" y="3657600"/><a:ext cx="10363200" cy="914400"/></a:xfrm></p:spPr>'
                  '<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="zh-CN"/><a:t>Subtitle</a:t></a:r></a:p></p:txBody></p:sp>')
        elif idx == 1:
            ph = ('<p:sp><p:nvSpPr><p:cNvPr id="2" name="Title 1"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>'
                  '<p:spPr><a:xfrm><a:off x="609600" y="365760"/><a:ext cx="10972800" cy="914400"/></a:xfrm></p:spPr>'
                  '<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="zh-CN"/><a:t>Title</a:t></a:r></a:p></p:txBody></p:sp>'
                  '<p:sp><p:nvSpPr><p:cNvPr id="3" name="Content 2"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph idx="1"/></p:nvPr></p:nvSpPr>'
                  '<p:spPr><a:xfrm><a:off x="609600" y="1463040"/><a:ext cx="10972800" cy="5029200"/></a:xfrm></p:spPr>'
                  '<p:txBody><a:bodyPr/><a:lstStyle/><a:p/></p:txBody></p:sp>')
        return (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<p:sldLayout xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}" type="{"title" if idx==0 else ("obj" if idx==1 else "blank")}">'
            f'<p:cSld name="{titles[idx]}"><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            f'{ph}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>'
        )
