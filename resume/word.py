"""Word 版简历（.docx）：照着所选模板排，学生下载以后还能自己改。

和 PDF 用同一份内容（fields.to_view 排好的简历）和同一套模板设置（catalog.page_context）。
按模板的抬头、栏目标题、版式、装饰、颜色和字体，用 Word 自己的段落、表格和图片排出来：
- 字体：中文用微软雅黑，衬线模板用宋体；英文无衬线用 Arial，衬线用 Times New Roman；
- 行距用固定值，和网页的行高一致（微软雅黑的“单倍行距”会撑得很高）；
- 经历里的要点是 Word 的项目符号列表，学生回车就能接着写；
- 多栏的抬头、时间单独一列、侧栏和申请表式用无边框的表格；页顶的色带放在首页页眉里；
- Word 排不出的效果：渐变画成纯色，时间轴只画竖线不画圆点，卡片和标签不是圆角。
校徽用 static/schools/png/ 里的 PNG（Word 不认 SVG；由 tools/logo_png.mjs 生成）。
"""

import io
from copy import deepcopy
from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_ROW_HEIGHT_RULE, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING, WD_TAB_ALIGNMENT
from docx.image.image import Image
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Mm, Pt, RGBColor
from docx.table import _Cell
from docx.text.paragraph import Paragraph

STATIC = Path(__file__).resolve().parents[1] / "static"
PT = 72 / 25.4  # points in a millimetre
PHOTO_SUFFIXES = (".jpg", ".jpeg", ".png")
LEFT, CENTER, RIGHT, SPREAD = (WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.RIGHT,
                               WD_ALIGN_PARAGRAPH.DISTRIBUTE)
TOP, MIDDLE = WD_CELL_VERTICAL_ALIGNMENT.TOP, WD_CELL_VERTICAL_ALIGNMENT.CENTER

# Colours of the CV page (cv.css).
TEXT, TITLE, ROLE, GREY, INTENT, SEP, BLACK, WHITE = (
    "222222", "1B1B1B", "333333", "555555", "3F3F3F", "B3B3B3", "111111", "FFFFFF")

# WordprocessingML wants child elements in this order.
RPR_ORDER = ("rStyle", "rFonts", "b", "bCs", "i", "iCs", "caps", "smallCaps", "strike", "dstrike", "outline", "shadow",
             "emboss", "imprint", "noProof", "snapToGrid", "vanish", "webHidden", "color", "spacing", "w", "kern",
             "position", "sz", "szCs", "highlight", "u", "effect", "bdr", "shd", "fitText", "vertAlign", "rtl", "cs",
             "em", "lang", "eastAsianLayout", "specVanish", "oMath")
PPR_ORDER = ("pStyle", "keepNext", "keepLines", "pageBreakBefore", "framePr", "widowControl", "numPr",
             "suppressLineNumbers", "pBdr", "shd", "tabs", "suppressAutoHyphens", "kinsoku", "wordWrap",
             "overflowPunct", "topLinePunct", "autoSpaceDE", "autoSpaceDN", "bidi", "adjustRightInd", "snapToGrid",
             "spacing", "ind", "contextualSpacing", "mirrorIndents", "suppressOverlap", "jc", "textDirection",
             "textAlignment", "textboxTightWrap", "outlineLvl", "divId", "cnfStyle", "rPr", "sectPr", "pPrChange")
TCPR_ORDER = ("cnfStyle", "tcW", "gridSpan", "hMerge", "vMerge", "tcBorders", "shd", "noWrap", "tcMar",
              "textDirection", "tcFitText", "vAlign", "hideMark")
TBLPR_ORDER = ("tblStyle", "tblpPr", "tblOverlap", "bidiVisual", "tblStyleRowBandSize", "tblStyleColBandSize", "tblW",
               "jc", "tblCellSpacing", "tblInd", "tblBorders", "shd", "tblLayout", "tblCellMar", "tblLook",
               "tblCaption", "tblDescription")
W_P, W_TBL = qn("w:p"), qn("w:tbl")


# ---------------------------------------------------------------------- small XML helpers

def _hex(color):
    return color.lstrip("#").upper()


def _twips(mm):
    return str(int(round(mm * 1440 / 25.4)))


def _el(tag, **attrs):
    element = OxmlElement(tag)
    for key, value in attrs.items():
        element.set(qn("w:" + key), str(value))
    return element


def _put(parent, child, order):
    """Add child to parent at its schema position, replacing an element with the same name."""
    name = child.tag.rsplit("}", 1)[-1]
    for old in parent.findall(child.tag):
        parent.remove(old)
    later = set(order[order.index(name) + 1:])
    for existing in parent:
        if existing.tag.rsplit("}", 1)[-1] in later:
            existing.addprevious(child)
            return child
    parent.append(child)
    return child


def _line(side, spec):
    """spec = (colour, width in eighths of a point, space in points[, style])."""
    color, size, space = spec[:3]
    return _el("w:" + side, val=spec[3] if len(spec) > 3 else "single", sz=size, space=space, color=_hex(color))


def par_borders(paragraph, **sides):
    box = OxmlElement("w:pBdr")
    for side in ("top", "left", "bottom", "right"):
        if side in sides:
            box.append(_line(side, sides[side]))
    _put(paragraph._p.get_or_add_pPr(), box, PPR_ORDER)


def par_shade(paragraph, fill):
    _put(paragraph._p.get_or_add_pPr(), _el("w:shd", val="clear", color="auto", fill=_hex(fill)), PPR_ORDER)


def cell_shade(cell, fill):
    _put(cell._tc.get_or_add_tcPr(), _el("w:shd", val="clear", color="auto", fill=_hex(fill)), TCPR_ORDER)


def cell_margins(cell, top=0.0, left=0.0, bottom=0.0, right=0.0):
    box = OxmlElement("w:tcMar")
    for side, value in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        box.append(_el("w:" + side, w=_twips(value), type="dxa"))
    _put(cell._tc.get_or_add_tcPr(), box, TCPR_ORDER)


