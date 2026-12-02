"""第三个入口「对话创建」：像聊天一样一问一答，边聊边把简历写好，右边实时预览。

- 问什么、按什么顺序问，由这里的脚本决定：先问用途；求学再问学校和简历语言；在对话里选模板；
  再问基本信息（求职多问性别、年龄，可以不写）、教育，按用途问各栏经历，最后下载或打印。
- AI 只做两件事：把学生说的一段经历整理成简历条目（规则在 rules/chat_entry.md），缺最关键的信息时追问一句；
  求职简历的自我评价也可以请 AI 根据已写好的内容起草（rules/chat_summary.md）。
  发给 AI 的只有这一段经历、栏目和求职意向（或申请方向），不发姓名、电话、邮箱。
- 基本信息、教育、获奖、技能由程序整理和复述，不需要 AI。
- 每段经历先给学生看整理好的样子，点「对」才写进简历；可以改，也可以不要；写好的段落随时能回来改。
- 学生说“没有”时，先给一两个提示帮他想起来，还是没有就跳过这一栏。
- 没有 AI 的 Key 也能用：按原话记下。环境变量 V2_FAKE_AI=1 时用替身，不联网（测试和走查用）。
"""

import os
import re
from pathlib import Path

from . import ai, catalog, fields, importer, schools, store

RULES = Path(__file__).resolve().parent / "rules"
MESSAGES_MAX = 400
LINES_MAX = 6
EDU_MAX = 3

NONE_WORDS = re.compile(r"^\s*(?:没有|无|没|暂无|没有了|都没有|确实没有|没做过|没参加过|none|no|nope|n/?a)\s*[。.!！]*\s*$", re.I)
SKIP_WORDS = re.compile(r"^\s*(?:跳过|不写|不填|不用|不用了|算了|先不写|不要|skip)\s*[。.!！]*\s*$", re.I)
YES_WORDS = re.compile(r"^\s*(?:对|是|好|好的|可以|没问题|对的|是的|ok|okay|yes|行)\s*[。.!！]*\s*$", re.I)

OPENING = "你好！我们一边聊一边把简历写好，预览会随时显示写好的部分。先说说，这份简历是用来求职，还是留学申请？"

ENTRY_SECTIONS = {
    "intern": {
        "name": "实习",
        "ask": "有实习经历吗？说说在哪家公司、做什么岗位、什么时候，都做了哪些事。",
        "recall": ["兼职、家教、帮老师或亲友做过的事也可以写。有类似的经历吗？",
                   "暑期社会实践、校内助理（比如助教、行政助理）也算。想起来了就说说，还是没有的话我们跳过这一栏。"],
    },
    "project": {
        "name": "项目",
        "ask": "做过什么项目吗？课程大作业、比赛、自己做的小程序都算。说说项目叫什么、你负责什么、怎么做的、结果怎样。",
        "recall": ["有没有哪门课的大作业或小组作业，是你出力比较多的？",
                   "参加过比赛，或者自己学着做过什么东西吗？还是没有的话我们跳过这一栏。"],
    },
    "campus": {
        "name": "校园经历",
        "ask": "在学校参加过社团、学生会、志愿者，或者当过班干部吗？说说是什么组织、什么职务、做了什么。",
        "recall": ["组织过活动、帮忙办过比赛，或者参加过志愿服务吗？",
                   "班级、宿舍或课程小组里，有没有你牵头做过的事？还是没有的话我们跳过这一栏。"],
    },
    "research": {
        "name": "科研经历",
        "ask": "有科研经历吗？比如跟老师做课题、毕业论文、暑期科研。说说课题是什么、你做了什么、用了什么方法、有什么结果。",
        "recall": ["课程里的调研报告、数据分析作业、毕业设计，有吗？",
                   "读过一些论文并做过总结，或者参加过学术比赛吗？还是没有的话我们跳过这一栏。"],
    },
}
LINE_SECTIONS = {
    "awards": {"name": "获奖", "ask": "获得过奖学金或者比赛奖项吗？一行写一个，最好带上年份。",
               "recall": ["学校的奖学金、优秀学生称号、比赛名次都算。有吗？"]},
    "activities": {"name": "课外活动", "ask": "课外活动呢？社团、学生会、志愿者、比赛都可以，一行写一项，说说做了什么。",
                   "recall": ["组织过活动、做过志愿服务，或者参加过兴趣社团吗？"]},
    "publications": {"name": "学术成果", "ask": "发表过论文，或者做过学术海报、会议报告吗？", "recall": []},
}
SKILL_GROUPS = (
    ("语言", "Languages", r"雅思|托福|ielts|toefl|gre|gmat|cet|四级|六级|专八|专四|英语|日语|韩语|法语|德语|西班牙语|普通话|粤语|"
                         r"english|japanese|mandarin|cantonese|french|german|korean|spanish"),
    ("证书", "Certificates", r"证书|资格|执照|cpa|acca|cfa|frm|计算机二级|计算机三级|教师资格|驾照|证$"),
    ("编程", "Programming", r"python|java(?!script)|javascript|typescript|c\+\+|c#|sql|matlab|r语言|^r$|golang|^go$|php|swift|"
                           r"kotlin|html|css|linux|git|pytorch|tensorflow|pandas|numpy|spring|flask|django|react|vue|node"),
    ("工具", "Tools", r"excel|word|ppt|powerpoint|office|photoshop|^ps$|illustrator|premiere|^pr$|after effects|^ae$|tableau|"
                     r"power ?bi|spss|stata|eviews|visio|figma|axure|cad|solidworks|xmind|notion|剪映|origin"),
)
SENTENCES = re.compile(r"[。；;！!？?\n]+")
CORRECTIONS = (
    ("title", r"(?:公司|单位|项目|组织|社团|课题|名称|标题)"),
    ("role", r"(?:职位|岗位|职务|角色|身份)"),
    ("date", r"(?:时间|日期)"),
    ("place", r"(?:地点|城市)"),
    ("school", r"(?:学校|大学)"),
    ("major", r"(?:专业)"),
    ("degree", r"(?:学位|学历)"),
)
CORRECTION = re.compile(r"^\s*(%s)\s*(?:是|为|改成|改为|应该是|叫|：|:)\s*(.+?)\s*[。.]?\s*$"
                        % "|".join("(?P<%s>%s)" % (key, pattern) for key, pattern in CORRECTIONS))
ADD_LINE = re.compile(r"^\s*(?:再)?(?:加一条|补一条|添加|补充)\s*[:：]?\s*(.+)$")
DROP_LINE = re.compile(r"^\s*(?:删掉|去掉|删除|不要)第\s*(\d+)\s*条")


