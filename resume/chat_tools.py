"""对话创建的工具：学生在对话里随时可以直接提要求，机器人从这些工具里挑一个来做。

- 先用规则认常见的说法：改成中文、换个蓝色的模板、删掉第二段实习、电话改成……、把实习的时间改成……、
  我还想补一段项目、下载 PDF。规则不需要 AI，也不发到网上；改姓名、电话、邮箱这类基本信息只走规则。
- 规则认不出、又像是在提要求时（或者简历已经写完时），交给 AI（rules/chat_tools.md）：AI 只能从这些工具里挑一个，
  或者简短地回答一句。发给 AI 的是这句话、当前的问题和简历的目录（栏目和每段的名称），不发姓名、电话、邮箱。
- 改文字的（改一段、加一段、翻译、优化）先给卡片，点「对」才写进简历；换模板、跳转、下载、删除直接做，
  删除和改基本信息可以撤销。
- 没有 AI 的 Key：规则认不出的要求，提示去「AI 设置」填 Key。
"""

import copy
import json
import os
import re

from . import ai, catalog, chat, fields, importer, optimize, schools, store

SECTION_WORDS = (
    ("intern", r"实习"), ("project", r"项目"), ("campus", r"校园|社团|学生会"), ("research", r"科研|研究|课题"),
    ("education", r"教育|学历|学校"), ("awards", r"获奖|奖项|奖学金|荣誉"), ("skills", r"技能|证书"),
    ("activities", r"课外|活动"), ("publications", r"学术成果|论文|发表|海报"), ("summary", r"自我评价|评价|简介"),
)
ORDINALS = {"一": 0, "1": 0, "二": 1, "两": 1, "2": 1, "三": 2, "3": 2, "四": 3, "4": 3, "五": 4, "5": 4,
            "六": 5, "6": 5, "七": 6, "7": 6, "八": 7, "8": 7, "九": 8, "9": 8, "十": 9, "10": 9}
ORDINAL = re.compile(r"第\s*(十|10|[一二两三四五六七八九1-9])\s*(?:段|条|个|行|项)|(最后一|最后)\s*(?:段|条|个|行|项)?|(头一|第一)")
REQUEST = re.compile(r"^\s*(?:请|帮我|麻烦|能不能|可以|可不可以|我想|我要|我还想|把|改|换|删|去掉|加|补|跳|回到|下载|导出|打印|优化|翻译|用)")
BASIC_EDIT = re.compile(r"(电话|手机号?|邮箱|姓名|名字|城市|求职意向|申请方向|意向|性别|年龄)\s*(?:改成|改为|换成|应该是|是)\s*(.+?)\s*[。.!！]?$")
BASIC_FIELD = {"电话": "phone", "手机": "phone", "手机号": "phone", "邮箱": "email", "姓名": "name", "名字": "name", "城市": "city",
               "求职意向": "intent", "申请方向": "intent", "意向": "intent", "性别": "gender", "年龄": "age"}
EDIT_FIELD = re.compile(r"(时间|日期|职位|岗位|职务|角色|名称|公司|项目名|地点)\s*(?:改成|改为|换成|应该是|是)\s*(.+?)\s*[。.]?$")
FIELD_WORD = {"时间": "时间", "日期": "时间", "职位": "职位", "岗位": "职位", "职务": "职位", "角色": "职位", "名称": "名称",
              "公司": "公司", "项目名": "名称", "地点": "地点"}
COLOURS = {"蓝": "蓝", "红": "红", "紫": "紫", "绿": "绿", "金": "金", "黑": "黑", "灰": "灰", "橙": "橙"}
KEY_HINT = ("这个要求需要 AI 才能听懂：先在「AI 设置」里填好 Key。不填 Key 也可以直接说：改成中文、换个模板、"
            "删掉第二段实习、电话改成……、把实习的时间改成……、下载 PDF。")
TOOLS = ("answer", "edit", "add", "delete", "language", "template", "goto", "download", "optimize", "reply")


