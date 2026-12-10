"""V2-14：对话机器人的工具——在对话里随时打字提要求：改内容、改语言、换模板、跳转、下载、按规则优化；
改文字的先确认，其余直接做（删除和改基本信息可以撤销）；没有 Key 时常见说法用规则认，其他的提示填 Key。"""

import json

from resume import ai, chat, chat_tools, fields, store


def finished(purpose="job", lang="zh"):
    """A CV whose conversation is done, with two internships (job) or one research entry (study)."""
    doc = chat.begin(purpose, "求职" if purpose == "job" else "留学申请")
    doc["basics"].update(name="王小明", phone="13800001234", email="xiaoming@example.com", intent="数据分析实习生")
    if purpose == "job":
        doc["sections"]["intern"] = [
            {"title": "示例科技", "role": "数据分析实习生", "start": "2025.07", "end": "2025.09", "place": "", "text": "汇总门店销售数据\n做周报"},
            {"title": "示例银行", "role": "柜员助理", "start": "2024.07", "end": "2024.08", "place": "", "text": "整理客户资料"}]
        doc["sections"]["awards"] = "2024 校级一等奖学金\n2023 数学建模省二等奖"
    else:
        doc["lang"] = lang
        fields.follow_school(doc)
        doc["sections"]["education"][0].update(major="Applied Mathematics", degree="BSc", start="2023.09", end="2027.06")
        doc["sections"]["research"] = [{"title": "Campus Electricity Study", "role": "", "start": "2025.06", "end": "2025.08",
                                        "place": "", "text": "Organised one semester of electricity data\nFound that use peaked between 10 pm and 12 am"}]
        doc["sections"]["awards"] = "2024 Academic Excellence Scholarship"
    doc["chat"]["step"], doc["chat"]["sub"] = "done", "ask"
    store.save_cv(doc)
    return doc["id"]


def say(client, cv_id, *turns):
    answer = None
    for turn in turns:
        body = {"action": "chip", "value": turn[0], "label": turn[1]} if isinstance(turn, tuple) else {"action": "text", "text": turn}
        answer = client.post("/cv/%s/chat" % cv_id, json=body).get_json()
        assert answer["ok"], answer
    return answer


def last_bot(answer):
    return [message for message in answer["messages"] if message["role"] == "bot"][-1]


def test_common_requests_work_without_a_key(client):
    cv_id = finished()
    answer = say(client, cv_id, "删掉第二段实习")
    assert "已删掉「示例银行」" in last_bot(answer)["text"] and [c["value"] for c in last_bot(answer)["chips"]] == ["undo"]
    assert [row["title"] for row in store.load_cv(cv_id)["sections"]["intern"]] == ["示例科技"]
    assert "已经恢复了" in last_bot(say(client, cv_id, ("undo", "撤销")))["text"]
    assert len(store.load_cv(cv_id)["sections"]["intern"]) == 2
    say(client, cv_id, "电话改成 13900002222")
    assert store.load_cv(cv_id)["basics"]["phone"] == "13900002222"
    say(client, cv_id, ("undo", "撤销"))
    assert store.load_cv(cv_id)["basics"]["phone"] == "13800001234"
    answer = say(client, cv_id, "换个蓝色的模板")
    assert "蓝" in answer["state"]["template_name"] and "已换成" in last_bot(answer)["text"]
    assert last_bot(say(client, cv_id, "下载 PDF"))["links"] == ["pdf", "docx", "print"]
    assert "只有中文版" in last_bot(say(client, cv_id, "把这些改成英文"))["text"]
    assert "AI 设置" in last_bot(say(client, cv_id, "帮我把简历整体写得更好一点"))["text"]  # needs the AI


def test_a_part_without_a_name_is_called_by_its_role_or_its_place(client):
    cv_id = finished()
    doc = store.load_cv(cv_id)
    doc["sections"]["intern"][1].update(title="", role="")
    doc["sections"]["intern"][0]["title"] = ""
    store.save_cv(doc)
    assert "已删掉实习经历的第二段。" in last_bot(say(client, cv_id, "删掉第二段实习"))["text"]
    assert "已删掉「数据分析实习生」。" in last_bot(say(client, cv_id, "删掉第一段实习"))["text"]


def test_changing_a_written_part_and_adding_one_come_back_to_where_the_student_was(client):
    cv_id = finished()
    answer = say(client, cv_id, "把第一段实习的时间改成 2024.06-2024.08")
    card = last_bot(answer)["card"]
    assert card["date"] == "2024.06 – 2024.08" and card["state"] == "draft"  # shown first
    assert store.load_cv(cv_id)["sections"]["intern"][0]["start"] == "2025.07"
    answer = say(client, cv_id, ("ok", "对，写进简历"))
    assert "改好了" in last_bot(answer)["text"] and "还有要改的" in last_bot(answer)["text"]
    assert store.load_cv(cv_id)["sections"]["intern"][0]["start"] == "2024.06"
    answer = say(client, cv_id, "我还想补一段项目")
    assert "来写项目经历" in last_bot(answer)["text"]
    say(client, cv_id, "校园二手书小程序 组长\n用 Flask 写后端接口", "2024.03-2024.06", ("ok", "对，写进简历"))
    answer = say(client, cv_id, ("next", "没有了"))
    assert "还有要改的" in last_bot(answer)["text"] and answer["state"]["done"]  # back to the end
    assert store.load_cv(cv_id)["sections"]["project"][0]["title"] == "校园二手书小程序"


