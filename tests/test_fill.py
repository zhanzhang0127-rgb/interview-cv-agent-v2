"""V2-05：用这套模板 → 一步一步填写 → 右边实时预览 → AI 润色。"""

import json
import re

import pytest
import requests

from resume import ai, fields, store

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def create(client, template="j01", **form):
    data = {"template": template, "school": "xjtlu", "lang": "zh", "photo": "1"}
    data.update(form)
    response = client.post("/cv", data=data)
    assert response.status_code == 302
    cv_id = response.headers["Location"].rsplit("/", 1)[-1]
    assert store.valid_id(cv_id)
    return cv_id


def save(client, cv_id, payload):
    response = client.post("/cv/%s/save" % cv_id, json=payload)
    assert response.status_code == 200
    return response.get_json()


def test_preview_page_offers_this_template(client):
    page = client.get("/preview/j01").get_data(as_text=True)
    assert 'action="/cv"' in page and "用这套模板" in page
    assert 'name="template" value="j01"' in page


def test_using_a_template_creates_a_cv_and_opens_the_fill_in_page(client):
    cv_id = create(client, "s04", lang="en", school="pku")
    doc = store.load_cv(cv_id)
    assert doc["template"] == "s04" and doc["purpose"] == "study"
    assert doc["school"] == "pku" and doc["lang"] == "en" and doc["photo"] is True
    assert doc["sections"]["education"] == [dict(fields.empty_entry("education"), school="Peking University")]
    page = client.get("/cv/" + cv_id).get_data(as_text=True)
    assert "← 换模板" in page and "填写" in page
    data = json.loads(re.search(r'<script id="editor-data" type="application/json">(.*?)</script>', page, re.S).group(1))
    assert [section["title"] for section in data["sections"]][:3] == ["教育经历", "科研经历", "学术成果"]


def editor_data(client, cv_id):
    page = client.get("/cv/" + cv_id).get_data(as_text=True)
    return json.loads(re.search(r'<script id="editor-data" type="application/json">(.*?)</script>', page, re.S).group(1))


def test_job_cvs_ask_for_internships_projects_and_campus(client):
    cv_id = create(client, "j05")
    titles = [section["title"] for section in editor_data(client, cv_id)["sections"]]
    assert titles == ["教育经历", "实习经历", "项目经历", "校园经历", "技能证书", "获奖荣誉", "自我评价"]


def test_saving_returns_the_new_preview(client):
    cv_id = create(client, "j01")
    result = save(client, cv_id, {
        "basics": {"name": "林小雨", "intent": "产品运营实习生", "phone": "139-0000-0000", "unknown": "x"},
        "sections": {
            "intern": [
                {"title": "示例传媒", "role": "运营实习生", "start": "2025.07", "end": "2025.09",
                 "text": "- 写了 12 篇推文\n\n• 整理用户反馈"},
                {"title": "", "role": "", "start": "", "end": "", "place": "", "text": ""},
            ],
            "skills": "技能：Excel、SQL\n语言：英语 CET-6",
            "awards": "2024 年 校级奖学金",
            "made_up_section": "ignored",
        },
    })
    assert result["ok"]
    sheet = result["sheet"]
    assert sheet.startswith('<div class="sheet') and "<html" not in sheet
    assert "林小雨" in sheet and "求职意向：产品运营实习生" in sheet and "139-0000-0000" in sheet
    assert "示例传媒" in sheet and "2025.07 – 2025.09" in sheet
    assert "<li>写了 12 篇推文</li>" in sheet and "<li>整理用户反馈</li>" in sheet  # bullet marks dropped
    assert "<dt>技能</dt><dd>Excel、SQL</dd>" in sheet
    assert "项目经历" not in sheet  # empty sections stay off the CV
    doc = store.load_cv(cv_id)
    assert doc["basics"]["name"] == "林小雨" and "unknown" not in doc["basics"]
    assert len(doc["sections"]["intern"]) == 2 and "made_up_section" not in doc["sections"]


def test_an_empty_cv_shows_a_name_placeholder_and_the_sheet_page_works(client):
    cv_id = create(client, "j02")
    page = client.get("/cv/%s/sheet" % cv_id).get_data(as_text=True)
    assert "as-thumb" in page and "你的名字" in page and "返回模板" not in page


def test_long_text_is_cut_and_entries_are_limited(client):
    cv_id = create(client, "j01")
    save(client, cv_id, {"basics": {"name": "名" * 500},
                         "sections": {"project": [{"title": "p%d" % i} for i in range(30)]}})
    doc = store.load_cv(cv_id)
    assert len(doc["basics"]["name"]) == fields.SHORT_MAX
    assert len(doc["sections"]["project"]) == fields.ENTRIES_MAX