def real_ai():
    return bool(store.api_key()) and os.environ.get("V2_FAKE_AI") != "1"


def _sections(doc):
    return {section["key"]: section for section in fields.SECTIONS[doc["purpose"]]}


def _step_of(key):
    return "edu" if key == "education" else key


def _say(doc, text, **extra):
    return chat._say(doc["chat"], text, **extra)


def continue_chips(doc):
    """The buttons of the question the conversation is at, so the student can carry on after a tool."""
    chat_state = doc["chat"]
    step, sub = chat_state["step"], chat_state["sub"]
    if step in chat.ENTRY_SECTIONS and sub == "more":
        return [chat.chip("还有", "more"), chat.chip("没有了", "next")]
    if sub in ("ask", "") and step != "done":
        return chat._question(doc, step)[1]
    return []


def _done(doc, text, chips=None, **extra):
    _say(doc, text, chips=(chips or []) + continue_chips(doc), **extra)


# ====================================================================== 1. what the student asked for

def handle(doc, text, touched):
    """A typed request: True when a tool (or a short reply) dealt with it, False when it is an answer to the question."""
    chat_state = doc["chat"]
    if chat_state["sub"] in ("follow", "confirm", "fix"):
        return False  # a card is being written: what is typed belongs to it
    command = rules(doc, text)
    if command and command["tool"] == "language" and chat_state["step"] == "lang":
        return False  # “用英文写” answers 简历用英文还是中文写
    asking = REQUEST.match(text) and len(text) <= 30 and chat_state["sub"] in ("ask", "more", "")
    if command is None and (chat_state["step"] == "done" or asking):
        if not chat.has_ai():
            if chat_state["step"] == "done":
                _done(doc, KEY_HINT)
                return True
            return False
        command = route(doc, text)
    if not command or command.get("tool") == "answer":
        return False
    run(doc, command, touched)
    return True


def _resolve(doc, text, section=None):
    """(section key, entry index or None, line index or None) that the words point at."""
    sections = _sections(doc)
    if section is None:
        for key, pattern in SECTION_WORDS:
            if key in sections and re.search(pattern, text):
                section = key
                break
    if section is None:
        for key in sections:  # a title said by name: “删掉示例咨询”
            for index, entry in enumerate(_rows(doc, key)):
                name = str(entry.get("title") or entry.get("school") or "").strip()
                if len(name) >= 2 and name in text:
                    return key, index, None
        return None, None, None
    count = len(_rows(doc, section)) if sections[section]["kind"] in fields.LIST_KINDS else len(_items(doc, section))
    found = ORDINAL.search(text)
    index = None
    if found and found.group(1):
        index = ORDINALS.get(found.group(1))
    elif found and found.group(2):
        index = count - 1
    elif found and found.group(3):
        index = 0
    elif count == 1:
        index = 0
    if sections[section]["kind"] in fields.LIST_KINDS:
        for number, entry in enumerate(_rows(doc, section)):
            name = str(entry.get("title") or entry.get("school") or "").strip()
            if index is None and len(name) >= 2 and name in text:
                index = number
        return section, index, None
    return section, None, index


