"""V2-13：第三个入口「对话创建」——一个页面里一问一答，边聊边写，右边实时预览；首页去掉小字。"""

import io
import json
import re

import pytest
from docx import Document

from resume import ai, chat, fields, importer, store


def start(client, purpose="job", **body):
    body = body or {"action": "chip", "value": purpose, "label": "求职" if purpose == "job" else "留学申请"}
    answer = client.post("/chat", json=body).get_json()
    assert answer["ok"]
    return answer


def say(client, cv_id, *turns):
    """Each turn is text, or (value, label) for a button. Returns the last answer."""
    answer = None
    for turn in turns:
        body = {"action": "chip", "value": turn[0], "label": turn[1]} if isinstance(turn, tuple) else {"action": "text", "text": turn}
        answer = client.post("/cv/%s/chat" % cv_id, json=body).get_json()
        assert answer["ok"], answer
    return answer


def last_bot(answer):
    return [message for message in answer["messages"] if message["role"] == "bot"][-1]


JOB_START = [("keep", "就用这个"), "王小明", ("男", "男"), "22", "13800001234", "xiaoming@example.com", ("skip", "跳过"),
             ("no", "不放照片"), "数据分析实习生"]
JOB_EDU = ["示例大学 信息管理 本科 2022.09-2026.06", ("ok", "对，写进简历"), "GPA 3.6/4.0", "统计学，数据库原理，Python",
           ("next", "没有了")]


def test_home_opens_the_conversation_and_has_no_small_print(client, tmp_path):
    home = client.get("/").get_data(as_text=True)
    assert 'href="/chat"' in home and "即将上线" not in home and "hero-sub" not in home
    page = client.get("/chat").get_data(as_text=True)
    assert 'id="chat-log"' in page and 'id="preview-frame"' in page and "下载 PDF" in page
    assert '<a class="back" href="/">← 返回首页</a>' in page  # the way back, like the other pages
    data = json.loads(re.search(r'<script id="chat-data" type="application/json">(.*?)</script>', page, re.S).group(1))
    assert data["cv"] == "" and data["messages"][0]["chips"] == [{"label": "求职", "value": "job"},
                                                                {"label": "留学申请", "value": "study"}]
    assert not list((tmp_path / "data").glob("**/*.json"))  # nothing is saved before the first answer


def test_the_first_answer_can_be_typed():
    assert chat.read_purpose("", "我想申请英国的硕士") == "study"
    assert chat.read_purpose("", "找一份数据分析的实习") == "job"
    assert chat.read_purpose("", "随便看看") == ""


def test_an_unclear_first_answer_is_asked_again(client):
    answer = start(client, action="text", text="随便看看")
    assert answer["cv"] == "" and "点下面的按钮" in answer["messages"][-1]["text"]


