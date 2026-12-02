"""第二个入口「导入简历」：把已有的简历，或任何写有经历的文字，放进新选的模板。

- 读文件：PDF（pypdf）、Word .docx（按文档顺序读段落、表格和文本框）、TXT 和 Markdown
  （自动认 UTF-8、GBK、UTF-16）。旧版 Word（.doc）、扫描件、加密 PDF 给出明白的提示。
- PDF 里被页边截断的行按位置接回去：缩在项目符号文字下面的行属于这一条；Word 导出的 PDF 每段末尾有空格，
  没有空格的宽行接下一行。
- 拆栏目：在本机按标题、日期和常见写法拆，不调用 AI，也不发到网上。
- 不丢内容：每一行要么放进了某一栏，要么留在「没认出来的内容」里，由学生决定放到哪一栏。
"""

import io
import os
import re
import time
import zipfile
from xml.etree import ElementTree

from . import fields, schools

MAX_BYTES = 8 * 1024 * 1024
MAX_CHARS = 30000
TEXT_TYPES = (".txt", ".text", ".md", ".markdown")
FILE_TYPES = (".pdf", ".docx") + TEXT_TYPES

ERR_TYPE = "只能导入 PDF、Word（.docx）、TXT 或 Markdown 文件。"
ERR_DOC = "这是旧版 Word（.doc）文件，请在 Word 里另存为 .docx 或 PDF 再导入，或者直接粘贴文字。"
ERR_BIG = "文件太大了（上限 8 MB），换一个小一点的文件，或者直接粘贴文字。"
ERR_PDF = "没能从这个 PDF 里读出文字（可能是扫描件或图片），换一个文件，或者直接粘贴文字。"
ERR_LOCKED = "这个 PDF 设了密码，去掉密码再导入，或者直接粘贴文字。"
ERR_DOCX = "没能读出这个 Word 文件，换一个文件，或者直接粘贴文字。"
ERR_TEXT = "没能读出这个文件的文字，换一个文件，或者直接粘贴文字。"
ERR_EMPTY = "没有读到文字，换一个文件，或者直接粘贴文字。"
ERR_PASTE = "先粘贴一些文字，或者选择一个文件。"
ERR_GARBLED = "这个 PDF 里的文字读出来是乱码（文件里的字体没有带文字信息），换成 Word 文件，或者直接粘贴文字。"

CJK = "㐀-䶿一-鿿豈-﫿"
CJK_MARKS = "（）【】《》“”‘’、，。；：！？"

# ====================================================================== reading files


def read_file(name, data):
    """The text of an uploaded file, or ("", a message the student can act on)."""
    ext = os.path.splitext(str(name or "").lower())[1]
    if ext == ".doc":
        return "", ERR_DOC
    if ext not in FILE_TYPES:
        return "", ERR_TYPE
    if len(data) > MAX_BYTES:
        return "", ERR_BIG
    if ext == ".pdf":
        text, error = _pdf_text(data)
    elif ext == ".docx":
        text, error = _docx_text(data)
    else:
        text = _decode(data)
        error = "" if text is not None else ERR_TEXT
        if text is not None and ext in (".md", ".markdown"):
            text = _markdown(text)
    if error:
        return "", error
    text = tidy(text)
    if not text.strip():
        return "", ERR_PDF if ext == ".pdf" else ERR_EMPTY
    if ext == ".pdf" and garbled(text):
        return "", ERR_GARBLED
    return text[:MAX_CHARS], ""


def _usual(char):
    """Characters a Chinese or English CV is written in: letters, CJK, kana, Hangul, punctuation and symbols."""
    code = ord(char)
    return (code < 0x250 or 0x370 <= code < 0x530 or 0x2000 <= code < 0x2800 or 0x3000 <= code < 0x3100
            or 0x3400 <= code < 0xA000 or 0xAC00 <= code < 0xD7B0 or 0xF900 <= code < 0xFB00
            or 0xFE30 <= code < 0xFE50 or 0xFF00 <= code < 0xFFF0)


def garbled(text):
    """Text from a PDF whose fonts carry no character map comes out in random scripts ("ഈࢌݚ๙ն࿐")."""
    chars = [char for char in str(text or "") if not char.isspace()]
    odd = sum(1 for char in chars if not _usual(char))
    return odd >= 20 and odd > 0.1 * len(chars)


def _pdf_text(data):
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            try:
                if not reader.decrypt(""):
                    return "", ERR_LOCKED
            except Exception:  # noqa: BLE001 - any failure to open means the same thing to the student
                return "", ERR_LOCKED
        pages = [_paragraphs(_page_lines(page)) for page in reader.pages[:10]]
    except Exception:  # noqa: BLE001
        return "", ERR_PDF
    return "\n".join(pages), ""


def _page_lines(page):
    """The page's lines as pypdf reads them, each with the x position where it starts (None when unknown)."""
    pieces = []

    def visit(text, cm, tm, _font, _size):
        if text:
            pieces.append((text, _start_x(tm, cm)))

    text = page.extract_text(visitor_text=visit) or ""
    if "".join(piece for piece, _x in pieces) != text:
        return [(line, None) for line in text.split("\n")]
    lines, current, start = [], "", False
    for piece, x in pieces:
        for number, part in enumerate(piece.split("\n")):
            if number:
                lines.append((current, start or None))
                current, start = "", False
            if start is False and part.strip():
                start = x if number == 0 else None
            current += part
    lines.append((current, start or None))
    return lines


def _start_x(tm, cm):
    try:
        return round(float(tm[4]) * float(cm[0]) + float(tm[5]) * float(cm[2]) + float(cm[4]), 1)
    except (TypeError, ValueError, IndexError):
        return None


# a bullet glyph at the start of a PDF line; symbol fonts (Wingdings, Symbol) come out as control or private-use characters
PDF_BULLET = re.compile("^[\x80-\x9f-•●○◦▪▫■□◆◇►▶▸➢➤✓✔☆★∙‣⁃·]")


def _paragraphs(lines):
    """Join the lines a PDF page cut. A line indented under the text of a bullet item goes on with that item; in a
    Word-made PDF (every paragraph ends with a space) a wide line without the space goes on in the next line."""
    filled = [text for text, _x in lines if text.strip()]
    ending = sum(1 for text in filled if text.endswith(" "))
    word_made = len(filled) >= 6 and ending >= 0.4 * len(filled)
    widest = max([_width(text.strip()) for text in filled] or [0])
    out, item_x, line_x, open_end, ended = [], None, None, False, False
    for text, x in lines:
        line = text.strip()
        if not line:
            out.append("")
            item_x, line_x, open_end, ended = None, None, False, False
            continue
        bullet = bool(PDF_BULLET.match(line))
        if out and out[-1] and not bullet and not ended:
            # the text of a bullet item goes on a little to the right of its bullet (a centred heading is far right)
            under_item = item_x is not None and x is not None and item_x + 2 < x <= item_x + 45
            same_paragraph = open_end and (x is None or line_x is None or abs(x - line_x) <= 40)
            if under_item or same_paragraph:
                out[-1] = _glue(out[-1], line)
                line_x = x if x is not None else line_x
                open_end = word_made and not text.endswith(" ") and _width(line) >= 0.6 * widest
                ended = word_made and text.endswith(" ")
                continue
        out.append(line)
        item_x = x if bullet else None
        line_x = x
        open_end = word_made and not text.endswith(" ") and _width(line) >= 0.6 * widest
        ended = word_made and text.endswith(" ")  # Word ended the paragraph here: the next line starts a new one
    return "\n".join(out)


def _glue(previous, line):
    """Two pieces of one paragraph: a space between Latin words, nothing next to Chinese, a split word made whole."""
    if re.search(r"[a-z]-$", previous) and re.match(r"[a-z]", line):
        return previous[:-1] + line
    if re.search(r"[A-Za-z0-9,.;:!?)%]$", previous) and re.match(r"[A-Za-z0-9(]", line):
        return previous + " " + line
    return previous + line


W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"


def _docx_text(data):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            body = ElementTree.fromstring(archive.read("word/document.xml")).find(W + "body")
    except Exception:  # noqa: BLE001 - not a zip, no document part, broken XML
        return "", ERR_DOCX
    lines = []
    for child in list(body if body is not None else []):
        _word_block(child, lines)
    return "\n".join(lines), ""


def _word_block(element, lines):
    if element.tag == W + "p":
        _word_paragraph(element, lines)
    elif element.tag == W + "tbl":
        _word_table(element, lines)
    elif element.tag == W + "sdt":  # a content control wraps ordinary paragraphs and tables
        content = element.find(W + "sdtContent")
        for child in list(content if content is not None else []):
            _word_block(child, lines)


