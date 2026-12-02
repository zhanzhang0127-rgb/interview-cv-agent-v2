"""Make tests/fixtures/word_style_zh.docx: a fictional CV laid out like many students' Word CVs.

What it copies from a real Word CV that did not import well (2026-12-01):
- name, then one line "Tel: … Email: … 目标岗位：…";
- the school with "（本科生）" and the dates pushed right with a tab; the major as a bullet "专业：…";
- projects without dates: a bold name line, then bullets that wrap onto two or three lines;
- bullets from a symbol font (Wingdings), with a hanging indent.

Turn it into word_style_zh.pdf with Word or WPS (save as PDF), or on Windows through the Word.Application interface
(the PDF in this folder was exported by WPS 文字, which answers to that name):
    python tests/fixtures/make_word_style.py --pdf
Every name, number and detail here is made up.
"""
import os
import subprocess
import sys

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

HERE = os.path.dirname(os.path.abspath(__file__))
DOCX = os.path.join(HERE, "word_style_zh.docx")
PDF = os.path.join(HERE, "word_style_zh.pdf")

PROJECTS = [
    ("校园二手交易平台后端系统", [
        "独立设计并实现基于Flask的RESTful接口，覆盖用户注册、商品发布、搜索、下单和评价5个模块，统一接口的参数格式与错误码，"
        "梳理各模块之间的调用关系，为每个接口编写自动化测试",
        "设计商品与订单的数据表结构，围绕用户、商品、订单和评价建立外键关联与索引，保证下单写库与库存扣减的数据一致性，"
        "并用pytest覆盖40项测试用例，接入持续集成，实现每次提交自动运行全部测试并在失败时通知开发者",
    ]),
    ("基于LangGraph的多智能体问答助手", [
        "使用LangGraph拆分检索、回答和审查三个节点，通过条件路由判断是否需要重新检索，并为循环设置最大次数，避免无限调用",
        "使用MemorySaver结合thread_id实现多轮对话记忆与用户隔离，最终交付12个示例脚本、约1500行代码，沉淀为可复用的开发模板",
    ]),
    ("图书馆座位预约数据分析", [
        "清洗一学期的座位预约记录，用pandas统计各时段的空座率和爽约率，用matplotlib画出热力图，"
        "并根据结果向图书馆提出调整开放时间和预约规则的建议，被图书馆在下学期采纳了其中两条",
    ]),
]
SKILLS = ["编程语言：Python / Java / SQL", "框架与工具：Flask、LangGraph、pandas、Git、Docker"]


def bullet_numbering(document):
    """A one-level bullet list whose bullet is Wingdings character F09F, indented like Word's default list."""
    numbering = document.part.numbering_part.element
    abstract = OxmlElement("w:abstractNum")
    abstract.set(qn("w:abstractNumId"), "90")
    level = OxmlElement("w:lvl")
    level.set(qn("w:ilvl"), "0")
    for tag, value in (("w:start", "1"), ("w:numFmt", "bullet"), ("w:lvlText", ""), ("w:lvlJc", "left")):
        node = OxmlElement(tag)
        node.set(qn("w:val"), value)
        level.append(node)
    ppr = OxmlElement("w:pPr")
    indent = OxmlElement("w:ind")
    indent.set(qn("w:left"), "284")
    indent.set(qn("w:hanging"), "284")
    ppr.append(indent)
    level.append(ppr)
    rpr = OxmlElement("w:rPr")
    fonts = OxmlElement("w:rFonts")
    for attribute in ("w:ascii", "w:hAnsi", "w:hint"):
        fonts.set(qn(attribute), "Wingdings" if attribute != "w:hint" else "default")
    rpr.append(fonts)
    level.append(rpr)
    abstract.append(level)
    numbering.insert(0, abstract)
    number = OxmlElement("w:num")
    number.set(qn("w:numId"), "90")
    reference = OxmlElement("w:abstractNumId")
    reference.set(qn("w:val"), "90")
    number.append(reference)
    numbering.append(number)
    return "90"


def make_docx():
    document = Document()
    section = document.sections[0]
    section.left_margin = section.right_margin = Pt(36)
    section.top_margin = section.bottom_margin = Pt(36)
    style = document.styles["Normal"]
    style.font.size = Pt(9)
    style.font.name = "SimSun"
    style.element.rPr.rFonts.set(qn("w:eastAsia"), "SimSun")
    style.paragraph_format.space_after = Pt(0)
    number = bullet_numbering(document)

    def paragraph(text, bold=False, center=False, size=None):
        item = document.add_paragraph()
        run = item.add_run(text)
        run.bold = bold
        if size:
            run.font.size = Pt(size)
        if center:
            item.alignment = WD_ALIGN_PARAGRAPH.CENTER
        return item

    def bullet(text):
        item = document.add_paragraph()
        numbering = OxmlElement("w:numPr")
        for tag, value in (("w:ilvl", "0"), ("w:numId", number)):
            node = OxmlElement(tag)
            node.set(qn("w:val"), value)
            numbering.append(node)
        item._p.get_or_add_pPr().append(numbering)
        item.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        item.add_run(text)

    paragraph("李明", bold=True, center=True, size=12)
    paragraph("Tel: +86 13800000000 Email: liming@example.com 目标岗位：后端开发工程师、数据工程师", center=True)
    paragraph("教育背景", bold=True, size=10.5)
    school = paragraph("示例理工大学（本科生）", bold=True)
    school.paragraph_format.tab_stops.add_tab_stop(Pt(523), WD_TAB_ALIGNMENT.RIGHT)
    school.add_run("\t2022.9-2026.6").bold = True
    bullet("专业：软件工程")
    paragraph("项目经历", bold=True, size=10.5)
    for name, lines in PROJECTS:
        paragraph(name, bold=True)
        for line in lines:
            bullet(line)
    paragraph("技能", bold=True, size=10.5)
    for line in SKILLS:
        bullet(line)
    document.save(DOCX)


def make_pdf():
    """Word.Application (Word, or WPS) exports the PDF; one process for this one file. It may fail while closing,
    after the PDF is saved, so the file is checked instead of the exit code."""
    script = ("$w = New-Object -ComObject Word.Application; $w.Visible = $false; "
              "$d = $w.Documents.Open('%s'); $d.ExportAsFixedFormat('%s', 17); "
              "try { $d.Close(0) } catch {}; try { $w.Quit() } catch {}" % (DOCX, PDF))
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=False)
    if not os.path.exists(PDF):
        raise SystemExit("Word did not save the PDF")


if __name__ == "__main__":
    make_docx()
    if "--pdf" in sys.argv:
        make_pdf()