def chip(label, value):
    return {"label": label, "value": value}


def has_ai():
    return bool(store.api_key()) or os.environ.get("V2_FAKE_AI") == "1"


# ====================================================================== messages

def _say(chat, text, **extra):
    chat["seq"] += 1
    message = {"id": chat["seq"], "role": "bot", "text": text}
    message.update({key: value for key, value in extra.items() if value})
    chat["messages"].append(message)
    return message


def _me(chat, text):
    chat["seq"] += 1
    chat["messages"].append({"id": chat["seq"], "role": "me", "text": text})


def opening():
    """The first message, before anything is saved."""
    return [{"id": 1, "role": "bot", "text": OPENING, "chips": [chip("求职", "job"), chip("留学申请", "study")]}]


def read_purpose(value, text):
    if value in ("job", "study"):
        return value
    study = re.search(r"留学|读研|硕士|博士|研究生|出国|申请学校|master|phd|msc|graduate|study", text or "", re.I)
    job = re.search(r"求职|工作|实习|找工|应聘|校招|job|intern|work", text or "", re.I)
    if study and not job:
        return "study"
    if job and not study:
        return "job"
    return ""


def begin(purpose, said):
    """A new CV made by talking: the first template of this purpose, then the questions in order."""
    study = purpose == "study"
    template = catalog.for_purpose(purpose)[0]
    doc = fields.new_cv(template, schools.DEFAULT_SCHOOL if study else "", "zh", not study)
    doc["flow"] = "chat"
    doc["chat"] = {"step": "purpose", "sub": "", "seq": 0, "messages": [], "recall": {}, "draft": None,
                   "revise": None, "edu_index": 0}
    _say(doc["chat"], OPENING, chips=[chip("求职", "job"), chip("留学申请", "study")])
    _me(doc["chat"], said)
    advance(doc, "好的，写一份留学申请的简历。" if study else "好的，写一份求职简历。")
    return doc


def state(doc):
    """What the page needs besides the messages: the template, and how its thumbnails are drawn."""
    template = catalog.get(doc["template"]) or catalog.for_purpose(doc["purpose"])[0]
    chat = doc.get("chat") or {}
    return {
        "purpose": doc["purpose"], "school": doc["school"] or schools.DEFAULT_SCHOOL, "lang": doc["lang"],
        "photo": bool(doc["photo"]), "template": template["id"], "template_name": template["name"],
        "templates": [{"id": item["id"], "name": item["name"]} for item in catalog.for_purpose(doc["purpose"])],
        "step": chat.get("step", ""), "done": chat.get("step") == "done",
    }


# ====================================================================== the script

def plan(doc):
    study = doc["purpose"] == "study"
    steps = (["school", "lang"] if study else []) + ["template", "name"]
    steps += [] if study else ["gender", "age"]
    steps += ["phone", "email", "city", "photo", "intent"] + (["track"] if study else [])
    steps += ["edu", "grades", "courses", "edu_more"]
    if study:
        steps += ["research", "publications", "intern", "activities", "awards", "skills"]
    else:
        steps += ["intern", "project", "campus", "awards", "skills", "summary"]
    return steps + ["done"]


def _school_name(doc):
    school = schools.get(doc["school"])
    return school["en"] if doc["lang"] == "en" else school["zh"]


def _question(doc, step):
    study = doc["purpose"] == "study"
    if step == "school":
        return "你现在在哪所大学？申请研究生的话，说本科学校。", [chip(item["zh"], item["id"]) for item in schools.SCHOOLS]
    if step == "lang":
        return "简历用英文还是中文写？出国申请一般用英文。", [chip("英文", "en"), chip("中文", "zh")]
    if step == "template":
        return "选一个模板，预览会马上换成它，之后也能随时换。", [chip("就用这个", "keep")]
    if step == "name":
        return "你的姓名是？", []
    if step == "gender":
        return "性别要写在简历上吗？", [chip("男", "男"), chip("女", "女"), chip("不写", "skip")]
    if step == "age":
        return "年龄要写吗？写个数字就行，比如“22”。", [chip("不写", "skip")]
    if step == "phone":
        return "手机号是多少？", [chip("跳过", "skip")]
    if step == "email":
        return "邮箱是多少？", [chip("跳过", "skip")]
    if step == "city":
        return "现在在哪个城市？", [chip("跳过", "skip")]
    if step == "photo":
        return "要放一张证件照吗？", [chip("上传照片", "upload"), chip("不放照片", "no")]
    if step == "intent":
        return ("想申请什么方向？比如“数据科学硕士”。" if study else "想找什么岗位？比如“数据分析实习生”。"), []
    if step == "track":
        return "申请的是授课型硕士，还是研究型（研究型硕士、博士）？", [chip("授课型硕士", "taught"), chip("研究型", "research")]
    if step == "edu":
        if doc["chat"].get("edu_index", 0) > 0:
            return "说说这段学历：学校、专业、学位和起止时间。", []
        if study:
            return ("在%s读什么专业？加上学位和起止时间，比如“数据科学 本科 2023.09-2027.06”。" % _school_name(doc)), []
        return "说说你的学历：学校、专业、学位和起止时间，比如“西交利物浦大学 信息管理 本科 2022.09-2026.06”。", []
    if step == "grades":
        return "成绩或排名要写吗？比如“GPA 3.6/4.0，专业前 20%”。", [chip("跳过", "skip")]
    if step == "courses":
        return "写几门主修课程吧，用顿号隔开。", [chip("跳过", "skip")]
    if step == "edu_more":
        return "还有别的学历吗？比如交换、第二学位。", [chip("没有了", "next"), chip("还有", "more")]
    if step in ENTRY_SECTIONS:
        return ENTRY_SECTIONS[step]["ask"], [chip("没有", "none")]
    if step in LINE_SECTIONS:
        return LINE_SECTIONS[step]["ask"], [chip("没有", "none")]
    if step == "skills":
        return "会哪些技能和语言？比如“Python、SQL、Excel；雅思 7.0；英语六级”。", [chip("跳过", "skip")]
    if step == "summary":
        return "最后，要不要我根据前面的内容帮你写一段自我评价？", [chip("帮我写", "write"), chip("自己写", "own"),
                                                       chip("不写了", "skip")]
    return "简历写好了！预览里是完整的简历，可以下载或打印。哪一段要改，点那段下面的“改这段”就行。", []


def ask(doc, step, before=""):
    chat = doc["chat"]
    chat["step"], chat["sub"], chat["draft"] = step, "ask", None
    text, chips = _question(doc, step)
    extra = {}
    if step == "template":
        extra["templates"] = True
    if step == "done":
        extra["links"] = ["pdf", "docx", "print"]
    return _say(chat, before + text, chips=chips, **extra)


