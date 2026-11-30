"""V2-06：第 3 步下载——下载页、打印页、PDF 和 Word。"""

import io
import json
import re
from pathlib import Path

import pytest
from docx import Document
from docx.oxml.ns import qn

from resume import catalog, export, store, word

STATIC = Path(__file__).resolve().parents[1] / "static"
REAL_PNG = (STATIC / "schools" / "png" / "pku.png").read_bytes()  # a real picture, standing in for a photo
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def create(client, template="j01", **form):
    data = {"template": template, "school": "xjtlu", "lang": "zh", "photo": "1"}
    data.update(form)
    response = client.post("/cv", data=data)
    assert response.status_code == 302
    return response.headers["Location"].rsplit("/", 1)[-1]


def fill(client, cv_id, name="林小雨"):
    response = client.post("/cv/%s/save" % cv_id, json={
        "basics": {"name": name, "intent": "数据分析实习生", "phone": "139-0000-0000",
                   "email": "lin@example.com", "city": "苏州"},
        "sections": {
            "education": [{"school": "西交利物浦大学", "major": "应用数学", "degree": "本科", "start": "2023.09",
                           "end": "2027.06", "gpa": "3.7/4.0", "courses": "统计学、数据库"}],
            "intern": [{"title": "示例传媒", "role": "运营实习生", "start": "2025.07", "end": "2025.09",
                        "place": "苏州", "text": "写了 12 篇推文\n整理用户反馈"}],
            "research": [{"title": "校园用电数据分析", "role": "研究助理", "start": "2024.06", "end": "2024.08",
                          "text": "整理了两个学期的宿舍用电数据"}],
            "skills": "技能：Excel、SQL\n语言：英语 CET-6",
            "awards": "2024 年 校级奖学金",
            "summary": "做事细心，习惯用数据说明问题。",
        },
    })
    assert response.status_code == 200


def upload_photo(client, cv_id, data=REAL_PNG, name="me.png", mimetype="image/png"):
    answer = client.post("/cv/%s/photo" % cv_id, data={"photo": (io.BytesIO(data), name, mimetype)},
                         content_type="multipart/form-data").get_json()
    assert answer["ok"]


def docx_text(data):
    document = Document(io.BytesIO(data))
    parts = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for cell in table._tbl.iter(qn("w:tc")):
            parts.extend(node.text or "" for node in cell.iter(qn("w:t")))
    return document, "\n".join(parts)


# ---------------------------------------------------------------------- the pages

def test_the_fill_in_page_leads_to_the_download_step(client):
    cv_id = create(client)
    page = client.get("/cv/" + cv_id).get_data(as_text=True)
    assert 'href="/cv/%s/download" id="go-download"' % cv_id in page
    data = json.loads(re.search(r'<script id="editor-data" type="application/json">(.*?)</script>', page, re.S).group(1))
    assert data["downloadUrl"] == "/cv/%s/download" % cv_id


def test_download_page_offers_pdf_word_and_print(client):
    cv_id = create(client, "j05", photo="0")
    fill(client, cv_id)
    page = client.get("/cv/%s/download" % cv_id).get_data(as_text=True)
    assert "下载简历" in page and "林小雨_简历" in page
    assert 'data-url="/cv/%s/export.pdf" data-name="林小雨_简历.pdf"' % cv_id in page
    assert 'data-url="/cv/%s/export.docx" data-name="林小雨_简历.docx"' % cv_id in page
    assert 'id="print-btn"' in page and 'src="/cv/%s/print"' % cv_id in page
    assert 'href="/cv/%s">← 返回修改' % cv_id in page
    assert '<a href="/cv/%s"><b>✓</b>填写</a>' % cv_id in page and "校招 · 照片右上" in page
    assert "未上传" not in page  # no photo was asked for