def test_answers_are_not_taken_for_requests(client):
    cv_id = finished()
    doc = store.load_cv(cv_id)
    doc["chat"]["step"], doc["chat"]["sub"] = "project", "ask"
    store.save_cv(doc)
    answer = say(client, cv_id, "去年暑假做了一个校园二手书小程序，负责后端接口")
    assert "什么时候" in last_bot(answer)["text"]  # taken as a description (dates asked for), not as “去 …”
    assert store.load_cv(cv_id)["chat"]["sub"] == "follow"
    answer = say(client, cv_id, "删掉第二段实习")  # while a card is open, words belong to it
    assert len(store.load_cv(cv_id)["sections"]["intern"]) == 2


def test_a_study_cv_changes_language_without_a_key_headings_only(client):
    cv_id = finished("study", "en")
    answer = say(client, cv_id, "改成中文")
    assert "标题已经换成中文" in last_bot(answer)["text"] and "AI 设置" in last_bot(answer)["text"]
    doc = store.load_cv(cv_id)
    assert doc["lang"] == "zh" and doc["sections"]["education"][0]["school"] == "西交利物浦大学"
    assert doc["sections"]["research"][0]["title"] == "Campus Electricity Study"  # the words stay as they were


def fake_model(monkeypatch, answers, asked):
    monkeypatch.setattr(store, "api_key", lambda: "test-key")
    queue = list(answers)

    def reply(system, question, temperature=0.3, timeout=45):
        asked.append((system, json.dumps(question, ensure_ascii=False)))
        return queue.pop(0)

    monkeypatch.setattr(ai, "chat_json", reply)


def test_the_ai_picks_a_tool_and_sees_no_personal_details(client, monkeypatch):
    asked = []
    fake_model(monkeypatch, [{"tool": "delete", "section": "awards", "line": 1},
                             {"tool": "reply", "text": "实习每段写 3 到 4 条比较合适。"}], asked)
    cv_id = finished()
    answer = say(client, cv_id, "第二个奖不要了")
    assert "已删掉「2023 数学建模省二等奖」" in last_bot(answer)["text"]
    assert store.load_cv(cv_id)["sections"]["awards"] == "2024 校级一等奖学金"
    assert "3 到 4 条" in last_bot(say(client, cv_id, "实习一般写几条？"))["text"]
    system, question = asked[0]
    assert "只能用这些工具" in system and "intern 0：示例科技 · 数据分析实习生" in question
    for private in ("王小明", "13800001234", "xiaoming@example.com"):
        assert private not in question


def test_the_whole_cv_is_translated_after_it_is_shown(client, monkeypatch):
    asked = []
    cv_id = finished("study", "en")
    content = chat_tools.translatable(store.load_cv(cv_id))
    good = json.loads(json.dumps(content))
    good["education"][0].update(major="应用数学", degree="理学学士")
    good["entries"]["research"][0].update(title="校园用电研究", lines=["整理一学期的用电数据", "发现晚上 10 点到 12 点用电最多"])
    good["lines"]["awards"] = ["2024 学业优秀奖学金"]
    bad = json.loads(json.dumps(good))
    bad["lines"]["awards"] = ["2024 学业优秀奖学金（前 5%）"]  # a number that was never there
    fake_model(monkeypatch, [bad, good], asked)
    assert "没翻译好" in last_bot(say(client, cv_id, "把这些改成中文的"))["text"]
    answer = say(client, cv_id, "把这些改成中文的")
    assert last_bot(answer)["card"]["state"] == "draft" and store.load_cv(cv_id)["lang"] == "en"  # shown first
    answer = say(client, cv_id, ("ok", "对，写进简历"))
    doc = store.load_cv(cv_id)
    assert doc["lang"] == "zh" and doc["sections"]["research"][0]["title"] == "校园用电研究"
    assert doc["sections"]["education"][0]["school"] == "西交利物浦大学" and doc["sections"]["awards"] == "2024 学业优秀奖学金"
    assert answer["changed"][0]["card"]["state"] == "applied"
    assert "王小明" not in asked[-1][1] and "Campus Electricity Study" in asked[-1][1]


def test_a_part_is_optimised_by_our_rules_after_it_is_shown(client, monkeypatch):
    monkeypatch.setenv("V2_FAKE_AI", "1")
    cv_id = finished("study", "en")
    answer = say(client, cv_id, "优化第一段科研经历")
    card = last_bot(answer)["card"]
    assert card["how"] == "ai" and card["added"] == [2] and card["lines"][0].startswith("[Opt]")
    assert not store.load_cv(cv_id)["sections"]["research"][0]["text"].startswith("[Opt]")
    say(client, cv_id, ("ok", "对，写进简历"))
    assert store.load_cv(cv_id)["sections"]["research"][0]["text"].startswith("[Opt]")
    job = finished()
    assert "还没做" in last_bot(say(client, job, "优化第一段实习"))["text"]