def advance(doc, before=""):
    detour = doc["chat"].get("detour")
    if detour and doc["chat"]["step"] == detour["section"]:  # a section the student asked for: back to where they were
        doc["chat"]["detour"] = None
        return _resume(doc, detour["step"], detour["sub"], before)
    steps = plan(doc)
    current = doc["chat"]["step"]
    index = steps.index(current) + 1 if current in steps else 0
    return ask(doc, steps[min(index, len(steps) - 1)], before)


def _again(doc, text, chips=None):
    """Ask the same question again, worded for what went wrong."""
    chips = chips if chips is not None else _question(doc, doc["chat"]["step"])[1]
    return _say(doc["chat"], text, chips=chips)


# ====================================================================== one turn

def reply(doc, payload):
    """Take one answer (typed text, a chip, a template, or 改这段); returns (new messages, changed old messages)."""
    chat = doc["chat"]
    last = chat["seq"]
    touched = set()
    payload = payload if isinstance(payload, dict) else {}
    action = str(payload.get("action") or "text")
    value = str(payload.get("value") or "")[:80]
    text = str(payload.get("text") or "").strip()[:2000]
    label = str(payload.get("label") or "").strip()[:40]
    if action == "template":
        _choose_template(doc, value, touched)
    elif action == "revise":
        _start_revise(doc, value, touched)
    elif action == "chip" and value:
        _me(chat, label or value)
        _turn(doc, value, "", touched)
    elif text:
        _me(chat, text)
        _turn(doc, "", text, touched)
    chat["messages"] = chat["messages"][-MESSAGES_MAX:]
    new = [message for message in chat["messages"] if message["id"] > last]
    changed = [message for message in chat["messages"] if message["id"] in touched and message["id"] <= last]
    return new, changed


def _turn(doc, value, text, touched):
    from . import chat_tools  # the tools for requests typed at any point

    if doc["chat"].get("pending"):
        return chat_tools.on_pending(doc, value, text, touched)
    if value == "undo":
        return chat_tools.undo(doc, touched)
    if text and chat_tools.handle(doc, text, touched):
        return
    step = doc["chat"]["step"]
    handler = {
        "school": _on_school, "lang": _on_lang, "template": _on_template, "name": _on_name, "gender": _on_gender,
        "age": _on_age, "phone": _on_phone, "email": _on_email, "city": _on_city, "photo": _on_photo,
        "intent": _on_intent, "track": _on_track, "grades": _on_grades, "courses": _on_courses,
        "edu_more": _on_edu_more, "summary": _on_summary, "done": _on_done,
    }.get(step)
    if handler:
        handler(doc, value, text, touched)
    elif step == "edu" or step in ENTRY_SECTIONS or step in LINE_SECTIONS or step == "skills":
        _on_card_step(doc, value, text, touched)


# ---------------------------------------------------------------- the first questions

def _on_school(doc, value, text, touched):
    listed = {item["id"]: item for item in schools.SCHOOLS}
    school = listed.get(value) or (schools.find(text) if text else None)
    if school is None and text:
        name = re.sub(r"^(?:我在|在|我是|就读于|就读|目前在)\s*", "", text).strip(" 。.!！")
        if not name or len(name) > 40 or not re.search(r"[一-鿿A-Za-z]", name):
            return _again(doc, "说一下学校的名字就行，比如“西交利物浦大学”。")
        school = schools.custom(re.sub(r"(?:读书|上学|读本科|读大学)$", "", name).strip())
    if school is None:
        return _again(doc, "说一下学校的名字就行，比如“西交利物浦大学”。")
    doc["school"] = school["id"]
    fields.follow_school(doc)
    advance(doc, "好的，%s。" % school["zh"])


def _on_lang(doc, value, text, touched):
    lang = value if value in ("en", "zh") else ""
    if not lang and re.search(r"英|english", text, re.I):
        lang = "en"
    elif not lang and re.search(r"中|chinese", text, re.I):
        lang = "zh"
    if not lang:
        return _again(doc, "点“英文”或“中文”就行。")
    doc["lang"] = lang
    fields.follow_school(doc)
    note = "没有设置 AI 的话，经历请直接用英文说。" if lang == "en" and not has_ai() else ""
    advance(doc, ("好的，用英文写。" if lang == "en" else "好的，用中文写。") + note)


def _choose_template(doc, value, touched):
    chat = doc["chat"]
    template = catalog.get(value)
    if template is None or template["purpose"] != doc["purpose"]:
        _say(chat, "没找到这个模板，换一个试试。")
        return
    doc["template"] = template["id"]
    if chat["step"] == "template":  # the answer to “选一个模板”: the conversation goes on
        _me(chat, "用「%s」" % template["name"])
        advance(doc, "已换成「%s」。" % template["name"])
    # at any other point the new template shows in the preview only; the conversation stays where it is


def _on_template(doc, value, text, touched):
    if value == "keep" or YES_WORDS.match(text or "") or re.search(r"就用|这个|默认", text or ""):
        name = (catalog.get(doc["template"]) or {}).get("name", "")
        return advance(doc, "好的，用「%s」。" % name)
    _again(doc, "点一个模板，或者点“就用这个”。")


NAME_PREFIX = re.compile(r"^(?:我叫|我是|姓名是|名字是|叫我|我的名字是|我的名字叫|姓名\s*[:：]?)\s*")


def _on_name(doc, value, text, touched):
    name = NAME_PREFIX.sub("", text).strip(" 。.!！，,")
    if not name or len(name) > 30 or re.search(r"\d|@", name):
        return _again(doc, "这看起来不像名字，再说一次你的姓名？")
    doc["basics"]["name"] = name
    advance(doc, "你好，%s！" % name)


def _on_gender(doc, value, text, touched):
    choice = value or text
    if value == "skip" or SKIP_WORDS.match(text or ""):
        gender = ""
    elif re.search(r"女|female|\bf\b", choice, re.I):
        gender = "女"
    elif re.search(r"男|male|\bm\b", choice, re.I):
        gender = "男"
    else:
        return _again(doc, "点“男”“女”，或者“不写”。")
    doc["basics"]["gender"] = gender
    advance(doc)


def _on_age(doc, value, text, touched):
    if value == "skip" or SKIP_WORDS.match(text or ""):
        doc["basics"]["age"] = ""
        return advance(doc)
    number = re.fullmatch(r"\s*(\d{2})\s*(?:岁|周岁)?\s*", text or "")
    born = dates(text or "")
    if number and 14 <= int(number.group(1)) <= 70:
        doc["basics"]["age"] = number.group(1)
    elif born:
        doc["basics"]["age"] = born[0] + " 出生"
    else:
        return _again(doc, "写个数字就行，比如“22”；不想写就点“不写”。")
    advance(doc)