def test_a_job_cv_from_start_to_finish(client, monkeypatch):
    monkeypatch.setenv("V2_FAKE_AI", "1")
    answer = start(client)
    cv_id = answer["cv"]
    assert answer["state"]["purpose"] == "job" and answer["messages"][-1].get("templates")  # the picker comes first
    say(client, cv_id, *JOB_START, *JOB_EDU)
    answer = say(client, cv_id, "在示例科技做数据分析实习生，负责每周汇总门店销售数据，用 Excel 做透视表")
    assert "什么时候" in last_bot(answer)["text"]  # one follow-up for the missing dates
    answer = say(client, cv_id, "2025年7月到9月")
    card = last_bot(answer)["card"]
    assert card["date"] == "2025.07 – 2025.09" and card["how"] == "ai" and card["state"] == "draft"
    say(client, cv_id, ("ok", "对，写进简历"), ("next", "没有了"))
    answer = say(client, cv_id, ("none", "没有"))  # no project: two prompts to help remember, then skip
    assert "大作业" in last_bot(answer)["text"]
    answer = say(client, cv_id, ("none", "确实没有"))
    assert "比赛" in last_bot(answer)["text"]
    answer = say(client, cv_id, ("none", "确实没有"))
    assert "这一栏先空着" in last_bot(answer)["text"] and "社团" in last_bot(answer)["text"]
    say(client, cv_id, "学生会学术部 干事\n组织了 5 场讲座", "2023.09-2024.06", ("fix", "改一下"), "职位是部长",
        ("ok", "对，写进简历"), ("next", "没有了"),
        "2024 年校级一等奖学金\n2023 年数学建模竞赛省二等奖", ("ok", "对，写进简历"),
        "Python、SQL、Excel；英语六级", ("ok", "对，写进简历"))
    answer = say(client, cv_id, ("write", "帮我写"), ("ok", "对，写进简历"))
    final = last_bot(answer)
    assert "简历写好了" in final["text"] and final["links"] == ["pdf", "docx", "print"] and answer["state"]["done"]

    doc = store.load_cv(cv_id)
    assert doc["flow"] == "chat"
    assert doc["basics"] == {"name": "王小明", "intent": "数据分析实习生", "phone": "13800001234",
                             "email": "xiaoming@example.com", "city": "", "gender": "男", "age": "22"}
    school = doc["sections"]["education"][0]
    assert (school["school"], school["major"], school["degree"], school["gpa"]) == ("示例大学", "信息管理", "本科", "3.6/4.0")
    assert school["courses"] == "统计学、数据库原理、Python"
    intern, = doc["sections"]["intern"]
    assert (intern["start"], intern["end"]) == ("2025.07", "2025.09") and "汇总门店销售数据" in intern["text"]
    assert doc["sections"]["project"] == []
    campus, = doc["sections"]["campus"]
    assert (campus["title"], campus["role"]) == ("学生会学术部", "部长")
    assert doc["sections"]["awards"].split("\n") == ["2024 年校级一等奖学金", "2023 年数学建模竞赛省二等奖"]
    assert doc["sections"]["skills"].split("\n") == ["编程：Python、SQL", "工具：Excel", "语言：英语六级"]
    assert doc["sections"]["summary"]
    sheet = client.get("/cv/%s/sheet" % cv_id).get_data(as_text=True)
    for want in ("王小明", "男", "22岁", "示例科技", "部长", "2025.07 – 2025.09"):
        assert want in sheet, want
    document = Document(io.BytesIO(client.get("/cv/%s/export.docx" % cv_id).data))
    assert "22岁" in "\n".join(paragraph.text for paragraph in document.paragraphs) + "".join(
        cell.text for table in document.tables for row in table.rows for cell in row.cells)


def test_a_study_cv_with_a_school_not_in_the_list(client):
    answer = start(client, "study")
    assert "哪所大学" in last_bot(answer)["text"]
    cv_id = answer["cv"]
    answer = say(client, cv_id, "苏州大学")
    assert "苏州大学" in last_bot(answer)["text"]
    answer = say(client, cv_id, ("en", "英文"))
    assert "直接用英文说" in last_bot(answer)["text"]  # no AI to translate
    answer = say(client, cv_id, ("keep", "就用这个"), "我叫林小雨")
    assert "性别" not in last_bot(answer)["text"] and "手机号" in last_bot(answer)["text"]  # a study CV leaves it out
    say(client, cv_id, "13900001111", "xiaoyu@example.com", "苏州", ("no", "不放照片"), "数据科学硕士",
        ("research", "研究型"))
    answer = say(client, cv_id, "Applied Mathematics BSc 2023.09-2027.06")
    card = last_bot(answer)["card"]
    assert card["school"] == "苏州大学" and card["degree"] and card["date"] == "2023.09 – 2027.06"
    doc = store.load_cv(cv_id)
    assert doc["school"] == "custom:苏州大学" and doc["study_track"] == "research" and doc["lang"] == "en"
    sheet = client.get("/cv/%s/sheet" % cv_id).get_data(as_text=True)
    assert "苏州大学" in sheet and "schools/xjtlu" not in sheet and "校徽占位" in sheet  # no other school's logo
    assert "--accent:#24405c" in sheet