def rules(doc, text):
    """Common requests in plain words, understood without AI."""
    said = text.strip()
    if len(said) > 60:
        return None
    language = re.search(r"(?:改|换|翻译|变|写)成?\s*(中文|英文|english|chinese)|用\s*(中文|英文)\s*写", said, re.I)
    if language:
        word = (language.group(1) or language.group(2)).lower()
        return {"tool": "language", "lang": "zh" if word in ("中文", "chinese") else "en"}
    basic = BASIC_EDIT.search(said)
    if basic and not re.search(r"实习|项目|校园|科研|教育", said):
        return {"tool": "basic", "field": BASIC_FIELD[basic.group(1)], "value": basic.group(2)}
    if "模板" in said and re.search(r"换|改|用|试试", said):
        return {"tool": "template", "query": said}
    if re.search(r"下载|导出|打印|\bpdf\b|\bword\b", said, re.I) and len(said) <= 24:
        kind = "print" if "打印" in said else ("docx" if re.search(r"word|docx", said, re.I) else "pdf")
        return {"tool": "download", "kind": kind}
    deleted = re.match(r"^\s*(?:请|帮我)?\s*(?:把)?\s*(删掉|删除|去掉|不要)(.+)$", said) or \
        re.match(r"^\s*(?:请|帮我)?\s*把(.+?)(删掉|删除|去掉)\s*[。.!！]?$", said)
    if deleted:
        section, index, line = _resolve(doc, said)
        if section:
            return {"tool": "delete", "section": section, "index": index, "line": line}
    field = EDIT_FIELD.search(said)
    if field and re.match(r"^\s*(?:请|帮我)?\s*把", said):
        section, index, _line = _resolve(doc, said[:field.start()] or said)
        if section and section in _list_sections(doc):
            return {"tool": "edit", "section": section, "index": index,
                    "instruction": "%s是%s" % (FIELD_WORD[field.group(1)], field.group(2))}
    added = re.search(r"(?:加|补|添|增加|补充|再写)(?:一段|一个|一条|点)?\s*(实习|项目|校园经历|科研|获奖|奖项|技能|课外活动|学术成果)", said)
    if added and re.match(r"^\s*(?:我)?(?:还)?(?:想|要)?(?:再)?\s*(?:加|补|添|增加|补充|再写)", said):
        section, _index, _line = _resolve(doc, added.group(1))
        if section:
            rest = re.split(r"[:：]", said, maxsplit=1)
            if len(rest) == 2 and rest[1].strip():
                return {"tool": "add", "section": section, "text": rest[1].strip()}
            return {"tool": "goto", "section": section}
    went = re.match(r"^\s*(?:回到|跳到|转到|去写)\s*(.{1,8}?)(?:那一栏|那里|这一栏)?\s*$", said)
    if went:
        section, _index, _line = _resolve(doc, went.group(1))
        if section:
            return {"tool": "goto", "section": section}
    better = re.match(r"^\s*(?:帮我)?优化(?:一下)?(.+)$", said)
    if better:
        section, index, _line = _resolve(doc, better.group(1))
        if section:
            return {"tool": "optimize", "section": section, "index": index}
    return None


def _list_sections(doc):
    return [key for key, section in _sections(doc).items() if section["kind"] in fields.LIST_KINDS]


def outline(doc):
    """The CV's table of contents for the AI: sections and the names of their parts; no name or contacts."""
    lines = []
    for key, section in _sections(doc).items():
        if section["kind"] in fields.LIST_KINDS:
            rows = _rows(doc, key)
            for index, entry in enumerate(rows):
                if any(str(value).strip() for value in entry.values()):
                    name = " · ".join(part for part in (entry.get("title") or entry.get("school", ""), entry.get("role") or entry.get("major", "")) if part)
                    lines.append("%s %d：%s" % (key, index, name or "（无名称）"))
            if not rows:
                lines.append("%s：空" % key)
        else:
            items = _items(doc, key)
            lines.append("%s：%s" % (key, "；".join("%d. %s" % (number, item[:30]) for number, item in enumerate(items)) or "空"))
    return lines


