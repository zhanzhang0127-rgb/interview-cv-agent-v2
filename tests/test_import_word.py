"""V2-12：导入真实的 Word 简历——符号字体的项目符号、按位置接回被页边截断的行、不写日期的项目、
一行里的几项联系方式、写在学校后面的学历、太长的内容退回给学生而不是丢掉。"""

import json
from pathlib import Path

import pytest

from resume import fields, importer

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def parse_file(name, purpose):
    text, error = importer.read_file(name, (FIXTURES / name).read_bytes())
    assert error == ""
    return text, importer.parse(text, purpose)


@pytest.mark.parametrize("name, purpose, key", [("word_style_zh.pdf", "job", "project"),
                                                ("word_style_zh.pdf", "study", "research"),
                                                ("word_style_zh.docx", "job", "project")])
def test_a_word_cv_with_symbol_bullets_and_projects_without_dates(name, purpose, key):
    text, result = parse_file(name, purpose)
    basics, sections = result["basics"], result["sections"]
    assert result["unassigned"] == []
    assert basics["name"] == "李明" and basics["phone"] == "+86 13800000000"
    assert basics["email"] == "liming@example.com" and basics["intent"] == "后端开发工程师、数据工程师"
    school = sections["education"][0]
    assert (school["school"], school["major"], school["degree"]) == ("示例理工大学", "软件工程", "本科")
    assert (school["start"], school["end"]) == ("2022.9", "2026.6")
    projects = sections[key]
    assert [entry["title"].replace(" ", "") for entry in projects] == [
        "校园二手交易平台后端系统", "基于LangGraph的多智能体问答助手", "图书馆座位预约数据分析"]
    assert [len(entry["text"].split("\n")) for entry in projects] == [2, 2, 1]
    assert projects[0]["text"].split("\n")[0].endswith("为每个接口编写自动化测试")
    assert projects[1]["text"].endswith("沉淀为可复用的开发模板")  # its last line on the page is one character
    assert "被图书馆在下学期采纳了其中两条" in projects[2]["text"]
    assert sections["skills"].split("\n")[0] == "编程语言：Python / Java / SQL"
    assert not importer.ICONS.search(json.dumps(result, ensure_ascii=False))


def test_lines_a_pdf_cut_are_joined_by_where_they_start():
    lines = [("项目经历", 36.0), ("甲项目", 36.0),
             (" 第一条写到了页面最右边", 36.0), ("接着写完", 50.2),
             (" 第二条", 36.0), ("乙项目", 36.0), (" 第三条", 36.0), ("", None)]
    assert importer._paragraphs(lines).split("\n") == [
        "项目经历", "甲项目", " 第一条写到了页面最右边接着写完", " 第二条", "乙项目", " 第三条", ""]
    # Word on a Mac ends every paragraph with a space: a wide line without it goes on in the next line
    word = [("张三 ", 280.0), ("Tel: 13800000000 ", 120.0), ("项目经历 ", 36.0), ("校园项目 ", 36.0),
            ("负责后端接口和数据库的设计，覆盖注册、发布、搜索和下单四个模块，并且编写了", 36.0), ("自动化测试 ", 36.0),
            ("第二段很短 ", 36.0), ("Designed the data pipeline for the survey and the re-", 36.0), ("ports ", 36.0)]
    assert importer._paragraphs(word).split("\n") == [
        "张三", "Tel: 13800000000", "项目经历", "校园项目",
        "负责后端接口和数据库的设计，覆盖注册、发布、搜索和下单四个模块，并且编写了自动化测试", "第二段很短",
        "Designed the data pipeline for the survey and the reports"]
    # no position and no ending spaces (our own templates): the lines stay as they are, for the parser to judge
    plain = [("负责每周汇总门店的销售数据，用 Excel 做数据透视表，后来也会用 SQL 从数据", None), ("库取数", None)]
    assert importer._paragraphs(plain).split("\n") == [text for text, _x in plain]


