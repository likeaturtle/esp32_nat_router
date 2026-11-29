#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Styling toolkit for the ESP32 NAT Router product manual (docx).

The visual language mirrors the reference document
`Movio_产品说明书.docx` in structure (A4, 微软雅黑 / Calibri typography,
tinted panels, coloured table headers, thin rules, running header and
"— n —" footer), but uses the colour palette of the firmware Web UI
(components/http_server/theme.css): warm neutral paper, deep green
accent #1A5C4A, semantic success/warning/danger tints.

Only python-docx + lxml are used.
"""
from __future__ import annotations

import re
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.enum.text import WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor, Emu

# --------------------------------------------------------------------------
# Design tokens
# --------------------------------------------------------------------------
# Palette mirrors components/http_server/theme.css (light "instrument" theme)
ACCENT = "1A5C4A"        # primary accent (deep green)
ACCENT_DARK = "14523F"   # slightly deeper green for small headings
SUCCESS = "1A7A55"
WARNING = "9A6412"
DANGER = "B3261E"
INK = "17181A"
BODY = "33363B"
BODY_SOFT = "4A4E54"
GRAY = "666A71"
GRAY_LIGHT = "8C9096"
RULE = "E3E2DC"
RULE_SOFT = "EDECE7"
PANEL = "F4F3EE"
PANEL_SOFT = "F9F8F4"
CODE_BG = "F4F3EE"
WHITE = "FFFFFF"

# aliases kept so older content modules keep working
ORANGE = ACCENT
ORANGE_DARK = ACCENT_DARK
BEIGE = PANEL
BEIGE_SOFT = PANEL_SOFT

FONT_LATIN = "Calibri"
FONT_EA = "微软雅黑"
FONT_MONO = "Consolas"

PAGE_W = Cm(21.0)
PAGE_H = Cm(29.7)
MARGIN_LR = Cm(2.2)
MARGIN_TOP = Cm(2.25)
MARGIN_BOTTOM = Cm(2.0)
TEXT_W_CM = 16.6

FIG_NO = 0
TBL_NO = 0
CH_NO = 0

KIND_LABEL = {
    "note": "注意",
    "warn": "警告",
    "tip": "提示",
    "info": "说明",
}


# --------------------------------------------------------------------------
# Low level XML helpers
# --------------------------------------------------------------------------
def _el(tag: str, **attrs):
    e = OxmlElement(tag)
    for k, v in attrs.items():
        e.set(qn("w:" + k), str(v))
    return e


def _get_or_add(parent, tag):
    e = parent.find(qn(tag))
    if e is None:
        e = OxmlElement(tag)
        parent.append(e)
    return e


def rgb(hex_str: str) -> RGBColor:
    return RGBColor.from_string(hex_str)


def set_run_font(run, size=None, bold=None, italic=None, color=None,
                 latin=FONT_LATIN, ea=FONT_EA, spacing_pt=None,
                 underline=None, caps=None):
    """Font + east-asian font for a run."""
    if latin:
        run.font.name = latin
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    if italic is not None:
        run.font.italic = italic
    if underline is not None:
        run.font.underline = underline
    if color is not None:
        run.font.color.rgb = rgb(color)
    if caps is not None:
        run.font.all_caps = caps
    rPr = run._element.get_or_add_rPr()
    rFonts = _get_or_add(rPr, "w:rFonts")
    if latin:
        rFonts.set(qn("w:ascii"), latin)
        rFonts.set(qn("w:hAnsi"), latin)
        rFonts.set(qn("w:cs"), latin)
    if ea:
        rFonts.set(qn("w:eastAsia"), ea)
    if size is not None:
        szCs = _get_or_add(rPr, "w:szCs")
        szCs.set(qn("w:val"), str(int(size * 2)))
    if spacing_pt is not None:
        sp = _get_or_add(rPr, "w:spacing")
        sp.set(qn("w:val"), str(int(spacing_pt * 20)))
    return run


def style_font(style, size=None, bold=None, color=None,
               latin=FONT_LATIN, ea=FONT_EA):
    if latin:
        style.font.name = latin
    if size is not None:
        style.font.size = Pt(size)
    if bold is not None:
        style.font.bold = bold
    if color is not None:
        style.font.color.rgb = rgb(color)
    rPr = style.element.get_or_add_rPr()
    rFonts = _get_or_add(rPr, "w:rFonts")
    rFonts.set(qn("w:ascii"), latin or FONT_LATIN)
    rFonts.set(qn("w:hAnsi"), latin or FONT_LATIN)
    rFonts.set(qn("w:eastAsia"), ea or FONT_EA)
    rFonts.set(qn("w:cs"), latin or FONT_LATIN)
    if size is not None:
        szCs = _get_or_add(rPr, "w:szCs")
        szCs.set(qn("w:val"), str(int(size * 2)))


def para_border(paragraph_or_style_element, **edges):
    """edges: top=(color, size_eighths_pt, space_pt) or None to clear."""
    pPr = paragraph_or_style_element.get_or_add_pPr() if hasattr(
        paragraph_or_style_element, "get_or_add_pPr") else paragraph_or_style_element
    pBdr = pPr.find(qn("w:pBdr"))
    if pBdr is None:
        pBdr = OxmlElement("w:pBdr")
        pPr.append(pBdr)
    order = ["top", "left", "bottom", "right", "between", "bar"]
    for edge in order:
        if edge not in edges:
            continue
        spec = edges[edge]
        tag = "w:" + edge
        old = pBdr.find(qn(tag))
        if old is not None:
            pBdr.remove(old)
        if spec is None:
            continue
        color, sz, space = spec
        el = OxmlElement(tag)
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), str(sz))
        el.set(qn("w:space"), str(space))
        el.set(qn("w:color"), color)
        pBdr.append(el)
    # keep child order valid
    children = list(pBdr)
    for c in children:
        pBdr.remove(c)
    rank = {tag: i for i, tag in enumerate(["w:top", "w:left", "w:bottom",
                                            "w:right", "w:between", "w:bar"])}
    for c in sorted(children, key=lambda e: rank.get(e.tag, 9)):
        pBdr.append(c)


def shade_cell(cell, hex_color):
    tcPr = cell._tc.get_or_add_tcPr()
    old = tcPr.find(qn("w:shd"))
    if old is not None:
        tcPr.remove(old)
    shd = _el("w:shd", val="clear", color="auto", fill=hex_color)
    tcPr.append(shd)


def cell_margins(table, top=60, bottom=60, left=110, right=110):
    tblPr = table._tbl.tblPr
    old = tblPr.find(qn("w:tblCellMar"))
    if old is not None:
        tblPr.remove(old)
    mar = OxmlElement("w:tblCellMar")
    for side, val in (("top", top), ("left", left),
                      ("bottom", bottom), ("right", right)):
        e = OxmlElement("w:" + side)
        e.set(qn("w:w"), str(val))
        e.set(qn("w:type"), "dxa")
        mar.append(e)
    tblPr.append(mar)


def table_borders(table, color=RULE, sz=4, inside_v=False,
                  outside=True, inside_h=True):
    tblPr = table._tbl.tblPr
    old = tblPr.find(qn("w:tblBorders"))
    if old is not None:
        tblPr.remove(old)
    borders = OxmlElement("w:tblBorders")
    edges = ["top", "left", "bottom", "right", "insideH", "insideV"]
    for edge in edges:
        show = outside if edge in ("top", "left", "bottom", "right") else (
            inside_h if edge == "insideH" else inside_v)
        if not show:
            continue
        e = OxmlElement("w:" + edge)
        e.set(qn("w:val"), "single")
        e.set(qn("w:sz"), str(sz))
        e.set(qn("w:space"), "0")
        e.set(qn("w:color"), color)
        borders.append(e)
    if not inside_v:
        e = OxmlElement("w:insideV")
        e.set(qn("w:val"), "nil")
        borders.append(e)
    tblPr.append(borders)


def set_row_height(row, cm=None, exact=False):
    trPr = row._tr.get_or_add_trPr()
    if cm is not None:
        h = OxmlElement("w:trHeight")
        h.set(qn("w:val"), str(int(cm * 567)))
        h.set(qn("w:hRule"), "exact" if exact else "atLeast")
        trPr.append(h)


def repeat_header(row):
    trPr = row._tr.get_or_add_trPr()
    e = OxmlElement("w:tblHeader")
    trPr.append(e)


def cant_split(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))


def set_table_width(table, width_cm=TEXT_W_CM, widths=None):
    """Fixed layout table with explicit column widths (cm)."""
    tbl = table._tbl
    tblPr = tbl.tblPr
    old = tblPr.find(qn("w:tblW"))
    if old is not None:
        tblPr.remove(old)
    tblW = OxmlElement("w:tblW")
    tblW.set(qn("w:w"), str(int(width_cm * 567)))
    tblW.set(qn("w:type"), "dxa")
    tblPr.append(tblW)
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tblPr.append(layout)
    if widths:
        for row in table.rows:
            for cell, w in zip(row.cells, widths):
                cell.width = Cm(w)
        # grid
        grid = tbl.find(qn("w:tblGrid"))
        if grid is not None:
            for i, gc in enumerate(grid.findall(qn("w:gridCol"))):
                if i < len(widths):
                    gc.set(qn("w:w"), str(int(widths[i] * 567)))


def cell_text(cell, text, size=9, bold=False, color=INK, align="left",
              latin=FONT_LATIN, ea=FONT_EA, italic=False,
              line=1.25, mono=False, space_after=0):
    cell.text = ""
    p = cell.paragraphs[0]
    pf = p.paragraph_format
    pf.space_before = Pt(0)
    pf.space_after = Pt(space_after)
    pf.line_spacing = line
    p.alignment = {"left": WD_ALIGN_PARAGRAPH.LEFT,
                   "center": WD_ALIGN_PARAGRAPH.CENTER,
                   "right": WD_ALIGN_PARAGRAPH.RIGHT}[align]
    if ("`" in text or "**" in text) and not mono:
        rich_runs(p, text, size=size, color=color, bold=bold,
                  latin=latin, ea=ea, mono_size=max(size - 0.5, 7.5))
        return p
    run = p.add_run(text)
    if mono:
        set_run_font(run, size=size, bold=bold, color=color,
                     latin=FONT_MONO, ea=FONT_MONO, italic=italic)
    else:
        set_run_font(run, size=size, bold=bold, color=color,
                     latin=latin, ea=ea, italic=italic)
    return p


# --------------------------------------------------------------------------
# Rich text
# --------------------------------------------------------------------------
TOKEN_RE = re.compile(r"(\*\*.+?\*\*|`[^`]+`)")


def rich_runs(paragraph, text, size=10.5, color=INK, bold=False,
              latin=FONT_LATIN, ea=FONT_EA, mono_size=None):
    """Add runs from a tiny markup: **bold** and `mono`."""
    for chunk in TOKEN_RE.split(text):
        if not chunk:
            continue
        if chunk.startswith("**") and chunk.endswith("**"):
            run = paragraph.add_run(chunk[2:-2])
            set_run_font(run, size=size, bold=True, color=color,
                         latin=latin, ea=ea)
        elif chunk.startswith("`") and chunk.endswith("`"):
            run = paragraph.add_run(chunk[1:-1])
            msz = mono_size or (size - 1.0)
            set_run_font(run, size=msz, bold=False, color=BODY,
                         latin=FONT_MONO, ea=FONT_MONO)
        else:
            run = paragraph.add_run(chunk)
            set_run_font(run, size=size, bold=bold, color=color,
                         latin=latin, ea=ea)
    return paragraph


# --------------------------------------------------------------------------
# Manual builder
# --------------------------------------------------------------------------
class Manual:
    def __init__(self, toc_pages=None, total_pages=None):
        self.doc = Document()
        self.toc_pages = toc_pages or {}
        self.total_pages = total_pages
        self.outline = []          # [(level, text, number)]
        self.cover_done = False
        self._pages = 1
        self._setup_page()
        self._setup_styles()
        self._setup_props()

    # ---------------- setup ----------------
    def _setup_page(self):
        s = self.doc.sections[0]
        s.page_width = PAGE_W
        s.page_height = PAGE_H
        s.left_margin = MARGIN_LR
        s.right_margin = MARGIN_LR
        s.top_margin = MARGIN_TOP
        s.bottom_margin = MARGIN_BOTTOM
        s.header_distance = Cm(1.0)
        s.footer_distance = Cm(0.9)
        self.cover_section = s

    def _setup_styles(self):
        st = self.doc.styles

        normal = st["Normal"]
        style_font(normal, size=10.5, color=BODY)
        pf = normal.paragraph_format
        pf.line_spacing = 1.45
        pf.space_before = Pt(0)
        pf.space_after = Pt(6)
        # default language: zh-CN so Word uses chinese punctuation rules
        rPr = normal.element.get_or_add_rPr()
        lang = _get_or_add(rPr, "w:lang")
        lang.set(qn("w:val"), "en-US")
        lang.set(qn("w:eastAsia"), "zh-CN")

        def new(name, base="Normal"):
            try:
                return st[name]
            except KeyError:
                s = st.add_style(name, 1)
                s.base_style = st[base]
                return s

        # body copy with 2-character first line indent
        body = new("正文")
        style_font(body, size=10.5, color=BODY)
        bpf = body.paragraph_format
        bpf.line_spacing = 1.45
        bpf.space_after = Pt(6)
        bpf.space_before = Pt(0)
        ind = body.element.get_or_add_pPr()
        _el_ind = OxmlElement("w:ind")
        _el_ind.set(qn("w:firstLine"), "420")
        _el_ind.set(qn("w:firstLineChars"), "200")
        ind.append(_el_ind)

        lead = new("导语")
        style_font(lead, size=11, color=BODY_SOFT)
        lpf = lead.paragraph_format
        lpf.line_spacing = 1.5
        lpf.space_before = Pt(2)
        lpf.space_after = Pt(10)
        lpf.left_indent = Pt(10)
        para_border(lead.element, left=(ACCENT, 10, 8))

        h1 = st["Heading 1"]
        style_font(h1, size=24, bold=True, color=INK)
        h1pf = h1.paragraph_format
        h1pf.space_before = Pt(0)
        h1pf.space_after = Pt(14)
        h1pf.line_spacing = 1.0
        h1pf.keep_with_next = True
        para_border(h1.element, bottom=(ACCENT, 18, 8))

        h2 = st["Heading 2"]
        style_font(h2, size=13.5, bold=True, color=INK)
        h2pf = h2.paragraph_format
        h2pf.space_before = Pt(15)
        h2pf.space_after = Pt(7)
        h2pf.line_spacing = 1.0
        h2pf.keep_with_next = True
        h2pf.left_indent = Pt(6.3)
        para_border(h2.element, left=(ACCENT, 22, 8))

        # outline levels drive the Word TOC field (\o "1-2" / \u)
        for name, lvl in (("Heading 1", 0), ("Heading 2", 1), ("Heading 3", 2)):
            stl = st[name]
            pPr = stl.element.get_or_add_pPr()
            if pPr.find(qn("w:outlineLvl")) is None:
                pPr.append(OxmlElement("w:outlineLvl"))
            pPr.find(qn("w:outlineLvl")).set(qn("w:val"), str(lvl))

        h3 = st["Heading 3"]
        style_font(h3, size=11, bold=True, color=ACCENT_DARK)
        h3pf = h3.paragraph_format
        h3pf.space_before = Pt(10)
        h3pf.space_after = Pt(4)
        h3pf.line_spacing = 1.2
        h3pf.keep_with_next = True

        try:
            cap = st["Table Caption"]
        except KeyError:
            cap = st.add_style("Table Caption", 1)
            cap.base_style = st["Normal"]
        style_font(cap, size=9, bold=True, color=GRAY)
        cpf = cap.paragraph_format
        cpf.space_before = Pt(8)
        cpf.space_after = Pt(3)
        cpf.line_spacing = 1.0
        cpf.keep_with_next = True

        figcap = new("图注")
        style_font(figcap, size=9, color=GRAY)
        fpf = figcap.paragraph_format
        fpf.alignment = WD_ALIGN_PARAGRAPH.CENTER
        fpf.space_before = Pt(4)
        fpf.space_after = Pt(12)
        fpf.line_spacing = 1.0

        note = new("小注")
        style_font(note, size=8.5, color=GRAY_LIGHT)
        npf = note.paragraph_format
        npf.space_before = Pt(2)
        npf.space_after = Pt(8)
        npf.line_spacing = 1.35

        toc1 = new("toc 1")
        style_font(toc1, size=10.5, color=INK, bold=True)
        t1pf = toc1.paragraph_format
        t1pf.space_before = Pt(5)
        t1pf.space_after = Pt(0)
        t1pf.line_spacing = 1.0
        t1pf.tab_stops.add_tab_stop(Cm(TEXT_W_CM - 0.1),
                                    WD_TAB_ALIGNMENT.RIGHT,
                                    WD_TAB_LEADER.DOTS)

        toc2 = new("toc 2")
        style_font(toc2, size=9.5, color=BODY)
        t2pf = toc2.paragraph_format
        t2pf.space_before = Pt(0)
        t2pf.space_after = Pt(0)
        t2pf.line_spacing = 1.0
        t2pf.left_indent = Cm(0.75)
        t2pf.tab_stops.add_tab_stop(Cm(TEXT_W_CM - 0.1),
                                    WD_TAB_ALIGNMENT.RIGHT,
                                    WD_TAB_LEADER.DOTS)

        code = new("代码")
        style_font(code, size=8.5, color=INK, latin=FONT_MONO, ea=FONT_MONO)
        cpf2 = code.paragraph_format
        cpf2.line_spacing = 1.25
        cpf2.space_before = Pt(2)
        cpf2.space_after = Pt(8)
        cpf2.left_indent = Cm(0.2)
        cpf2.right_indent = Cm(0.1)
        pPr = code.element.get_or_add_pPr()
        shd = _el("w:shd", val="clear", color="auto", fill=CODE_BG)
        pPr.append(shd)
        para_border(code.element, top=(RULE, 4, 6), bottom=(RULE, 4, 6),
                    left=(RULE, 4, 6), right=(RULE, 4, 6))

    def _setup_props(self):
        # ask Word to refresh fields (TOC page numbers) when the file is opened
        settings = self.doc.settings.element
        if settings.find(qn("w:updateFields")) is None:
            uf = OxmlElement("w:updateFields")
            uf.set(qn("w:val"), "true")
            settings.append(uf)
        cp = self.doc.core_properties
        cp.title = "MetaMate Router 产品说明书"
        cp.subject = "MetaMate Router（ESP32-S3）产品说明书"
        cp.author = "MetaMate"
        cp.keywords = "MetaMate Router, ESP32-S3, NAT, 路由器, WireGuard"
        cp.comments = "面向 MetaMate Router 整机的产品说明书，固件版本 v2.5.0"

    # ---------------- header / footer ----------------
    def start_body_section(self, header_title="ESP32 NAT Router 产品说明书",
                           header_right="2026.11（V1.0.0）"):
        """Close the cover section and create the numbered body section."""
        s = self.doc.add_section(WD_SECTION.NEW_PAGE)
        s.page_width = PAGE_W
        s.page_height = PAGE_H
        s.left_margin = MARGIN_LR
        s.right_margin = MARGIN_LR
        s.top_margin = MARGIN_TOP
        s.bottom_margin = MARGIN_BOTTOM
        s.header_distance = Cm(1.0)
        s.footer_distance = Cm(0.9)
        s.header.is_linked_to_previous = False
        s.footer.is_linked_to_previous = False

        # page numbering restarts at 1 in this section
        sectPr = s._sectPr
        pgNum = sectPr.find(qn("w:pgNumType"))
        if pgNum is None:
            pgNum = OxmlElement("w:pgNumType")
            sectPr.append(pgNum)
        pgNum.set(qn("w:start"), "1")

        # header: 3-column bordered table
        header = s.header
        header.paragraphs[0].text = ""
        tbl = header.add_table(rows=1, cols=3, width=Cm(TEXT_W_CM))
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        set_table_width(tbl, TEXT_W_CM, [5.3, 6.0, 5.3])
        cell_margins(tbl, top=40, bottom=40, left=100, right=100)
        table_borders(tbl, color=RULE, sz=4, inside_h=False, inside_v=False)
        cells = tbl.rows[0].cells
        top_par = header.paragraphs[0]
        top_par.paragraph_format.space_after = Pt(2)
        top_par.paragraph_format.line_spacing = 1.0
        cell_text(cells[0], "", size=8, color=GRAY_LIGHT)
        cell_text(cells[1], header_title, size=8, color=GRAY_LIGHT,
                  align="center")
        cell_text(cells[2], header_right, size=8, color=GRAY_LIGHT,
                  align="right")
        for c in cells:
            c.paragraphs[0].paragraph_format.space_after = Pt(3)

        # footer: — page —
        footer = s.footer
        fp = footer.paragraphs[0]
        fp.text = ""
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        fp.paragraph_format.space_before = Pt(0)
        fp.paragraph_format.space_after = Pt(0)
        r1 = fp.add_run("—  ")
        set_run_font(r1, size=8.5, color=GRAY_LIGHT)
        r2 = fp.add_run()
        set_run_font(r2, size=8.5, color=GRAY_LIGHT)
        fld = _el("w:fldSimple", instr=" PAGE ")
        r = OxmlElement("w:r")
        rPr = OxmlElement("w:rPr")
        sz = OxmlElement("w:sz")
        sz.set(qn("w:val"), "17")
        color = OxmlElement("w:color")
        color.set(qn("w:val"), GRAY_LIGHT)
        rPr.append(color)
        rPr.append(sz)
        r.append(rPr)
        t = OxmlElement("w:t")
        t.text = "1"
        r.append(t)
        fld.append(r)
        fp._p.append(fld)
        r3 = fp.add_run("  —")
        set_run_font(r3, size=8.5, color=GRAY_LIGHT)

    # ---------------- primitives ----------------
    def para(self, text="", style="正文", align=None, space_after=None,
             space_before=None, indent_first=None, size=None, color=None,
             bold=None, keep_next=False, line=None):
        p = self.doc.add_paragraph(style=style)
        if align == "center":
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif align == "right":
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        elif align == "left":
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        pf = p.paragraph_format
        if space_after is not None:
            pf.space_after = Pt(space_after)
        if space_before is not None:
            pf.space_before = Pt(space_before)
        if line is not None:
            pf.line_spacing = line
        if indent_first is not None:
            pf.first_line_indent = Pt(indent_first)
        if keep_next:
            pf.keep_with_next = True
        if text:
            rich_runs(p, text, size=size or 10.5,
                      color=color or BODY, bold=bool(bold))
        return p

    def spacer(self, pts=6, style="Normal"):
        p = self.doc.add_paragraph(style=style)
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = Pt(pts)
        r = p.add_run("")
        set_run_font(r, size=1)
        return p

    def page_break(self):
        from docx.enum.text import WD_BREAK
        p = self.doc.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.add_run().add_break(WD_BREAK.PAGE)
        return p

    # ---------------- headings ----------------
    def h1(self, num, title, toc=True):
        global CH_NO
        text = f"{num}  {title}" if num else title
        p = self.doc.add_paragraph(style="Heading 1")
        p.paragraph_format.page_break_before = True
        # number in orange, title in ink
        if num:
            r = p.add_run(f"{num}  ")
            set_run_font(r, size=24, bold=True, color=ACCENT)
        r = p.add_run(title)
        set_run_font(r, size=24, bold=True, color=INK)
        if toc:
            self.outline.append((1, text))
        return p

    def h2(self, num, title, toc=True):
        text = f"{num}  {title}" if num else title
        p = self.doc.add_paragraph(style="Heading 2")
        if num:
            r = p.add_run(f"{num}  ")
            set_run_font(r, size=13.5, bold=True, color=ACCENT)
        r = p.add_run(title)
        set_run_font(r, size=13.5, bold=True, color=INK)
        if toc:
            self.outline.append((2, text))
        return p

    def h3(self, title):
        p = self.doc.add_paragraph(style="Heading 3")
        r = p.add_run(title)
        set_run_font(r, size=11, bold=True, color=ACCENT_DARK)
        return p

    # ---------------- content blocks ----------------
    def p(self, text):
        return self.para(text, style="正文")

    def lead(self, text):
        return self.para(text, style="导语")

    def bullets(self, items, char="▪", color=ACCENT):
        for item in items:
            p = self.doc.add_paragraph(style="正文")
            pf = p.paragraph_format
            pf.first_line_indent = Pt(-12)
            pf.left_indent = Pt(24)
            pf.space_after = Pt(4)
            r = p.add_run(char + "  ")
            set_run_font(r, size=10.5, bold=True, color=color)
            rich_runs(p, item, size=10.5, color=BODY)

    def steps(self, items):
        for i, item in enumerate(items, 1):
            p = self.doc.add_paragraph(style="正文")
            pf = p.paragraph_format
            pf.first_line_indent = Pt(-18)
            pf.left_indent = Pt(30)
            pf.space_after = Pt(5)
            r = p.add_run(f"{i:02d}  ")
            set_run_font(r, size=10, bold=True, color=ACCENT)
            rich_runs(p, item, size=10.5, color=BODY)

    def note(self, text):
        p = self.para(text, style="小注")
        return p

    def code(self, text):
        p = self.doc.add_paragraph(style="代码")
        p.paragraph_format.keep_together = True
        lines = text.strip("\n").split("\n")
        for i, line in enumerate(lines):
            if i:
                p.add_run().add_break()
            r = p.add_run(line)
            set_run_font(r, size=8.5, color=INK, latin=FONT_MONO,
                         ea=FONT_MONO)
        return p

    # ---------------- table ----------------
    def table(self, caption, header, rows, widths=None, first_bold=False,
              size=9, header_size=9, align=None, note=None,
              row_h_cm=0.34, header_fill=ACCENT, zebra=True):
        global TBL_NO
        TBL_NO += 1
        cap = self.para(caption, style="Table Caption")
        cap.paragraph_format.keep_with_next = True
        ncols = len(header) if header else len(rows[0])
        if widths is None:
            widths = [TEXT_W_CM / ncols] * ncols
        t = self.doc.add_table(rows=0, cols=ncols)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        set_table_width(t, sum(widths), widths)
        table_borders(t, color=RULE, sz=4, inside_h=True, inside_v=False)
        cell_margins(t, top=70, bottom=70, left=110, right=110)

        if header:
            row = t.add_row()
            set_row_height(row, row_h_cm)
            repeat_header(row)
            cant_split(row)
            for i, txt in enumerate(header):
                c = row.cells[i]
                shade_cell(c, header_fill)
                cell_text(c, txt, size=header_size, bold=True, color=WHITE,
                          align="center" if i == 0 else "left")
        for ri, data in enumerate(rows):
            row = t.add_row()
            set_row_height(row, row_h_cm)
            cant_split(row)
            for ci, txt in enumerate(data):
                c = row.cells[ci]
                bold = first_bold and ci == 0
                cell_text(c, txt, size=size, bold=bold,
                          color=INK if bold else BODY,
                          align=("left" if align is None else align))
                if zebra and ri % 2 == 1:
                    shade_cell(c, PANEL_SOFT)
        if note:
            p = self.doc.add_paragraph(style="小注")
            rich_runs(p, note, size=8.5, color=GRAY_LIGHT)
        else:
            p = self.doc.add_paragraph(style="Normal")
            p.paragraph_format.space_after = Pt(8)
            p.paragraph_format.line_spacing = Pt(4)
            r = p.add_run("")
            set_run_font(r, size=1)
        return t

    # ---------------- callout ----------------
    def callout(self, kind, title, lines):
        """Tinted panel with a thick semantic left rule (Web UI callout style)."""
        bar = {"warn": DANGER, "tip": SUCCESS, "note": ACCENT,
               "info": GRAY}.get(kind, ACCENT)
        bg = "FBF0EE" if kind == "warn" else PANEL
        t = self.doc.add_table(rows=1, cols=1)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        set_table_width(t, TEXT_W_CM, [TEXT_W_CM])
        tblPr = t._tbl.tblPr
        borders = OxmlElement("w:tblBorders")
        for edge, val, color, sz in (
                ("top", "nil", RULE, 4),
                ("bottom", "nil", RULE, 4),
                ("right", "nil", RULE, 4),
                ("left", "single", bar, 24),
                ("insideH", "nil", RULE, 4),
                ("insideV", "nil", RULE, 4)):
            e = OxmlElement("w:" + edge)
            e.set(qn("w:val"), val)
            e.set(qn("w:sz"), str(sz))
            e.set(qn("w:space"), "0")
            e.set(qn("w:color"), color)
            borders.append(e)
        tblPr.append(borders)
        cell_margins(t, top=140, bottom=140, left=220, right=220)
        cell = t.rows[0].cells[0]
        shade_cell(cell, bg)
        cell.text = ""
        tp = cell.paragraphs[0]
        tp.paragraph_format.space_before = Pt(0)
        tp.paragraph_format.space_after = Pt(4)
        tp.paragraph_format.line_spacing = 1.1
        r = tp.add_run(title)
        set_run_font(r, size=9, bold=True, color=bar)
        for line in lines:
            p = cell.add_paragraph()
            pf = p.paragraph_format
            pf.space_before = Pt(0)
            pf.space_after = Pt(2)
            pf.line_spacing = 1.45
            rich_runs(p, line, size=9, color=BODY_SOFT)
        after = self.doc.add_paragraph(style="Normal")
        after.paragraph_format.space_after = Pt(8)
        after.paragraph_format.line_spacing = Pt(4)
        after.add_run("")
        return t

    # ---------------- figures ----------------
    def figure(self, image_path, width_cm, caption=None, border=True,
               space_after=10):
        global FIG_NO
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.keep_with_next = bool(caption)
        run = p.add_run()
        shape = run.add_picture(image_path, width=Cm(width_cm))
        if border:
            self._picture_border(shape)
        if caption:
            FIG_NO += 1
            cp = self.doc.add_paragraph(style="图注")
            cp.paragraph_format.space_after = Pt(space_after)
            r = cp.add_run(caption)
            set_run_font(r, size=9, color=GRAY)
        return shape

    @staticmethod
    def _picture_border(shape, color=RULE, width_pt=0.75):
        try:
            inline = shape._inline
            spPr = inline.graphic.graphicData.pic.spPr
        except Exception:
            return
        ln = OxmlElement("a:ln")
        ln.set("w", str(int(width_pt * 12700)))
        fill = OxmlElement("a:solidFill")
        clr = OxmlElement("a:srgbClr")
        clr.set("val", color)
        fill.append(clr)
        ln.append(fill)
        spPr.append(ln)

    # ---------------- table of contents ----------------
    def toc_block(self):
        """Return (marker_paragraph, build_callable)."""
        marker = self.doc.add_paragraph()
        marker.paragraph_format.space_before = Pt(0)
        marker.paragraph_format.space_after = Pt(0)
        return marker

    def build_toc(self, marker):
        """TOC heading plus a real Word TOC field with cached entries.

        The cached result carries the page numbers resolved from the rendered
        PDF; updateFields makes Word refresh them when the document is opened.
        """
        elems = []
        kicker = self.doc.add_paragraph(style="Normal")
        kicker.paragraph_format.page_break_before = True
        kicker.paragraph_format.space_before = Pt(0)
        kicker.paragraph_format.space_after = Pt(2)
        kicker.paragraph_format.keep_with_next = True
        r = kicker.add_run("CONTENTS")
        set_run_font(r, size=8.5, bold=True, color=ACCENT, spacing_pt=1.2)
        elems.append(kicker._p)

        title = self.doc.add_paragraph(style="Normal")
        title.paragraph_format.space_before = Pt(0)
        title.paragraph_format.space_after = Pt(14)
        title.paragraph_format.keep_with_next = True
        para_border(title._p, bottom=(ACCENT, 12, 6))
        r = title.add_run("目　录")
        set_run_font(r, size=24, bold=True, color=INK)
        elems.append(title._p)

        entries = list(self.outline)
        last_p = None
        for idx, (level, text) in enumerate(entries):
            style = "toc 1" if level == 1 else "toc 2"
            p = self.doc.add_paragraph(style=style)
            last_p = p
            if idx == 0:
                # field begin + instruction + separator, then the cached result
                rb = p.add_run()
                set_run_font(rb, size=10.5)
                rb._r.append(_el("w:fldChar", fldCharType="begin", dirty="true"))
                ri = p.add_run()
                it = OxmlElement("w:instrText")
                it.set(qn("xml:space"), "preserve")
                it.text = ' TOC \\o "1-2" \\h \\z \\u '
                ri._r.append(it)
                rs = p.add_run()
                set_run_font(rs, size=10.5)
                rs._r.append(_el("w:fldChar", fldCharType="separate"))
            r = p.add_run(text)
            set_run_font(r, size=10.5 if level == 1 else 10,
                         bold=(level == 1), color=INK if level == 1 else BODY)
            page = self.toc_pages.get(" ".join(text.split()), 0)
            r = p.add_run("\t" + (str(page) if page else "—"))
            set_run_font(r, size=10 if level == 1 else 9.5,
                         bold=(level == 1),
                         color=GRAY if level == 1 else GRAY_LIGHT)
            elems.append(p._p)

        if last_p is not None:
            re_ = last_p.add_run()
            set_run_font(re_, size=10.5)
            re_._r.append(_el("w:fldChar", fldCharType="end"))

        hint = self.doc.add_paragraph(style="小注")
        hint.paragraph_format.space_before = Pt(10)
        r = hint.add_run(
            "提示：目录由 Word 自动生成。若页码未刷新，请右键单击目录并选择"
            "“更新域”（或按 F9）后选择“更新整个目录”。")
        set_run_font(r, size=8.5, color=GRAY_LIGHT)
        elems.append(hint._p)

        for e in elems:
            marker._p.addprevious(e)
        marker._p.getparent().remove(marker._p)

    def save(self, path):
        self.doc.save(path)