def _on_phone(doc, value, text, touched):
    if value == "skip" or SKIP_WORDS.match(text or ""):
        return advance(doc)
    found = importer.PHONE.search(text or "")
    if not found:
        return _again(doc, "手机号好像不太对，再输一次？")
    doc["basics"]["phone"] = found.group(0).strip()
    advance(doc)


def _on_email(doc, value, text, touched):
    if value == "skip" or SKIP_WORDS.match(text or ""):
        return advance(doc)
    found = importer.EMAIL.search(text or "")
    if not found:
        return _again(doc, "邮箱好像不太对，再输一次？")
    doc["basics"]["email"] = found.group(0)
    advance(doc)


def _on_city(doc, value, text, touched):
    if value == "skip" or SKIP_WORDS.match(text or ""):
        return advance(doc)
    city = re.sub(r"^(?:现在在|现在|在|住在|我在)\s*", "", text).strip(" 。.!！")
    if not city or len(city) > 24:
        return _again(doc, "说个城市名就行，比如“苏州”。")
    doc["basics"]["city"] = city
    advance(doc)


def _on_photo(doc, value, text, touched):
    if value == "photo_done":
        doc["photo"] = True
        return advance(doc, "照片放好了。")
    if value == "no" or NONE_WORDS.match(text or "") or SKIP_WORDS.match(text or ""):
        doc["photo"] = False
        return advance(doc, "好的，不放照片。")
    _again(doc, "点“上传照片”选一张照片，或者点“不放照片”。")


def _on_intent(doc, value, text, touched):
    intent = re.sub(r"^(?:我)?(?:想找|想做|想申请|想读|申请|目标是|求职意向是)\s*", "", text).strip(" 。.!！")
    if not intent or len(intent) > 60:
        return _again(doc, "简单说个方向就行，比如“数据分析实习生”或“数据科学硕士”。")
    doc["basics"]["intent"] = intent
    advance(doc, "明白，%s。" % intent)


def _on_track(doc, value, text, touched):
    track = value if value in ("taught", "research") else ""
    if not track and re.search(r"研究|博士|phd|mphil|research", text, re.I):
        track = "research"
    elif not track and re.search(r"授课|taught|一年|硕士", text, re.I):
        track = "taught"
    if not track:
        return _again(doc, "点“授课型硕士”或“研究型”就行。")
    doc["study_track"] = track
    advance(doc)


def _on_grades(doc, value, text, touched):
    if value == "skip" or SKIP_WORDS.match(text or "") or NONE_WORDS.match(text or ""):
        return advance(doc)
    grade = re.sub(r"(?i)^\s*(?:gpa|绩点|均分|成绩)\s*[:：是]?\s*", "", text).strip(" 。.")
    entry = _edu_entry(doc)
    if entry is not None and grade:
        entry["gpa"] = grade[:fields.SHORT_MAX]
    advance(doc, "记下了。")


def _on_courses(doc, value, text, touched):
    if value == "skip" or SKIP_WORDS.match(text or "") or NONE_WORDS.match(text or ""):
        return advance(doc)
    courses = re.sub(r"^(?:主修课程|课程)\s*[:：有是]?\s*", "", text)
    joiner = ", " if doc["lang"] == "en" else "、"
    courses = joiner.join(part.strip() for part in re.split(r"[、，,；;/\n]+", courses) if part.strip())
    entry = _edu_entry(doc)
    if entry is not None and courses:
        entry["courses"] = courses[:fields.SHORT_MAX]
    advance(doc, "记下了。")


def _edu_entry(doc):
    education = doc["sections"].get("education") or []
    index = doc["chat"].get("edu_index", 0)
    return education[index] if 0 <= index < len(education) else None


def _on_edu_more(doc, value, text, touched):
    chat = doc["chat"]
    if value == "next" or NONE_WORDS.match(text or "") or SKIP_WORDS.match(text or ""):
        return advance(doc)
    education = doc["sections"].get("education") or []
    if len(education) >= EDU_MAX:
        return advance(doc, "学历先写到这里。")
    chat["edu_index"] = len(education)
    if value == "more":
        return ask(doc, "edu")
    chat["step"], chat["sub"] = "edu", "ask"
    _on_card_step(doc, "", text, touched)


def _on_done(doc, value, text, touched):
    _say(doc["chat"], "想改哪一段，点那段下面的“改这段”就行；也可以换个模板，或者直接下载。", links=["pdf", "docx", "print"])


# ---------------------------------------------------------------- the steps that end in a card (对 / 改一下 / 不要了)

CARD_CHIPS = [chip("对，写进简历", "ok"), chip("改一下", "fix"), chip("不要了", "drop")]


def _name_of(step):
    if step == "edu":
        return "学历"
    if step == "skills":
        return "技能"
    return (ENTRY_SECTIONS.get(step) or LINE_SECTIONS.get(step) or {}).get("name", "经历")


def _on_card_step(doc, value, text, touched):
    chat = doc["chat"]
    step, sub = chat["step"], chat["sub"]
    if sub in ("ask", "more"):
        if value in ("next",) or (sub == "more" and (NONE_WORDS.match(text or "") or SKIP_WORDS.match(text or ""))):
            return advance(doc)
        if value in ("none", "skip") or NONE_WORDS.match(text or "") or SKIP_WORDS.match(text or ""):
            return _on_none(doc, step)
        if value == "remember":
            return _say(chat, "好，说说看。", chips=[chip("确实没有", "none")])
        if value == "more":
            chat["sub"] = "ask"
            return _say(chat, "说说下一段%s吧。" % _name_of(step))
        if text:
            return _draft(doc, step, text, touched)
        return _again(doc, "直接打字告诉我就行。")
    if sub == "follow":
        draft = chat["draft"] or {}
        if value in ("none", "skip") or NONE_WORDS.match(text or "") or SKIP_WORDS.match(text or ""):
            return _show(doc, step, draft.get("source", ""), draft.get("card"), asked=True, touched=touched,
                         answer="", asked_for=draft.get("asked_for", ""))
        return _show(doc, step, draft.get("source", ""), draft.get("card"), asked=True, touched=touched,
                     answer=text, asked_for=draft.get("asked_for", ""))
    if sub == "confirm":
        if value == "ok" or YES_WORDS.match(text or ""):
            return _save(doc, step, touched)
        if value == "drop":
            return _drop(doc, step, touched)
        if value == "fix":
            chat["sub"] = "fix"
            return _say(chat, "哪里要改？直接告诉我，比如“时间是 2024.07-2024.09”或“加一条：……”。")
        if text:
            return _fix(doc, step, text, touched)
        return _again(doc, "点“对，写进简历”，或者告诉我哪里要改。", chips=CARD_CHIPS)
    if sub == "fix":
        if YES_WORDS.match(text or "") and _last_card(chat) is not None:  # “对” after 改一下: nothing to change
            return _drop(doc, step, touched) if chat.get("revise") else _save(doc, step, touched)
        if text:
            return _fix(doc, step, text, touched)
        if value == "drop":
            return _drop(doc, step, touched)
        return _say(chat, "直接打字告诉我哪里要改就行。")
    return _again(doc, "直接打字告诉我就行。")