def _word_paragraph(paragraph, lines):
    """One paragraph: its own text, then the text boxes anchored in it (each once)."""
    parts, boxes = [], []

    def walk(node):
        for child in list(node):
            if child.tag == MC + "Fallback":  # the same drawing again, for old readers
                continue
            if child.tag == W + "txbxContent":
                for inner in list(child):
                    _word_block(inner, boxes)
                continue
            if child.tag == W + "t":
                parts.append(child.text or "")
            elif child.tag == W + "tab":
                parts.append("  ")
            elif child.tag in (W + "br", W + "cr"):
                parts.append("\n")
            walk(child)

    walk(paragraph)
    style = paragraph.find(W + "pPr/" + W + "pStyle")
    listed = paragraph.find(W + "pPr/" + W + "numPr") is not None or (
        style is not None and style.get(W + "val", "").lower().startswith("list"))  # List Bullet, List Paragraph…
    for number, line in enumerate("".join(parts).split("\n")):
        if line.strip():
            lines.append(("• " if listed and number == 0 else "") + line)
    lines.extend(boxes)


def _word_table(table, lines):
    """A row of one-line cells becomes one line (cells two spaces apart); bigger cells keep their lines."""
    for row in table.findall(W + "tr"):
        cells = []
        for cell in row.findall(W + "tc"):
            merged = cell.find(W + "tcPr/" + W + "vMerge")
            if merged is not None and merged.get(W + "val", "continue") == "continue":
                continue  # the lower part of a vertically merged cell: already read above
            cell_lines = []
            for child in list(cell):
                _word_block(child, cell_lines)
            if cell_lines:
                cells.append(cell_lines)
        if cells and all(len(cell) == 1 for cell in cells):
            lines.append("  ".join(cell[0].strip() for cell in cells))
        else:
            for cell in cells:
                lines.extend(cell)


def _decode(data):
    for mark, encoding in ((b"\xef\xbb\xbf", "utf-8-sig"), (b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16")):
        if data.startswith(mark):
            try:
                return data.decode(encoding)
            except UnicodeDecodeError:
                return None
    for encoding in ("utf-8", "gb18030"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return None


def _markdown(text):
    out = []
    for line in text.splitlines():
        if re.fullmatch(r"\s*(?:-{3,}|\*{3,}|_{3,}|\|?[\s:|-]+\|[\s:|-]*)\s*", line) and line.strip():
            continue  # rules and table separators
        line = re.sub(r"^\s{0,3}#{1,6}\s*", "", line)
        line = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "• ", line)
        line = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda match: match.group(1) or match.group(2), line)
        line = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", line)
        line = line.replace("`", "").strip("|").replace(" | ", "  ")
        out.append(line)
    return "\n".join(out)


# ====================================================================== cleaning the text

ZERO_WIDTH = re.compile("[​‌‍⁠﻿­]")
WIDE_SPACES = re.compile("[    　]")
# letter-spaced headings and names in PDFs: "教 育 经 历", "西 交 利 物 浦 大 学", "E D U C A T I O N"
SPACED_CJK = re.compile(r"(?<!\S)[%s%s](?: {1,3}[%s%s])+(?!\S)" % (CJK, CJK_MARKS, CJK, CJK_MARKS))
SPACED_CAPS = re.compile(r"(?<!\S)[A-Z](?: [A-Z]){3,}(?!\S)")
SPACE_AFTER_MARK = re.compile(r"([%s]) +(?=[^%s\s])" % (CJK_MARKS, CJK))
SPACE_BEFORE_MARK = re.compile(r"(?<=[^%s\s]) +([%s])" % (CJK, CJK_MARKS))
BULLET = re.compile("^\\s*(?:[•●○◦▪▫■□◆◇►▶▸➢➤✓✔☆★∙‣⁃·\\-–—\x80-\x9f-]+|\\*+(?=\\s)|"
                    "\\(?\\d{1,2}[.、)）](?!\\d))\\s*")  # "***项目" is not a bullet, "* 项目" is
# inside a sentence: "性能， 在" "工具调用 （Tool Use）" (a space between two words of a heading line separates its parts)
SENTENCE_GAP = re.compile(r"(?<=[，、。；：！？]) (?=\S)|(?<=[%s]) (?=[（《“])" % CJK)
# symbol-font glyphs left inside a line (phone and mail icons, bullets of a second level): not text
ICONS = re.compile("[\x80-\x9f-]")
LIGATURES = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st"}


def tidy(text):
    """Even out spaces and bullets; every line and word is kept as written."""
    value = ZERO_WIDTH.sub("", str(text or "")).replace("\r\n", "\n").replace("\r", "\n").replace("\t", "  ")
    value = WIDE_SPACES.sub(" ", value)
    for ligature, letters in LIGATURES.items():
        value = value.replace(ligature, letters)
    out, blank = [], False
    for line in value.split("\n"):
        match = BULLET.match(line)
        if match and ICONS.search(match.group(0)) and line[match.end():].strip():
            line = "• " + line[match.end():]
        line = ICONS.sub(" ", line)
        line = SPACED_CJK.sub(lambda match: match.group(0).replace(" ", ""), line)
        line = SPACED_CAPS.sub(lambda match: match.group(0).replace(" ", ""), line)
        line = SPACE_BEFORE_MARK.sub(r"\1", SPACE_AFTER_MARK.sub(r"\1", line))
        if _width(line) >= 30 and re.search("[，。；、]", line) and not find_dates(line):  # a sentence, not a heading
            line = SENTENCE_GAP.sub("", line)
        line = re.sub(r" {3,}", "  ", line).rstrip()
        match = BULLET.match(line)
        if match and line[match.end():].strip():
            line = "• " + line[match.end():].strip()
        elif match and not line[match.end():].strip():
            line = ""
        if not line.strip():
            if out and not blank:
                out.append("")
            blank = True
            continue
        blank = False
        out.append(line.strip(" "))
    return "\n".join(out).strip()


# ====================================================================== what each line is

YEAR = r"(?:19|20)\d{2}"
MONTH = r"(?:0?[1-9]|1[0-2])"
MONTH_EN = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|"
            r"Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?")
MONTH_POINT = (r"(?:%s\s*(?:[./\-]|年)\s*%s(?:\s*月)?(?!\d)|%s\s*,?\s*%s|%s\s*/\s*%s)"
               % (YEAR, MONTH, MONTH_EN, YEAR, MONTH, YEAR))
POINT = r"(?:%s|%s(?!\s*[./年]\s*\d)(?!\d))" % (MONTH_POINT, YEAR)
NOW = r"(?:至今|今|现在|目前|Present|Now|Current|Ongoing|Today)"
DASH = r"\s*(?:-|–|—|~|～|至|到|－|−|\bto\b)\s*"
RANGE = re.compile(r"(?<![\d.])(%s)%s(%s|%s)" % (POINT, DASH, POINT, NOW), re.I)
SINGLE = re.compile(r"(?<![\d.])(%s)" % MONTH_POINT, re.I)

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE = re.compile(r"(?<![\d.])(?:\+?86[\s-]?)?1[3-9]\d(?:[\s-]?\d){8}(?!\d)|\+\d{1,3}(?:[\s-]?\d{2,4}){2,4}(?!\d)")

CITIES = ("北京 上海 天津 重庆 广州 深圳 杭州 苏州 南京 无锡 宁波 成都 武汉 西安 长沙 厦门 青岛 大连 沈阳 哈尔滨 济南 郑州 "
          "合肥 福州 昆明 南宁 贵阳 兰州 太原 石家庄 南昌 长春 珠海 佛山 东莞 常州 南通 温州 绍兴 嘉兴 扬州 徐州 烟台 "
          "昆山 常熟 张家港 太仓 江阴 宜兴 义乌 慈溪 余姚 顺德 泉州 漳州 惠州 中山 江门 汕头 湛江 潍坊 临沂 淄博 台州 "
          "金华 湖州 镇江 泰州 盐城 淮安 连云港 洛阳 宜昌 襄阳 芜湖 绵阳 桂林 三亚 海口 呼和浩特 乌鲁木齐 银川 西宁 "
          "拉萨 秦皇岛 保定 唐山 廊坊 鞍山 九江 赣州 株洲 岳阳 柳州 "
          "香港 澳门 台北 新加坡 伦敦 利物浦 曼彻斯特 爱丁堡 纽约 波士顿 旧金山 悉尼 墨尔本 多伦多 温哥华 东京 远程").split()
