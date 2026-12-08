"""
gdd_render.py — 《长夜》设计文档渲染器

把 content 模块里的块列表渲染成排版好的 docx。
块格式: (kind, payload)
  ("h1", "标题") / ("h2", ...) / ("h3", ...)
  ("p", "正文")
  ("bullets", ["条目", ...])
  ("numbers", ["条目", ...])
  ("table", {"header": [...], "rows": [[...]], "widths": [cm...], "size": 9.5})
  ("callout", "标注框文字")          设计批注 / 重点提示
  ("quote", "引言")
  ("pagebreak", None)
  ("hr", None)
  ("kv", [(k, v), ...])              键值小表
"""
from __future__ import annotations

import sys

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

# ------------------------------------------------------------------ 主题

FONT_CN = "PingFang SC"
FONT_MONO = "Menlo"

INK = RGBColor(0x1A, 0x1C, 0x2C)      # 正文近黑
MUTED = RGBColor(0x5A, 0x62, 0x7A)    # 次要文字
ACCENT = RGBColor(0xB1, 0x3E, 0x53)   # 强调红
WARM = RGBColor(0xEF, 0x7D, 0x57)     # 暖橙
GOLD = RGBColor(0xD9, 0x9A, 0x2B)     # 金

HEADER_FILL = "29366F"    # 表头深藏蓝
ROW_FILL_A = "FFFFFF"
ROW_FILL_B = "F2F4F9"
CALLOUT_FILL = "FFF6E8"
CALLOUT_EDGE = "EF7D57"
QUOTE_FILL = "F4F6FB"
QUOTE_EDGE = "29366F"


# ------------------------------------------------------------------ 底层工具

def _set_run(run, size=None, bold=None, color=None, name=FONT_CN, italic=None):
    if name:
        run.font.name = name
        rPr = run._element.get_or_add_rPr()
        rFonts = rPr.find(qn("w:rFonts"))
        if rFonts is None:
            rFonts = OxmlElement("w:rFonts")
            rPr.append(rFonts)
        rFonts.set(qn("w:ascii"), name)
        rFonts.set(qn("w:hAnsi"), name)
        rFonts.set(qn("w:eastAsia"), name)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    if italic is not None:
        run.font.italic = italic
    if color is not None:
        run.font.color.rgb = color


def _emit_rich(paragraph, text, size=10.5, color=None, base_bold=False,
               italic=False, name=FONT_CN):
    """把 `**加粗**` 解析成多个 run，避免星号直接显示出来。"""
    if color is None:
        color = INK
    for i, part in enumerate(str(text).split("**")):
        if not part:
            continue
        run = paragraph.add_run(part)
        _set_run(run, size=size, color=color,
                 bold=(base_bold or i % 2 == 1), italic=italic, name=name)


TBLPR_ORDER = ["tblStyle", "tblpPr", "tblOverlap", "bidiVisual", "tblStyleRowBandSize",
               "tblStyleColBandSize", "tblW", "jc", "tblCellSpacing", "tblInd", "tblBorders",
               "shd", "tblLayout", "tblCellMar", "tblLook", "tblCaption", "tblDescription"]

TCPR_ORDER = ["cnfStyle", "tcW", "gridSpan", "hMerge", "vMerge", "tcBorders", "shd", "noWrap",
              "tcMar", "textDirection", "tcFitText", "vAlign", "hideMark"]

TRPR_ORDER = ["cnfStyle", "divId", "gridBefore", "gridAfter", "wBefore", "wAfter",
              "cantSplit", "trHeight", "tblHeader", "tblCellSpacing", "jc", "hidden"]

PPR_ORDER = ["pStyle", "keepNext", "keepLines", "pageBreakBefore", "framePr", "widowControl",
             "numPr", "suppressLineNumbers", "pBdr", "shd", "tabs", "suppressAutoHyphens",
             "kinsoku", "wordWrap", "overflowPunct", "topLinePunct", "autoSpaceDE",
             "autoSpaceDN", "bidi", "adjustRightInd", "snapToGrid", "spacing", "ind",
             "contextualSpacing", "mirrorIndents", "suppressOverlap", "jc", "textDirection",
             "textAlignment", "textboxTightWrap", "outlineLvl", "divId", "cnfStyle",
             "rPr", "sectPr", "pPrChange"]