def test_answers_that_do_not_fit_are_asked_again(client):
    cv_id = start(client)["cv"]
    say(client, cv_id, ("keep", "就用这个"))
    for wrong, again in (("13800001234", "不像名字"),):
        assert again in last_bot(say(client, cv_id, wrong))["text"]
    say(client, cv_id, "王小明", ("skip", "不写"), ("skip", "不写"))
    assert "不太对" in last_bot(say(client, cv_id, "12345"))["text"]
    say(client, cv_id, "138-0000-1234")
    assert "不太对" in last_bot(say(client, cv_id, "xiaoming#example"))["text"]
    doc = store.load_cv(cv_id)
    assert doc["basics"]["phone"] == "138-0000-1234" and doc["basics"]["email"] == "" and doc["chat"]["step"] == "email"


def fake_model(monkeypatch, answers, asked):
    """Stand in for DeepSeek with prepared answers; keep what was sent."""
    monkeypatch.setattr(store, "api_key", lambda: "test-key")
    queue = list(answers)

    def reply(system, question, temperature=0.3, timeout=45):
        asked.append((system, json.dumps(question, ensure_ascii=False)))
        return queue.pop(0)

    monkeypatch.setattr(ai, "chat_json", reply)


def test_ai_sees_only_the_experience_and_may_not_add_anything(client, monkeypatch):
    asked = []
    fake_model(monkeypatch, [
        {"title": "示例科技", "role": "数据分析实习生", "start": "2025.07", "end": "2025.09", "place": "上海",
         "lines": ["每周汇总 30 家门店的销售数据，用 Excel 透视表整理成周报"], "ask": ""},  # 30 was never said
        {"title": "示例科技", "role": "数据分析实习生", "start": "2025.07", "end": "2019.09", "place": "",
         "lines": ["每周汇总门店销售数据，用 Excel 透视表整理成周报，供运营经理在周会使用"], "ask": ""},
    ], asked)
    cv_id = start(client)["cv"]
    say(client, cv_id, *JOB_START, *JOB_EDU)
    answer = say(client, cv_id, "2025年7月到9月在示例科技做数据分析实习生，每周汇总门店销售数据，用 Excel 做透视表")
    first = last_bot(answer)
    assert first["text"].startswith("AI 暂时没整理好") and first["card"]["how"] == "words"  # the invented 30 was refused
    assert "30" not in json.dumps(first["card"], ensure_ascii=False)
    answer = say(client, cv_id, "加一条：周报给运营经理在周会上用")
    card = last_bot(answer)["card"]
    assert card["how"] == "ai" and card["lines"][0].endswith("供运营经理在周会使用")
    assert (card["start"], card["end"]) == ("2025.07", "")  # a year that was never said is left out
    sent = " ".join(question for _system, question in asked)
    for private in ("王小明", "13800001234", "xiaoming@example.com"):
        assert private not in sent
    assert "学生的修改意见" in asked[-1][1] and "周报给运营经理" in asked[-1][1]
    assert "只用学生说过的事实" in asked[0][0]  # the rules in rules/chat_entry.md


def test_a_written_entry_can_be_changed_later(client, monkeypatch):
    monkeypatch.setenv("V2_FAKE_AI", "1")
    cv_id = start(client)["cv"]
    say(client, cv_id, *JOB_START, *JOB_EDU)
    answer = say(client, cv_id, "示例科技 数据分析实习生 2025.07-2025.09\n汇总门店销售数据", ("ok", "对，写进简历"))
    saved = [message for message in store.load_cv(cv_id)["chat"]["messages"]
             if (message.get("card") or {}).get("state") == "saved" and message["card"]["kind"] == "entry"][-1]
    answer = client.post("/cv/%s/chat" % cv_id, json={"action": "revise", "value": str(saved["id"])}).get_json()
    assert "要怎么改" in last_bot(answer)["text"]
    answer = say(client, cv_id, "时间是 2025.06-2025.08", ("ok", "对，写进简历"))
    assert "改好了" in last_bot(answer)["text"] and "还有别的实习吗" in last_bot(answer)["text"]
    rows = store.load_cv(cv_id)["sections"]["intern"]
    assert len(rows) == 1 and (rows[0]["start"], rows[0]["end"]) == ("2025.06", "2025.08")
    states = [message["card"]["state"] for message in store.load_cv(cv_id)["chat"]["messages"] if message.get("card")
              and message["card"]["kind"] == "entry"]
    assert states.count("saved") == 1 and "replaced" in states