def test_changing_the_template_keeps_what_was_written(client):
    cv_id = create(client, "j01")
    save(client, cv_id, {"basics": {"name": "林小雨", "intent": "数据科学硕士"},
                         "sections": {"education": [{"school": "西交利物浦大学", "major": "数学", "gpa": "3.7/4.0"}]}})
    gallery = client.get("/templates?purpose=study&cv=" + cv_id).get_data(as_text=True)
    assert "← 返回填写" in gallery and 'href="/cv/%s"' % cv_id in gallery
    assert "/preview/s01?purpose=study&amp;school=xjtlu&amp;lang=zh&amp;photo=1&amp;cv=" + cv_id in gallery
    preview = client.get("/preview/s01?cv=" + cv_id).get_data(as_text=True)
    assert 'action="/cv/%s/template"' % cv_id in preview
    response = client.post("/cv/%s/template" % cv_id, data={"template": "s01", "school": "xjtlu", "lang": "zh", "photo": "0"})
    assert response.status_code == 302 and response.headers["Location"].endswith("/cv/" + cv_id)
    doc = store.load_cv(cv_id)
    assert doc["template"] == "s01" and doc["purpose"] == "study" and doc["photo"] is False
    assert doc["basics"]["name"] == "林小雨"
    sheet = client.get("/cv/%s/sheet" % cv_id).get_data(as_text=True)
    assert "schools/xjtlu-lockup.svg" in sheet and "申请方向：数据科学硕士" in sheet and "GPA 3.7/4.0" in sheet


def test_the_chosen_school_is_filled_in_for_study_cvs_only(client):
    assert store.load_cv(create(client, "s01", school="xjtlu"))["sections"]["education"][0]["school"] == "西交利物浦大学"
    assert store.load_cv(create(client, "s05", school="thu", lang="en"))["sections"]["education"][0]["school"] == "Tsinghua University"
    assert store.load_cv(create(client, "j01"))["sections"]["education"][0]["school"] == ""


def test_changing_school_updates_a_filled_in_school_but_not_a_typed_one(client):
    cv_id = create(client, "s01", school="xjtlu")
    client.post("/cv/%s/template" % cv_id, data={"template": "s02", "school": "pku", "lang": "zh", "photo": "1"})
    assert store.load_cv(cv_id)["sections"]["education"][0]["school"] == "北京大学"
    save(client, cv_id, {"sections": {"education": [{"school": "南京大学", "major": "数学"}]}})
    client.post("/cv/%s/template" % cv_id, data={"template": "s03", "school": "fudan", "lang": "zh", "photo": "1"})
    assert store.load_cv(cv_id)["sections"]["education"][0]["school"] == "南京大学"


def test_unknown_or_malformed_cv_ids_are_not_found(client):
    assert client.get("/cv/000000000000").status_code == 404
    assert client.get("/cv/../settings").status_code == 404
    assert client.post("/cv/zzz/save", json={}).status_code == 404


# ------------------------------------------------------------------ AI 润色

class FakeResponse:
    status_code = 200

    def __init__(self, lines):
        self._lines = lines

    def json(self):
        return {"choices": [{"message": {"content": json.dumps({"lines": self._lines}, ensure_ascii=False)}}]}


def test_polish_without_a_key_points_to_the_settings(client):
    cv_id = create(client, "j01")
    answer = client.post("/cv/%s/polish" % cv_id, json={"section": "intern", "text": "写了推文"}).get_json()
    assert answer == {"ok": False, "error": "还没有填 AI 的 Key。", "needs_key": True}


def test_polish_sends_only_the_text_and_returns_lines(client, monkeypatch):
    cv_id = create(client, "j01")
    save(client, cv_id, {"basics": {"name": "林小雨", "phone": "139-0000-0000", "intent": "运营实习生"}})
    client.post("/settings", data={"key": "sk-test-not-real-1234"})
    sent = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        sent.update(url=url, body=json, headers=headers)
        return FakeResponse(["撰写 12 篇公众号推文", "整理用户反馈并分类"])

    monkeypatch.setattr(requests, "post", fake_post)
    answer = client.post("/cv/%s/polish" % cv_id,
                         json={"section": "intern", "text": "写了 12 篇推文\n整理了用户的反馈"}).get_json()
    assert answer == {"ok": True, "lines": ["撰写 12 篇公众号推文", "整理用户反馈并分类"]}
    assert sent["url"] == ai.API_URL and sent["headers"]["Authorization"] == "Bearer sk-test-not-real-1234"
    question = sent["body"]["messages"][1]["content"]
    assert "林小雨" not in question and "139-0000-0000" not in question
    assert "实习经历" in question and "运营实习生" in question