def _on_none(doc, step):
    chat = doc["chat"]
    prompts = (ENTRY_SECTIONS.get(step) or LINE_SECTIONS.get(step) or {}).get("recall", [])
    used = chat["recall"].get(step, 0)
    if step != "edu" and used < len(prompts):
        chat["recall"][step] = used + 1
        chat["sub"] = "ask"
        return _say(chat, prompts[used], chips=[chip("想起来了", "remember"), chip("确实没有", "none")])
    if step == "edu":
        return advance(doc)
    return advance(doc, "好的，这一栏先空着。")


def _draft(doc, step, text, touched):
    _show(doc, step, text, None, asked=False, touched=touched)


def _fix(doc, step, text, touched):
    chat = doc["chat"]
    draft = chat["draft"] or {}
    _show(doc, step, draft.get("source", ""), draft.get("card"), asked=True, touched=touched, correction=text)


def _show(doc, step, source, previous, asked, touched, answer="", correction="", asked_for=""):
    """Make (or remake) the card for this step, ask one follow-up if something key is missing, else show it."""
    chat = doc["chat"]
    if answer:
        source = (source + "\n" + answer).strip()
    if step == "edu":
        card, follow, note = _edu_card(doc, source, previous, correction)
    elif step in ENTRY_SECTIONS:
        card, follow, note = _entry_card(doc, step, source, previous, correction, asked, asked_for, answer)
    elif step in LINE_SECTIONS:
        card, follow, note = _lines_card(doc, step, source, previous, correction)
    else:
        card, follow, note = _skills_card(doc, source, previous, correction)
    if previous is not None:
        _retire(chat, touched)
    chat["draft"] = {"source": source if not correction else (source + "\n（修改）" + correction).strip(),
                     "card": card, "asked_for": follow[1] if follow else ""}
    if follow and not asked:
        chat["sub"] = "follow"
        chat["draft"]["card"] = card
        return _say(chat, follow[0], chips=[chip("不知道", "none")])
    chat["sub"] = "confirm"
    intro = note or ("帮你整理成这样，对吗？" if card.get("how") == "ai" else "我按你的原话记下了，对吗？")
    _say(chat, intro, card=card, chips=CARD_CHIPS)


def _retire(chat, touched):
    """The card shown before a correction stays in the conversation, greyed out."""
    for message in reversed(chat["messages"]):
        card = message.get("card")
        if card and card.get("state") == "draft":
            card["state"] = "old"
            touched.add(message["id"])
            break


def _last_card(chat):
    for message in reversed(chat["messages"]):
        card = message.get("card")
        if card and card.get("state") == "draft":
            return message
    return None


def _save(doc, step, touched):
    chat = doc["chat"]
    message = _last_card(chat)
    if message is None:
        return _again(doc, "这一段找不到了，再说一次吧。")
    card = message["card"]
    revise = chat.get("revise")
    sections = doc["sections"]
    index = revise["index"] if revise else None
    if card["kind"] == "entry":
        entry = {key: str(card.get(key, ""))[:fields.SHORT_MAX] for key in ("title", "role", "start", "end", "place")}
        entry["text"] = "\n".join(card.get("lines", []))[:fields.LONG_MAX]
        rows = sections.setdefault(step, [])
        if index is not None and 0 <= index < len(rows):
            rows[index] = entry
        elif len(rows) < fields.ENTRIES_MAX:
            rows.append(entry)
            index = len(rows) - 1
    elif card["kind"] == "education":
        row = {key: str(card.get(key, ""))[:fields.SHORT_MAX] for key in ("school", "major", "degree", "start", "end")}
        rows = sections.setdefault("education", [])
        if index is None:
            index = chat.get("edu_index", 0)
        if 0 <= index < len(rows):
            row.update({key: rows[index].get(key, "") for key in ("gpa", "courses")})
            rows[index] = row
        else:
            rows.append(dict(fields.empty_entry("education"), **row))
            index = len(rows) - 1
        chat["edu_index"] = index
    elif card["kind"] == "list":
        sections[step] = "\n".join(card.get("lines", []))[:fields.LONG_MAX]
        index = 0
    elif card["kind"] == "pairs":
        joiner = ": " if doc["lang"] == "en" else "："
        sections["skills"] = "\n".join(joiner.join(pair) if pair[0] else pair[1] for pair in card.get("pairs", []))
        index = 0
    else:
        sections["summary"] = str(card.get("text", ""))[:fields.LONG_MAX]
        index = 0
    card["state"], card["ref"] = "saved", index
    touched.add(message["id"])
    chat["draft"] = None
    if revise:
        return _finish_revise(doc, touched)
    if card["kind"] == "entry":
        chat["sub"] = "more"
        return _say(chat, "写好了，预览已经更新。还有别的%s吗？" % _name_of(step), chips=[chip("还有", "more"), chip("没有了", "next")])
    advance(doc, "写好了，预览已经更新。")


def _drop(doc, step, touched):
    chat = doc["chat"]
    message = _last_card(chat)
    if message is not None:
        message["card"]["state"] = "dropped"
        touched.add(message["id"])
    chat["draft"] = None
    if chat.get("revise"):
        return _finish_revise(doc, touched, "好的，这段保持原样。")
    if step in ENTRY_SECTIONS:
        chat["sub"] = "more"
        return _say(chat, "好的，这段不写了。还有别的%s吗？" % _name_of(step), chips=[chip("还有", "more"), chip("没有了", "next")])
    advance(doc, "好的，这一栏先空着。")


# ---------------------------------------------------------------- 改这段: go back to a card already written