def test_symbol_font_bullets_and_icons_are_not_text():
    text = importer.tidy("\x9f 专业：数据科学\n 负责后端\n 138-0000-0000  a@b.com\nOfﬁce ﬂow")
    assert text.split("\n") == ["• 专业：数据科学", "• 负责后端", "• 138-0000-0000  a@b.com", "Office flow"]
    spaced = importer.tidy("• 优化流式执行的稳定性， 在首个事件发出前对限流、 超时等异常重试， 工具调用 （Tool Use）")
    assert spaced == "• 优化流式执行的稳定性，在首个事件发出前对限流、超时等异常重试，工具调用（Tool Use）"
    heading = "2024.09 共享单车需求预测（数学建模竞赛） 队员，负责建模和编程，以及论文的写作和排版"
    assert importer.tidy(heading) == heading  # a heading line keeps the space between its parts


def test_one_line_with_several_contact_details():
    text = "王芳\nTel: +86 13800000000 Email: wangfang@example.com 目标岗位：数据分析师、产品经理\n\n项目经历\n" \
           "问卷平台\n• 设计表单，收集用户的地址：省、市、区三级\n• 统计 300 份问卷"
    result = importer.parse(importer.tidy(text), "job")
    assert result["basics"] == {"name": "王芳", "phone": "+86 13800000000", "email": "wangfang@example.com",
                                "intent": "数据分析师、产品经理", "city": "", "gender": "", "age": ""}
    assert "地址：省、市、区三级" in result["sections"]["project"][0]["text"]  # one label inside a bullet stays put


@pytest.mark.parametrize("lines, expected", [
    (["示例大学（硕士研究生）  2024.09-2026.06", "专业：金融学"], ("示例大学", "金融学", "硕士")),
    (["示例大学  2022.09-2026.06", "• 专业：金融学（本科）", "• GPA：3.6/4.0"], ("示例大学", "金融学", "本科")),
    (["2022.09-2026.06  示例大学  本科生  金融学"], ("示例大学", "金融学", "本科")),
])
def test_the_degree_written_after_the_school_or_the_major(lines, expected):
    entries, rest = importer.parse_education(lines)
    assert rest == []
    assert (entries[0]["school"], entries[0]["major"], entries[0]["degree"]) == expected


def test_projects_without_dates_and_bullets_cut_into_page_lines():
    # each item still in page lines: a short line after a full one ends that item, it does not name a project
    text = "\n".join([
        "项目经历", "甲项目",
        "• 负责接口设计和数据库设计，统一参数格式与错误码，并为每一个接口都编写了自动化测",
        "试",
        "• 设计数据表结构，建立外键关联与索引，保证下单写库与库存扣减的数据一致性，以及订单",
        "状态",
        "乙项目",
        "• 统计 300 份问卷"])
    projects = importer.parse(importer.tidy(text), "job")["sections"]["project"]
    assert [entry["title"] for entry in projects] == ["甲项目", "乙项目"]
    assert projects[0]["text"].split("\n")[0].endswith("都编写了自动化测试")
    # whole paragraphs (a Word file, or a PDF already joined): every short line between bullets names a project
    paragraphs = "项目经历\n甲项目\n• 第一条\n• 第二条写得很长，一直写到了这一段的最后，和别的段落差不多长\n乙项目\n• 第三条\n丙项目\n• 第四条"
    projects = importer.parse(importer.tidy(paragraphs), "job")["sections"]["project"]
    assert [entry["title"] for entry in projects] == ["甲项目", "乙项目", "丙项目"]


def test_a_project_name_between_dated_entries_and_bullets():
    text = "实习经历\n2025.07-2025.09  示例科技有限公司  数据分析实习生\n• 汇总门店数据\n" \
           "校园二手书平台\n• 负责后端接口\n2024.07-2024.08  示例银行  柜员助理\n• 整理客户资料"
    entries = importer.parse(importer.tidy(text), "job")["sections"]["intern"]
    assert [entry["title"] for entry in entries] == ["示例科技有限公司", "校园二手书平台", "示例银行"]


