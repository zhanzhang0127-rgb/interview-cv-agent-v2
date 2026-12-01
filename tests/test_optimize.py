"""V2-08：第 3 步「优化」——按样本总结的规则评分，按规则让 AI 改写。"""

import json
import re

import pytest
import requests

from resume import optimize, review, store

FILLED = {
    "basics": {"name": "林小雨", "intent": "数据科学硕士", "phone": "139-0000-0000", "email": "lin@example.com", "city": "苏州"},
    "sections": {
        "education": [{"school": "西交利物浦大学", "major": "应用数学", "degree": "本科", "start": "2023.09",
                       "end": "2027.06", "gpa": "3.7/4.0", "courses": "统计学"}],
        "research": [{"title": "校园用电数据分析", "role": "研究助理（指导老师：王老师）", "start": "2024.06", "end": "2024.08",
                      "text": "整理两个学期的宿舍用电数据，用 Python 画出用电高峰图\n完成一份分析报告，在组会上汇报"}],
        "intern": [{"title": "示例科技有限公司", "role": "数据分析实习生", "start": "2025.07", "end": "2025.09",
                    "text": "用 SQL 按周汇总门店销售数据\n整理成周报交给运营组"}],
        "skills": "编程：Python、R、SQL\n语言：雅思 7.0",
        "awards": "2024 年 校级学业优秀奖学金",
    },
}


def create(client, template="s01", **form):
    data = {"template": template, "school": "xjtlu", "lang": "zh", "photo": "0"}
    data.update(form)
    return client.post("/cv", data=data).headers["Location"].rsplit("/", 1)[-1]


def fill(client, cv_id, payload=FILLED):
    assert client.post("/cv/%s/save" % cv_id, json=payload).status_code == 200


class FakeAnswer:
    status_code = 200

    def __init__(self, answer):
        self._answer = answer

    def json(self):
        return {"choices": [{"message": {"content": json.dumps(self._answer, ensure_ascii=False)}}]}


# ---------------------------------------------------------------------- the rules

def test_the_two_kinds_of_programme_get_different_rules():
    taught, research = optimize.system_prompt("taught"), optimize.system_prompt("research")
    assert taught != research
    for prompt in (taught, research):
        assert "79 份" in prompt and "硬事实不改" in prompt and "数字只用原文里有的" in prompt and '"added"' in prompt
    assert "授课型硕士" in taught and "研究型硕士或博士" in research
    assert optimize.system_prompt("anything") == taught


def test_the_question_carries_the_entry_but_no_personal_details():
    entry = FILLED["sections"]["research"][0]
    asked = optimize.question(entry, "research", "research", "zh", "数据科学硕士")
    text = json.dumps(asked, ensure_ascii=False)
    assert "校园用电数据分析" in text and "数据科学硕士" in text and "研究型硕士或博士" in text
    assert asked["可以补全写法"] is True and optimize.question(entry, "intern", "taught", "zh", "")["可以补全写法"] is False
    assert "林小雨" not in text and "139-0000-0000" not in text


# ---------------------------------------------------------------------- the score

def test_an_empty_study_cv_scores_low_and_says_what_to_add(client):
    cv_id = create(client)
    result = review.score(store.load_cv(cv_id), "taught")
    assert result["score"] < 50 and "补充内容" in result["verdict"]
    failed = {check["id"] for check in result["checks"] if check["applicable"] and not check["passed"]}
    assert {"gpa", "research", "skills"} <= failed
    assert all(re.search(r"\d", check["evidence"]) for check in result["checks"])  # every check cites the samples


def test_a_filled_study_cv_scores_high(client):
    cv_id = create(client)
    fill(client, cv_id)
    result = review.score(store.load_cv(cv_id), "taught")
    passed = {check["id"]: check["passed"] for check in result["checks"]}
    assert passed["education"] and passed["gpa"] and passed["research"] and passed["supervisor"]
    assert passed["verb_first"] and passed["methods"] and passed["results"] and passed["first_person"]
    assert result["score"] >= 85 and result["basis"] == 51


def test_the_kind_of_programme_changes_the_weights_and_is_saved(client):
    cv_id = create(client)
    fill(client, cv_id, {"sections": {"education": FILLED["sections"]["education"], "skills": "Python"}})
    taught = client.get("/cv/%s/review?track=taught" % cv_id).get_json()["review"]
    research = client.get("/cv/%s/review?track=research" % cv_id).get_json()["review"]
    assert research["score"] < taught["score"]  # no research yet weighs more for a research degree
    fill(client, cv_id, {"study_track": "research"})
    assert store.load_cv(cv_id)["study_track"] == "research"
    fill(client, cv_id, {"study_track": "nonsense"})
    assert store.load_cv(cv_id)["study_track"] == "research"


def test_job_cvs_are_not_scored_yet(client):
    cv_id = create(client, "j01")
    assert review.score(store.load_cv(cv_id)) is None
    page = client.get("/cv/%s/optimize" % cv_id).get_data(as_text=True)
    assert "求职简历的优化规则即将推出" in page and "下一步：下载" in page