def _insert_ordered(parent, el, order):
    """按 OOXML schema 顺序插入子元素；顺序错了 Word/LibreOffice 会直接忽略。"""
    tag = el.tag.split("}")[1]
    idx = order.index(tag)
    for old in parent.findall(qn("w:" + tag)):
        parent.remove(old)
    for i, child in enumerate(list(parent)):
        ctag = child.tag.split("}")[1]
        if ctag in order and order.index(ctag) > idx:
            parent.insert(i, el)
            return
    parent.append(el)


def _shade(cell, hex_fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_fill)
    _insert_ordered(tcPr, shd, TCPR_ORDER)


def _cell_margins(cell, top=60, bottom=60, left=100, right=100):
    tcPr = cell._tc.get_or_add_tcPr()
    mar = OxmlElement("w:tcMar")
    for tag, val in (("top", top), ("start", left), ("bottom", bottom), ("end", right)):
        el = OxmlElement(f"w:{tag}")
        el.set(qn("w:w"), str(val))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    _insert_ordered(tcPr, mar, TCPR_ORDER)


def _table_borders(table, color="C9CFDD", size=6, inner=True):
    tbl = table._tbl
    tblPr = tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ["top", "left", "bottom", "right", "insideH", "insideV"]:
        el = OxmlElement(f"w:{edge}")
        show = (edge in ("top", "left", "bottom", "right")) or inner
        if show:
            el.set(qn("w:val"), "single")
            el.set(qn("w:sz"), str(size))
            el.set(qn("w:space"), "0")
            el.set(qn("w:color"), color)
        else:
            el.set(qn("w:val"), "nil")
            el.set(qn("w:sz"), "0")
            el.set(qn("w:space"), "0")
            el.set(qn("w:color"), "auto")
        borders.append(el)
    _insert_ordered(tblPr, borders, TBLPR_ORDER)


def _box_borders(table, edge_color=CALLOUT_EDGE, edge_size=24, left_only=True):
    tbl = table._tbl
    tblPr = tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ["top", "left", "bottom", "right"]:
        el = OxmlElement(f"w:{edge}")
        if edge == "left" or not left_only:
            el.set(qn("w:val"), "single")
            el.set(qn("w:sz"), str(edge_size))
            el.set(qn("w:color"), edge_color)
        else:
            el.set(qn("w:val"), "nil")
        el.set(qn("w:space"), "0")
        borders.append(el)
    _insert_ordered(tblPr, borders, TBLPR_ORDER)


def _cover_rules(table):
    """封面键值表：只留极淡的横向分隔线，去掉外框与竖线。"""
    tblPr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ["top", "left", "bottom", "right", "insideV"]:
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "nil")
        borders.append(el)
    el = OxmlElement("w:insideH")
    el.set(qn("w:val"), "single")
    el.set(qn("w:sz"), "4")
    el.set(qn("w:space"), "0")
    el.set(qn("w:color"), "E8EBF2")
    borders.append(el)
    _insert_ordered(tblPr, borders, TBLPR_ORDER)


def _cell_width(cell, width_cm):
    cell.width = Cm(width_cm)
    tcPr = cell._tc.get_or_add_tcPr()
    tcW = OxmlElement("w:tcW")
    tcW.set(qn("w:w"), str(int(width_cm * 567)))
    tcW.set(qn("w:type"), "dxa")
    _insert_ordered(tcPr, tcW, TCPR_ORDER)


def _prevent_row_split(row):
    trPr = row._tr.get_or_add_trPr()
    _insert_ordered(trPr, OxmlElement("w:cantSplit"), TRPR_ORDER)


def _repeat_header(row):
    trPr = row._tr.get_or_add_trPr()
    _insert_ordered(trPr, OxmlElement("w:tblHeader"), TRPR_ORDER)


def _para_bottom_border(paragraph, color="EF7D57", size=12):
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), str(size))
    bottom.set(qn("w:space"), "4")
    bottom.set(qn("w:color"), color)
    pBdr.append(bottom)
    _insert_ordered(pPr, pBdr, PPR_ORDER)


def _add_field(paragraph, instr, placeholder="1", size=9, color=MUTED):
    """插入一个真正的域（PAGE / NUMPAGES），结构必须是五段，否则不渲染。"""
    def _r():
        run = paragraph.add_run()
        _set_run(run, size=size, color=color)
        return run

    r1 = _r()
    fc = OxmlElement("w:fldChar"); fc.set(qn("w:fldCharType"), "begin")
    r1._r.append(fc)

    r2 = _r()
    it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve")
    it.text = f" {instr} "
    r2._r.append(it)

    r3 = _r()
    fc = OxmlElement("w:fldChar"); fc.set(qn("w:fldCharType"), "separate")
    r3._r.append(fc)

    r4 = _r()
    r4.text = placeholder

    r5 = _r()
    fc = OxmlElement("w:fldChar"); fc.set(qn("w:fldCharType"), "end")
    r5._r.append(fc)