def _start_revise(doc, value, touched):
    chat = doc["chat"]
    if chat["sub"] in ("follow", "confirm", "fix") and not chat.get("revise"):
        _say(chat, "先把正在写的这一段确认完，再改前面的。")
        return
    try:
        target = int(value)
    except ValueError:
        target = -1
    message = next((item for item in chat["messages"] if item["id"] == target and (item.get("card") or {}).get("state") == "saved"), None)
    if message is None:
        _say(chat, "这一段找不到了，刷新页面再试试。")
        return
    card = message["card"]
    _me(chat, "改这段：%s" % (card.get("title") or card.get("school") or _name_of(card["step"])))
    chat["revise"] = {"message": message["id"], "index": card.get("ref"), "step": chat["step"], "sub": chat["sub"]}
    fresh = dict(card, state="draft")
    fresh.pop("ref", None)
    chat["step"], chat["sub"] = card["step"], "fix"
    chat["draft"] = {"source": card.get("source", ""), "card": fresh, "asked_for": ""}
    card["state"] = "revising"
    touched.add(message["id"])
    _say(chat, "这段要怎么改？直接告诉我，比如“时间是 2024.07-2024.09”或“加一条：……”。", card=fresh,
         chips=[chip("不改了", "drop")])


def _finish_revise(doc, touched, before="改好了，预览已经更新。"):
    chat = doc["chat"]
    revise = chat.pop("revise", None) or {}
    chat["revise"] = None
    old = next((item for item in chat["messages"] if item["id"] == revise.get("message")), None)
    if old is not None and old.get("card", {}).get("state") == "revising":
        old["card"]["state"] = "saved" if before.startswith("好的") else "replaced"
        touched.add(old["id"])
    return _resume(doc, revise.get("step", "done"), revise.get("sub", "ask"), before)


def _resume(doc, step, sub, before):
    """Back to the question the conversation was at before a revision or a detour."""
    chat = doc["chat"]
    if step in ENTRY_SECTIONS and sub == "more":
        chat["step"], chat["sub"], chat["draft"] = step, "more", None
        return _say(chat, before + "还有别的%s吗？" % _name_of(step), chips=[chip("还有", "more"), chip("没有了", "next")])
    if step == "done":  # the CV was finished already: no need to say it all again
        chat["step"], chat["sub"], chat["draft"] = "done", "ask", None
        return _say(chat, before + "还有要改的，直接告诉我。", links=["pdf", "docx", "print"])
    ask(doc, step, before)


# ---------------------------------------------------------------- cards

def _date_text(card):
    return " – ".join(part for part in (card.get("start", ""), card.get("end", "")) if part)


def _entry_card(doc, step, source, previous, correction, asked, asked_for, answer):
    """(card, (question, what it asks for) or None, note) for a piece of experience."""
    note = ""
    entry, ask_text, how = None, "", "words"
    if has_ai():
        try:
            entry, ask_text = _ai_entry(doc, step, source, previous, correction, asked)
            how = "ai"
        except ai.PolishError as error:
            note = ("AI 的 Key 好像不对，我先按你的原话记下，对吗？" if error.needs_key
                    else "AI 暂时没整理好，我先按你的原话记下，对吗？")
    if entry is None:
        entry = _words_entry(source, previous, correction, asked_for, answer)
        if not asked and not entry["start"]:
            ask_text = "这段经历大概是什么时候？比如“2024.07-2024.09”。"
            asked_for = "dates"
    section = fields.all_sections()[step]
    card = {"kind": "entry", "step": step, "section": section["title"], "title_label": section.get("title_label", "名称"),
            "role_label": section.get("role_label", "角色"), "state": "draft", "how": how, "source": source}
    card.update({key: entry.get(key, "") for key in ("title", "role", "start", "end", "place")})
    card["date"] = _date_text(card)
    card["lines"] = entry.get("lines", [])
    follow = (ask_text, asked_for or "more") if ask_text and not asked else None
    return card, follow, note


def _words_entry(source, previous=None, correction="", asked_for="", answer=""):
    """The student's own words as an entry (no AI): a short first line is the heading; sentences become lines."""
    if previous is not None and (correction or asked_for):
        entry = {key: previous.get(key, "") for key in ("title", "role", "start", "end", "place")}
        entry["lines"] = list(previous.get("lines", []))
        if correction:
            _apply_correction(entry, correction)
        elif asked_for == "dates" and answer:
            found = dates(answer)
            if found:
                entry["start"], entry["end"] = found
        elif answer:
            entry["lines"] = (entry["lines"] + _sentences(answer))[:LINES_MAX]
        return entry
    entry = {key: "" for key in ("title", "role", "start", "end", "place")}
    rows = [line.strip() for line in importer.tidy(source).split("\n") if line.strip()]
    body = rows
    if rows and importer._width(rows[0]) <= 36 and not re.search(r"[，,。；;]", rows[0]) and len(rows) > 1:
        entry.update(importer._header([rows[0]]))
        body = rows[1:]
    found = dates(source) if not entry["start"] or not entry["end"] else None
    if found and (not entry["start"] or entry["start"] == found[0]):
        entry["start"], entry["end"] = found
    lines = []
    for row in body:
        lines += _sentences(row.lstrip("• "))
    entry["lines"] = lines[:LINES_MAX]
    return entry


def _sentences(text):
    pieces = []
    for piece in SENTENCES.split(str(text or "")):
        piece = piece.strip(" ，,、")
        found = importer.find_dates(piece)
        if piece and not (found and importer._width(piece) <= 16):  # a bare date is not a line
            pieces.append(piece)
    return pieces


def _apply_correction(entry, text):
    """A correction in words: “公司是……”“时间是……”“加一条：……”“删掉第 2 条”; anything else is added as a line."""
    for part in re.split(r"[；;\n]+", text):
        part = part.strip()
        if not part:
            continue
        matched = CORRECTION.match(part)
        added, dropped = ADD_LINE.match(part), DROP_LINE.match(part)
        if matched:
            key = next(name for name in ("title", "role", "date", "place", "school", "major", "degree") if matched.group(name))
            value = matched.group(len(CORRECTIONS) + 2).strip()
            if key == "date":
                found = dates(value)
                if found:
                    entry["start"], entry["end"] = found
            elif key in entry:
                entry[key] = value
            elif key == "school" and "title" in entry:
                entry["title"] = value
        elif added:
            entry.setdefault("lines", []).append(added.group(1).strip())
        elif dropped and "lines" in entry:
            number = int(dropped.group(1)) - 1
            if 0 <= number < len(entry["lines"]):
                entry["lines"].pop(number)
        elif dates(part) and importer._width(part) <= 24 and "start" in entry:
            entry["start"], entry["end"] = dates(part)
        elif "lines" in entry:
            entry["lines"] = (entry["lines"] + _sentences(part))[:LINES_MAX]