def test_download_page_mentions_a_photo_that_was_never_uploaded(client):
    cv_id = create(client, "j05", photo="1")
    assert "未上传" in client.get("/cv/%s/download" % cv_id).get_data(as_text=True)
    upload_photo(client, cv_id)
    assert "未上传" not in client.get("/cv/%s/download" % cv_id).get_data(as_text=True)


def test_unknown_cvs_cannot_be_downloaded(client):
    for path in ("download", "print", "export.pdf", "export.docx"):
        assert client.get("/cv/000000000000/" + path).status_code == 404


# ---------------------------------------------------------------------- the print page (the PDF is printed from it)

def test_print_page_is_self_contained(client):
    cv_id = create(client, "s01", school="xjtlu", photo="1")
    fill(client, cv_id)
    page = client.get("/cv/%s/print" % cv_id).get_data(as_text=True)
    assert "<title>林小雨_简历</title>" in page and "@page { size: A4; margin: 0; }" in page
    assert "<link" not in page and 'src="/' not in page  # styles and pictures are inside the page
    assert "data:image/svg+xml;base64," in page  # the XJTLU logo
    sheet_class = re.search(r'<div class="(sheet [^"]*)"', page).group(1)
    assert "photo-placeholder" not in page and "with-photo" not in sheet_class  # no empty photo frame
    upload_photo(client, cv_id)
    page = client.get("/cv/%s/print" % cv_id).get_data(as_text=True)
    assert "with-photo" in re.search(r'<div class="(sheet [^"]*)"', page).group(1)
    assert "data:image/png;base64," in page


@pytest.mark.parametrize("view, lang, title", [
    ({"name_given": "林小雨"}, "zh", "林小雨_简历"),
    ({"name_given": "Siyuan  Chen"}, "en", "Siyuan_Chen_CV"),
    ({"name_given": ""}, "zh", "简历"),
    ({"name_given": 'a/b:c*?"<>|'}, "zh", "abc_简历"),
])
def test_file_names(view, lang, title):
    assert export.file_title(view, lang) == title


def test_pdf_download_prints_the_print_page(client, monkeypatch):
    cv_id = create(client, "j01", photo="0")
    fill(client, cv_id)
    printed = {}

    def fake_pdf(html, timeout=60):
        printed["html"] = html
        return b"%PDF-1.7 test"

    monkeypatch.setattr(export, "html_to_pdf", fake_pdf)
    response = client.get("/cv/%s/export.pdf" % cv_id)
    assert response.status_code == 200 and response.mimetype == "application/pdf"
    assert response.data == b"%PDF-1.7 test"
    assert "filename*=UTF-8''%E6%9E%97%E5%B0%8F%E9%9B%A8_%E7%AE%80%E5%8E%86.pdf" in response.headers["Content-Disposition"]
    assert "林小雨" in printed["html"] and "@page" in printed["html"] and "示例传媒" in printed["html"]


def test_pdf_without_a_browser_says_what_to_do(client, monkeypatch):
    cv_id = create(client)
    monkeypatch.setattr(export, "find_browser", lambda: "")
    response = client.get("/cv/%s/export.pdf" % cv_id)
    assert response.status_code == 503
    assert response.get_json()["ok"] is False and "Edge" in response.get_json()["error"]


@pytest.mark.skipif(not export.find_browser(), reason="needs Edge or Chrome on this computer")
def test_a_real_pdf_is_one_a4_page(client):
    pypdf = pytest.importorskip("pypdf")
    cv_id = create(client, "s04", school="xjtlu", photo="1")
    fill(client, cv_id)
    upload_photo(client, cv_id)
    response = client.get("/cv/%s/export.pdf" % cv_id)
    assert response.status_code == 200 and response.data.startswith(b"%PDF")
    pdf = pypdf.PdfReader(io.BytesIO(response.data))
    assert len(pdf.pages) == 1
    box = pdf.pages[0].mediabox
    assert abs(float(box.width) - 595.3) < 1.5 and abs(float(box.height) - 841.9) < 1.5  # A4
    text = pdf.pages[0].extract_text()
    assert "139-0000-0000" in text and "lin@example.com" in text and "林小雨" in text