# ------------------------------------------------------------------ 文档构建

class GDD:
    def __init__(self):
        self.doc = Document()
        self._setup_styles()
        self._setup_page()

    # -- 样式 ------------------------------------------------------
    def _setup_styles(self):
        doc = self.doc
        normal = doc.styles["Normal"]
        normal.font.name = FONT_CN
        normal.font.size = Pt(10.5)
        normal.font.color.rgb = INK
        rPr = normal.element.get_or_add_rPr()
        rFonts = rPr.find(qn("w:rFonts"))
        if rFonts is None:
            rFonts = OxmlElement("w:rFonts")
            rPr.append(rFonts)
        rFonts.set(qn("w:eastAsia"), FONT_CN)
        pf = normal.paragraph_format
        pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
        pf.line_spacing = 1.5
        pf.space_after = Pt(4)

        specs = {
            "Heading 1": (18, True, INK, 18, 8),
            "Heading 2": (14, True, ACCENT, 14, 6),
            "Heading 3": (11.5, True, HEADER_DARK_RGB, 10, 4),
        }
        for name, (size, bold, color, before, after) in specs.items():
            st = doc.styles[name]
            st.font.name = FONT_CN
            st.font.size = Pt(size)
            st.font.bold = bold
            st.font.color.rgb = color
            rPr = st.element.get_or_add_rPr()
            rFonts = rPr.find(qn("w:rFonts"))
            if rFonts is None:
                rFonts = OxmlElement("w:rFonts")
                rPr.append(rFonts)
            rFonts.set(qn("w:eastAsia"), FONT_CN)
            st.paragraph_format.space_before = Pt(before)
            st.paragraph_format.space_after = Pt(after)
            st.paragraph_format.keep_with_next = True

        for name in ("List Bullet", "List Number"):
            st = doc.styles[name]
            st.font.name = FONT_CN
            st.font.size = Pt(10.5)
            st.paragraph_format.line_spacing = 1.5
            st.paragraph_format.space_after = Pt(2)

    def _setup_page(self):
        sec = self.doc.sections[0]
        sec.page_width = Cm(21.0)
        sec.page_height = Cm(29.7)
        sec.top_margin = Cm(2.4)
        sec.bottom_margin = Cm(2.2)
        sec.left_margin = Cm(2.6)
        sec.right_margin = Cm(2.4)
        self.content_width = 21.0 - 2.6 - 2.4   # 16.0 cm

    # -- 基础块 ----------------------------------------------------
    def para(self, text, size=10.5, color=INK, bold=False, align=None,
             space_after=4, italic=False, indent=0):
        p = self.doc.add_paragraph()
        _emit_rich(p, text, size=size, color=color, base_bold=bold, italic=italic)
        if align is not None:
            p.alignment = align
        p.paragraph_format.space_after = Pt(space_after)
        if indent:
            p.paragraph_format.left_indent = Cm(indent)
        return p

    def heading(self, text, level, page_break=False):
        if page_break:
            self.doc.add_page_break()
        h = self.doc.add_heading(text, level=level)
        if level == 1:
            h.paragraph_format.space_before = Pt(26)
            _para_bottom_border(h)
        return h

    def bullets(self, items):
        for i, it in enumerate(items):
            p = self.doc.add_paragraph(style="List Bullet")
            _emit_rich(p, it, size=10.5, color=INK)
            if len(items) <= 6 and i < len(items) - 1:
                p.paragraph_format.keep_with_next = True

    def numbers(self, items):
        """手动编号：List Number 样式会全局累加，导致每张列表的序号接着上一张走。"""
        for i, it in enumerate(items, 1):
            p = self.doc.add_paragraph()
            pf = p.paragraph_format
            pf.left_indent = Cm(1.0)
            pf.first_line_indent = Cm(-0.62)
            pf.space_after = Pt(2)
            pf.line_spacing = 1.5
            run = p.add_run(f"{i}. ")
            _set_run(run, size=10.5, bold=True, color=ACCENT)
            _emit_rich(p, it, size=10.5, color=INK)
            if len(items) <= 8 and i < len(items):
                pf.keep_with_next = True

    def table(self, header, rows, widths=None, size=9.5, align_center=None):
        ncol = len(header)
        t = self.doc.add_table(rows=1, cols=ncol)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        _table_borders(t)

        if widths is None:
            widths = [self.content_width / ncol] * ncol
        scale = self.content_width / sum(widths)
        widths = [w * scale for w in widths]

        hdr = t.rows[0]
        _repeat_header(hdr)
        _prevent_row_split(hdr)
        for i, txt in enumerate(header):
            cell = hdr.cells[i]
            _cell_width(cell, widths[i])
            _shade(cell, HEADER_FILL)
            _cell_margins(cell)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.15
            run = p.add_run(str(txt))
            _set_run(run, size=size, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))

        for ri, row in enumerate(rows):
            cells = t.add_row().cells
            _prevent_row_split(t.rows[-1])
            fill = ROW_FILL_A if ri % 2 == 0 else ROW_FILL_B
            for ci, val in enumerate(row):
                cell = cells[ci]
                _cell_width(cell, widths[ci])
                _shade(cell, fill)
                _cell_margins(cell)
                p = cell.paragraphs[0]
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1.2
                if align_center and ci in align_center:
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                _emit_rich(p, str(val), size=size, color=INK)

        # 少于 14 行的小表整体不跨页（最后一行除外，避免推空白页）
        if len(rows) <= 13:
            for row in t.rows[:-1]:
                for cell in row.cells:
                    for para in cell.paragraphs:
                        para.paragraph_format.keep_with_next = True

        self.para("", size=6, space_after=2)
        return t

    def callout(self, text, edge=CALLOUT_EDGE, fill=CALLOUT_FILL, label="设计批注"):
        t = self.doc.add_table(rows=1, cols=1)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        _box_borders(t, edge_color=edge, edge_size=24)
        _prevent_row_split(t.rows[0])
        cell = t.rows[0].cells[0]
        _cell_width(cell, self.content_width)
        _shade(cell, fill)
        _cell_margins(cell, top=120, bottom=120, left=200, right=160)
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.4
        r1 = p.add_run(f"【{label}】")
        _set_run(r1, size=9, bold=True, color=RGBColor.from_string(edge))
        _emit_rich(p, text, size=9.5, color=INK)
        self.para("", size=4, space_after=2)

    def quote(self, text):
        t = self.doc.add_table(rows=1, cols=1)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        _box_borders(t, edge_color=QUOTE_EDGE, edge_size=18)
        _prevent_row_split(t.rows[0])
        cell = t.rows[0].cells[0]
        _cell_width(cell, self.content_width)
        _shade(cell, QUOTE_FILL)
        _cell_margins(cell, top=140, bottom=140, left=220, right=160)
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.5
        _emit_rich(p, text, size=11, color=RGBColor(0x29, 0x36, 0x6F), italic=True)
        self.para("", size=4, space_after=2)

    def kv(self, pairs, size=9.5):
        return self.table(["项目", "内容"], [[k, v] for k, v in pairs], widths=[4.2, 11.8], size=size)

    def spacer(self, pt=6):
        self.para("", size=pt, space_after=0)

    def pagebreak(self):
        self.doc.add_page_break()

    # -- 封面 ------------------------------------------------------
    def cover(self, title, subtitle, meta_rows):
        for _ in range(3):
            self.para("", size=12)
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(title)
        _set_run(run, size=52, bold=True, color=INK)
        p.paragraph_format.space_after = Pt(6)

        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(subtitle)
        _set_run(run, size=15, color=MUTED)
        p.paragraph_format.space_after = Pt(30)

        # 一条暖色分隔线
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run("◆  ◆  ◆")
        _set_run(run, size=11, color=WARM)
        p.paragraph_format.space_after = Pt(30)

        for _ in range(4):
            self.para("", size=12)

        from docx.enum.text import WD_TAB_ALIGNMENT
        label_right = Cm(8.6)     # 标签右对齐位置
        value_left = Cm(9.2)      # 值左起始位置
        for k, v in meta_rows:
            p = self.doc.add_paragraph()
            pf = p.paragraph_format
            pf.space_after = Pt(6)
            pf.line_spacing = 1.0
            pf.left_indent = Cm(3.4)
            pf.tab_stops.add_tab_stop(label_right, WD_TAB_ALIGNMENT.RIGHT)
            pf.tab_stops.add_tab_stop(value_left, WD_TAB_ALIGNMENT.LEFT)
            run = p.add_run("\t" + k)
            _set_run(run, size=10.5, color=MUTED)
            run = p.add_run("\t" + v)
            _set_run(run, size=10.5, bold=True, color=INK)
            _para_bottom_border(p, color="E8EBF2", size=4)

        self.doc.add_page_break()

    # -- 目录 ------------------------------------------------------
    def toc(self, entries):
        self.heading("目　录", 1)
        for level, text in entries:
            p = self.doc.add_paragraph()
            pf = p.paragraph_format
            pf.space_after = Pt(1)
            pf.line_spacing = 1.12
            pf.left_indent = Cm(0 if level == 1 else 0.85)
            pf.space_before = Pt(4 if level == 1 else 0)
            run = p.add_run(text)
            _set_run(run, size=10.5 if level == 1 else 9,
                     bold=(level == 1), color=INK if level == 1 else MUTED)
        self.doc.add_page_break()

    # -- 页眉页脚 --------------------------------------------------
    def footer(self, left_text):
        sec = self.doc.sections[0]
        f = sec.footer.paragraphs[0]
        f.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = f.add_run(left_text + "　·　第 ")
        _set_run(run, size=9, color=MUTED)
        _add_field(f, "PAGE", size=9)
        run2 = f.add_run(" 页 / 共 ")
        _set_run(run2, size=9, color=MUTED)
        _add_field(f, "NUMPAGES", size=9)
        run3 = f.add_run(" 页")
        _set_run(run3, size=9, color=MUTED)

    def header(self, text):
        sec = self.doc.sections[0]
        h = sec.header.paragraphs[0]
        h.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        run = h.add_run(text)
        _set_run(run, size=8.5, color=MUTED)

    # -- 保存 ------------------------------------------------------
    def save(self, path):
        self.doc.save(path)
        return path