ORG_WORDS = re.compile(r"银行|分行|支行|公司|集团|大学|学院|学校|研究|中心|医院|协会|学会|竞赛|比赛|大赛|移动|电信|联通|"
                       r"事务所|实验室|工作室|委员会|政府|科技|证券|基金|保险|学生会|社团|俱乐部")
# "中国昆山" "美国北卡州达勒姆": a country, then the place
COUNTRY_PLACE = re.compile(r"^(?:中国|美国|英国|澳大利亚|加拿大|日本|韩国|新加坡|德国|法国|荷兰|瑞士|新西兰|爱尔兰|意大利|"
                           r"西班牙|瑞典|丹麦|芬兰|挪威|比利时|奥地利|马来西亚|泰国)[%s]{0,10}$" % "㐀-䶿一-鿿")
CITIES_EN = ("Beijing|Shanghai|Tianjin|Chongqing|Guangzhou|Shenzhen|Hangzhou|Suzhou|Nanjing|Wuxi|Ningbo|Chengdu|Wuhan|"
             "Xi'an|Xian|Changsha|Xiamen|Qingdao|Dalian|Shenyang|Harbin|Jinan|Zhengzhou|Hefei|Fuzhou|Kunming|Hong Kong|"
             "Macau|Macao|Taipei|Singapore|London|Liverpool|Manchester|Edinburgh|New York|Boston|San Francisco|"
             "Sydney|Melbourne|Toronto|Vancouver|Tokyo|Remote")
CITY_EN = re.compile(r"^(?:%s)(?:\s*,\s*[A-Z][A-Za-z .]+)?$" % CITIES_EN)


def find_dates(line):
    """(start, end, the matched text) of a date range or a month, or None."""
    match = RANGE.search(line)
    if match:
        return _point(match.group(1)), _point(match.group(2)), match.group(0)
    match = SINGLE.search(line)
    if match:
        return _point(match.group(1)), "", match.group(0)
    return None


def _point(text):
    return re.sub(r"\s*([./\-])\s*", r"\1", text.strip())


def is_city(text):
    text = re.sub(r"\s*(?:（[^（）]{1,6}）|\([^()]{1,12}\))$", "", text.strip())  # "上海（远程）" "Shanghai (Remote)"
    if not text or len(text) > 24:
        return False
    if CITY_EN.match(text):
        return True
    if not re.fullmatch(r"[%s]{2,12}" % CJK, text) or ORG_WORDS.search(text):
        return False  # "北京大学" "苏州银行" name a place but are not one
    return any(city in text for city in CITIES) or bool(COUNTRY_PLACE.match(text) and re.search("[省市州县区岛]", text))


# ---------------------------------------------------------------- section headings

HEADING_WORDS = {
    "basics": "个人信息 基本信息 个人资料 联系方式 个人概况 | personal information,personal details,contact,"
              "contact information,contact details",
    "intent": "求职意向 意向岗位 应聘职位 申请方向 求职目标 目标岗位 | objective,career objective",
    "education": "教育背景 教育经历 学历背景 学历 教育 | education,educational background,academic background,"
                 "education background",
    "research": "科研经历 研究经历 科研项目 科研经验 研究项目 科研 科研与项目经历 项目与科研经历 | research,"
                "research experience,research experiences,research projects,research and projects",
    "project": "项目经历 项目经验 项目 竞赛经历 课程项目 项目与竞赛 | projects,project,project experience,"
               "selected projects,academic projects,projects and competitions",
    "intern": "实习经历 实习经验 工作经历 工作经验 实践经历 职业经历 实习 实习与工作经历 | internship,internships,"
              "internship experience,work experience,professional experience,employment,experience,"
              "work history,employment history",
    "campus": "校园经历 校园活动 学生工作 社团经历 社团活动 课外活动 社会实践 志愿经历 志愿服务 领导经历 "
              "学生工作与社会实践 社会实践与志愿服务 校园与社会实践 | leadership,leadership experience,activities,"
              "extracurricular activities,extracurricular,volunteer experience,volunteering,campus activities,"
              "campus involvement,leadership and activities",
    "awards": "获奖情况 获奖经历 获奖荣誉 荣誉奖励 奖励荣誉 荣誉 获奖 奖项 奖学金 荣誉证书 荣誉与奖励 奖项与荣誉 获奖与证书 | "
              "honors,honours,awards,honors and awards,honours and awards,awards and honors,awards and honours,"
              "scholarships,achievements",
    "skills": "技能 专业技能 技能证书 技能特长 个人技能 技能与语言 语言能力 语言 证书 技能与证书 证书与技能 语言与技能 "
              "计算机能力 附加信息 其他信息 补充信息 | skills,technical skills,skills and languages,languages,language,"
              "certifications,certificates,computer skills,skills and interests,skills and certifications,"
              "additional information,additional,other information",
    "publications": "学术成果 论文发表 发表论文 科研成果 论文 发表 | publications,publications and presentations,"
                    "papers,presentations,conference presentations",
    "summary": "自我评价 个人评价 个人总结 个人简介 自我介绍 个人优势 | summary,profile,about me,personal statement,"
               "professional summary",
}
HEADINGS = {}
for _key, _words in HEADING_WORDS.items():
    _zh, _en = _words.split("|")
    for _word in _zh.split() + [word.strip() for word in _en.split(",")]:
        HEADINGS[_word] = _key
# a single generic word inside an entry ("项目：…") is a field of that entry, not a new section
GENERIC = {"项目", "实习", "科研", "教育", "语言", "证书", "发表", "论文", "荣誉", "获奖", "奖项", "project", "experience"}
DECORATION = re.compile(r"[■□●◆◇▌▍▎▏|│｜【】\[\]#*=_~·•\-—–]+")
NUMBERED = re.compile(r"^(?:[一二三四五六七八九十]+|\d{1,2})\s*[、.．)）]\s*")


def heading(line):
    """(section, label, the text after a colon) when the line is a section heading, else None."""
    text = NUMBERED.sub("", line.strip().lstrip("• ").strip())
    label, rest = text, ""
    match = re.match(r"^([^:：]{1,24}?)\s*[:：]\s*(.*)$", text)
    if match:
        label, rest = match.group(1), match.group(2).strip()
    if len(label) > 32:
        return None
    key = _heading_key(label)
    return (key, label.strip(), rest) if key else None


def _heading_key(label):
    text = DECORATION.sub(" ", label).strip().lower().replace("&", " and ").replace("＆", " and ")
    runs = re.findall(r"[%s]+|[a-z][a-z' ]*[a-z]" % CJK, text)
    leftover = re.sub(r"[%s]+|[a-z][a-z' ]*[a-z]|[\s/()（）、与和]" % CJK, "", text)
    if not runs or leftover:
        return None
    keys = {HEADINGS.get(re.sub(r"\s+", " ", run.strip())) for run in runs}
    return keys.pop() if len(keys) == 1 and None not in keys else None


NOISE = re.compile(r"^(?:个人简历|求职简历|简历|履历|resume|résumé|cv|curriculum vitae|第\s*\d+\s*页(?:\s*/?\s*共\s*\d+\s*页)?|"
                   r"page\s*\d+(?:\s*of\s*\d+)?|\d+\s*/\s*\d+|-\s*\d+\s*-)$", re.I)
EMPTY_LABEL = re.compile(r"^(?:姓名|申请方向|求职意向|电话|手机|邮箱|城市|地址|性别|年龄|name|phone|email|e-mail|city|address)\s*[:：]?$",
                         re.I)

# ---------------------------------------------------------------- basics