def route(doc, text):
    """Ask the AI which tool the request needs (or the stand-in, which knows only the rules)."""
    if os.environ.get("V2_FAKE_AI") == "1":  # the stand-in knows only the rules
        if doc["chat"]["step"] != "done":
            return {"tool": "answer"}
        return {"tool": "reply", "text": "我还不太明白，可以说得具体一点吗？比如“删掉第二段实习”。"}
    question_text = ""
    for message in reversed(doc["chat"]["messages"]):
        if message["role"] == "bot" and not message.get("card"):
            question_text = message["text"]
            break
    try:
        answer = ai.chat_json(chat.system_prompt("chat_tools.md"), {
            "学生的话": text, "当前的问题": question_text[-200:], "简历用途": "留学申请" if doc["purpose"] == "study" else "求职",
            "简历语言": "英文" if doc["lang"] == "en" else "中文", "简历的目录": outline(doc)}, timeout=30)
    except ai.PolishError as error:
        return {"tool": "reply", "text": ("AI 的 Key 好像不对，请在「AI 设置」里重新填。" if error.needs_key
                                          else "AI 暂时没回应，过一会儿再试，或者换个说法。")}
    tool = str(answer.get("tool") or "")
    if tool not in TOOLS:
        return {"tool": "reply", "text": "我没太明白，可以换个说法吗？比如“把实习的时间改成 2024.06-2024.08”。"}
    command = {"tool": tool}
    for key in ("section", "instruction", "text", "lang", "query", "kind"):
        if answer.get(key) is not None:
            command[key] = str(answer[key])[:600]
    for key in ("index", "line"):
        try:
            command[key] = int(answer[key]) if answer.get(key) is not None else None
        except (TypeError, ValueError):
            command[key] = None
    if command.get("section") and command["section"] not in _sections(doc):
        return {"tool": "reply", "text": "你的简历没有这一栏，换个说法试试。"}
    return command


# ====================================================================== 2. the tools

def run(doc, command, touched):
    tool = command["tool"]
    if tool == "reply":
        return _done(doc, command.get("text") or "好的。")
    if tool == "language":
        return language(doc, command.get("lang", "zh"), touched)
    if tool == "basic":
        return basic(doc, command["field"], command["value"])
    if tool == "template":
        return template(doc, command.get("query", ""))
    if tool == "download":
        return _done(doc, "可以下载了：", links=["pdf", "docx", "print"])
    section = command.get("section")
    if not section or section not in _sections(doc):
        return _done(doc, "说一下是哪一栏，比如“删掉第二段实习”。")
    if tool == "goto":
        return goto(doc, section)
    if tool == "add":
        return add(doc, section, command.get("text", ""), touched)
    if tool == "delete":
        return delete(doc, section, command.get("index"), command.get("line"))
    if tool == "edit":
        return edit(doc, section, command.get("index"), command.get("instruction", ""), touched)
    if tool == "optimize":
        return better(doc, section, command.get("index"))
    return _done(doc, "我没太明白，可以换个说法吗？")


def _rows(doc, key):
    rows = doc["sections"].get(key)
    return rows if isinstance(rows, list) else []


def _items(doc, key):
    return [line for line in str(doc["sections"].get(key) or "").split("\n") if line.strip()]


NUMBERS = "一二三四五六七八九十"


def _name(doc, key, index):
    """How a reply names an entry: its name, else its role, else its place, like “实习经历的第二段”."""
    entry = _rows(doc, key)[index]
    name = str(entry.get("title") or entry.get("school") or entry.get("role") or "").strip()
    if name:
        return "「%s」" % name
    return "%s的第%s段" % (_sections(doc)[key]["title"], NUMBERS[index] if index < len(NUMBERS) else index + 1)


def _busy(doc):
    return doc["chat"]["sub"] in ("follow", "confirm", "fix") or doc["chat"].get("pending")


def goto(doc, section):
    chat_state = doc["chat"]
    if _busy(doc):
        return _say(doc, "先把正在写的这一段确认完，再去别的栏目。")
    step = _step_of(section)
    if chat_state["step"] != step:
        chat_state["detour"] = {"section": step, "step": chat_state["step"], "sub": chat_state["sub"]}
    if section == "education":
        chat_state["edu_index"] = len(_rows(doc, "education")) if any(
            str(value).strip() for row in _rows(doc, "education") for key, value in row.items() if key != "school") else 0
    chat.ask(doc, step, "好，来写%s。" % _sections(doc)[section]["title"])


