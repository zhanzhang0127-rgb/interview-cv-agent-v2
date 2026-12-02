"""V2-11：第二个入口「导入简历」——读文件、按栏目放进新模板、没认出来的由学生放；首页更像产品；优化页可以自己改。"""

import io
import json
import re
from pathlib import Path

import pytest

from resume import fields, importer, store

FIXTURES = Path(__file__).resolve().parent / "fixtures"

ZH_CV = """陈思远
电话：138-0000-0000 | 邮箱：chensiyuan@example.com | 现居：苏州
求职意向：数据分析实习生

教育背景
2022.09-2026.06    西交利物浦大学    信息管理与信息系统    本科
GPA：3.6/4.0    专业排名：前 20%
主修课程：统计学、数据库原理、Python 程序设计

实习经历
2025.07-2025.09    示例科技有限公司    数据分析实习生    上海
• 负责每周汇总门店销售数据，用 Excel 做透视表
• 做周报给运营经理

项目经历
校园二手书交易小程序    组长    2024.03-2024.06
• 负责后端接口开发，用 Flask 和 MySQL
• 项目课程评分 92 分

校园经历
2023.09-2024.06    学生会学术部    部长
• 组织 5 场学术讲座

获奖情况
2024 年 校级一等奖学金
2023 年 全国大学生数学建模竞赛 江苏赛区二等奖

技能证书
语言：CET-6（560）
技能：Python、SQL、Excel、Tableau

自我评价
做事认真，对数据敏感，喜欢用数据解决实际问题。
"""

EN_CV = """JAMIE WU
jamie.wu@example.com | +44 7700 900123 | London

EDUCATION
University of Liverpool                                   Sep 2022 – Jun 2025
BSc in Economics
Relevant coursework: Econometrics, Microeconomics, Statistics

EXPERIENCE
Example Bank Plc — Summer Analyst                       Jun 2024 – Aug 2024
- Built a pricing model in Excel for retail loans
- Presented findings to the product team

LEADERSHIP & ACTIVITIES
Economics Society, Treasurer                              2023 – 2024
- Managed the society budget

SKILLS
Programming: Python, R, SQL
"""

NOTES = """我叫王小明，手机 13900001111
大二暑假在一家咨询公司实习了两个月，主要是整理行业报告，用 Excel 画图。

大三跟着李老师做了一个关于城市绿地的研究，我负责收集问卷，用 SPSS 做了分析。

还参加过学校的辩论队。
"""


def create(client, template="s04", flow="import", **form):
    data = {"template": template, "school": "xjtlu", "lang": "zh", "photo": "0", "flow": flow}
    data.update(form)
    response = client.post("/cv", data=data)
    return response.headers["Location"].rsplit("/", 2)[-2 if flow == "import" else -1], response


def upload(client, cv_id, name, data):
    return client.post("/cv/%s/import" % cv_id, data={"file": (io.BytesIO(data), name)},
                       content_type="multipart/form-data").get_json()


def docx_bytes(build):
    from docx import Document

    document = Document()
    build(document)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


# ---------------------------------------------------------------------- reading files

@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "gbk", "utf-16"])
def test_text_files_in_common_encodings(encoding):
    text, error = importer.read_file("cv.txt", "林小满\n- 写推文 12 篇".encode(encoding))
    assert error == "" and text == "林小满\n• 写推文 12 篇"


def test_markdown_loses_its_marks_but_keeps_the_words():
    text, error = importer.read_file("cv.md", "# 实习经历\n- **负责**汇总数据\n[作品](https://example.com)".encode())
    assert error == "" and text == "实习经历\n• 负责汇总数据\n作品"