def _ai_entry(doc, step, source, previous, correction, asked):
    """(entry, follow-up question) from the model, checked: nothing the student did not say."""
    section = fields.all_sections()[step]
    if os.environ.get("V2_FAKE_AI") == "1":
        words = _words_entry(source, previous, correction)
        words["lines"] = [("[AI] " if doc["lang"] == "en" else "【AI】") + line.lstrip("【AI】[AI] ") for line in words["lines"]]
        ask_text = "" if (asked or words["start"]) else "这段经历大概是什么时候？比如“2024.07-2024.09”。"
        return words, ask_text
    question = {
        "栏目": section["title"],
        "简历语言": "英文" if doc["lang"] == "en" else "中文",
        "求职意向或申请方向": doc["basics"].get("intent", ""),
        "学生的原话": source,
        "上一次整理的结果": {key: previous.get(key) for key in ("title", "role", "start", "end", "place", "lines")}
        if previous else "",
        "学生的修改意见": correction,
        "已经追问过": bool(asked),
    }
    answer = ai.chat_json(system_prompt("chat_entry.md"), question, timeout=60)
    entry = {key: str(answer.get(key) or "").strip()[:fields.SHORT_MAX] for key in ("title", "role", "start", "end", "place")}
    entry["lines"] = [str(item).strip().lstrip("-*•·●▪").strip() for item in (answer.get("lines") or []) if str(item).strip()]
    entry["lines"] = entry["lines"][:LINES_MAX]
    said = " ".join([source, correction] + ([str(previous.get(key, "")) for key in ("title", "role", "start", "end", "place")]
                                           + list(previous.get("lines", [])) if previous else []))
    _check(entry, said)
    ask_text = str(answer.get("ask") or "").strip()
    return entry, ("" if asked else ask_text[:200])


def _numbers(text):
    return {number.lstrip("0") or "0" for number in re.findall(r"\d+", str(text or ""))}


def _check(entry, said):
    """Nothing the student did not say: no new numbers, no inflated words; dates only from what was said."""
    if not entry["lines"]:
        raise ai.PolishError("AI 没整理出要点。")
    allowed = _numbers(said)
    joined = " ".join(entry["lines"] + [entry["title"], entry["role"], entry["place"]])
    if _numbers(joined) - allowed:
        raise ai.PolishError("AI 的整理里出现了你没说过的数字。")
    lowered = joined.lower()
    if any(word in lowered and word not in said.lower() for word in ai.STRONG_WORDS):
        raise ai.PolishError("AI 的整理用了夸大的词。")
    for key in ("start", "end"):
        if _numbers(entry[key]) - allowed:
            entry[key] = ""


def _edu_card(doc, source, previous, correction):
    edu = {key: "" for key in ("school", "major", "degree", "start", "end")}
    if previous:
        edu.update({key: previous.get(key, "") for key in edu})
    if correction:
        _apply_correction(edu, correction)
        text = correction
    else:
        text = source
    text = re.sub(r"^(?:我|目前|现在)?(?:在|就读于|是)\s*", "", importer.tidy(text))
    sentence = bool(re.search(r"[，。；我]|读", text)) and not CORRECTION.match(correction or "")
    real_ai = bool(store.api_key()) and os.environ.get("V2_FAKE_AI") != "1"
    entries, _rest = importer.parse_education([text])
    found = entries[0] if entries and not (sentence and real_ai) else {}
    for key in edu:
        if found.get(key) and (not edu[key] or not correction or not CORRECTION.match(correction)):
            edu[key] = found[key]
    _split_degree(edu)
    if doc["purpose"] == "study" and not edu["school"] and doc["chat"].get("edu_index", 0) == 0:
        edu["school"] = _school_name(doc)
    how = "words"
    if (sentence or not edu["school"] or not edu["major"]) and real_ai:
        try:
            answer = ai.chat_json(EDU_SYSTEM, {"学生的原话": source, "学生的修改意见": correction}, timeout=30)
            for key in edu:
                value = str(answer.get(key) or "").strip()
                if value and not edu[key] and not (_numbers(value) - _numbers(source + " " + correction)):
                    edu[key] = value[:fields.SHORT_MAX]
            how = "ai"
        except ai.PolishError:
            pass
    card = {"kind": "education", "step": "edu", "section": "教育经历", "state": "draft", "how": how, "source": source}
    card.update(edu)
    card["date"] = _date_text(card)
    return card, None, ""


EDU_SYSTEM = ("从学生的话里提取一段教育经历，只用原话里的信息，不要补充。school 是学校，major 是专业，degree 是学位或学历"
              "（本科、硕士等），start 和 end 是起止时间，写成“2023.09”这样的年月，只有年份就写年份。"
              "只输出 JSON：{\"school\": \"\", \"major\": \"\", \"degree\": \"\", \"start\": \"\", \"end\": \"\"}")


def _split_items(text):
    items = []
    for row in re.split(r"[\n；;]+", str(text or "")):
        row = re.sub(r"^\s*(?:[-*•·●▪]+|\(?\d{1,2}[.、)）](?!\d))\s*", "", row).strip()  # bullets and “1.”, not a year
        if row and not NONE_WORDS.match(row):
            items.append(row)
    return items


def _month(year, month):
    return "%s.%02d" % (year, int(month))


def dates(text):
    """(start, end) from what was said: “2024.07-2024.09”, “2025年7月到9月”, “2024年6月至今”; or None."""
    text = str(text or "")
    same_year = re.search(r"((?:19|20)\d{2})\s*[年./-]\s*(\d{1,2})\s*月?\s*(?:-|–|—|~|～|至|到)\s*(\d{1,2})\s*月(?!\d)", text)
    if same_year:
        year, first, last = same_year.groups()
        return _month(year, first), _month(year, last)
    found = importer.find_dates(text)
    if not found:
        return None
    start, end = (re.sub(r"((?:19|20)\d{2})\s*[年./-]\s*(\d{1,2})\s*月?$", lambda m: _month(m.group(1), m.group(2)), part.strip())
                  for part in found[:2])
    if end in ("今", "现在", "目前"):  # “2024年6月至今”: 至 joined the two dates
        end = "至今"
    return start, end


DEGREE_WORD = re.compile(r"^(.*?)[\s,，·]+(BSc|BA|BEng|BBA|LLB|MSc|MA|MEng|MBA|MPhil|PhD|Bachelor|Master|本科|学士|硕士|博士)\.?$|"
                         r"^(BSc|BA|BEng|BBA|LLB|MSc|MA|MEng|MBA|MPhil|PhD)\.?\s+(?:in\s+)?(.+)$", re.I)


def _split_degree(edu):
    """“Applied Mathematics BSc” or “BSc Applied Mathematics” in the major: the degree goes into its own field."""
    if edu.get("degree") or not edu.get("major"):
        return
    match = DEGREE_WORD.match(edu["major"].strip())
    if match and match.group(1) is not None:
        edu["major"], edu["degree"] = match.group(1).strip(), match.group(2)
    elif match:
        edu["degree"], edu["major"] = match.group(3), match.group(4).strip()