LABELS = (
    ("name", r"姓名|name"),
    ("phone", r"联系电话|手机号码|手机号|电话号码|电话|手机|phone|mobile|tel"),
    ("email", r"电子邮箱|邮箱|e-?mail"),
    ("city", r"现居城市|现居地|现居|所在城市|所在地|居住地|城市|地址|location|city|address"),
    ("intent", r"求职意向|意向岗位|应聘职位|应聘岗位|申请方向|申请专业|目标岗位|求职目标|objective|applying for|"
               r"target (?:role|position|programme|program)"),
    ("gender", r"性别|gender"),
    ("age", r"年龄|出生年月|出生日期|age"),
)
LABELED = re.compile(r"^\s*(?:(%s))\s*[:：]\s*(.*)$" % ")|(".join(pattern for _key, pattern in LABELS), re.I)
# "Tel: … Email: … 目标岗位：…" on one line: a new label starts a new segment
LABEL_INSIDE = re.compile(r"\s+(?=(?:%s)\s*[:：])" % "|".join(pattern for _key, pattern in LABELS), re.I)
NAME_SAID = re.compile(r"(?:我叫|我是)([%s]{2,4})(?=[，,。；\s]|$)|(?:My name is|I am|I'm)\s+([A-Z][a-z]+(?: [A-Z][a-z]+){1,2})" % CJK)
CONTACT_WORDS = re.compile(r"(?i)手机号?|电话|邮箱|联系方式|微信|e-?mail|tel|phone|mobile")
NAME_ZH = re.compile(r"^[%s]{2,4}(?:·[%s]{1,6})?$" % (CJK, CJK))
NAME_EN = re.compile(r"^[A-Z][a-zA-Z'’-]+(?: [A-Z][a-zA-Z'’-]+){1,3}$")
NOT_NAME = re.compile(r"姓名|简历|履历|信息|大学|学院|university|college|school|resume|curriculum|experience|education",
                      re.I)
INTENT_WORDS = re.compile(r"硕士|博士|研究生|实习|工程师|分析|经理|运营|设计|开发|产品|销售|市场|财务|会计|咨询|教师|助理|"
                          r"master|msc|\bma\b|phd|intern|engineer|analyst|manager|designer|developer|consultant|"
                          r"assistant|programme|program", re.I)


def _segments(line):
    return [part.strip() for part in re.split(r"\s*[|｜丨]\s*|\s{2,}|\s+[•·]\s+", line.strip()) if part.strip()]


def _label_parts(segment):
    """A segment holding two or more labelled fields, split at each label; any other segment as it is."""
    parts = [part for part in LABEL_INSIDE.split(segment) if part.strip()]
    return parts if sum(1 for part in parts if LABELED.match(part)) >= 2 else [segment]


def _labeled(segment):
    match = LABELED.match(segment)
    if not match:
        return None, ""
    for (key, _pattern), group in zip(LABELS, match.groups()[:-1]):
        if group:
            return key, match.groups()[-1].strip()
    return None, ""


def _name_like(line):
    text = line.strip()
    return (bool(NAME_ZH.match(text) or NAME_EN.match(text)) and not NOT_NAME.search(text)
            and heading(text) is None and not NOISE.match(text))


def _contacts(lines, basics):
    """Fill the basics from contact lines anywhere in the text: (indexes of the lines used up, what else they said)."""
    used, extra = set(), []
    for index, line in enumerate(lines):
        segments = [part for segment in _segments(line) for part in _label_parts(segment)]
        took, others = False, []
        for segment in segments:
            key, value = _labeled(segment)
            if key:
                took = True
                if key in ("phone", "email"):
                    found = (PHONE if key == "phone" else EMAIL).search(value)
                    value = found.group(0) if found else value
                if value and not basics[key]:
                    basics[key] = value
                continue
            email, phone = EMAIL.search(segment), PHONE.search(segment)
            if email or phone:
                took = True
                if email and not basics["email"]:
                    basics["email"] = email.group(0)
                if phone and not basics["phone"]:
                    basics["phone"] = phone.group(0).strip()
                rest = segment
                for found in (email, phone):
                    if found:
                        rest = rest.replace(found.group(0), " ")
                rest = re.sub(r"^[\s:：,，;；/]+|[\s:：,，;；/]+$", "", re.sub(r"(?i)\b(?:e-?mail|tel|phone|mobile)\b", "", rest))
                if rest:
                    others.append(rest)
                continue
            others.append(segment)
        if not took:
            continue
        used.add(index)
        for segment in others:
            said = NAME_SAID.search(segment)
            if said and not basics["name"]:
                basics["name"] = said.group(1) or said.group(2)
                segment = segment.replace(said.group(0), " ")
            segment = re.sub(r"^[\s:：,，;；/]+|[\s:：,，;；/]+$", "", CONTACT_WORDS.sub(" ", segment))
            if is_city(segment) and not basics["city"]:
                basics["city"] = segment
            elif segment and not basics["intent"] and INTENT_WORDS.search(segment) and len(segment) <= 40:
                basics["intent"] = segment
            elif len(re.findall(r"[%s]" % CJK, segment)) >= 2 or len(re.findall(r"[A-Za-z]", segment)) >= 3:
                extra.append(segment)
    return used, extra


def _find_name(lines, used, basics):
    if basics["name"]:
        return
    for index, line in enumerate(lines[:8]):
        said = NAME_SAID.search(line)
        if said:
            basics["name"] = said.group(1) or said.group(2)
            return
    first_heading = next((index for index, line in enumerate(lines) if heading(line)), len(lines))
    contact_lines = sorted(used)
    for index, line in enumerate(lines):
        if index in used or not _name_like(line):
            continue
        near = any(0 < contact - index <= 4 for contact in contact_lines)
        top = index < first_heading and index < 6
        if near or top:
            basics["name"] = line.strip()
            used.add(index)
            return


# ====================================================================== parsing a whole CV

ROLE_ZH = re.compile(r"实习生|实习|助理|助教|研究员|工程师|分析师|经理|主管|专员|顾问|组长|队长|队员|成员|负责人|主席|部长|干事|"
                     r"会长|社长|班长|委员|志愿者|讲师|编辑|记者|设计师|运营|主理人|创始人|骨干|核心成员|毕业设计|毕业论文|大使|"
                     r"研究助理|科研助理|独立完成")
ROLE_EN = re.compile(r"\b(?:interns?|assistant|researcher|engineer|analyst|manager|associate|consultant|leader|lead|"
                     r"member|officer|president|chair|captain|volunteer|tutor|mentor|coordinator|representative|"
                     r"founder|co-founder|developer|designer|editor|writer|fellow|trainee|thesis|treasurer|secretary|director|organi[sz]er|ambassador|instructor|coach|chairperson|host|head)\b", re.I)
ROLE_QUALIFIERS = set("""summer research teaching undergraduate graduate postgraduate student software data engineering
analysis analytics marketing product business finance financial technical team project lab laboratory junior senior
visiting associate vice co head chief operations sales consulting legal audit tax hr content design frontend front-end
backend back-end full-stack machine learning ai quantitative investment strategy communications media editorial
programme program event events club society union class peer course module executive general administrative office
clinical medical policy public relations ux ui web mobile game mechanical civil electrical chemical biology chemistry
physics math mathematics statistics economics english language writing international ambassador""".split())
ORG_SUFFIX = re.compile(r"^((?:[^（()）]|[（(][^（()）]*[）)])+?(?:有限责任公司|有限公司|股份公司|公司|集团|银行|研究院|研究所|大学|学院|医院|中心|实验室|事务所|"
                        r"工作室|协会|学生会|委员会|课题组))(.+)$")
SCHOOL_WORDS = re.compile(r"大学|学院|学校|中学|University|College|Institute|School|Academy|Polytechnic", re.I)
DEGREE = re.compile(r"^(?:(?:本科生?|学士|硕士(?:研究生)?|研究生|博士(?:研究生)?|专科生?|大专)(?:在读)?|交换生?|访问学生|"
                    r"双学士学位|双学士|双学位|辅修|"
                    r"[理工文法医农管经教艺]学(?:学士|硕士|博士)|"
                    r"Bachelor(?:'s)?(?: of [A-Za-z ]+?)?|Master(?:'s)?(?: of [A-Za-z ]+?)?|B\.?Sc\.?|B\.?A\.?|B\.?Eng\.?|"
                    r"B\.?S\.?|M\.?Sc\.?|M\.?A\.?|M\.?Eng\.?|M\.?Phil\.?|MBA|Ph\.?D\.?|Exchange(?: Student| Programme)?|"
                    r"Diploma|Undergraduate|Postgraduate)$", re.I)
DEGREE_IN = re.compile(r"^(B\.?Sc\.?|B\.?A\.?|B\.?Eng\.?|B\.?S\.?|M\.?Sc\.?|M\.?A\.?|M\.?Eng\.?|M\.?Phil\.?|Ph\.?D\.?|"
                       r"Bachelor(?:'s)?(?: of [A-Za-z]+)?|Master(?:'s)?(?: of [A-Za-z]+)?)\s+(?:in|of)\s+(.+)$", re.I)
DEGREE_START = re.compile(r"^(?:B\.?Sc|BSc|B\.?A\b|BA\b|B\.?Eng|BEng|B\.?S\b|M\.?Sc|MSc|M\.?A\b|MEng|M\.?Phil|MPhil|MBA|"
                          r"Ph\.?D|PhD|Bachelor|Master|本科|学士|硕士|博士|[理工文法医农管经教艺]学学士)", re.I)