def test_word_paragraphs_lists_tables_and_text_boxes_in_order():
    from docx.oxml import parse_xml

    def build(document):
        document.add_paragraph("个人简历")
        table = document.add_table(rows=2, cols=4)
        for col, value in enumerate(["姓名", "林小满", "电话", "138-0000-1234"]):
            table.cell(0, col).text = value
        merged = table.cell(1, 0).merge(table.cell(1, 1))
        merged.text = "项目经历"
        table.cell(1, 2).text = "图书管理系统"
        table.cell(1, 3).text = "用 Flask 写了 3 个接口\n负责后端开发"
        document.add_paragraph("技能：Python、MySQL", style="List Bullet")
        box = parse_xml(
            '<w:p xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
            'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006">'
            '<w:r><w:t>正文</w:t></w:r><w:r><mc:AlternateContent><mc:Choice Requires="wps"><w:drawing>'
            '<w:txbxContent><w:p><w:r><w:t>文本框里的经历</w:t></w:r></w:p></w:txbxContent></w:drawing></mc:Choice>'
            '<mc:Fallback><w:pict><w:txbxContent><w:p><w:r><w:t>文本框里的经历</w:t></w:r></w:p></w:txbxContent>'
            '</w:pict></mc:Fallback></mc:AlternateContent></w:r></w:p>')
        document.element.body.insert(len(document.element.body) - 1, box)

    text, error = importer.read_file("cv.docx", docx_bytes(build))
    assert error == ""
    lines = text.split("\n")
    assert lines[0] == "个人简历"
    assert "姓名  林小满  电话  138-0000-1234" in lines
    assert text.count("项目经历") == 1  # a merged cell is read once
    assert "• 技能：Python、MySQL" in lines  # a Word list item keeps its bullet
    assert text.count("文本框里的经历") == 1  # the copy kept for old readers is skipped
    assert text.index("负责后端开发") < text.index("技能：Python") < text.index("正文") < text.index("文本框里的经历")


def test_unreadable_files_get_a_message_the_student_can_act_on():
    from pypdf import PdfWriter

    blank = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    writer.write(blank)
    assert importer.read_file("cv.doc", b"x") == ("", importer.ERR_DOC)
    assert importer.read_file("photo.png", b"x") == ("", importer.ERR_TYPE)
    assert importer.read_file("cv.pdf", b"not a pdf") == ("", importer.ERR_PDF)
    assert importer.read_file("scan.pdf", blank.getvalue()) == ("", importer.ERR_PDF)  # no text: a scan
    assert importer.read_file("cv.docx", b"not a docx") == ("", importer.ERR_DOCX)
    assert importer.read_file("cv.txt", b"x" * (importer.MAX_BYTES + 1)) == ("", importer.ERR_BIG)
    assert importer.read_file("empty.txt", b"  \n ") == ("", importer.ERR_EMPTY)


def test_pdf_letter_spacing_and_odd_spaces_are_evened_out():
    assert importer.tidy("教 育 经 历\n2023.09 – 2027.06 西 交 利 物 浦 大 学 应用数学") == \
        "教育经历\n2023.09 – 2027.06 西交利物浦大学 应用数学"
    assert importer.tidy("使用  pandas 、 matplotlib 绘图\nE D U C A T I O N") == "使用  pandas、matplotlib 绘图\nEDUCATION"
    assert importer.tidy("● 第一条\n1. 第二条\n2023.09 入学") == "• 第一条\n• 第二条\n2023.09 入学"


# ---------------------------------------------------------------------- parsing

def test_a_chinese_cv_is_split_into_the_new_templates_sections():
    result = importer.parse(importer.tidy(ZH_CV), "job")
    assert result["basics"] == {"name": "陈思远", "intent": "数据分析实习生", "phone": "138-0000-0000",
                                "email": "chensiyuan@example.com", "city": "苏州", "gender": "", "age": ""}
    sections = result["sections"]
    assert sections["education"] == [{"school": "西交利物浦大学", "major": "信息管理与信息系统", "degree": "本科",
                                      "start": "2022.09", "end": "2026.06", "gpa": "3.6/4.0，专业排名：前 20%",
                                      "courses": "统计学、数据库原理、Python 程序设计"}]
    assert sections["intern"] == [{"title": "示例科技有限公司", "role": "数据分析实习生", "start": "2025.07",
                                   "end": "2025.09", "place": "上海",
                                   "text": "负责每周汇总门店销售数据，用 Excel 做透视表\n做周报给运营经理"}]
    assert sections["project"][0]["title"] == "校园二手书交易小程序" and sections["project"][0]["role"] == "组长"
    assert sections["campus"][0]["title"] == "学生会学术部" and sections["campus"][0]["text"] == "组织 5 场学术讲座"
    assert sections["skills"] == "语言：CET-6（560）\n技能：Python、SQL、Excel、Tableau"
    assert sections["awards"].split("\n") == ["2024 年 校级一等奖学金", "2023 年 全国大学生数学建模竞赛 江苏赛区二等奖"]
    assert sections["summary"] == "做事认真，对数据敏感，喜欢用数据解决实际问题。"
    assert result["unassigned"] == []