def test_the_template_can_change_at_any_time(client):
    cv_id = start(client)["cv"]
    answer = client.post("/cv/%s/chat" % cv_id, json={"action": "template", "value": "s01"}).get_json()
    assert "没找到" in last_bot(answer)["text"] and store.load_cv(cv_id)["template"] == "j01"
    answer = client.post("/cv/%s/chat" % cv_id, json={"action": "template", "value": "j03"}).get_json()
    assert answer["state"]["template"] == "j03" and "姓名" in last_bot(answer)["text"]
    say(client, cv_id, "王小明")
    count = len(store.load_cv(cv_id)["chat"]["messages"])
    answer = client.post("/cv/%s/chat" % cv_id, json={"action": "template", "value": "j05"}).get_json()
    # later in the conversation a new template only changes the preview: no new messages, the conversation stays put
    assert answer["messages"] == [] and answer["state"]["template"] == "j05"
    doc = store.load_cv(cv_id)
    assert len(doc["chat"]["messages"]) == count and doc["chat"]["step"] == "gender" and doc["basics"]["name"] == "王小明"


def test_photo_and_the_page_coming_back(client):
    cv_id = start(client)["cv"]
    say(client, cv_id, ("keep", "就用这个"), "王小明", ("skip", "不写"), ("skip", "不写"), ("skip", "跳过"),
        ("skip", "跳过"), ("skip", "跳过"))
    say(client, cv_id, ("photo_done", "已上传照片"))
    assert store.load_cv(cv_id)["photo"] is True
    page = client.get("/cv/%s/chat" % cv_id).get_data(as_text=True)
    data = json.loads(re.search(r'<script id="chat-data" type="application/json">(.*?)</script>', page, re.S).group(1))
    texts = " ".join(message["text"] for message in data["messages"])
    assert "已上传照片" in texts and "想找什么岗位" in texts  # the whole conversation is still there
    assert data["state"]["photo"] is True and data["urls"]["pdf"].endswith("/export.pdf")
    assert client.get("/templates?cv=%s" % cv_id).status_code == 200
    plain = store.load_cv(cv_id)
    plain.pop("chat")
    plain["flow"] = "create"
    store.save_cv(plain)
    response = client.get("/cv/%s/chat" % cv_id)
    assert response.status_code == 302 and response.headers["Location"].endswith("/cv/" + cv_id)


def test_skills_are_grouped_without_adding_any():
    assert chat.skill_pairs("Python、SQL、Excel；雅思 7.0；英语六级；驾照；会剪辑视频") == [
        ["编程", "Python、SQL"], ["工具", "Excel"], ["语言", "雅思 7.0、英语六级"], ["证书", "驾照"], ["技能", "会剪辑视频"]]
    assert chat.skill_pairs("编程：Java\nTableau, IELTS 7.0", english=True) == [
        ["编程", "Java"], ["Tools", "Tableau"], ["Languages", "IELTS 7.0"]]


@pytest.mark.parametrize("said, expected", [
    ("2025年7月到9月", ("2025.07", "2025.09")), ("2024.06-2024.08", ("2024.06", "2024.08")),
    ("2024年6月至今", ("2024.06", "至今")), ("大概是去年暑假", None)])
def test_dates_as_students_say_them(said, expected):
    assert chat.dates(said) == expected


def test_gender_and_age_show_on_job_cvs_only():
    doc = fields.new_cv({"id": "j01", "purpose": "job"}, "", "zh", True)
    doc["basics"].update(name="王小明", gender="男", age="22", phone="13800001234")
    assert fields.to_view(doc)["contacts"] == ["男", "22岁", "13800001234"]
    study = fields.new_cv({"id": "s01", "purpose": "study"}, "xjtlu", "en", False)
    study["basics"].update(gender="女", age="21", email="a@example.com")
    assert fields.to_view(study)["contacts"] == ["a@example.com"]
    parsed = importer.parse(importer.tidy("王芳\n性别：女 | 年龄：23 | 电话：13900001111"), "job")
    assert (parsed["basics"]["gender"], parsed["basics"]["age"]) == ("女", "23")