GPA_LINE = re.compile(r"^(?:GPA|G\.P\.A\.?|绩点|平均绩点|均分|平均分|加权平均分|综合成绩|成绩|Average(?: grade| mark| score)?)"
                      r"\s*[:：]?\s*(.+)$", re.I)
GPA_IN = re.compile(r"(?:GPA|绩点)\s*[:：]?\s*(\d+(?:\.\d+)?\s*/\s*\d+(?:\.\d+)?|\d+(?:\.\d+)?)", re.I)
RANK_LINE = re.compile(r"^(?:专业排名|排名|年级排名|Rank(?:ing)?|Class rank)\s*[:：]?\s*(.+)$", re.I)
COURSES_LINE = re.compile(r"^(?:主修课程|核心课程|相关课程|专业课程|主要课程|课程|Relevant coursework|Relevant courses|"
                          r"Core modules|Core courses|Coursework|Courses|Modules)\s*[:：]\s*(.+)$", re.I)
ENTRY_LABELS = (
    ("title", r"公司名称|公司|单位|实习单位|工作单位|项目名称|项目|课题名称|课题|组织|社团|学校|title|company|organisation|organization|project"),
    ("role", r"职位|岗位|职务|担任|角色|身份|position|role"),
    ("date", r"时间|起止时间|在校时间|任职时间|日期|period|dates?|time"),
    ("place", r"地点|城市|location|city"),
    ("major", r"专业|major"),
    ("degree", r"学历|学位|degree"),
    ("text", r"工作内容|实习内容|主要工作|工作职责|职责|项目描述|项目内容|内容|描述|description|responsibilities"),
)
ENTRY_LABEL = re.compile(r"^\s*(?:(%s))\s*[:：]\s*(.*)$" % ")|(".join(pattern for _key, pattern in ENTRY_LABELS), re.I)

# what a section of the old CV becomes in the new one
TARGETS = {
    "study": {"education": "education", "research": "research", "project": "research", "intern": "intern",
              "campus": "activities", "awards": "awards", "skills": "skills", "publications": "publications"},
    "job": {"education": "education", "research": "project", "project": "project", "intern": "intern",
            "campus": "campus", "awards": "awards", "skills": "skills", "summary": "summary"},
}
SKILL_LABELS_EN = ("Frameworks and tools", "Programming languages", "Programming", "Languages", "Language", "Tools",
                   "Software", "Frameworks", "Lab techniques", "Data analysis", "Certifications", "Certificates",
                   "Technical skills", "Technical", "Interests", "Computer skills", "Office")
SKILL_HEADING_LABEL = {"语言": "语言", "语言能力": "语言", "证书": "证书", "languages": "Languages", "language": "Languages",
                       "certifications": "Certifications", "certificates": "Certifications"}


def parse(text, purpose):
    """The CV in the new template's shape: {basics, sections, unassigned}; nothing written is dropped."""
    purpose = purpose if purpose in TARGETS else "job"
    lines = str(text or "").split("\n")
    basics = {key: "" for key in fields.BASIC_FIELDS}
    used, extra = _contacts(lines, basics)
    _find_name(lines, used, basics)
    sections = {section["key"]: ([] if section["kind"] in fields.LIST_KINDS else "")
                for section in fields.SECTIONS[purpose]}
    kinds = {section["key"]: section["kind"] for section in fields.SECTIONS[purpose]}
    unassigned = _blocks(extra, "联系方式")
    for key, label, body in _chunks(lines, used):
        body = _trim(body)
        if not body:
            continue
        if key in (None, "basics", "intent"):
            leftovers = _basics_rest(body, basics, key)
            unassigned.extend(_blocks(leftovers, label))
            continue
        target = TARGETS[purpose].get(key)
        if target is None:
            unassigned.extend(_blocks(body, label))
            continue
        kind = kinds[target]
        if kind == "education":
            entries, rest = parse_education(body)
            sections[target].extend(entries)
            unassigned.extend(_blocks(rest, label))
        elif kind == "entries":
            entries, rest = parse_entries(body)
            sections[target].extend(entries)
            unassigned.extend(_blocks(rest, label))
        elif kind == "lines":
            structured = key in ("campus", "intern", "project", "research") and any(
                line.strip().startswith("• ") for line in body)
            items = _entry_lines(body) if structured else _items(body, wrapped=key == "publications")
            overflow = []
            sections[target] = _add_lines(sections[target], items, overflow)
            unassigned.extend(_blocks(["• " + line for line in overflow], label))
        elif kind == "pairs":
            overflow = []
            sections[target] = _add_lines(sections[target], _skill_items(body, label), overflow)
            unassigned.extend(_blocks(["• " + line for line in overflow], label))
        else:
            joiner = " " if _english(" ".join(body)) else ""
            sections[target] = (sections[target] + "\n" if sections[target] else "") + joiner.join(_items(body))
    for block in unassigned:
        block["guess"] = guess(block["text"], purpose)
    return {"basics": basics, "sections": sections, "unassigned": unassigned}


GUESSES = (
    ("intern", r"实习|公司|入职|intern|company|ltd\b|inc\b"),
    ("research", r"研究|课题|实验|论文|问卷|老师|导师|项目|竞赛|research|lab\b|thesis|project|survey|experiment"),
    ("education", r"大学|学院|本科|硕士|绩点|主修|university|college|bachelor|degree|gpa"),
    ("publications", r"发表|期刊|海报|publication|journal|poster"),
    ("activities", r"社团|学生会|辩论|志愿|协会|社长|部长|干事|club|society|volunteer|union"),
    ("awards", r"奖|冠军|荣誉|称号|award|prize|scholarship|honou?r|champion"),
    ("skills", r"技能|证书|雅思|托福|CET|四级|六级|熟练|掌握|skills|ielts|toefl|python|excel|sql"),
    ("summary", r"自我评价|性格|热爱|善于|责任心|passionate|motivated"),
)


def guess(text, purpose):
    """The section a block most likely belongs to in this purpose's CV, or ""."""
    keys = [section["key"] for section in fields.SECTIONS.get(purpose, [])]
    aliases = {"research": ("research", "project"), "activities": ("activities", "campus")}
    for key, pattern in GUESSES:
        if re.search(pattern, text, re.I):
            for candidate in aliases.get(key, (key,)):
                if candidate in keys:
                    return candidate
    return ""


def _chunks(lines, used):
    """Split the text at section headings: [(section or None, heading text, lines)]."""
    chunks = [[None, "", []]]
    for index, line in enumerate(lines):
        if index in used:
            continue
        text = line.strip()
        if not text:
            chunks[-1][2].append("")
            continue
        if NOISE.match(text) or EMPTY_LABEL.match(text):
            continue
        found = heading(text)
        if found:
            key, label, rest = found
            inside_entries = chunks[-1][0] in ("research", "project", "intern", "campus", "education")
            if rest and inside_entries and label.lower() in GENERIC:
                found = None  # "项目：…" inside an entry is a field of that entry
            elif rest and key == chunks[-1][0]:
                found = None  # "语言：英语流利" under 附加信息 is a line of that section, not a new one
        if found:
            key, label, rest = found
            first = []
            if rest:
                first = [text.lstrip("• ")] if key == "skills" else [rest]
            chunks.append([key, label, first])
            continue
        chunks[-1][2].append(line.rstrip())
    return chunks


def _trim(body):
    while body and not body[0].strip():
        body = body[1:]
    while body and not body[-1].strip():
        body = body[:-1]
    return body


def _basics_rest(body, basics, key):
    """Lines in a 基本信息 / 求职意向 part, or before the first heading: what is not a basic stays for the student."""
    rest = []
    for line in body:
        text = line.strip().lstrip("• ").strip()
        if not text:
            rest.append("")
            continue
        if key == "intent" and not basics["intent"]:
            basics["intent"] = text
            continue
        if key == "basics" and is_city(text) and not basics["city"]:
            basics["city"] = text
            continue
        if key == "basics" and not basics["intent"] and INTENT_WORDS.search(text) and len(text) <= 30:
            basics["intent"] = text
            continue
        if key == "basics" and not basics["name"] and _name_like(text):
            basics["name"] = text
            continue
        rest.append(line)
    return rest


