"""V2-02：模板清单、模板列表页和每套模板的整页预览。"""

import re

import pytest

from resume import catalog, schools

JOB = [t["id"] for t in catalog.for_purpose("job")]
STUDY = [t["id"] for t in catalog.for_purpose("study")]


def test_ten_templates_for_each_purpose():
    assert len(JOB) == 10 and len(STUDY) == 10
    assert len(set(JOB + STUDY)) == 20
    for template in catalog.TEMPLATES:
        for key in ("id", "purpose", "name", "desc", "ref", "header", "heading", "layout", "deco", "font"):
            assert template.get(key) is not None, (template["id"], key)
        if template["purpose"] == "job":
            assert re.fullmatch(r"#[0-9a-f]{6}", template["accent"])


def test_schools_include_xjtlu_and_fall_back_to_it():
    ids = [school["id"] for school in schools.SCHOOLS]
    assert ids[0] == "xjtlu" and len(ids) >= 5
    assert schools.get("no-such-school")["zh"] == "西交利物浦大学"


def test_gallery_shows_job_templates_first(client):
    page = client.get("/templates").get_data(as_text=True)
    assert "简历模板" in page and "求职" in page and "求学" in page
    for leftover in ("选一套模板", "套</em>", "找实习、找工作", "照着：", "新版预览"):
        assert leftover not in page
    assert page.count('class="card"') == 10
    for template_id in JOB:
        assert "/preview/%s?" % template_id in page
    assert 'id="school-select"' not in page  # the school only matters for study templates


def test_gallery_for_study_has_school_and_language(client):
    page = client.get("/templates?purpose=study&school=pku&lang=en").get_data(as_text=True)
    assert page.count('class="card"') == 10
    assert 'id="school-select"' in page and 'value="pku" selected' in page
    assert "/preview/s01?purpose=study&amp;school=pku&amp;lang=en&amp;photo=1" in page


def test_home_has_three_ways_in_named_like_a_product(client):
    page = client.get("/").get_data(as_text=True)
    for title in ("新建简历", "导入简历", "对话创建"):
        assert title in page
    for old in ("我已经有简历", "我还没有简历", "现在直接创建", "即将推出"):  # V2-11: product names, not "I have…"
        assert old not in page
    assert page.count('class="way ready') == 3  # V2-13: 对话创建 works too
    assert page.index("新建简历") < page.index("导入简历") < page.index("对话创建")
    assert "即将上线" not in page
    assert 'class="way ready primary" role="listitem" href="/templates"' in page
    assert 'class="way ready" role="listitem" href="/templates?flow=import"' in page
    assert 'class="way ready" role="listitem" href="/chat"' in page


def test_home_shows_real_templates_and_no_explanations(client):
    page = client.get("/").get_data(as_text=True)
    assert "简历制作与优化" in page and 'class="topnav"' in page
    assert "hero-sub" not in page and "79 份" not in page  # V2-13: no line of small print under the headline
    assert page.count('class="paper paper-') == 3
    for template_id in ("j01", "s04", "s05"):
        assert "/preview/%s?thumb=1&amp;" % template_id in page
    for leftover in ("还在做", "示例是虚构的", "新版预览", "上传或粘贴现有的简历"):
        assert leftover not in page
    for src in re.findall(r'<iframe src="([^"]+)"', page):
        assert client.get(src.replace("&amp;", "&")).status_code == 200


def test_gallery_leads_back_home_and_shows_the_steps(client):
    page = client.get("/templates?purpose=study").get_data(as_text=True)
    assert 'href="/">← 返回首页' in page
    assert "选模板" in page and "填写" in page and "下载" in page


@pytest.mark.parametrize("lang, title, basics", [("zh", "简　历", "基本信息"), ("en", "Curriculum Vitae", "Personal Details")])
def test_official_school_template_follows_the_xjtlu_sample(client, lang, title, basics):
    page = client.get("/preview/s04?school=xjtlu&lang=%s" % lang).get_data(as_text=True)
    assert "head-official" in page and "layout-datecol" in page
    assert title in page and basics in page
    assert "schools/xjtlu-lockup.svg" in page  # the official XJTLU logo with both names


@pytest.mark.parametrize("template_id", JOB)
@pytest.mark.parametrize("photo", ["1", "0"])
def test_every_job_template_renders(client, template_id, photo):
    response = client.get("/preview/%s?photo=%s" % (template_id, photo))
    page = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "陈思远" in page and "示例科技有限公司" in page and "实习经历" in page
    assert "tpl-%s" % template_id in page
    assert ("photo-placeholder.svg" in page) == (photo == "1")
    assert "校徽占位" not in page  # job templates carry no school header
    assert "返回模板" in page


@pytest.mark.parametrize("template_id", STUDY)
@pytest.mark.parametrize("lang", ["zh", "en"])
def test_every_study_template_renders_in_both_languages(client, template_id, lang):
    page = client.get("/preview/%s?lang=%s&school=xjtlu" % (template_id, lang)).get_data(as_text=True)
    if lang == "en":
        assert "Siyuan Chen" in page and "Xi&#39;an Jiaotong-Liverpool University" in page
        assert "Research Experience" in page
    else:
        assert "陈思远" in page and "西交利物浦大学" in page and "科研经历" in page
    assert "schools/xjtlu-" in page  # the real XJTLU logo files
    assert "--accent:#00084d" in page


@pytest.mark.parametrize("school", [school["id"] for school in schools.SCHOOLS])
def test_study_header_follows_the_chosen_school(client, school):
    chosen = schools.get(school)
    page = client.get("/preview/s01?school=%s" % school).get_data(as_text=True)
    assert chosen["zh"] in page and "--accent:%s" % chosen["color"] in page


def test_unknown_values_fall_back(client):
    assert client.get("/preview/zz9").status_code == 404
    page = client.get("/preview/s03?lang=fr&school=x&photo=maybe").get_data(as_text=True)
    assert "西交利物浦大学" in page and "photo-placeholder.svg" in page


def test_thumbnail_has_no_back_bar(client):
    page = client.get("/preview/j01?thumb=1").get_data(as_text=True)
    assert "as-thumb" in page and "返回模板" not in page


def test_preview_back_link_keeps_the_choices(client):
    page = client.get("/preview/s02?school=fudan&lang=en&photo=0").get_data(as_text=True)
    assert 'href="/templates?purpose=study&amp;school=fudan&amp;lang=en&amp;photo=0"' in page


@pytest.mark.parametrize("path", ["/", "/templates", "/templates?purpose=study", "/preview/j07", "/preview/s06?lang=en"])
def test_pages_use_no_outside_files(client, path):
    page = client.get(path).get_data(as_text=True)
    assert not re.search(r"""(src|href)=["']https?://""", page)