def _lines_card(doc, step, source, previous, correction):
    lines = list(previous.get("lines", [])) if previous else _split_items(source)
    how = "words"
    if previous and correction:
        holder = {"lines": lines}
        if ADD_LINE.match(correction) or DROP_LINE.match(correction):
            _apply_correction(holder, correction)
            lines = holder["lines"]
        else:
            lines = _split_items(correction)
    if step == "activities" and has_ai() and lines and not (previous and correction and lines == previous.get("lines")):
        try:
            lines = ai.polish("\n".join(lines), lang=doc["lang"], section="课外活动", target=doc["basics"].get("intent", ""))
            how = "ai"
        except ai.PolishError:
            pass
    card = {"kind": "list", "step": step, "section": fields.all_sections()[step]["title"], "state": "draft", "how": how,
            "source": source, "lines": lines[:12]}
    return card, None, ""


def skill_pairs(text, english=False):
    """“Python、SQL；雅思 7.0；英语六级” -> [["编程", "Python、SQL"], ["语言", "雅思 7.0、英语六级"]]; nothing is added."""
    joiner = ", " if english else "、"
    groups, labelled, other = {}, [], []
    for group in re.split(r"[\n；;。]+", str(text or "")):
        group = group.strip()
        if not group or NONE_WORDS.match(group):
            continue
        if re.search(r"[:：]", group):
            label, value = re.split(r"[:：]", group, maxsplit=1)
            labelled.append([label.strip(), value.strip()])
            continue
        for item in re.split(r"[、，,/]+|\s{2,}", group):
            item = item.strip(" 。.")
            if not item:
                continue
            label = next(((en if english else zh) for zh, en, pattern in SKILL_GROUPS if re.search(pattern, item, re.I)), None)
            if label:
                groups.setdefault(label, []).append(item)
            else:
                other.append(item)
    pairs = labelled + [[label, joiner.join(items)] for label, items in groups.items()]
    if other:
        pairs.append(["Skills" if english else "技能", joiner.join(other)])
    return pairs


def _skills_card(doc, source, previous, correction):
    text = correction if previous and correction else source
    pairs = skill_pairs(text, english=doc["lang"] == "en")
    if previous and correction and ADD_LINE.match(correction):
        pairs = list(previous.get("pairs", [])) + skill_pairs(ADD_LINE.match(correction).group(1), doc["lang"] == "en")
    card = {"kind": "pairs", "step": "skills", "section": fields.all_sections()["skills"]["title"], "state": "draft",
            "how": "words", "source": source, "pairs": pairs}
    return card, None, ""


# ---------------------------------------------------------------- 自我评价 (job CVs)

def _on_summary(doc, value, text, touched):
    chat = doc["chat"]
    sub = chat["sub"]
    if sub == "confirm":
        if value == "ok" or YES_WORDS.match(text or ""):
            return _save(doc, "summary", touched)
        if value == "drop":
            return _drop(doc, "summary", touched)
        if value == "fix":
            chat["sub"] = "fix"
            return _say(chat, "哪里要改？直接告诉我。")
        if text:
            return _summary_card(doc, touched, correction=text)
    if sub == "fix" and text:
        return _summary_card(doc, touched, correction=text)
    if sub == "own":
        if text:
            return _summary_card(doc, touched, own=text)
        return _say(chat, "直接写一两句就行。")
    if value == "skip" or SKIP_WORDS.match(text or "") or NONE_WORDS.match(text or ""):
        return advance(doc)
    if value == "own":
        chat["sub"] = "own"
        return _say(chat, "好，写一两句介绍自己的话，我放进简历。")
    if value == "write" or YES_WORDS.match(text or "") or "帮" in (text or ""):
        if not has_ai():
            chat["sub"] = "own"
            return _say(chat, "还没有设置 AI，没法帮你写。你可以直接写一两句，我放进简历。", chips=[chip("不写了", "skip")])
        return _summary_card(doc, touched)
    if text:
        return _summary_card(doc, touched, own=text)
    _again(doc, "点“帮我写”“自己写”，或者“不写了”。")


def cv_text(doc):
    """The written CV without the basics: what the summary may draw on."""
    view = fields.to_view(doc)
    parts = []
    for section in view["sections"]:
        if section["key"] == "summary":
            continue
        parts.append(section["title"])
        for entry in section.get("entries", []):
            parts.append(" ".join(item for item in (entry["title"], entry["role"], entry["date"]) if item))
            parts += entry.get("bullets", [])
        parts += [" ".join(pair) for pair in section.get("pairs", [])] + section.get("lines", [])
    return "\n".join(parts)


def _summary_card(doc, touched, correction="", own=""):
    chat = doc["chat"]
    previous = (chat.get("draft") or {}).get("card")
    how, note = "words", ""
    if own:
        text = own.strip()
    elif os.environ.get("V2_FAKE_AI") == "1":
        text = "【AI】" + ("对%s有兴趣，" % doc["basics"].get("intent", "这个方向") if not correction else correction)
        how = "ai"
    else:
        content = cv_text(doc)
        try:
            answer = ai.chat_json(system_prompt("chat_summary.md"), {
                "求职意向": doc["basics"].get("intent", ""), "简历语言": "英文" if doc["lang"] == "en" else "中文",
                "简历内容": content, "上一次的草稿": (previous or {}).get("text", ""), "学生的修改意见": correction}, timeout=45)
            text = str(answer.get("text") or "").strip()[:600]
            if not text or _numbers(text) - _numbers(content + " " + correction):
                raise ai.PolishError("AI 写的自我评价里有简历上没有的数字。")
            if any(word in text.lower() and word not in content.lower() for word in ai.STRONG_WORDS):
                raise ai.PolishError("AI 写的自我评价用了夸大的词。")
            how = "ai"
        except ai.PolishError:
            chat["sub"] = "own"
            return _say(chat, "AI 这次没写好。你可以直接写一两句，我放进简历。", chips=[chip("不写了", "skip")])
    if previous is not None:
        _retire(chat, touched)
    card = {"kind": "text", "step": "summary", "section": "自我评价", "state": "draft", "how": how, "source": own or "",
            "text": text}
    chat["draft"] = {"source": own or "", "card": card, "asked_for": ""}
    chat["sub"] = "confirm"
    _say(chat, note or ("帮你写成这样，对吗？" if how == "ai" else "这样放进简历，对吗？"), card=card, chips=CARD_CHIPS)


def system_prompt(name):
    return (RULES / name).read_text(encoding="utf-8")