def add(doc, section, text, touched):
    chat_state = doc["chat"]
    if _busy(doc):
        return _say(doc, "先把正在写的这一段确认完，再加新的。")
    step = _step_of(section)
    chat_state["detour"] = {"section": step, "step": chat_state["step"], "sub": chat_state["sub"]}
    chat_state["step"], chat_state["sub"] = step, "ask"
    if section == "education":
        chat_state["edu_index"] = len(_rows(doc, "education"))
    chat._draft(doc, step, text, touched)


def _card_of(doc, section, index):
    """A card for what is already written, so it can be changed the same way as a new one."""
    kind = _sections(doc)[section]["kind"]
    title = _sections(doc)[section]["title"]
    if kind == "entries":
        entry = _rows(doc, section)[index]
        card = {"kind": "entry", "step": section, "section": title, "state": "draft", "how": "words",
                "title_label": _sections(doc)[section].get("title_label", "名称"),
                "role_label": _sections(doc)[section].get("role_label", "角色")}
        card.update({key: str(entry.get(key, "")) for key in ("title", "role", "start", "end", "place")})
        card["lines"] = ai.split_lines(entry.get("text"))
        card["source"] = "\n".join([" ".join(part for part in (card["title"], card["role"]) if part)] + card["lines"])
    elif kind == "education":
        entry = _rows(doc, section)[index]
        card = {"kind": "education", "step": "edu", "section": title, "state": "draft", "how": "words"}
        card.update({key: str(entry.get(key, "")) for key in ("school", "major", "degree", "start", "end")})
        card["source"] = " ".join(card[key] for key in ("school", "major", "degree") if card[key])
    elif kind == "pairs":
        card = {"kind": "pairs", "step": "skills", "section": title, "state": "draft", "how": "words",
                "pairs": [fields._pair(line) for line in _items(doc, section)], "source": doc["sections"].get(section, "")}
    elif kind == "lines":
        card = {"kind": "list", "step": section, "section": title, "state": "draft", "how": "words",
                "lines": _items(doc, section), "source": doc["sections"].get(section, "")}
    else:
        card = {"kind": "text", "step": "summary", "section": title, "state": "draft", "how": "words",
                "text": str(doc["sections"].get(section, "")), "source": ""}
    card["date"] = chat._date_text(card)
    return card


def edit(doc, section, index, instruction, touched):
    chat_state = doc["chat"]
    if _busy(doc):
        return _say(doc, "先把正在写的这一段确认完，再改别的。")
    kind = _sections(doc)[section]["kind"]
    rows = _rows(doc, section)
    if kind in fields.LIST_KINDS:
        if index is None and len(rows) > 1:
            return _done(doc, "是第几段？比如“把第二段%s的时间改成……”。" % _sections(doc)[section]["title"].replace("经历", ""))
        index = 0 if index is None else index
        if not 0 <= index < len(rows):
            return _done(doc, "%s里没有这一段。" % _sections(doc)[section]["title"])
    elif not _items(doc, section) and section != "summary":
        return _done(doc, "%s还是空的，直接说内容我来写。" % _sections(doc)[section]["title"])
    card = _card_of(doc, section, index or 0)
    step = _step_of(section)
    chat_state["revise"] = {"message": None, "index": index or 0, "step": chat_state["step"], "sub": chat_state["sub"]}
    chat_state["step"], chat_state["sub"] = step, "fix"
    chat_state["draft"] = {"source": card.get("source", ""), "card": card, "asked_for": ""}
    if step == "summary":
        return chat._summary_card(doc, touched, correction=instruction)
    chat._fix(doc, step, instruction, touched)