def cell_borders(cell, **sides):
    box = OxmlElement("w:tcBorders")
    for side in ("top", "left", "bottom", "right"):
        if side in sides:
            box.append(_line(side, sides[side]))
    _put(cell._tc.get_or_add_tcPr(), box, TCPR_ORDER)


def _text_mm(text, size, spacing=0.0, bold=True):
    """A rough width of a line of text, used to size centred headings and labels."""
    width = 0.0
    for char in text:
        if ord(char) > 0x2E80:
            width += 1.0
        elif char.isupper():
            width += 0.68 if bold else 0.64
        elif char == " ":
            width += 0.3
        else:
            width += 0.56 if bold else 0.52
    return (width * size + spacing * len(text)) / PT


def _readable(path):
    try:
        Image.from_file(str(path))
    except Exception:  # python-docx cannot read this picture
        return False
    return True


def _cover_crop(path, box_w, box_h):
    """Crop fractions (left, top, right, bottom) that fill the box like CSS object-fit: cover."""
    image = Image.from_file(str(path))
    ratio, target = image.px_width / image.px_height, box_w / box_h
    if abs(ratio - target) < 0.01:
        return None
    if ratio > target:
        side = (1 - target / ratio) / 2
        return (side, 0, side, 0)
    side = (1 - ratio / target) / 2
    return (0, side, 0, side)


# ---------------------------------------------------------------------- the builder