def test_a_study_cv_files_projects_as_research_and_keeps_what_it_has_no_place_for():
    result = importer.parse(importer.tidy(ZH_CV), "study")
    sections = result["sections"]
    assert sections["research"][0]["title"] == "校园二手书交易小程序"  # 科研经历（含项目）
    assert sections["activities"] == "学生会学术部 部长（2023.09–2024.06）：组织 5 场学术讲座"
    assert [block["from"] for block in result["unassigned"]] == ["自我评价"]  # a study CV has no 自我评价
    assert "summary" not in sections


def test_an_english_cv_with_dashes_and_commas_in_headings():
    result = importer.parse(importer.tidy(EN_CV), "job")
    assert result["basics"]["email"] == "jamie.wu@example.com" and result["basics"]["city"] == "London"
    education = result["sections"]["education"][0]
    assert (education["school"], education["degree"], education["major"]) == ("University of Liverpool", "BSc", "Economics")
    assert education["courses"] == "Econometrics, Microeconomics, Statistics"
    intern = result["sections"]["intern"][0]
    assert (intern["title"], intern["role"], intern["start"], intern["end"]) == \
        ("Example Bank Plc", "Summer Analyst", "Jun 2024", "Aug 2024")
    assert intern["text"] == "Built a pricing model in Excel for retail loans\nPresented findings to the product team"
    campus = result["sections"]["campus"][0]
    assert (campus["title"], campus["role"]) == ("Economics Society", "Treasurer")


def test_loose_notes_keep_every_paragraph_with_a_suggested_section():
    result = importer.parse(importer.tidy(NOTES), "study")
    assert result["basics"]["name"] == "王小明" and result["basics"]["phone"] == "13900001111"
    blocks = result["unassigned"]
    assert [block["guess"] for block in blocks] == ["intern", "research", "activities"]
    assert "城市绿地" in blocks[1]["text"]


@pytest.mark.parametrize("name, purpose", [("demo_zh_s04.pdf", "study"), ("demo_en_s01.pdf", "study")])
def test_pdfs_from_real_templates_come_back_into_the_same_sections(name, purpose):
    text, error = importer.read_file(name, (FIXTURES / name).read_bytes())
    assert error == ""
    result = importer.parse(text, purpose)
    sections, basics = result["sections"], result["basics"]
    assert result["unassigned"] == []
    assert all(basics[key] for key in ("name", "intent", "phone", "email", "city"))  # even when printed at the end
    assert len(sections["research"]) == 2 and len(sections["intern"]) == 1
    assert sections["education"][0]["gpa"] and sections["education"][0]["courses"]
    if name.startswith("demo_zh"):
        assert basics["name"] == "林小雨"
        assert sections["research"][1]["title"] == "共享单车停放需求预测（全国大学生数学建模竞赛）"
        intern = sections["intern"][0]["text"].split("\n")
        assert len(intern) == 3 and intern[0].endswith("后来也会用 SQL 从数据库取数")  # a line cut by the page edge
        assert sections["education"][0]["gpa"] == "3.72/4.0（专业前 15%）"
    else:
        assert basics["name"] == "Hao Lin"
        assert sections["intern"][0]["title"] == "Example Tech Co., Ltd."
        assert sections["intern"][0]["role"] == "Software Engineering Intern"
        assert len(sections["research"][0]["text"].split("\n")) == 3