def _blocks(lines, label=""):
    """Unplaced lines as blocks the student can place, split at blank lines."""
    blocks, current = [], []
    for line in list(lines) + [""]:
        text = line.strip()
        if text:
            current.append(_clean(text.lstrip("• ")) if not text.startswith("• ") else "• " + _clean(text[2:]))
            continue
        if current:
            blocks.append({"text": "\n".join(current)[:fields.LONG_MAX], "from": label})
            current = []
    return blocks


def _clean(text):
    return re.sub(r"\s{2,}", " ", str(text or "")).strip()


def _english(text):
    return len(re.findall(r"[A-Za-z]", text)) > len(re.findall(r"[%s]" % CJK, text))


def _width(text):
    """Printed width in Chinese characters: a Latin letter, digit or space is about half of one."""
    return sum(0.5 if ord(char) < 0x2000 else 1 for char in str(text))


def _wrapped(previous, current, widest):
    """A Chinese line cut by the page edge: the line above is about as wide as the widest line, this one shorter.
    (English lines that go on start in lower case; _continues handles those.)"""
    return (not _english(previous) and widest >= 26 and _width(previous) >= 0.9 * widest
            and _width(current) <= 0.6 * widest and not re.search(r"[。；！？.;!?]$", previous))


def _continues(previous, current):
    """A wrapped line: an English line that goes on in lower case, or a Chinese line cut after a comma."""
    if not previous:
        return False
    if _english(previous):
        return bool(re.match(r"[a-z(]", current)) and not re.search(r"[.;!?]$", previous)
    return previous[-1] in "，、（(" or current[0] in "，、。；）)"


def _items(body, wrapped=False):
    """One item per line (bullets dropped); wrapped lines joined back.

    wrapped: long English lines that stop mid-sentence go on in the next line (references wrap in PDFs)."""
    bullets = any(line.strip().startswith("• ") for line in body)
    widest = max([_width(_clean(line.strip())) for line in body if line.strip()] or [0])
    items, last_bullet = [], False
    for line in body:
        text = line.strip()
        if not text:
            last_bullet = False
            continue
        is_bullet = text.startswith("• ")
        text = _clean(text[2:] if is_bullet else text)
        cut = wrapped and _english(items[-1] if items else "") and len(items[-1]) >= 80 \
            and not re.search(r"[.;!?)\]0-9]$", items[-1])
        if items and not is_bullet and ((bullets and last_bullet) or _continues(items[-1], text) or cut
                                        or _wrapped(items[-1], text, widest)):
            items[-1] = items[-1] + (" " if _english(items[-1]) else "") + text
            continue
        items.append(text)
        last_bullet = is_bullet or (last_bullet and not is_bullet)
    return items


def _add_lines(existing, items, overflow=None):
    """The section's lines with the new ones added; lines that no longer fit go to overflow when it is given."""
    lines = [line for line in str(existing or "").split("\n") if line.strip()] + [item for item in items if item]
    kept = _fit(lines)
    if overflow is not None:
        overflow.extend(lines[len(kept):])
    return "\n".join(kept)


def _skill_items(body, label):
    prefix = SKILL_HEADING_LABEL.get(str(label or "").strip().lower(), "")
    items = []
    for item in _items(body):
        if not re.search(r"[:：]", item):
            match = re.match(r"^([%s]{2,6})\s+(.+)$" % CJK, item)
            known = next((name for name in SKILL_LABELS_EN if item.lower().startswith(name.lower() + " ")), None)
            if match:
                item = "%s：%s" % (match.group(1), match.group(2))
            elif known:
                item = "%s: %s" % (item[:len(known)], item[len(known):].strip())
            elif prefix:
                item = ("%s：%s" if not prefix.isascii() else "%s: %s") % (prefix, item)
        items.append(item)
    return items


def _entry_lines(body):
    """Entries written into a one-line-per-item section (校园经历 → 课外活动): one line each."""
    entries, rest = parse_entries(body)
    lines = []
    for entry in entries:
        dates = "–".join(part for part in (entry["start"], entry["end"]) if part)
        head = " ".join(part for part in (entry["title"], entry["role"]) if part)
        if dates:
            head = "%s（%s）" % (head, dates) if head else dates
        text = "；".join(line for line in entry["text"].split("\n") if line.strip())
        lines.append("%s：%s" % (head, text) if head and text else head or text)
    return lines + _items(rest)


# ---------------------------------------------------------------- entries (实习、科研、项目、校园)

def _rows(body):
    rows = []
    for line in body:
        text = line.strip()
        if not text:
            rows.append(("blank", "", None))
        elif text.startswith("• "):
            rows.append(("bullet", _clean(text[2:]), None))
        else:
            rows.append(("plain", text, find_dates(text) if len(text) <= 140 else None))
    return rows


def parse_entries(body):
    """Entries of an experience section, and lines that belong to none of them."""
    rows = _rows(body)
    if any(kind == "plain" and ENTRY_LABEL.match(text) for kind, text, _date in rows):
        return _labeled_entries(rows), []
    headers = _header_rows(rows)
    bullets = any(kind == "bullet" for kind, _text, _date in rows)
    widest = max([_width(text) for index, (kind, text, _date) in enumerate(rows)
                  if kind != "blank" and index not in headers] or [0])
    # bullet items still cut into page lines (a long plain line follows a bullet): a short line after a full one is
    # the end of that item, not the name of the next entry
    after = _after_items(rows, headers)
    full = [index for index in after if rows[index - 1][0] == "bullet" and _width(rows[index - 1][1]) >= 0.97 * widest]
    cut_lines = bullets and (any(not _title_like(rows[index][1]) for index in after) or len(full) >= 2)
    entries, rest = [], []
    current, header_lines, text_lines = None, [], []

    def finish():
        if current is not None:
            current.update(_header(header_lines))
            kept = _fit(text_lines)
            current["text"] = "\n".join(kept)
            rest.extend("• " + line for line in text_lines[len(kept):])  # too long for one entry: back to the student
            entries.append(current)

    after_header = False
    closed = False
    for index, (kind, text, _date) in enumerate(rows):
        if kind == "blank":
            closed = bool(text_lines)
            continue
        named = (kind == "plain" and bullets and bool(text_lines) and index not in headers
                 and _names_entry(rows, index, text_lines[-1], widest, cut_lines, headers))
        starts = index in headers or named or (
            not headers and kind == "plain" and (current is None or (not bullets and closed)))
        if starts:
            if current is not None and after_header and not text_lines:
                header_lines.append(text)  # a second header line (title above, date below)
                continue
            finish()
            if index not in headers and not bullets and _sentence(text):
                current, header_lines, text_lines = _empty_entry(), [], [_clean(text)]  # a sentence is content
                after_header, closed = False, False
                continue
            current, header_lines, text_lines = _empty_entry(), [text], []
            after_header, closed = True, False
            continue
        if current is None:
            rest.append(text if kind == "plain" else "• " + text)
            continue
        if kind == "plain" and after_header and not text_lines and is_city(text) and not current["place"]:
            current["place"] = text
            continue
        if kind == "plain" and after_header and not text_lines and _role_line(text) and not _header(header_lines)["role"]:
            header_lines.append(text)
            continue
        if kind == "plain" and bullets and text_lines and not closed:
            text_lines[-1] = text_lines[-1] + (" " if _english(text_lines[-1]) else "") + _clean(text)
            continue
        if kind == "plain" and text_lines and (_continues(text_lines[-1], _clean(text))
                                               or _wrapped(text_lines[-1], _clean(text), widest)):
            text_lines[-1] = text_lines[-1] + (" " if _english(text_lines[-1]) else "") + _clean(text)
            continue
        text_lines.append(_clean(text))
        after_header, closed = False, False
    finish()
    return [entry for entry in entries if any(entry.values())], rest


def _sentence(text):
    """Too long, or ending like a sentence, to be the name of an entry."""
    return _width(text) > 30 or bool(re.search(r"[。！？.!?]$", text.strip()))


def _title_like(text):
    return not _sentence(text) and not re.search(r"[，。；;]", text)


def _after_items(rows, headers):
    """Plain rows right after a bullet item (before a blank line or an entry heading)."""
    found, inside = [], False
    for index, (kind, _text, _date) in enumerate(rows):
        if kind == "blank" or index in headers:
            inside = False
        elif kind == "bullet":
            inside = True
        elif inside:
            found.append(index)
    return found