def test_a_cv_laid_out_like_a_career_centre_template():
    # the layout of a university career centre's Chinese template (filled in with made-up details)
    text = "\n".join([
        "王雨", "+86 139-0000-0000 • wangyu@example.com • 领英 linkedin.com/in/wangyu",
        "教育背景", "示例大学，美国示例大学（双学士学位）2026（毕业年份）",
        "理学学士：环境科学（公共政策方向）", "理学学士：跨学科研究（环境科学、公共政策）", "• 绩点：3.7/4.0",
        "实习经历", "示例咨询有限公司 06/2025-至今", "实习生，海外产品部 上海（远程）", "• 整理 20 份行业报告",
        "学生职业发展办公室，示例大学 08/2024-至今", "学生大使 昆山", "• 组织 3 场校友分享会",
        "附加信息", "• 语言：英语流利（托福 110 分）", "• 计算机技术：熟练使用 Wind、Bloomberg", "• 志愿者或爱好等其他信息"])
    result = importer.parse(importer.tidy(text), "job")
    basics, sections = result["basics"], result["sections"]
    assert (basics["name"], basics["phone"], basics["email"]) == ("王雨", "+86 139-0000-0000", "wangyu@example.com")
    school = sections["education"][0]
    assert (school["school"], school["degree"], school["end"], school["gpa"]) == (
        "示例大学，美国示例大学", "双学士学位", "2026", "3.7/4.0")
    assert school["major"] == "环境科学（公共政策方向）；跨学科研究（环境科学、公共政策）"
    first, second = sections["intern"]
    assert (first["title"], first["role"], first["place"]) == ("示例咨询有限公司", "实习生，海外产品部", "上海（远程）")
    assert (second["title"], second["role"], second["place"]) == ("学生职业发展办公室，示例大学", "学生大使", "昆山")
    assert sections["skills"].split("\n") == [
        "语言：英语流利（托福 110 分）", "计算机技术：熟练使用 Wind、Bloomberg", "志愿者或爱好等其他信息"]


def test_places_and_things_named_after_places():
    for place in ("上海（远程）", "Shanghai (Remote)", "中国昆山", "美国北卡州达勒姆", "苏州"):
        assert importer.is_city(place), place
    for name in ("北京大学", "中国移动", "苏州银行", "上海交通大学", "美国大学生数学建模竞赛"):
        assert not importer.is_city(name), name


def test_stars_and_centred_headings_after_bullets():
    assert importer.tidy("***项目，雇主  08/2021-05/2022\n* 负责后端") == "***项目，雇主  08/2021-05/2022\n• 负责后端"
    # a heading centred on the page is far to the right of the bullet above it: not the rest of that bullet
    assert importer._paragraphs([(" 主要课程：统计", 51.3), ("实习经历", 272.9)]).split("\n") == [
        " 主要课程：统计", "实习经历"]
    # in a Word-made PDF a line ending with a space ends its paragraph, wherever the next line starts
    word = [("姓名 ", 269.0), ("教育背景 ", 270.1), ("示例大学 ", 43.0), ("• 绩点：3.7/4.0 ", 51.3),
            ("• 主要课程：统计学、计量经济学、写作 ", 51.3), ("说明文字 ", 68.0), ("实习经历 ", 272.9)]
    assert importer._paragraphs(word).split("\n") == [text.strip() for text, _x in word]


def test_a_pdf_whose_text_comes_out_garbled_is_refused(monkeypatch):
    garbage = "ഈࢌݚ๙ն࿐, ഈݚ 2013 – ᇀࣂ ᄝ؀ණൖ࿹࣮ള ྐ༏ა๙ྐ۽ӱ, ყ࠹ 2016 ୍ 3 ᄅиြ ༆ν׈ሰ॓࠯ն࿐"
    assert importer.garbled(garbage * 2)
    assert not importer.garbled("西交利物浦大学 数据科学 GPA 3.7/4.0 • Python、SQL；Ünïcödé café naïve résumé")
    monkeypatch.setattr(importer, "_pdf_text", lambda data: ("my_address@example.com\n" + garbage * 3, ""))
    assert importer.read_file("cv.pdf", b"%PDF-1.5") == ("", importer.ERR_GARBLED)


def test_text_too_long_for_one_entry_goes_back_to_the_student():
    bullets = ["• 第 %d 条：%s" % (number, "很长的内容" * 40) for number in range(1, 21)]
    result = importer.parse("项目经历\n只有一个项目\n" + "\n".join(bullets), "job")
    kept = result["sections"]["project"][0]["text"]
    assert len(kept) <= fields.LONG_MAX
    everything = kept + json.dumps(result["unassigned"], ensure_ascii=False)
    assert all("第 %d 条" % number in everything for number in range(1, 21))
    skills = importer.parse("技能\n" + "\n".join("技能%d：%s" % (n, "Python" * 30) for n in range(1, 31)), "job")
    assert len(skills["sections"]["skills"]) <= fields.LONG_MAX
    assert skills["unassigned"] and "技能30" in json.dumps(skills["unassigned"], ensure_ascii=False)