def test_nothing_written_is_lost():
    for text, purpose in ((ZH_CV, "study"), (ZH_CV, "job"), (EN_CV, "study"), (NOTES, "job")):
        result = importer.parse(importer.tidy(text), purpose)
        everything = json.dumps(result, ensure_ascii=False)
        for phrase in ("负责每周汇总门店销售数据", "组织 5 场学术讲座", "做事认真", "Managed the society budget",
                       "城市绿地", "辩论队", "Econometrics"):
            if phrase in text:
                assert phrase in everything, (purpose, phrase)


def test_placing_a_block_files_it_like_the_import_does():
    doc = fields.new_cv({"id": "s04", "purpose": "study"}, "xjtlu", "zh", False)
    importer.apply(doc, importer.parse(importer.tidy(NOTES), "study"), "notes.txt", NOTES)
    assert len(doc["import"]["unassigned"]) == 3
    assert importer.place(doc, 1, "research")
    assert doc["sections"]["research"][0]["text"].startswith("大三跟着李老师")
    assert importer.place(doc, 1, "")  # 忽略 the 辩论队 block
    assert importer.place(doc, 0, "intern")
    assert doc["import"]["unassigned"] == [] and "咨询公司" in doc["sections"]["intern"][0]["text"]
    assert not importer.place(doc, 0, "intern")  # nothing left
    doc["import"]["unassigned"] = [{"text": "做事认真", "from": "", "guess": ""}]
    assert not importer.place(doc, 0, "summary")  # a study CV has no 自我评价


# ---------------------------------------------------------------------- the pages

def test_the_import_way_runs_through_the_gallery_to_the_import_page(client):
    gallery = client.get("/templates?flow=import&purpose=study").get_data(as_text=True)
    assert "<b>2</b>导入</li>" in gallery and "flow=import" in gallery
    preview = client.get("/preview/s04?purpose=study&school=xjtlu&lang=zh&flow=import").get_data(as_text=True)
    assert 'name="flow" value="import"' in preview
    cv_id, response = create(client)
    assert response.headers["Location"].endswith("/cv/%s/import" % cv_id)
    page = client.get("/cv/%s/import" % cv_id).get_data(as_text=True)
    assert 'id="drop"' in page and 'id="paste"' in page and "<b>2</b>导入</li>" in page
    assert store.load_cv(cv_id)["flow"] == "import"
    plain_id, plain = create(client, flow="create")
    assert plain.headers["Location"].endswith("/cv/%s" % plain_id)  # 新建简历 still opens the fill-in page


def test_importing_a_file_fills_the_cv_and_opens_the_check_step(client):
    cv_id, _ = create(client)
    answer = upload(client, cv_id, "陈思远简历.txt", ZH_CV.encode("utf-8"))
    assert answer == {"ok": True, "next": "/cv/%s" % cv_id}
    doc = store.load_cv(cv_id)
    assert doc["basics"]["name"] == "陈思远" and doc["sections"]["research"][0]["title"] == "校园二手书交易小程序"
    assert doc["import"]["file"] == "陈思远简历.txt" and doc["import"]["unassigned"][0]["from"] == "自我评价"
    editor = client.get("/cv/%s" % cv_id).get_data(as_text=True)
    assert '"importInfo"' in editor and "<b>2</b>导入</li>" in editor
    sheet = client.get("/cv/%s/sheet" % cv_id).get_data(as_text=True)
    assert "陈思远" in sheet and "示例科技有限公司" in sheet


def test_pasted_text_and_errors(client):
    cv_id, _ = create(client)
    assert client.post("/cv/%s/import" % cv_id, data={"text": "  "}).get_json() == {"ok": False, "error": importer.ERR_PASTE}
    assert upload(client, cv_id, "old.doc", b"x") == {"ok": False, "error": importer.ERR_DOC}
    assert client.post("/cv/%s/import" % cv_id, data={"text": NOTES}).get_json()["ok"]
    assert store.load_cv(cv_id)["basics"]["name"] == "王小明"
    too_big = client.post("/cv/%s/import" % cv_id, data={"file": (io.BytesIO(b"x" * (11 * 1024 * 1024)), "big.txt")},
                          content_type="multipart/form-data")
    assert too_big.status_code == 413 and too_big.get_json()["error"] == importer.ERR_BIG