@pytest.mark.parametrize("lines, word", [
    (["撰写 15 篇推文"], "数字"),
    (["主导撰写 12 篇推文"], "夸大"),
    (["撰写 12 篇推文", "另一条", "又一条"], "多出"),
])
def test_polish_refuses_made_up_content(client, monkeypatch, lines, word):
    cv_id = create(client, "j01")
    client.post("/settings", data={"key": "sk-test-not-real-1234"})
    monkeypatch.setattr(requests, "post", lambda *args, **kwargs: FakeResponse(lines))
    answer = client.post("/cv/%s/polish" % cv_id, json={"section": "intern", "text": "写了 12 篇推文"}).get_json()
    assert answer["ok"] is False and word in answer["error"]


def test_polish_with_the_stand_in_needs_no_network(client, monkeypatch):
    monkeypatch.setenv("V2_FAKE_AI", "1")
    cv_id = create(client, "s05", lang="en")
    answer = client.post("/cv/%s/polish" % cv_id, json={"section": "research", "text": "cleaned the data"}).get_json()
    assert answer == {"ok": True, "lines": ["[AI] cleaned the data"]}


def test_polish_needs_some_text(client):
    cv_id = create(client, "j01")
    answer = client.post("/cv/%s/polish" % cv_id, json={"section": "summary", "text": "  "}).get_json()
    assert answer["ok"] is False and "先写点内容" in answer["error"]


# ------------------------------------------------------------------ photo and settings

def test_photo_upload_shows_on_the_cv_and_can_be_removed(client):
    cv_id = create(client, "j05", photo="0")
    answer = client.post("/cv/%s/photo" % cv_id, data={"photo": (__import__("io").BytesIO(PNG), "me.png", "image/png")},
                         content_type="multipart/form-data").get_json()
    assert answer["ok"] and "/cv/%s/photo?v=" % cv_id in answer["sheet"]
    assert store.load_cv(cv_id)["photo"] is True
    assert client.get("/cv/%s/photo" % cv_id).status_code == 200
    removed = client.post("/cv/%s/photo/delete" % cv_id).get_json()
    assert "photo-placeholder.svg" in removed["sheet"]
    assert client.get("/cv/%s/photo" % cv_id).status_code == 404


def test_photo_upload_refuses_other_files(client):
    cv_id = create(client, "j05")
    io = __import__("io")
    gif = client.post("/cv/%s/photo" % cv_id, data={"photo": (io.BytesIO(b"GIF89a"), "a.gif", "image/gif")},
                      content_type="multipart/form-data").get_json()
    assert gif["ok"] is False and "JPG" in gif["error"]
    big = client.post("/cv/%s/photo" % cv_id, data={"photo": (io.BytesIO(b"x" * (3 * 1024 * 1024 + 1)), "a.png", "image/png")},
                      content_type="multipart/form-data").get_json()
    assert big["ok"] is False and "3 MB" in big["error"]


def test_settings_keep_the_key_and_never_show_it(client):
    page = client.post("/settings", data={"key": "sk-test-abcdef-9876", "back": "/cv/000000000000"}).get_data(as_text=True)
    assert "已保存" in page and "9876" in page and "sk-test-abcdef" not in page
    assert store.api_key() == "sk-test-abcdef-9876"
    assert 'href="/"' in page  # an unknown CV is not a place to go back to
    cleared = client.post("/settings", data={"action": "clear"}).get_data(as_text=True)
    assert "已清除" in cleared and store.api_key() == ""


# ------------------------------------------------------------------ from the form to the CV

def test_to_view_handles_every_kind_of_section():
    doc = fields.new_cv({"id": "s05", "purpose": "study"}, "xjtlu", "en", False)
    doc["basics"].update(name="Siyuan Chen", intent="MSc Data Science", email="a@example.com")
    doc["sections"]["education"] = [{"school": "XJTLU", "major": "Maths", "degree": "BSc", "start": "Sep 2023",
                                     "end": "", "gpa": "GPA 3.6", "courses": "Statistics"}]
    doc["sections"]["skills"] = "Languages: IELTS 7.0\nPython, R"
    doc["sections"]["publications"] = "· Poster, 2024"
    view = fields.to_view(doc)
    assert view["intent"] == "Applying for: MSc Data Science" and view["contacts"] == ["a@example.com"]
    titles = [section["title"] for section in view["sections"]]
    assert titles == ["Education", "Publications and Presentations", "Skills and Languages"]
    education = view["sections"][0]["entries"][0]
    assert education["role"] == "Maths · BSc" and education["date"] == "Sep 2023" and education["sub"] == "GPA 3.6"
    assert education["bullets"] == ["Core modules: Statistics"]
    assert view["sections"][1]["lines"] == ["Poster, 2024"]
    assert view["sections"][2]["pairs"] == [["Languages", "IELTS 7.0"], ["", "Python, R"]]
    assert view["major"] == "Maths"