class _Word:
    def __init__(self, ctx, photo_path):
        self.ctx = ctx
        self.t = template = ctx["t"]
        self.cv = ctx["cv"]
        self.school = ctx["school"]
        self.en = ctx["lang"] == "en"
        self.L = ctx["L"]
        self.c = {key: _hex(value) for key, value in ctx["colors"].items()}
        self.H = template["header"]
        self.deco = template["deco"]
        serif = template["font"] == "serif"
        self.latin = "Times New Roman" if serif else ("Arial" if self.en else "Microsoft YaHei")
        self.east = "SimSun" if serif else "Microsoft YaHei"
        if template["id"] == "s04":
            self.size, ratio = (9.0 if self.en else 9.5), 1.48
        elif "compact" in self.deco:
            self.size, ratio = 9.0, 1.45
        else:
            self.size, ratio = (10.0 if serif else 9.5), 1.55
        self.line = round(self.size * ratio * 2) / 2
        self.photo_on = bool(ctx["photo"])
        path = Path(photo_path) if photo_path else None
        usable = bool(path and path.is_file() and path.suffix.lower() in PHOTO_SUFFIXES and _readable(path))
        if path and not usable:
            self.photo_on = False  # a photo Word cannot show (WebP, a broken file) is left out, not shown as an empty frame
        self.photo = path if (self.photo_on and usable) else None
        self.margins = {"top": 13.0, "bottom": 12.0, "left": 14.0, "right": 14.0}
        self.gap_after_head = 4.0
        self.section_gap = {"s04": 2.6, "s10": 2.0}.get(template["id"], 2.8 if "compact" in self.deco else 3.2)
        self.doc = Document()
        self.bullets = {}
        self.first_heading = None

    # ------------------------------------------------------------------ basics

    @property
    def width(self):
        return 210 - self.margins["left"] - self.margins["right"]

    def par(self, container):
        """A new paragraph at the end of the container; reuses the empty one a new cell starts with,
        and the empty one python-docx leaves after a table inside a cell."""
        if isinstance(container, _Cell):
            blocks = [child for child in container._tc.iterchildren() if child.tag in (W_P, W_TBL)]
            last = blocks[-1] if blocks else None
            if last is not None and last.tag == W_P and len(last) == 0 and (len(blocks) == 1 or blocks[-2].tag == W_TBL):
                return Paragraph(last, container)
        return container.add_paragraph()

    @staticmethod
    def fmt(paragraph, line=None, before=0.0, after=0.0, align=None, keep=False, left=None, right=None, hanging=None):
        pf = paragraph.paragraph_format
        pf.space_before = Pt(before)
        pf.space_after = Pt(after)
        if line:
            pf.line_spacing = Pt(line)
            pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
        else:
            pf.line_spacing = 1.0
        if align is not None:
            pf.alignment = align
        if keep:
            pf.keep_with_next = True
        if left is not None:
            pf.left_indent = Mm(left)
        if right is not None:
            pf.right_indent = Mm(right)
        if hanging is not None:
            pf.first_line_indent = Mm(-hanging)
        return paragraph

    def run(self, paragraph, text, size=None, bold=None, italic=None, color=None, latin=None, east=None,
            spacing=None, caps=False, small_caps=False, underline=False, shade=None):
        run = paragraph.add_run(text)
        font = run.font
        if size is not None:
            font.size = Pt(size)
        if bold is not None:
            font.bold = bold
        if italic is not None:
            font.italic = italic
        if caps:
            font.all_caps = True
        if small_caps:
            font.small_caps = True
        if underline:
            font.underline = True
        if color:
            font.color.rgb = RGBColor.from_string(_hex(color))
        rpr = run._r.get_or_add_rPr()
        if latin or east:
            fonts = rpr.get_or_add_rFonts()
            if latin:
                for key in ("w:ascii", "w:hAnsi", "w:cs"):
                    fonts.set(qn(key), latin)
            if east:
                fonts.set(qn("w:eastAsia"), east)
        if spacing:
            _put(rpr, _el("w:spacing", val=int(round(spacing * 20))), RPR_ORDER)
        if shade:
            _put(rpr, _el("w:shd", val="clear", color="auto", fill=_hex(shade)), RPR_ORDER)
        return run

    def spacer(self, container, height_mm):
        paragraph = self.par(container)
        self.fmt(paragraph, line=max(height_mm * PT, 1))
        return paragraph

    def table(self, container, widths, indent=0.0, align=None):
        lone = None
        if isinstance(container, _Cell):
            blocks = [child for child in container._tc.iterchildren() if child.tag in (W_P, W_TBL)]
            if len(blocks) == 1 and blocks[0].tag == W_P and len(blocks[0]) == 0:
                lone = blocks[0]  # the empty paragraph a new cell starts with; the table takes its place
        table = container.add_table(rows=1, cols=len(widths))
        if lone is not None:
            lone.getparent().remove(lone)
        table.autofit = False
        props = table._tbl.tblPr
        _put(props, _el("w:tblW", w=_twips(sum(widths)), type="dxa"), TBLPR_ORDER)
        if indent:
            _put(props, _el("w:tblInd", w=_twips(indent), type="dxa"), TBLPR_ORDER)
        _put(props, _el("w:tblLayout", type="fixed"), TBLPR_ORDER)
        margins = OxmlElement("w:tblCellMar")
        for side in ("top", "left", "bottom", "right"):
            margins.append(_el("w:" + side, w="0", type="dxa"))
        _put(props, margins, TBLPR_ORDER)
        for column, width in zip(table._tbl.tblGrid.findall(qn("w:gridCol")), widths):
            column.set(qn("w:w"), _twips(width))
        for cell, width in zip(table.rows[0].cells, widths):
            cell.width = Mm(width)
        if align is not None:
            table.alignment = align
        return table

    def new_row(self, table, widths):
        row = table.add_row()
        for cell, width in zip(row.cells, widths):
            cell.width = Mm(width)
        return row

    @staticmethod
    def keep_row(row):
        _put(row._tr.get_or_add_trPr(), OxmlElement("w:cantSplit"), ("cantSplit",))

    def picture(self, paragraph, path, width=None, height=None, crop=None, ellipse=False):
        shape = paragraph.add_run().add_picture(str(path), width=Mm(width) if width else None,
                                                height=Mm(height) if height else None)
        pic = shape._inline.graphic.graphicData.pic
        if crop:
            rect = OxmlElement("a:srcRect")
            for key, value in zip(("l", "t", "r", "b"), crop):
                if value:
                    rect.set(key, str(int(round(value * 100000))))
            pic.blipFill.blip.addnext(rect)
        if ellipse:
            for geometry in pic.xpath("./pic:spPr/a:prstGeom"):
                geometry.set("prst", "ellipse")
        return shape

    # ------------------------------------------------------------------ the document

    def setup(self):
        doc = self.doc
        section = doc.sections[0]
        section.page_width, section.page_height = Mm(210), Mm(297)
        section.top_margin, section.bottom_margin = Mm(self.margins["top"]), Mm(self.margins["bottom"])
        section.left_margin, section.right_margin = Mm(self.margins["left"]), Mm(self.margins["right"])
        section.header_distance = section.footer_distance = Mm(0)
        styles = doc.styles.element
        defaults = styles.find(qn("w:docDefaults"))
        rpr = defaults.find(qn("w:rPrDefault")).find(qn("w:rPr"))
        fonts = rpr.find(qn("w:rFonts"))
        for key in list(fonts.attrib):
            del fonts.attrib[key]
        for key in ("w:ascii", "w:hAnsi", "w:cs"):
            fonts.set(qn(key), self.latin)
        fonts.set(qn("w:eastAsia"), self.east)
        for tag in ("w:sz", "w:szCs"):
            rpr.find(qn(tag)).set(qn("w:val"), str(int(self.size * 2)))
        _put(rpr, _el("w:color", val=TEXT), RPR_ORDER)
        lang = rpr.find(qn("w:lang"))
        lang.set(qn("w:eastAsia"), "zh-CN")
        ppr = defaults.find(qn("w:pPrDefault")).find(qn("w:pPr"))
        _put(ppr, _el("w:spacing", after=0, line=int(self.line * 20), lineRule="exact"), PPR_ORDER)
        settings = doc.settings.element
        for setting in settings.iter(qn("w:compatSetting")):
            if setting.get(qn("w:name")) == "compatibilityMode":
                setting.set(qn("w:val"), "15")
        for theme_lang in settings.iter(qn("w:themeFontLang")):
            theme_lang.set(qn("w:eastAsia"), "zh-CN")
        self.bullets = {}
        for key, color in (("dark", "444444"), ("light", WHITE)):
            self.bullets[key] = self._bullet_list(color)

    def _bullet_list(self, color):
        numbering = self.doc.part.numbering_part.element
        abstract_id = 90 + len(self.bullets)
        abstract = parse_xml(
            '<w:abstractNum %s w:abstractNumId="%d"><w:multiLevelType w:val="singleLevel"/>'
            '<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="&#8226;"/>'
            '<w:lvlJc w:val="left"/><w:pPr><w:ind w:left="%s" w:hanging="%s"/></w:pPr>'
            '<w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:hint="default"/><w:color w:val="%s"/></w:rPr>'
            '</w:lvl></w:abstractNum>' % (nsdecls("w"), abstract_id, _twips(4.6), _twips(3.4), color))
        first_num = numbering.find(qn("w:num"))
        if first_num is not None:
            first_num.addprevious(abstract)
        else:
            numbering.append(abstract)
        return numbering.add_num(abstract_id).numId

    def page_band(self, height_mm, color):
        """A coloured band across the top of the first page, drawn in the first-page header."""
        section = self.doc.sections[0]
        section.different_first_page_header_footer = True
        paragraph = section.first_page_header.paragraphs[0]
        self.fmt(paragraph, line=height_mm * PT, left=-self.margins["left"], right=-self.margins["right"])
        par_shade(paragraph, color)

    def finish(self):
        body = self.doc.element.body
        blocks = [child for child in body.iterchildren() if child.tag in (W_P, W_TBL)]
        if blocks and blocks[-1].tag == W_TBL:
            self.fmt(self.doc.add_paragraph(), line=1)
        # Word needs a paragraph after a table inside a cell; keep those as thin as possible.
        for table in body.iter(W_TBL):
            following = table.getnext()
            if following is not None and following.tag == W_P and len(following) == 0 \
                    and following.getparent().tag == qn("w:tc"):
                self.fmt(Paragraph(following, None), line=1)
        props = self.doc.core_properties
        name = self.cv.get("name_given") or self.cv.get("name", "")
        props.author = props.last_modified_by = name
        props.title = name + (" CV" if self.en else " 简历") if name else ""
        props.comments = props.subject = props.keywords = ""

    # ------------------------------------------------------------------ pieces of the header

    def name_size(self):
        by_template = {"j01": 22, "j02": 23, "j04": 19, "j05": 24, "s08": 18}
        by_header = {"school": 20, "crest-center": 22, "letterhead": 18, "academic": 19, "sidebar": 19}
        return by_template.get(self.t["id"], by_header.get(self.H, 21))

    def who(self, container, align=LEFT, white=False, name_color=None):
        size = self.name_size()
        color = WHITE if white else (name_color or {"j02": "2D2F5A", "j08": "145F5C", "s10": self.c["accent"]}.get(
            self.t["id"], TITLE))
        spacing = 2 if self.t["id"] == "j02" or self.H == "crest-center" else (0 if self.H == "academic" else 0.5)
        paragraph = self.fmt(self.par(container), line=size * 1.25, align=align)
        self.run(paragraph, self.cv["name"], size=size, bold=self.H != "crest-center", color=color, spacing=spacing,
                 small_caps=self.t["id"] == "s05")
        if self.cv.get("intent"):
            paragraph = self.fmt(self.par(container), line=self.line + 0.5, before=1.6 * PT, align=align)
            if "intentbadge" in self.deco:
                self.run(paragraph, " %s " % self.cv["intent"], size=10, bold=True, color=self.c["accent"],
                         shade=self.c["soft"])
            else:
                self.run(paragraph, self.cv["intent"], size=10, color=WHITE if white else INTENT)
        if self.cv.get("contacts"):
            paragraph = self.fmt(self.par(container), line=13, before=1.2 * PT, align=align)
            for index, item in enumerate(self.cv["contacts"]):
                if index:
                    self.run(paragraph, "  |  ", size=9, color="C9D3E6" if white else SEP)
                self.run(paragraph, item, size=9, color=WHITE if white else GREY)

    def photo_box(self, container, width, height, align=RIGHT, ellipse=False):
        paragraph = self.fmt(self.par(container), align=align)
        if self.photo:
            self.picture(paragraph, self.photo, width=width, height=height,
                         crop=_cover_crop(self.photo, width, height), ellipse=ellipse)
            return
        # The template preview has a photo frame but no photo yet: a grey frame of the same size.
        frame = self.table(container, [width], align={LEFT: WD_TABLE_ALIGNMENT.LEFT, CENTER: WD_TABLE_ALIGNMENT.CENTER,
                                                      RIGHT: WD_TABLE_ALIGNMENT.RIGHT}[align])
        cell = frame.rows[0].cells[0]
        cell_shade(cell, "E7EAEE")
        frame.rows[0].height = Mm(height)
        frame.rows[0].height_rule = WD_ROW_HEIGHT_RULE.EXACTLY
        self.fmt(cell.paragraphs[0], line=1)
        paragraph._p.getparent().remove(paragraph._p)

    def emblem(self, container, height, align=LEFT, white_box=False):
        paragraph = self.fmt(self.par(container), align=align)
        logo = self.school.get("logo", "")
        path = STATIC / (logo if logo.endswith(".png") else "schools/png/" + Path(logo).stem + ".png")
        if path.is_file():
            self.picture(paragraph, path, height=height)
        else:
            self.run(paragraph, self.school["short_en" if self.en else "short"], bold=True, color=self.c["accent"])
        if white_box:
            par_shade(paragraph, WHITE)
        return paragraph

    def lockup(self, container, height, max_width, align=LEFT, official=False):
        """The school's full logo when there is one; otherwise the emblem with the names beside it."""
        if self.school.get("lockup"):
            path = STATIC / "schools" / "png" / (Path(self.school["lockup"]).stem + ".png")
            image = Image.from_file(str(path))
            width = min(max_width, height * image.px_width / image.px_height)
            self.picture(self.fmt(self.par(container), align=align), path, width=width)
            return
        zh, en = self.school["zh"], self.school["en"]
        if official:
            names_width = max(_text_mm(en, 12.5), _text_mm(zh, 18, 4)) + 2
        elif self.en:
            names_width = _text_mm(en, 8.5) + 2
        else:
            names_width = max(_text_mm(zh, 11, 0.8), _text_mm(en.upper(), 6.5, 0.3, bold=False)) + 2
        names_width = min(names_width, max_width - height - 3)
        table = self.table(container, [height + 3, names_width],
                           align=WD_TABLE_ALIGNMENT.CENTER if align == CENTER else None)
        mark, names = table.rows[0].cells
        mark.vertical_alignment = names.vertical_alignment = MIDDLE
        self.emblem(mark, height)
        if official:
            self.run(self.fmt(self.par(names), line=16), en, size=12.5, bold=True, color=self.c["accent"],
                     latin="Arial")
            self.run(self.fmt(self.par(names), line=24), zh, size=18, bold=True, color=self.c["accent"], spacing=4,
                     latin="KaiTi", east="KaiTi")
        else:
            self.school_names(names)

    def school_names(self, container, align=LEFT, white=False, big=11.0):
        color = WHITE if white else self.c["accent"]
        paragraph = self.fmt(self.par(container), line=big * 1.3, align=align)
        if self.en:
            self.run(paragraph, self.school["en"], size=big - 2.5 if big > 9 else big, bold=True, color=color)
            return
        self.run(paragraph, self.school["zh"], size=big, bold=True, color=color, spacing=0.8)
        paragraph = self.fmt(self.par(container), line=8.5, before=0.6, align=align)
        self.run(paragraph, self.school["en"], size=6.5, color=color, caps=True, spacing=0.3)

    # ------------------------------------------------------------------ the header, per template

    def header(self):
        handler = getattr(self, "head_" + self.H.replace("-", "_"), None) or self.head_left
        handler()

    def head_left(self):
        if self.H == "school-band":
            self.band_school()
        widths = [self.width - 31, 6, 25] if self.photo_on else [self.width]
        table = self.table(self.doc, widths)
        cells = table.rows[0].cells
        cells[0].vertical_alignment = TOP
        self.who(cells[0])
        if self.photo_on:
            self.photo_box(cells[2], 25, 33)
        if self.t["id"] in ("j06", "j09"):
            for cell in cells:
                cell_borders(cell, bottom=("E5E8E8", 6, 0))
                cell_margins(cell, bottom=3)

    def head_center(self):
        widths = [30, self.width - 60, 30] if self.photo_on else [self.width]
        table = self.table(self.doc, widths)
        cells = table.rows[0].cells
        self.who(cells[1] if self.photo_on else cells[0], align=CENTER)
        if self.photo_on:
            self.photo_box(cells[2], 25, 33)

    def head_photo_left(self):
        widths = [25, 6, self.width - 31] if self.photo_on else [self.width]
        table = self.table(self.doc, widths)
        cells = table.rows[0].cells
        if self.photo_on:
            self.photo_box(cells[0], 25, 33, align=LEFT)
        main = cells[-1]
        main.vertical_alignment = MIDDLE
        self.who(main)
        for cell in cells:
            cell_borders(cell, bottom=("E6E6E6", 6, 0))
            cell_margins(cell, bottom=3)

    def head_band_center(self):
        self.page_band(self.margins["top"], self.c["accent"])
        table = self.table(self.doc, [210], indent=-self.margins["left"])
        cell = table.rows[0].cells[0]
        cell_shade(cell, self.c["accent"])
        cell_margins(cell, 0, 14, 5, 14)
        if self.photo_on:
            self.photo_box(cell, 26, 26, align=CENTER, ellipse=True)
            self.spacer(cell, 2.5)
        self.who(cell, align=CENTER, white=True)
        self.gap_after_head = 4.5

    def band_school(self):
        self.page_band(self.margins["top"], self.c["accent"])
        widths = [14 + 15, 210 - 29 - 50, 50]
        table = self.table(self.doc, widths, indent=-self.margins["left"])
        mark, names, note = table.rows[0].cells
        for cell in (mark, names, note):
            cell_shade(cell, self.c["accent"])
            cell.vertical_alignment = MIDDLE
        cell_margins(mark, 0, 14, 5, 0)
        cell_margins(names, 0, 3, 5, 0)
        cell_margins(note, 0, 0, 5, 14)
        self.emblem(mark, 13, align=CENTER, white_box=True)
        self.school_names(names, white=True, big=12.5)
        paragraph = self.fmt(self.par(note), align=RIGHT)
        self.run(paragraph, self.L["doc"], size=9, color="E6EAF2", caps=True, spacing=2)
        self.spacer(self.doc, 6)

    def head_school(self):
        lock = bool(self.school.get("lockup"))
        widths = [58, self.width - 92, 34] if lock else [45, self.width - 90, 45]
        table = self.table(self.doc, widths)
        mark, who, side = table.rows[0].cells
        for cell in (mark, who, side):
            cell.vertical_alignment = MIDDLE
            cell_borders(cell, bottom=(self.c["accent"], 10, 0))
            cell_margins(cell, bottom=3.5)
        self.lockup(mark, 13, widths[0])
        self.who(who, align=CENTER)
        if self.photo_on:
            self.photo_box(side, 25, 33)

    def head_crest_center(self):
        widths = [28, self.width - 56, 28] if self.photo_on else [self.width]
        table = self.table(self.doc, widths)
        cells = table.rows[0].cells
        main = cells[1] if self.photo_on else cells[0]
        self.emblem(main, 17, align=CENTER)
        paragraph = self.fmt(self.par(main), line=12, before=1.2 * PT, after=2 * PT, align=CENTER)
        self.run(paragraph, self.school["en"] if self.en else self.school["zh"], size=9, color=self.c["accent"],
                 caps=True, spacing=2)
        self.who(main, align=CENTER)
        if self.photo_on:
            self.photo_box(cells[2], 25, 33)
        for cell in cells:
            cell_borders(cell, bottom=(self.c["accent"], 6, 0, "double"))
            cell_margins(cell, bottom=3)

    def head_official(self):
        paragraph_holder = self.table(self.doc, [self.width])
        cell = paragraph_holder.rows[0].cells[0]
        cell_borders(cell, bottom=(BLACK, 8, 0))
        cell_margins(cell, bottom=2.4)
        self.lockup(cell, 14, 150, align=CENTER, official=True)
        paragraph = self.fmt(self.par(self.doc), line=26, before=3 * PT, align=CENTER)
        if self.en:
            self.run(paragraph, self.L["title"], size=16, bold=True, color=BLACK, caps=True, spacing=2,
                     latin="Times New Roman")
        else:
            self.run(paragraph, self.L["title"], size=17, bold=True, color=BLACK, spacing=10, latin="SimHei",
                     east="SimHei")
        self.heading(self.doc, self.L["basics"], self.width, before=2.6 * PT)
        widths = [self.width - 30, 6, 24] if self.photo_on else [self.width]
        table = self.table(self.doc, widths)
        cells = table.rows[0].cells
        label_w = 24 if self.en else 17
        info = self.table(cells[0], [label_w, 3, widths[0] - label_w - 3])
        rows = [(self.L["name"], self.cv["name"]), (self.L["intent"], self.cv.get("intent_short", "")),
                (self.L["phone"], self.cv.get("phone", "")), (self.L["email"], self.cv.get("email", "")),
                (self.L["city"], self.cv.get("city", ""))]
        for index, (label, value) in enumerate(rows):
            row = info.rows[0] if index == 0 else self.new_row(info, [label_w, 3, widths[0] - label_w - 3])
            label_cell, colon, value_cell = row.cells
            self.run(self.fmt(label_cell.paragraphs[0], line=self.line, align=LEFT if self.en else SPREAD), label)
            self.run(self.fmt(colon.paragraphs[0], line=self.line), ":" if self.en else "：")
            self.run(self.fmt(value_cell.paragraphs[0], line=self.line), value)
        if self.photo_on:
            self.photo_box(cells[2], 24, 32)
        self.gap_after_head = self.section_gap

    def head_academic(self):
        widths = [24, self.width - 48, 24]
        table = self.table(self.doc, widths)
        crest, main, side = table.rows[0].cells
        self.emblem(crest, 13)
        self.who(main, align=CENTER)
        if self.photo_on:
            self.photo_box(side, 20, 26)
        self.gap_after_head = 3

    def head_letterhead(self):
        widths = [self.width - 92 - 27, 92, 6, 21] if self.photo_on else [self.width - 92, 92]
        table = self.table(self.doc, widths)
        cells = table.rows[0].cells
        for cell in cells:
            cell.vertical_alignment = MIDDLE
            cell_borders(cell, bottom=(self.c["accent"], 6, 0, "double"))
            cell_margins(cell, bottom=3)
        self.lockup(cells[0], 12.5, widths[0] - 2)
        self.who(cells[1], align=RIGHT)
        if self.photo_on:
            self.photo_box(cells[3], 21, 28)

    def head_grid(self):
        top = self.table(self.doc, [self.width - 60, 60])
        mark, title = top.rows[0].cells
        for cell in (mark, title):
            cell.vertical_alignment = MIDDLE
            cell_borders(cell, bottom=(self.c["accent"], 14, 0))
            cell_margins(cell, bottom=2.6)
        self.lockup(mark, 11, self.width - 62)
        paragraph = self.fmt(self.par(title), align=RIGHT)
        self.run(paragraph, self.L["doc"], size=13 if self.en else 16, bold=True, color=self.c["accent"],
                 caps=self.en, spacing=1 if self.en else 3)
        self.spacer(self.doc, 3)
        main = self.width - 28 if self.photo_on else self.width
        label = 24 if self.en else 20
        widths = [label, main / 2 - label, label, main / 2 - label] + ([28] if self.photo_on else [])
        info = self.table(self.doc, widths)
        school_name = self.school["en"] if self.en else self.school["zh"]
        rows = [(self.L["name"], self.cv["name"], self.L["intent"], self.cv.get("intent_short", "")),
                (self.L["phone"], self.cv.get("phone", ""), self.L["email"], self.cv.get("email", "")),
                (self.L["school"], school_name, self.L["major"], self.cv.get("major", ""))]
        rule = (self.c["line"], 6, 0)
        for index, values in enumerate(rows):
            row = info.rows[0] if index == 0 else self.new_row(info, widths)
            for position, cell in enumerate(row.cells):
                cell_borders(cell, top=rule, left=rule, bottom=rule, right=rule)
                cell.vertical_alignment = MIDDLE
                if position >= len(values):
                    continue
                head = position % 2 == 0
                cell_margins(cell, 1.5, 2.2, 1.5, 2.2)
                if head:
                    cell_shade(cell, self.c["soft"])
                self.run(self.fmt(cell.paragraphs[0], line=self.line - 1), values[position], size=9,
                         bold=head or None, color=ROLE if head else None)
        if self.photo_on:
            merged = info.rows[0].cells[4].merge(info.rows[2].cells[4])
            cell_margins(merged, 1.2, 1.2, 1.2, 1.2)
            for extra in merged.paragraphs[1:]:
                extra._p.getparent().remove(extra._p)
            self.photo_box(merged, 24, 31, align=CENTER)

    def head_chip(self):
        widths = [self.width - 31, 6, 25] if self.photo_on else [self.width]
        table = self.table(self.doc, widths)
        cells = table.rows[0].cells
        main = cells[0]
        main.vertical_alignment = MIDDLE
        name = self.school["en"] if self.en else self.school["zh"]
        chip_width = 6.5 + 4.6 + _text_mm(name, 8.8, bold=True)
        chip = self.table(main, [8, chip_width - 8 + 1.5])
        logo, label = chip.rows[0].cells
        for cell in (logo, label):
            cell_shade(cell, self.c["soft"])
            cell.vertical_alignment = MIDDLE
            cell_margins(cell, 0.8, 1, 0.8, 1.5)
        self.emblem(logo, 6.5, align=CENTER)
        self.run(self.fmt(label.paragraphs[0], line=12), name, size=8.8, bold=True, color=self.c["accent"])
        self.spacer(main, 2)
        self.who(main)
        if self.photo_on:
            self.photo_box(cells[2], 25, 33)

    # ------------------------------------------------------------------ sections

    def heading_color(self, white=False):
        if white:
            return WHITE
        if self.t["heading"] in ("caps", "underline-text"):
            return BLACK
        return {"j02": "3C4691", "j07": "1E56B0"}.get(self.t["id"], self.c["accent"])

    def heading(self, container, title, width, before=0.0, side=False, white=False):
        style = "underline" if side else self.t["heading"]
        size = 10.5 if side else {"center-caps": 11, "caps": 10.5, "tag": 10.5}.get(style, 11.5)
        if style == "underline-text" and self.en:
            size = 11
        color = self.heading_color(white)
        text = title.upper() if style in ("caps", "center-caps") and self.en else title
        spacing = {"caps": 0.8 if self.en else 2, "center": 1, "center-caps": 1.6,
                   "underline-text": 1 if self.en else 3}.get(style, 0)
        line = round(size * 1.3 * 2) / 2
        if style in ("center", "center-caps"):
            return self.center_heading(container, text, width, size, color, spacing, line, before)
        paragraph = self.fmt(self.par(container), line=line + (2 if style in ("bar", "tag") else 0), before=before,
                             after=1.8 * PT, keep=True)
        if self.first_heading is None:
            self.first_heading = paragraph
        accent, rule = self.c["accent"], self.c["line"]
        latin = east = None
        if style == "bar":
            par_borders(paragraph, left=(accent, 24, 6), bottom=(rule, 4, 1))
        elif style in ("circle", "underline-circle"):
            self.run(paragraph, "● ", size=round(size * 0.8), color=accent)
            par_borders(paragraph, bottom=(rule, 6, 2) if style == "circle" else (accent, 10, 2))
        elif style == "triangle":
            self.run(paragraph, "▶ ", size=round(size * 0.6), color=accent)
            par_borders(paragraph, bottom=(accent, 8, 2))
        elif style == "underline":
            par_borders(paragraph, bottom=("A9B7C9" if white else accent, 10, 2))
        elif style == "caps":
            par_borders(paragraph, bottom=("222222", 6, 1))
        elif style == "tag":
            par_borders(paragraph, bottom=(rule, 8, 0))
            self.run(paragraph, " %s " % text, size=size, bold=True, color=WHITE, shade=accent, spacing=0.5)
            return paragraph
        elif style == "underline-text":
            latin, east = ("Times New Roman", None) if self.en else ("SimHei", "SimHei")
            self.run(paragraph, text, size=size, bold=True, color=color, spacing=spacing, underline=True,
                     latin=latin, east=east, caps=self.en)
            return paragraph
        self.run(paragraph, text, size=size, bold=True, color=color, spacing=spacing)
        return paragraph

    def center_heading(self, container, text, width, size, color, spacing, line, before):
        if before:
            self.spacer(container, before / PT)
        middle = min(_text_mm(text, size, spacing) + 10, width - 24)
        side = (width - middle) / 2
        table = self.table(container, [side, middle, side])
        left, center, right = table.rows[0].cells
        cell_margins(center, bottom=1.8)
        paragraph = self.fmt(center.paragraphs[0], line=line, align=CENTER, keep=True)
        self.run(paragraph, text, size=size, bold=True, color=color, spacing=spacing)
        for cell in (left, right):
            rule = self.fmt(cell.paragraphs[0], line=line / 2, keep=True)
            par_borders(rule, bottom=(self.c["line"], 6, 0))
        if self.first_heading is None:
            self.first_heading = paragraph
        return paragraph

    def section(self, container, sec, width, before, side=False, white=False):
        self.heading(container, sec["title"], width, before=before, side=side, white=white)
        kind = sec["kind"]
        if kind == "entries":
            if self.t["layout"] in ("timeline", "datecol") and not side:
                self.entries_table(container, sec["entries"], width)
            else:
                for index, entry in enumerate(sec["entries"]):
                    self.entry(container, entry, width, last=index == len(sec["entries"]) - 1)
        elif kind == "pairs":
            self.pairs(container, sec["pairs"], width, side=side, white=white)
        elif kind == "lines":
            for index, line in enumerate(sec["lines"]):
                self.bullet(container, line, white=white, keep=index < len(sec["lines"]) - 1)
        else:
            self.text(container, sec, width)

    def entry_lines(self, container, entry, width, date_right=True):
        """The title line, the line under it and the bullets of one entry; returns its paragraphs."""
        italic = True if self.t["id"] == "s05" else None
        paragraph = self.fmt(self.par(container), line=self.line, keep=True)
        if date_right:
            paragraph.paragraph_format.tab_stops.add_tab_stop(Mm(width), WD_TAB_ALIGNMENT.RIGHT)
        if self.t["layout"] == "timeline":
            self.run(paragraph, "● ", size=6.5, color=self.c["accent"])
        if entry.get("title"):
            self.run(paragraph, entry["title"], bold=True, color=TITLE)
        if entry.get("role"):
            self.run(paragraph, (" " if entry.get("title") else "") + entry["role"], color=ROLE)
        if date_right and entry.get("date"):
            self.run(paragraph, "\t" + entry["date"], size=9, color=GREY, italic=italic)
        paragraphs = [paragraph]
        if entry.get("sub"):
            paragraph = self.fmt(self.par(container), line=self.line - 1, before=0.8, keep=True)
            self.run(paragraph, entry["sub"], size=9, color=GREY, italic=italic)
            paragraphs.append(paragraph)
        for bullet in entry.get("bullets", []):
            paragraphs.append(self.bullet(container, bullet, keep=True))
        paragraphs[-1].paragraph_format.keep_with_next = False
        return paragraphs

    def entry(self, container, entry, width, last):
        paragraphs = self.entry_lines(container, entry, width)
        if not last:
            paragraphs[-1].paragraph_format.space_after = Pt(2 * PT)

    def entries_table(self, container, entries, width):
        datecol = self.t["layout"] == "datecol"
        first = 29 if datecol else 26
        widths = [first, width - first]
        table = self.table(container, widths)
        for index, entry in enumerate(entries):
            row = table.rows[0] if index == 0 else self.new_row(table, widths)
            self.keep_row(row)
            when, main = row.cells
            last = index == len(entries) - 1
            paragraph = self.fmt(when.paragraphs[0], line=self.line)
            if datecol:
                self.run(paragraph, entry.get("date", ""), size=9, bold=True, color=BLACK, latin="Arial")
                cell_margins(main, 0, 3, 0 if last else 2, 0)
                cell_margins(when, 0, 0, 0 if last else 2, 0)
            else:
                self.run(paragraph, entry.get("date", ""), size=9, color=GREY)
                cell_borders(main, left=(self.c["line"], 8, 0))
                cell_margins(main, 0, 3.6, 2.4, 0)
            self.entry_lines(main, entry, widths[1] - 4, date_right=False)

    def bullet(self, container, text, white=False, keep=False):
        paragraph = self.fmt(self.par(container), line=self.line, before=0.6, after=0.6, keep=keep)
        numbering = paragraph._p.get_or_add_pPr().get_or_add_numPr()
        numbering.get_or_add_ilvl().val = 0
        numbering.get_or_add_numId().val = self.bullets["light" if white else "dark"]
        self.run(paragraph, text, color=WHITE if white else None)
        return paragraph

    def pairs(self, container, pairs, width, side=False, white=False):
        if side:
            for label, value in pairs:
                if label:
                    self.run(self.fmt(self.par(container), line=self.line, keep=True), label, bold=True,
                             color=WHITE if white else ROLE)
                self.run(self.fmt(self.par(container), line=self.line, after=1.6 * PT), value,
                         color=WHITE if white else None)
            return
        labels = [label for label, _value in pairs if label]
        column = min(max((max(_text_mm(label, self.size) for label in labels) if labels else 0) + 4, 10), 45)
        for label, value in pairs:
            paragraph = self.fmt(self.par(container), line=self.line, after=0.8 * PT, left=column, hanging=column)
            paragraph.paragraph_format.tab_stops.add_tab_stop(Mm(column))
            if label:
                self.run(paragraph, label, bold=True, color=ROLE)
            self.run(paragraph, "\t" + value)

    def text(self, container, sec, width):
        text = (" " if self.en else "").join(part.strip() for part in sec["text"].splitlines() if part.strip())
        if sec["key"] == "summary" and "summarybox" in self.deco:
            box = self.table(container, [width])
            cell = box.rows[0].cells[0]
            cell_shade(cell, "F2F5F6")
            cell_margins(cell, 2, 3, 2, 3)
            self.run(self.fmt(cell.paragraphs[0], line=self.line), text, color=ROLE)
            return
        self.run(self.fmt(self.par(container), line=self.line), text)

    # ------------------------------------------------------------------ whole pages

    def body(self):
        if "topband" in self.deco:
            self.margins["top"] = 16.0
        elif "topline" in self.deco:
            self.margins["top"] = 14.0
        if self.H == "band-center":
            self.margins["top"] = 7.0
        elif self.H == "school-band":
            self.margins["top"] = 5.0
        elif self.t["id"] == "s04":
            self.margins["top"] = 11.0
        self.setup()
        if "topband" in self.deco:
            self.page_band(5, self.c["accent"])
        elif "topline" in self.deco:
            self.page_band(1.8, self.c["accent"])
        self.header()
        cards = self.t["layout"] == "cards"
        for index, sec in enumerate(self.ctx["sections"]):
            before = (self.gap_after_head if index == 0 else self.section_gap) * PT
            if not cards:
                self.section(self.doc, sec, self.width, before)
                continue
            self.spacer(self.doc, before / PT)
            box = self.table(self.doc, [self.width])
            cell = box.rows[0].cells[0]
            cell_shade(cell, self.c["soft"])
            cell_margins(cell, 2, 3.4, 2.2, 3.4)
            self.section(cell, sec, self.width - 6.8, 0)
        if "watermark" in self.deco:
            self.watermark()

    def sidebar_page(self):
        self.margins = {"top": 0.0, "bottom": 0.0, "left": 0.0, "right": 0.0}
        self.setup()
        dark = "side-dark" in self.deco
        table = self.table(self.doc, [64, 146])
        row = table.rows[0]
        # Word adds the cells' top and bottom margins (13 + 10 mm) to this height; the whole row stays
        # just under one page, so the coloured sidebar runs down the page without spilling onto a second one.
        row.height = Mm(273)
        row.height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
        side, main = row.cells
        cell_shade(side, self.c["accent"] if dark else self.c["soft"])
        cell_margins(side, 13, 7, 10, 7)
        cell_margins(main, 12, 9, 10, 13)
        if self.photo_on:
            self.photo_box(side, 26, 26, align=CENTER, ellipse=True)
            self.spacer(side, 5)
        if self.school:
            self.emblem(side, 16, align=CENTER)
            self.school_names(side, align=CENTER, white=dark, big=11)
            self.spacer(side, 4)
        name_color = WHITE if dark else self.c["accent"]
        self.run(self.fmt(self.par(side), line=24), self.cv["name"], size=19, bold=True, color=name_color)
        if self.cv.get("intent"):
            self.run(self.fmt(self.par(side), line=self.line, before=1.5 * PT), self.cv["intent"], size=9.5,
                     color="E6EAF2" if dark else INTENT)
        for index, item in enumerate(self.cv.get("contacts", [])):
            self.run(self.fmt(self.par(side), line=15.5, before=4 * PT if index == 0 else 0), item, size=9,
                     color="E6EAF2" if dark else TEXT)
        for sec in self.ctx["side_sections"]:
            self.section(side, sec, 50, 3.2 * PT, side=True, white=dark)
        for index, sec in enumerate(self.ctx["main_sections"]):
            self.section(main, sec, 124, 0 if index == 0 else self.section_gap * PT)

    def watermark(self):
        """The large, faint school emblem in the lower right of template s06."""
        if self.first_heading is None or not self.school:
            return
        logo = self.school.get("logo", "")
        path = STATIC / (logo if logo.endswith(".png") else "schools/png/" + Path(logo).stem + ".png")
        if not path.is_file():
            return
        image = Image.from_file(str(path))
        ratio = image.px_width / image.px_height
        height = 105.0 if ratio <= 1 else 105.0 / ratio
        width = height * ratio
        shape = self.first_heading.add_run().add_picture(str(path), width=Mm(width), height=Mm(height))
        inline = shape._inline
        anchor = parse_xml(
            '<wp:anchor %s distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="251658240" '
            'behindDoc="1" locked="0" layoutInCell="1" allowOverlap="1"><wp:simplePos x="0" y="0"/>'
            '<wp:positionH relativeFrom="page"><wp:posOffset>%d</wp:posOffset></wp:positionH>'
            '<wp:positionV relativeFrom="page"><wp:posOffset>%d</wp:posOffset></wp:positionV></wp:anchor>'
            % (nsdecls("wp"), Mm(210 - 8 - width), Mm(297 - 10 - height)))
        anchor.append(deepcopy(inline.find(qn("wp:extent"))))
        anchor.append(parse_xml('<wp:effectExtent %s l="0" t="0" r="0" b="0"/>' % nsdecls("wp")))
        anchor.append(parse_xml('<wp:wrapNone %s/>' % nsdecls("wp")))
        anchor.append(deepcopy(inline.find(qn("wp:docPr"))))
        frame = inline.find(qn("wp:cNvGraphicFramePr"))
        anchor.append(deepcopy(frame) if frame is not None else parse_xml('<wp:cNvGraphicFramePr %s/>' % nsdecls("wp")))
        anchor.append(deepcopy(inline.find(qn("a:graphic"))))
        anchor.find(".//" + qn("a:blip")).append(parse_xml('<a:alphaModFix %s amt="6000"/>' % nsdecls("a")))
        inline.getparent().replace(inline, anchor)

    def build(self):
        if self.t["layout"] == "sidebar":
            self.sidebar_page()
        else:
            self.body()
        self.finish()
        out = io.BytesIO()
        self.doc.save(out)
        return out.getvalue()


def build(ctx, photo_path=None):
    """The .docx bytes of one CV page; ctx is catalog.page_context(...)."""
    return _Word(ctx, photo_path).build()