# ---------------------------------------------------------------------- Word

def test_word_download_has_the_content_the_photo_and_real_bullets(client):
    cv_id = create(client, "j05", photo="1")
    fill(client, cv_id)
    upload_photo(client, cv_id)
    response = client.get("/cv/%s/export.docx" % cv_id)
    assert response.status_code == 200 and response.mimetype == DOCX
    assert "filename*=UTF-8''%E6%9E%97%E5%B0%8F%E9%9B%A8_%E7%AE%80%E5%8E%86.docx" in response.headers["Content-Disposition"]
    document, text = docx_text(response.data)
    section = document.sections[0]
    assert round(section.page_width.mm) == 210 and round(section.page_height.mm) == 297
    for want in ("林小雨", "求职意向：数据分析实习生", "139-0000-0000", "示例传媒", "运营实习生", "2025.07 – 2025.09",
                 "写了 12 篇推文", "整理用户反馈", "技能", "Excel、SQL", "2024 年 校级奖学金", "做事细心"):
        assert want in text, want
    assert "校园用电数据分析" not in text  # research belongs to study CVs only
    assert len(document.inline_shapes) == 1  # the photo
    bullets = [p for p in document.element.body.iter(qn("w:p")) if p.find(".//" + qn("w:numPr")) is not None]
    assert len(bullets) >= 4  # the two lines of the internship, the courses and the award
    assert document.core_properties.author == "林小雨" and "python-docx" not in document.core_properties.comments


def test_word_leaves_out_a_photo_it_cannot_show(tmp_path):
    template = catalog.get("j05")
    ctx = catalog.page_context(template, {"purpose": "job", "lang": "zh", "school": "", "photo": True, "cv": ""})
    webp = tmp_path / "photo.webp"
    webp.write_bytes(b"RIFF\x00\x00\x00\x00WEBPVP8 ")
    document = Document(io.BytesIO(word.build(ctx, webp)))
    assert len(document.inline_shapes) == 0
    assert "E7EAEE" not in document.element.xml  # and no empty grey frame either


JOB = [t["id"] for t in catalog.for_purpose("job")]
STUDY = [t["id"] for t in catalog.for_purpose("study")]


@pytest.mark.parametrize("template_id", JOB)
def test_every_job_template_makes_a_word_file(client, template_id):
    cv_id = create(client, template_id, photo="0")
    fill(client, cv_id)
    document, text = docx_text(client.get("/cv/%s/export.docx" % cv_id).data)
    for want in ("林小雨", "教育经历", "实习经历", "示例传媒", "技能证书", "获奖荣誉", "自我评价"):
        assert want in text, (template_id, want)
    accent = catalog.get(template_id)["accent"].lstrip("#").upper()
    assert accent in document.element.xml or template_id in ("j02", "j07")  # their headings use their own blue


@pytest.mark.parametrize("template_id", STUDY)
@pytest.mark.parametrize("lang", ["zh", "en"])
def test_every_study_template_makes_a_word_file_with_the_school_logo(client, template_id, lang):
    cv_id = create(client, template_id, school="xjtlu", lang=lang, photo="0")
    fill(client, cv_id)
    document, text = docx_text(client.get("/cv/%s/export.docx" % cv_id).data)
    assert "林小雨" in text and "示例传媒" in text and "校园用电数据分析" in text
    titles = ("Education", "Research Experience", "Skills and Languages") if lang == "en" else ("教育经历", "科研经历", "技能与语言")
    for title in titles:
        assert title.upper() in text.upper(), (template_id, title)
    pictures = document.element.body.findall(".//" + qn("pic:pic"))
    assert pictures, template_id  # the XJTLU logo
    assert ("wp:anchor" in document.element.xml) == (template_id == "s06")  # only s06 has the watermark