def test_importing_again_replaces_the_content_and_the_before_copy(client):
    cv_id, _ = create(client)
    upload(client, cv_id, "a.txt", ZH_CV.encode())
    client.post("/cv/%s/save" % cv_id, json={"sections": {"intern": []}, "keep_before": True})
    assert store.load_cv(cv_id)["before_optimize"]
    upload(client, cv_id, "b.txt", NOTES.encode())
    doc = store.load_cv(cv_id)
    assert "before_optimize" not in doc and doc["basics"]["name"] == "王小明" and doc["sections"]["research"] == []
    assert doc["sections"]["education"][0]["school"] == "西交利物浦大学"  # the template's school, as for a new CV


def test_placing_blocks_from_the_check_step(client):
    cv_id, _ = create(client)
    upload(client, cv_id, "notes.txt", NOTES.encode())
    answer = client.post("/cv/%s/import/place" % cv_id, json={"index": 0, "section": "intern"}).get_json()
    assert answer["ok"] and len(answer["unassigned"]) == 2 and "咨询公司" in answer["sheet"]
    assert "咨询公司" in answer["sections"]["intern"][0]["text"]
    assert not client.post("/cv/%s/import/place" % cv_id, json={"index": 9, "section": "intern"}).get_json()["ok"]
    assert not client.post("/cv/%s/import/place" % cv_id, json={"index": "x"}).get_json()["ok"]


def test_steps_and_back_links_follow_the_way_in(client):
    cv_id, _ = create(client, template="s01")
    upload(client, cv_id, "a.txt", ZH_CV.encode())
    optimise = client.get("/cv/%s/optimize" % cv_id).get_data(as_text=True)
    assert "上一步：修改" in optimise and "<b>✓</b>导入</a>" in optimise
    keys = json.loads(re.search(r'<script id="optimize-data" type="application/json">(.*?)</script>', optimise, re.S).group(1))
    assert keys["stepKeys"][:2] == ["import", "basics"]  # the check links open the right step
    assert "<b>✓</b>导入</a>" in client.get("/cv/%s/download" % cv_id).get_data(as_text=True)
    # changing the template keeps the imported content and comes back to the check step
    response = client.post("/cv/%s/template" % cv_id, data={"template": "s05", "school": "xjtlu", "lang": "en", "photo": "0"})
    assert response.headers["Location"].endswith("/cv/%s" % cv_id)
    assert store.load_cv(cv_id)["basics"]["name"] == "陈思远"
    fresh_id, _ = create(client)
    response = client.post("/cv/%s/template" % fresh_id, data={"template": "s05", "school": "xjtlu", "lang": "en", "photo": "0"})
    assert response.headers["Location"].endswith("/cv/%s/import" % fresh_id)  # nothing imported yet


def test_the_optimise_page_offers_writing_it_yourself(client):
    cv_id, _ = create(client, template="s01")
    upload(client, cv_id, "a.txt", ZH_CV.encode())
    page = client.get("/cv/%s/optimize" % cv_id).get_data(as_text=True)
    assert page.count('class="btn ghost small opt-edit">自己改</button>') == page.count('class="btn ai small opt-go"') >= 2


def test_a_mark_that_is_not_a_gpa_is_not_called_gpa():
    view = fields.to_view(dict(fields.new_cv({"id": "s04", "purpose": "study"}, "xjtlu", "zh", False), sections=dict(
        fields.new_cv({"id": "s04", "purpose": "study"}, "xjtlu", "zh", False)["sections"],
        education=[{"school": "A 大学", "major": "", "degree": "", "start": "", "end": "", "gpa": "均分 85/100", "courses": ""},
                   {"school": "B 大学", "major": "", "degree": "", "start": "", "end": "", "gpa": "3.7/4.0", "courses": ""}])))
    subs = [entry["sub"] for entry in view["sections"][0]["entries"]]
    assert subs == ["均分 85/100", "GPA 3.7/4.0"]