# ---------------------------------------------------------------------- the pages

def test_the_optimise_page_shows_the_score_checks_and_entries(client):
    cv_id = create(client)
    fill(client, cv_id)
    page = client.get("/cv/%s/optimize" % cv_id).get_data(as_text=True)
    assert "简历优化" in page and 'id="score-num"' in page and "对照 51 份" in page
    assert page.count('class="opt-item"') == 2 and "校园用电数据分析" in page and "示例科技有限公司" in page
    assert "授课型硕士" in page and "研究型硕士或博士" in page
    assert 'href="/cv/%s/download" id="go-download"' % cv_id in page


def test_the_steps_now_include_optimising(client):
    cv_id = create(client)
    editor = client.get("/cv/" + cv_id).get_data(as_text=True)
    assert 'href="/cv/%s/optimize" id="go-optimize"' % cv_id in editor and '"optimizeUrl"' in editor
    download = client.get("/cv/%s/download" % cv_id).get_data(as_text=True)
    assert '<a href="/cv/%s/optimize"><b>✓</b>优化</a>' % cv_id in download
    gallery = client.get("/templates").get_data(as_text=True)
    assert "<b>3</b>优化" in gallery and "<b>4</b>下载" in gallery


# ---------------------------------------------------------------------- AI 优化

def test_optimising_needs_the_key(client):
    cv_id = create(client)
    fill(client, cv_id)
    answer = client.post("/cv/%s/optimize/item" % cv_id, json={"section": "research", "index": 0}).get_json()
    assert answer["ok"] is False and answer["needs_key"] is True


def test_the_stand_in_marks_what_it_adds_only_for_research(client, monkeypatch):
    monkeypatch.setenv("V2_FAKE_AI", "1")
    cv_id = create(client)
    fill(client, cv_id)
    research = client.post("/cv/%s/optimize/item" % cv_id, json={"section": "research", "index": 0}).get_json()
    assert research["ok"] and [line["added"] for line in research["lines"]] == [False, False, True]
    assert research["why"] and research["ask"]
    intern = client.post("/cv/%s/optimize/item" % cv_id, json={"section": "intern", "index": 0}).get_json()
    assert intern["ok"] and not any(line["added"] for line in intern["lines"])


def test_optimising_sends_our_rules_and_keeps_the_added_marks(client, monkeypatch):
    cv_id = create(client)
    fill(client, cv_id)
    client.post("/settings", data={"key": "sk-test-not-real-1234"})
    sent = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        sent.update(body=json)
        return FakeAnswer({"lines": [{"text": "整理两个学期的宿舍用电数据并绘制用电高峰图", "added": False},
                                     {"text": "使用 pandas 清洗数据并比较不同楼栋的用电规律", "added": True}],
                           "why": ["动词开头"], "ask": ["数据量有多大？"]})

    monkeypatch.setattr(requests, "post", fake_post)
    answer = client.post("/cv/%s/optimize/item" % cv_id,
                         json={"section": "research", "index": 0, "track": "research"}).get_json()
    assert answer["ok"] and answer["lines"][1] == {"text": "使用 pandas 清洗数据并比较不同楼栋的用电规律", "added": True}
    system, question = sent["body"]["messages"][0]["content"], sent["body"]["messages"][1]["content"]
    assert "研究型硕士或博士" in system and "硬事实不改" in system
    assert "林小雨" not in question and "139-0000-0000" not in question and "校园用电数据分析" in question


@pytest.mark.parametrize("lines, word", [
    ([{"text": "整理 3 个学期的用电数据", "added": False}], "数字"),
    ([{"text": "主导校园用电数据分析", "added": False}], "夸大"),
    ([{"text": "第%s条" % n, "added": True} for n in "一二三四五六"], "多出"),
])
def test_optimising_refuses_made_up_numbers_inflation_and_padding(client, monkeypatch, lines, word):
    cv_id = create(client)
    fill(client, cv_id)
    client.post("/settings", data={"key": "sk-test-not-real-1234"})
    monkeypatch.setattr(requests, "post", lambda *args, **kwargs: FakeAnswer({"lines": lines, "why": [], "ask": []}))
    answer = client.post("/cv/%s/optimize/item" % cv_id, json={"section": "research", "index": 0}).get_json()
    assert answer["ok"] is False and word in answer["error"]


@pytest.mark.parametrize("payload", [
    {"section": "research", "index": -1}, {"section": "research", "index": 9}, {"section": "awards", "index": 0},
    {"section": "research", "index": "x"},
])
def test_optimising_something_that_is_not_there_is_refused(client, payload):
    cv_id = create(client)
    fill(client, cv_id)
    answer = client.post("/cv/%s/optimize/item" % cv_id, json=payload).get_json()
    assert answer["ok"] is False


# ---------------------------------------------------------------------- found in the rehearsal (2026-12-01)