def delete(doc, section, index, line):
    chat_state = doc["chat"]
    if _busy(doc):
        return _say(doc, "先把正在写的这一段确认完，再删别的。")
    kind = _sections(doc)[section]["kind"]
    title = _sections(doc)[section]["title"]
    before = copy.deepcopy(doc["sections"].get(section))
    if kind in fields.LIST_KINDS:
        rows = _rows(doc, section)
        if index is None:
            return _done(doc, "是第几段？比如“删掉第二段%s”。" % title.replace("经历", ""))
        if not 0 <= index < len(rows):
            return _done(doc, "%s里没有这一段。" % title)
        what = _name(doc, section, index)
        rows.pop(index)
        if section == "education" and not rows:
            rows.append(fields.empty_entry("education"))
    elif kind in ("lines", "pairs"):
        items = _items(doc, section)
        if line is None and len(items) == 1:
            line = 0
        if line is None:
            doc["sections"][section] = ""
            what = "整个%s" % title
        elif 0 <= line < len(items):
            what = "「%s」" % items.pop(line)[:30]
            doc["sections"][section] = "\n".join(items)
        else:
            return _done(doc, "%s里没有这一条。" % title)
    else:
        doc["sections"][section] = ""
        what = title
    chat_state["undo"] = {"what": "section", "section": section, "value": before}
    _done(doc, "已删掉%s。" % what, chips=[chat.chip("撤销", "undo")])


def basic(doc, field, value):
    value = value.strip(" 。.")
    old = doc["basics"].get(field, "")
    if field == "phone":
        found = importer.PHONE.search(value)
        if not found:
            return _done(doc, "这个电话好像不对，再说一次？")
        value = found.group(0).strip()
    elif field == "email":
        found = importer.EMAIL.search(value)
        if not found:
            return _done(doc, "这个邮箱好像不对，再说一次？")
        value = found.group(0)
    elif field == "age":
        number = re.search(r"\d{2}", value)
        value = number.group(0) if number else ""
    elif field == "gender":
        value = "女" if re.search(r"女|female", value, re.I) else ("男" if re.search(r"男|male", value, re.I) else "")
    if field in ("gender", "age") and doc["purpose"] != "job":
        return _done(doc, "留学申请的简历一般不写性别和年龄，这里先不加。")
    doc["basics"][field] = value[:fields.SHORT_MAX]
    doc["chat"]["undo"] = {"what": "basic", "field": field, "value": old}
    label = {"phone": "电话", "email": "邮箱", "name": "姓名", "city": "城市", "intent": "方向", "gender": "性别", "age": "年龄"}[field]
    _done(doc, "已改好：%s → %s。" % (label, value or "不写"), chips=[chat.chip("撤销", "undo")])


def template(doc, query):
    templates = catalog.for_purpose(doc["purpose"])
    current = next((index for index, item in enumerate(templates) if item["id"] == doc["template"]), 0)
    chosen = next((item for item in templates if item["name"].split(" ")[0] in query or item["name"] in query), None)
    if chosen is None:
        for word in COLOURS:
            if word in query:
                chosen = next((item for item in templates if word in item["name"] and item["id"] != doc["template"]), None)
                break
    if chosen is None:
        chosen = templates[(current + 1) % len(templates)]
    doc["template"] = chosen["id"]
    _done(doc, "已换成「%s」。" % chosen["name"])


def undo(doc, touched):
    saved = doc["chat"].pop("undo", None)
    doc["chat"]["undo"] = None
    if not saved:
        return _done(doc, "没有可以撤销的了。")
    if saved["what"] == "basic":
        doc["basics"][saved["field"]] = saved["value"]
    else:
        doc["sections"][saved["section"]] = saved["value"]
    _done(doc, "已经恢复了。")


# ---------------------------------------------------------------- the two that change wording in many places: shown first