def _names_entry(rows, index, previous, widest, cut_lines, headers):
    """A plain line after bullet items that names the next entry (a project written without dates)."""
    text = rows[index][1]
    if not _title_like(text) or _continues(previous, _clean(text)):
        return False
    above = next((rows[number][1] for number in range(index - 1, -1, -1) if rows[number][0] != "blank"), "")
    if cut_lines and _width(above) >= 0.9 * widest and not re.search(r"[。；！？.;!?]$", above):
        return False  # the line above was cut by the page edge: this is its end
    if not headers:
        return True
    following = next((number for number in range(index + 1, len(rows)) if rows[number][0] != "blank"), None)
    return following is not None and (rows[following][0] == "bullet" or following in headers)


def _fit(lines):
    """The first lines that fit in one field."""
    kept, size = [], 0
    for line in lines:
        size += len(line) + (1 if kept else 0)
        if size > fields.LONG_MAX:
            break
        kept.append(line)
    return kept


def _empty_entry():
    return {key: "" for key in fields.ENTRY_FIELDS}


def _header_rows(rows):
    """Which rows start or belong to an entry heading: lines with dates, and the title line above a bare date line."""
    headers = set()
    for index, (kind, text, date) in enumerate(rows):
        if kind != "plain" or not date:
            continue
        headers.add(index)
        if not _header([text])["title"]:
            above = index - 1
            while above >= 0 and rows[above][0] == "blank":
                above -= 1
            if above >= 0 and rows[above][0] == "plain" and not rows[above][2] and len(rows[above][1]) <= 60:
                headers.add(above)
    return headers


def _role_line(text):
    """The second line of an entry heading: a role ("学生大使 昆山"), or anything short that ends with a place
    ("头衔，部门 广州")."""
    text = text.strip()
    if len(text) > 40 or re.search(r"[。；;.]$", text):
        return False
    parts = _split_parts(text)
    if len(parts) >= 2 and is_city(parts[-1]):
        return True
    return bool(ROLE_ZH.search(text) if not _english(text) else ROLE_EN.search(text))


def _split_parts(text):
    """Parts of a heading line: split at |, ·, tabs, two spaces, or a space between Chinese words; not inside brackets."""
    text = re.sub(r"\s+[—–-]{1,2}\s+", "  ", text)  # "Bank — Summer Analyst"
    # a bracket left open ("公司全称（品牌名 06/2022") must not hold the rest of the line together
    balanced = sum(text.count(char) for char in "（(【[") == sum(text.count(char) for char in "）)】]")
    parts, buffer, depth, index = [], [], 0, 0
    while index < len(text):
        char = text[index]
        if balanced and char in "（(【[":
            depth += 1
        elif balanced and char in "）)】]":
            depth = max(0, depth - 1)
        if depth == 0 and char in "|｜丨·•":
            parts.append("".join(buffer))
            buffer = []
            index += 1
            continue
        if depth == 0 and char == " ":
            end = index
            while end < len(text) and text[end] == " ":
                end += 1
            before = text[index - 1] if index else ""
            after = text[end] if end < len(text) else ""
            if end - index >= 2 or (re.match(r"[%s%s]" % (CJK, CJK_MARKS), before or "a")
                                    and re.match(r"[%s]" % CJK, after or "a")):
                parts.append("".join(buffer))
                buffer = []
                index = end
                continue
        buffer.append(char)
        index += 1
    parts.append("".join(buffer))
    return [part.strip(" ,，;；:：-–—/") for part in parts if part.strip(" ,，;；:：-–—/")]


def _without_dates(text):
    found = find_dates(text)
    if not found:
        return text, "", ""
    start, end, matched = found
    rest = text.replace(matched, "  ")
    rest = re.sub(r"[（(]\s*[)）]", " ", rest)
    return rest, start, end


def _split_role_en(text):
    """'Campus mini-program (course project) Team leader' -> ('Campus mini-program (course project)', 'Team leader')."""
    words = text.split()
    for index, word in enumerate(words):
        if not ROLE_EN.fullmatch(word.strip(",.;:").lower()):
            continue
        start = index
        while start > 0 and index - start < 3:
            previous = words[start - 1]
            if len(previous) == 1 or previous.strip(",.;:()").lower() not in ROLE_QUALIFIERS or previous[-1] in ".,)":
                break
            start -= 1
        if start == 0:
            return "", text
        return " ".join(words[:start]), " ".join(words[start:])
    return text, ""


def _header(lines):
    """Title, role, place and dates from the heading line(s) of an entry."""
    entry = {"title": "", "role": "", "place": "", "start": "", "end": ""}
    text = "  ".join(line.strip() for line in lines if line.strip())
    if not text:
        return entry
    text, entry["start"], entry["end"] = _without_dates(text)
    parts = _split_parts(text)
    leftover = []
    for part in parts:
        if not entry["place"] and is_city(part):
            entry["place"] = part
        elif not entry["role"] and entry["title"] and (ROLE_ZH.search(part) if not _english(part) else ROLE_EN.search(part)):
            entry["role"] = part
        elif not entry["title"]:
            entry["title"] = part
        else:
            leftover.append(part)
    if not entry["role"] and entry["title"] and not leftover:
        head, comma, tail = entry["title"].rpartition(", ")
        if comma and _english(tail) and ROLE_EN.search(tail) and _split_role_en(tail)[0] == "":
            entry["title"], entry["role"] = head, tail
        elif _english(entry["title"]):
            title, role = _split_role_en(entry["title"])
            if title and role:
                entry["title"], entry["role"] = title, role
        else:
            match = ORG_SUFFIX.match(entry["title"])
            if match and ROLE_ZH.search(match.group(2)):
                entry["title"], entry["role"] = match.group(1), match.group(2).strip()
    if not entry["title"] and entry["role"] and not _english(entry["role"]):
        match = ORG_SUFFIX.match(entry["role"])
        if match:
            entry["title"], entry["role"] = match.group(1), match.group(2).strip()
    if leftover:
        entry["role"] = "，".join(part for part in [entry["role"]] + leftover if part) if not _english(" ".join(leftover)) \
            else ", ".join(part for part in [entry["role"]] + leftover if part)
    if entry["title"] and not entry["role"] and ROLE_ZH.fullmatch(entry["title"] or "x"):
        entry["role"], entry["title"] = entry["title"], ""
    return entry


def _labeled_entries(rows):
    """Entries written as 公司：… / 职位：… / 时间：… / 工作内容：… lines."""
    entries, current, in_text = [], None, False
    for kind, text, _date in rows:
        if kind == "blank":
            continue
        match = ENTRY_LABEL.match(text) if kind == "plain" else None
        key, value = None, ""
        if match:
            for (name, _pattern), group in zip(ENTRY_LABELS, match.groups()[:-1]):
                if group:
                    key, value = name, match.groups()[-1].strip()
                    break
        if key == "title" and (current is None or current["title"]):
            current = _empty_entry()
            entries.append(current)
        elif current is None:
            current = _empty_entry()
            entries.append(current)
        if key == "date":
            found = find_dates(value)
            current["start"], current["end"] = (found[0], found[1]) if found else (value, "")
            in_text = False
        elif key in ("title", "role", "place"):
            current[key] = value
            in_text = False
        elif key in ("major", "degree"):
            current["role"] = "，".join(part for part in (current["role"], value) if part)
            in_text = False
        else:
            line = value if key == "text" else _clean(text)
            if line:
                current["text"] = (current["text"] + "\n" if current["text"] else "") + line
            in_text = True
    return [entry for entry in entries if any(entry.values())]


# ---------------------------------------------------------------- education