@pytest.mark.parametrize("line, expected", [
    ("用 SQL 每周汇总各门店的销售数据", True),       # a short method phrase, then the verb
    ("将汇总结果整理成每周销售周报", True),
    ("基于问卷数据比较不同年级的睡眠时长", True),
    ("宿舍用电数据", False),                          # a noun phrase is not what was done
    ("Learned to use FlowJo", True),                  # starts with a verb, though the rules discourage it
    ("Topic: antibody screening", False),
])
def test_chinese_lines_may_open_with_a_short_method_phrase(line, expected):
    assert review.verb_first(line) is expected


@pytest.mark.parametrize("line", [
    "Screened antibodies using ELISA and cell culture",
    "Developed the backend services and database",
    "Analysed flow cytometry data in FlowJo",
    "用 Excel 数据透视表汇总销售数据",
    "搭建小程序的后端接口",
])
def test_lab_techniques_and_software_count_as_methods(line):
    assert review.has_method(line)


def test_course_projects_are_not_asked_for_a_supervisor(client):
    cv_id = create(client)
    fill(client, cv_id, {"sections": {"research": [
        {"title": "二手书交易小程序（课程项目）", "role": "组长", "start": "2024.03", "end": "2024.06",
         "text": "搭建小程序的后端接口\n完成课程答辩"}]}})
    supervisor = {c["id"]: c for c in review.score(store.load_cv(cv_id))["checks"]}["supervisor"]
    assert supervisor["applicable"] is False
    fill(client, cv_id, {"sections": {"research": [
        {"title": "校园用电数据分析", "role": "研究助理", "start": "2024.06", "end": "2024.08", "text": "整理用电数据\n绘制趋势图"}]}})
    supervisor = {c["id"]: c for c in review.score(store.load_cv(cv_id))["checks"]}["supervisor"]
    assert supervisor["applicable"] is True and supervisor["passed"] is False


# ---------------------------------------------------------------------- rule set v3 and 优化前 / 优化后 (2026-12-01)

def test_the_rules_ask_for_full_lines_and_using_every_detail():
    for track in ("taught", "research"):
        prompt = optimize.system_prompt(track)
        assert "第 3 版" in prompt and "先把原文用足" in prompt and "写足" in prompt
        assert "一个都不能丢" in prompt and "只用原文，但要写足" in prompt


@pytest.mark.parametrize("line, expected", [
    ("Measuring cytokine levels in mouse lung samples by ELISA", True),   # ongoing work
    ("Investigating cytokine changes in allergic asthma", True),
    ("Reviewing the literature on allergic asthma", True),
    ("Ongoing project on asthma", False),
])
def test_ongoing_work_may_open_with_an_ing_verb(line, expected):
    assert review.verb_first(line) is expected


def test_a_long_internship_line_may_be_split_into_its_tasks():
    entry = {"title": "示例公司", "role": "实习生", "text": "负责汇总门店数据，做周报给经理，还整理了会员记录"}
    three = {"lines": [{"text": text, "added": False} for text in ("汇总门店数据", "撰写周报提交经理", "整理会员记录")]}
    optimize.check(entry, "intern", three)  # one line holding three tasks becomes three lines
    four = {"lines": three["lines"] + [{"text": "多出来的一条", "added": False}]}
    with pytest.raises(optimize.ai.PolishError):
        optimize.check(entry, "intern", four)


def test_accepting_an_optimisation_keeps_the_cv_as_it_was_once(client):
    cv_id = create(client)
    fill(client, cv_id)
    page = client.get("/cv/%s/optimize" % cv_id).get_data(as_text=True)
    assert re.search(r'id="compare"[^>]*hidden', page)  # nothing accepted yet: no 优化前 / 优化后
    research = dict(FILLED["sections"]["research"][0], text="新的第一条\n新的第二条")
    assert client.post("/cv/%s/save" % cv_id, json={"sections": {"research": [research]}, "keep_before": True}).status_code == 200
    research["text"] = "再改一次"
    client.post("/cv/%s/save" % cv_id, json={"sections": {"research": [research]}, "keep_before": True})
    doc = store.load_cv(cv_id)
    assert doc["sections"]["research"][0]["text"] == "再改一次"
    assert doc["before_optimize"]["research"][0]["text"] == FILLED["sections"]["research"][0]["text"]
    before = client.get("/cv/%s/sheet?v=before" % cv_id).get_data(as_text=True)
    now = client.get("/cv/%s/sheet" % cv_id).get_data(as_text=True)
    assert "整理两个学期的宿舍用电数据" in before and "再改一次" not in before
    assert "再改一次" in now and "整理两个学期的宿舍用电数据" not in now
    page = client.get("/cv/%s/optimize" % cv_id).get_data(as_text=True)
    assert not re.search(r'id="compare"[^>]*hidden', page) and "优化前" in page and "优化后" in page


def test_ordinary_saves_do_not_touch_the_before_copy(client):
    cv_id = create(client)
    fill(client, cv_id)
    assert "before_optimize" not in store.load_cv(cv_id)
    assert client.get("/cv/%s/sheet?v=before" % cv_id).status_code == 200  # no copy yet: the CV as it is