def language(doc, lang, touched):
    if doc["purpose"] != "study":
        return _done(doc, "求职简历现在只有中文版。")
    if doc["lang"] == lang:
        return _done(doc, "现在已经是%s了。" % ("中文" if lang == "zh" else "英文"))
    if _busy(doc):
        return _say(doc, "先把正在写的这一段确认完，再换语言。")
    if not chat.has_ai():
        doc["lang"] = lang
        fields.follow_school(doc)
        return _done(doc, "标题已经换成%s。经历的内容还是原来的语言：在「AI 设置」里填好 Key，我就能帮你翻译。"
                     % ("中文" if lang == "zh" else "英文"))
    content = translatable(doc)
    try:
        translated = _translate(content, lang)
    except ai.PolishError:
        return _done(doc, "AI 这次没翻译好，过一会儿再试。")
    card = {"kind": "list", "step": "language", "section": "翻成%s" % ("中文" if lang == "zh" else "英文"), "state": "draft",
            "how": "ai", "lines": preview_lines(translated)}
    doc["chat"]["pending"] = {"kind": "language", "lang": lang, "content": translated}
    _say(doc, "整份简历翻成这样，对吗？", card=card, chips=[chat.chip("对，写进简历", "ok"), chat.chip("不要了", "drop")])


def translatable(doc):
    """Everything worded in the CV in a fixed shape: what is translated. Of the basics only the 申请方向 / 求职意向
    goes (it is not personal); the name, phone, email and city do not."""
    content = {"intent": str(doc["basics"].get("intent", "")), "education": [], "entries": {}, "lines": {}, "skills": [],
               "summary": ""}
    for key, section in _sections(doc).items():
        kind = section["kind"]
        if kind == "education":
            content["education"] = [{field: str(row.get(field, "")) for field in ("major", "degree", "gpa", "courses")}
                                    for row in _rows(doc, key)]
        elif kind == "entries":
            rows = [{"title": str(row.get("title", "")), "role": str(row.get("role", "")), "place": str(row.get("place", "")),
                     "lines": ai.split_lines(row.get("text"))} for row in _rows(doc, key)]
            if rows:
                content["entries"][key] = rows
        elif kind == "lines" and _items(doc, key):
            content["lines"][key] = _items(doc, key)
        elif kind == "pairs":
            content["skills"] = [fields._pair(line) for line in _items(doc, key)]
        elif kind == "text":
            content["summary"] = str(doc["sections"].get(key, ""))
    return content


def _same_shape(before, after):
    if isinstance(before, dict):
        return isinstance(after, dict) and set(before) == set(after) and all(_same_shape(before[k], after[k]) for k in before)
    if isinstance(before, list):
        return isinstance(after, list) and len(before) == len(after) and all(_same_shape(a, b) for a, b in zip(before, after))
    return isinstance(after, str)


def _translate(content, lang):
    if os.environ.get("V2_FAKE_AI") == "1":
        mark = "[EN] " if lang == "en" else "【中】"

        def marked(value):
            if isinstance(value, dict):
                return {key: marked(item) for key, item in value.items()}
            if isinstance(value, list):
                return [marked(item) for item in value]
            return mark + value if value else value
        return marked(content)
    answer = ai.chat_json(chat.system_prompt("chat_translate.md"),
                          {"目标语言": "中文" if lang == "zh" else "英文", "简历内容": content}, timeout=90)
    answer = {key: answer.get(key, content[key]) for key in content}
    if not _same_shape(content, answer):
        raise ai.PolishError("AI 的翻译少了或多了内容。")
    if chat._numbers(json.dumps(answer, ensure_ascii=False)) - chat._numbers(json.dumps(content, ensure_ascii=False)):
        raise ai.PolishError("AI 的翻译里出现了原文没有的数字。")
    return answer


def preview_lines(content):
    lines = [content["intent"]] if content.get("intent") else []
    for row in content["education"]:
        lines.append(" · ".join(part for part in (row["major"], row["degree"], row["gpa"]) if part))
    for rows in content["entries"].values():
        for row in rows:
            lines.append(" · ".join(part for part in (row["title"], row["role"]) if part))
            lines += row["lines"]
    for items in content["lines"].values():
        lines += items
    lines += ["%s：%s" % (label, value) if label else value for label, value in content["skills"]]
    if content["summary"]:
        lines.append(content["summary"])
    return [line for line in lines if line][:40]