def parse_education(body):
    """Education entries (school, major, degree, dates, GPA, courses), and lines that fit none of the fields."""
    rows = _rows(body)
    entries, rest = [], []
    current = None
    for kind, text, date in rows:
        if kind == "blank":
            continue
        line = _clean(text)
        label = ENTRY_LABEL.match(line)
        if label:  # also as a bullet: "• 专业：数据科学"
            key = next((name for (name, _pattern), group in zip(ENTRY_LABELS, label.groups()[:-1]) if group), None)
            value = label.groups()[-1].strip()
            if key == "title" and SCHOOL_WORDS.search(value):
                current = _new_education(entries) if current is None or current["school"] else current
                current["school"] = value
                continue
            if key in ("major", "degree", "date") and current is None:
                current = _new_education(entries)
            if key == "major":
                major, degree = value, ""
                for match in BRACKET_DEGREE.finditer(value):  # "数据科学（本科）"
                    if _degree(match.group(1)):
                        major, degree = value.replace(match.group(0), "").strip(), _degree(match.group(1))
                current["major"] = major
                current["degree"] = current["degree"] or degree
                continue
            if key == "degree":
                current["degree"] = _degree(value) or value
                continue
            if key == "date":
                found = find_dates(value)
                current["start"], current["end"] = (found[0], found[1]) if found else (value, "")
                continue
        if current is not None and _grades(current, text, rest):
            continue
        named = DEGREE_NAMED.match(line)
        if named and _degree(named.group(1)):  # "理学学士：环境科学（公共政策方向）"
            current = current if current is not None else _new_education(entries)
            current["degree"] = current["degree"] or _degree(named.group(1))
            current["major"] = _join(current["major"], named.group(2), "；")
            continue
        if current is not None and not current["degree"] and DEGREE_START.match(line):
            _education_parts(current, line)
            continue
        if kind == "plain" and (date or SCHOOL_WORDS.search(line)) and (current is None or current["school"] or date):
            if current is not None and not current["start"] and date and not SCHOOL_WORDS.search(line):
                current["start"], current["end"] = date[0], date[1]
                _education_parts(current, _without_dates(line)[0])
                continue
            current = _new_education(entries)
            text_without, current["start"], current["end"] = _without_dates(line)
            if not date:  # only the year of graduation: "2026（毕业年份）"
                year = GRADUATION_YEAR.search(text_without)
                if year:
                    current["end"], text_without = year.group(1), text_without[:year.start()]
            _education_parts(current, text_without)
            continue
        if current is not None and not current["degree"] and _degree(line):
            current["degree"] = _degree(line)
            continue
        rest.append(line if kind == "plain" else "• " + line)
    return [entry for entry in entries if any(entry.values())], rest


def _grades(entry, line, rest):
    """GPA, rank and courses (several may share a line); True when the line held any of them."""
    segments = _segments(line)
    leftovers, last = [], None
    for segment in segments:
        gpa, rank, courses = GPA_LINE.match(segment), RANK_LINE.match(segment), COURSES_LINE.match(segment)
        if courses:
            entry["courses"] = _join(entry["courses"], courses.group(1), "、")
            last = "courses"
        elif gpa:
            value = gpa.group(1).strip()
            entry["gpa"] = _join(entry["gpa"], value if value[:1].isdigit() else segment, "，")
            last = "gpa"
        elif rank:
            entry["gpa"] = _join(entry["gpa"], segment, "，")
            last = "gpa"
        elif last and len(segment) <= 20:
            entry[last] = entry[last] + " " + segment  # the rest of the same item ("（专业前  15%）" printed apart)
        else:
            leftovers.append(segment)
            last = None
    if len(leftovers) == len(segments):
        return False
    if leftovers:
        rest.append("  ".join(leftovers))
    return True


def _new_education(entries):
    entry = {key: "" for key in fields.EDU_FIELDS}
    entries.append(entry)
    return entry


def _join(existing, value, joiner):
    value = str(value or "").strip()
    return existing + joiner + value if existing and value else existing or value


BRACKET_DEGREE = re.compile(r"[（(]\s*([^（()）]{2,12}?)\s*[)）]")
DEGREE_NAMED = re.compile(r"^([^:：]{2,30}?)\s*[:：]\s*(.+)$")
GRADUATION_YEAR = re.compile(r"(?<![\d.])((?:19|20)\d{2})\s*(?:[（(]\s*(?:毕业年份|预计毕业|毕业|预计|expected|Expected)\s*[)）]|"
                             r"届|年毕业)?\s*$")


def _degree(text):
    """The degree a short phrase names, as a CV writes it ("本科生" -> "本科"), or ""."""
    text = str(text or "").strip().strip("（）()【】[] ")
    if not DEGREE.match(text):
        return ""
    return re.sub(r"^(本科|专科)生$|^(硕士|博士)研究生$", lambda match: match.group(1) or match.group(2), text)


def _education_parts(entry, text):
    gpa = GPA_IN.search(text)
    if gpa:
        entry["gpa"] = entry["gpa"] or gpa.group(1).strip()
        text = text.replace(gpa.group(0), "  ")
    for match in BRACKET_DEGREE.finditer(text):  # "西交利物浦大学（本科生）"
        if not entry["degree"] and _degree(match.group(1)):
            entry["degree"] = _degree(match.group(1))
            text = text.replace(match.group(0), "  ")
    for part in _split_parts(text):
        degree_in = DEGREE_IN.match(part)
        if degree_in and not entry["degree"]:
            entry["degree"], entry["major"] = degree_in.group(1), entry["major"] or degree_in.group(2).strip()
        elif _degree(part) and not entry["degree"]:
            entry["degree"] = _degree(part)
        elif not entry["school"] and SCHOOL_WORDS.search(part):
            school, major = _split_school(part)
            entry["school"] = school
            if major and not entry["major"]:
                entry["major"] = re.sub(r"^专业[:：]?", "", major).strip()
        elif is_city(part):
            continue
        elif not entry["major"]:
            entry["major"] = re.sub(r"^专业[:：]?|专业$", "", part).strip()
        else:
            entry["major"] = "%s · %s" % (entry["major"], part)


def _split_school(text):
    """'Xi'an Jiaotong-Liverpool University Computer Science' -> (school, the rest)."""
    school, rest = _first_school(text)
    second = re.match(r"^[，,、/&]\s*([^，,、/&]*?(?:大学|学院|University|College|Institute))(.*)$", rest)
    if second:  # two schools of a joint degree: "昆山杜克大学，美国杜克大学"
        school, rest = school + rest[:second.end(1)], second.group(2)
    return school, rest.strip(" ,，·")


def _first_school(text):
    for school in schools.SCHOOLS:
        for name in (school["en"], school["zh"]):
            if text.startswith(name):
                return name, text[len(name):].strip(" ·")
    match = re.match(r"^(.*?(?:大学|学院)(?:（[^）]*）)?)(.*)$", text)
    if match and match.group(2).strip() and not _english(text):
        return match.group(1), match.group(2).strip()
    match = re.match(r"^(.*?\b(?:University|College|Institute|Academy|School)\b(?: of(?: [A-Z][\w'&.-]*){1,2})?)\s+(.+)$", text)
    if match:
        return match.group(1), match.group(2)
    return text, ""


# ====================================================================== putting it into the CV

def apply(doc, parsed, source, text):
    """Replace the CV's content with what was read; the template, school and photo stay as chosen."""
    for key, section in fields.all_sections().items():
        doc["sections"][key] = [] if section["kind"] in fields.LIST_KINDS else ""
    doc["basics"] = {key: "" for key in fields.BASIC_FIELDS}
    fields.apply_edits(doc, {"basics": parsed["basics"], "sections": parsed["sections"]})
    if not doc["sections"].get("education"):
        doc["sections"]["education"] = [fields.empty_entry("education")]
    fields.follow_school(doc)
    doc.pop("before_optimize", None)
    doc["import"] = {
        "file": os.path.basename(str(source or "").replace("\\", "/"))[:120],
        "when": time.strftime("%Y-%m-%d %H:%M"),
        "text": str(text or "")[:MAX_CHARS],
        "unassigned": parsed["unassigned"][:40],
    }
    return doc


def place(doc, index, key):
    """Move one unplaced block into a section (or drop it when key is empty). False when there is no such block."""
    info = doc.get("import") or {}
    blocks = info.get("unassigned") or []
    if not isinstance(index, int) or not 0 <= index < len(blocks):
        return False
    sections = {section["key"]: section for section in fields.SECTIONS[doc["purpose"]]}
    if key and key not in sections:
        return False
    block = blocks.pop(index)
    if not key:
        return True
    lines = str(block.get("text", "")).split("\n")
    kind = sections[key]["kind"]
    current = doc["sections"].get(key)
    if kind in ("education", "entries"):
        if kind == "education":
            new, rest = parse_education(lines)
        else:
            new, rest = parse_entries(lines)
        if rest or not new:
            loose = [line.lstrip("• ").strip() for line in (rest if new else lines) if line.strip()]
            filler = {"school": loose[0]} if kind == "education" else {"text": "\n".join(loose)}
            new.append(dict(fields.empty_entry(kind), **filler))
        kept = [entry for entry in (current if isinstance(current, list) else []) if any(str(v).strip() for v in entry.values())]
        fields.apply_edits(doc, {"sections": {key: kept + new}})
    elif kind in ("lines", "pairs"):
        items = _skill_items(lines, "") if kind == "pairs" else _items(lines)
        fields.apply_edits(doc, {"sections": {key: _add_lines(current, items)}})
    else:
        joiner = " " if _english(" ".join(lines)) else ""
        text = joiner.join(_items(lines))
        fields.apply_edits(doc, {"sections": {key: (str(current or "") + "\n" + text).strip()}})
    return True