HEADER_DARK_RGB = RGBColor(0x29, 0x36, 0x6F)


# ------------------------------------------------------------------ 主流程

def collect_toc(blocks):
    out = []
    for kind, payload in blocks:
        if kind == "h1":
            out.append((1, payload))
        elif kind == "h2":
            out.append((2, payload))
    return out


def render(blocks, out_path, cover_cfg, pagebreak_h1=False):
    g = GDD()
    g.cover(cover_cfg["title"], cover_cfg["subtitle"], cover_cfg["meta_rows"])
    g.toc(collect_toc(blocks))
    g.header(cover_cfg["header_text"])

    first_h1 = True
    for kind, payload in blocks:
        if kind == "h1":
            g.heading(payload, 1, page_break=not first_h1 and pagebreak_h1)
            first_h1 = False
        elif kind == "h2":
            g.heading(payload, 2)
        elif kind == "h3":
            g.heading(payload, 3)
        elif kind == "p":
            g.para(payload)
        elif kind == "bullets":
            g.bullets(payload)
        elif kind == "numbers":
            g.numbers(payload)
        elif kind == "table":
            g.table(payload["header"], payload["rows"],
                    widths=payload.get("widths"), size=payload.get("size", 9.5),
                    align_center=payload.get("align_center"))
        elif kind == "callout":
            g.callout(payload)
        elif kind == "quote":
            g.quote(payload)
        elif kind == "kv":
            g.kv(payload)
        elif kind == "spacer":
            g.spacer(payload)
        elif kind == "pagebreak":
            g.pagebreak()
        elif kind == "hr":
            g.spacer(10)
        else:
            raise ValueError(f"unknown block kind: {kind}")

    g.footer(cover_cfg["footer_text"])
    return g.save(out_path)


def main():
    sys.path.insert(0, __file__.rsplit("/", 1)[0])
    from gdd_content_a import BLOCKS_A
    from gdd_content_b import BLOCKS_B

    blocks = BLOCKS_A + BLOCKS_B
    cover_cfg = dict(
        title="长　夜",
        subtitle="Long Night　·　游戏设计文档（GDD）",
        meta_rows=[
            ("文档版本", "v0.2"),
            ("文档状态", "设计定稿 · 待评审"),
            ("项目类型", "挂机 + 战斗 · 2D 像素 · 网页游戏"),
            ("目标引擎", "Phaser 3 / PixiJS（HTML5）"),
            ("日期", "2026-12-08"),
            ("撰写", "设计组"),
        ],
        header_text="长夜 Long Night　|　游戏设计文档 v0.2",
        footer_text="长夜 Long Night · GDD",
    )
    out = sys.argv[1] if len(sys.argv) > 1 else "docs/长夜-游戏设计文档.docx"
    path = render(blocks, out, cover_cfg)
    print("written:", path, "blocks:", len(blocks), "toc:", len(collect_toc(blocks)))
    return path


if __name__ == "__main__":
    main()