def apply_translation(doc, lang, content):
    if content.get("intent"):
        doc["basics"]["intent"] = content["intent"][:fields.SHORT_MAX]
    for index, row in enumerate(content["education"]):
        if index < len(_rows(doc, "education")):
            _rows(doc, "education")[index].update({key: value[:fields.SHORT_MAX] for key, value in row.items()})
    for key, rows in content["entries"].items():
        for index, row in enumerate(rows):
            if index < len(_rows(doc, key)):
                target = _rows(doc, key)[index]
                target.update({field: row[field][:fields.SHORT_MAX] for field in ("title", "role", "place")})
                target["text"] = "\n".join(row["lines"])[:fields.LONG_MAX]
    for key, items in content["lines"].items():
        doc["sections"][key] = "\n".join(items)[:fields.LONG_MAX]
    if content["skills"]:
        joiner = ": " if lang == "en" else "："
        doc["sections"]["skills"] = "\n".join(joiner.join(pair) if pair[0] else pair[1] for pair in content["skills"])
    if content["summary"]:
        doc["sections"]["summary"] = content["summary"][:fields.LONG_MAX]
    doc["lang"] = lang
    fields.follow_school(doc)


def better(doc, section, index):
    if doc["purpose"] != "study":
        return _done(doc, "求职简历的优化规则还没做，可以直接说要怎么改。")
    if section not in optimize.SECTION_NAMES:
        return _done(doc, "现在能优化的是科研经历和实习经历。")
    rows = _rows(doc, section)
    if index is None and len(rows) > 1:
        return _done(doc, "优化第几段？比如“优化第一段科研经历”。")
    index = 0 if index is None else index
    if not 0 <= index < len(rows):
        return _done(doc, "%s里没有这一段。" % _sections(doc)[section]["title"])
    if _busy(doc):
        return _say(doc, "先把正在写的这一段确认完，再优化。")
    if not chat.has_ai():
        return _done(doc, KEY_HINT)
    try:
        result = optimize.optimise(rows[index], section, doc.get("study_track", "taught"), doc["lang"],
                                   doc["basics"].get("intent", ""))
    except ai.PolishError as error:
        return _done(doc, str(error))
    card = _card_of(doc, section, index)
    card.update({"lines": [line["text"] for line in result["lines"]], "how": "ai", "state": "draft",
                 "added": [number for number, line in enumerate(result["lines"]) if line["added"]]})
    doc["chat"]["pending"] = {"kind": "optimize", "section": section, "index": index, "lines": card["lines"]}
    asks = "；".join(result.get("ask") or [])
    _say(doc, "按我们的规则优化成这样，对吗？" + ("（还可以补充：%s）" % asks if asks else ""), card=card,
         chips=[chat.chip("对，写进简历", "ok"), chat.chip("不要了", "drop")])


def on_pending(doc, value, text, touched):
    """The answer to a translation or an optimisation that was shown first."""
    chat_state = doc["chat"]
    pending = chat_state.get("pending")
    message = next((item for item in reversed(chat_state["messages"]) if (item.get("card") or {}).get("state") == "draft"), None)
    if value == "ok" or chat.YES_WORDS.match(text or ""):
        if pending["kind"] == "language":
            apply_translation(doc, pending["lang"], pending["content"])
        else:
            rows = _rows(doc, pending["section"])
            if pending["index"] < len(rows):
                rows[pending["index"]]["text"] = "\n".join(pending["lines"])[:fields.LONG_MAX]
        state = "saved"
        reply = "写好了，预览已经更新。"
    elif value == "drop" or chat.NONE_WORDS.match(text or "") or chat.SKIP_WORDS.match(text or ""):
        state = "dropped"
        reply = "好的，保持原样。"
    else:
        return _say(doc, "点“对，写进简历”或“不要了”。", chips=[chat.chip("对，写进简历", "ok"), chat.chip("不要了", "drop")])
    if message is not None:
        message["card"]["state"] = "applied" if state == "saved" else state  # written, but not one part to change later
        touched.add(message["id"])
    chat_state["pending"] = None
    _done(doc, reply)
