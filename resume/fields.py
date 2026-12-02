"""填写页：每种用途要填哪些栏目，以及怎么把填的内容排成简历。

栏目的种类（kind）：
- education：学校、专业、学历、起止时间、GPA、主修课程；
- entries：名称、角色、起止时间、地点、内容（一行一条）；
- lines：一行一项（获奖、学术成果、课外活动）；
- pairs：一行一项“标签：内容”（技能）；
- text：一段话（自我评价）。
"""

import copy
import time

from . import schools, store

ENTRY_FIELDS = ("title", "role", "start", "end", "place", "text")
EDU_FIELDS = ("school", "major", "degree", "start", "end", "gpa", "courses")
BASIC_FIELDS = ("name", "intent", "phone", "email", "city", "gender", "age")  # 性别、年龄只用在求职简历
SHORT_MAX = 120
LONG_MAX = 3000
ENTRIES_MAX = 12

SECTIONS = {
    "job": [
        {"key": "education", "title": "教育经历", "title_en": "Education", "kind": "education"},
        {"key": "intern", "title": "实习经历", "title_en": "Internships", "kind": "entries",
         "title_label": "公司", "role_label": "职位"},
        {"key": "project", "title": "项目经历", "title_en": "Projects", "kind": "entries",
         "title_label": "项目名称", "role_label": "你的角色"},
        {"key": "campus", "title": "校园经历", "title_en": "Campus Activities", "kind": "entries",
         "title_label": "组织", "role_label": "职务"},
        {"key": "skills", "title": "技能证书", "title_en": "Skills", "kind": "pairs"},
        {"key": "awards", "title": "获奖荣誉", "title_en": "Awards", "kind": "lines"},
        {"key": "summary", "title": "自我评价", "title_en": "Summary", "kind": "text"},
    ],
    "study": [
        {"key": "education", "title": "教育经历", "title_en": "Education", "kind": "education"},
        {"key": "research", "title": "科研经历", "title_en": "Research Experience", "kind": "entries",
         "title_label": "项目或课题", "role_label": "你的角色"},
        {"key": "publications", "title": "学术成果", "title_en": "Publications and Presentations", "kind": "lines"},
        {"key": "intern", "title": "实习经历", "title_en": "Professional Experience", "kind": "entries",
         "title_label": "公司", "role_label": "职位"},
        {"key": "awards", "title": "获奖荣誉", "title_en": "Honours and Awards", "kind": "lines"},
        {"key": "skills", "title": "技能与语言", "title_en": "Skills and Languages", "kind": "pairs"},
        {"key": "activities", "title": "课外活动", "title_en": "Activities", "kind": "lines"},
    ],
}
LIST_KINDS = ("education", "entries")


def all_sections():
    """Every section of both purposes, once each (a CV keeps all of them when its purpose changes)."""
    seen = {}
    for sections in SECTIONS.values():
        for section in sections:
            seen.setdefault(section["key"], section)
    return seen


def empty_entry(kind):
    return {key: "" for key in (EDU_FIELDS if kind == "education" else ENTRY_FIELDS)}


def new_cv(template, school_id, lang, photo):
    sections = {}
    for key, section in all_sections().items():
        sections[key] = [] if section["kind"] in LIST_KINDS else ""
    sections["education"] = [empty_entry("education")]
    study = template["purpose"] == "study"
    doc = {
        "id": store.new_id(),
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "template": template["id"],
        "purpose": template["purpose"],
        "school": school_id if study else "",
        "lang": lang if study else "zh",
        "photo": bool(photo),
        "flow": "create",
        "study_track": "taught",
        "basics": {key: "" for key in BASIC_FIELDS},
        "sections": sections,
    }
    follow_school(doc)
    return doc


def follow_school(doc):
    """A study CV already names its school (the template header shows it), so the first education
    entry is filled in with that school. A school the student typed in themselves is left alone."""
    if doc.get("purpose") != "study":
        return
    school = schools.get(doc.get("school"))
    name = school["en"] if doc.get("lang") == "en" else school["zh"]
    known = {item[key] for item in schools.SCHOOLS for key in ("zh", "en")}
    education = doc["sections"].get("education")
    if not isinstance(education, list):
        education = doc["sections"]["education"] = []
    if not education:
        education.append(empty_entry("education"))
    current = str(education[0].get("school", "")).strip()
    if not current or current in known:
        education[0]["school"] = name


def _clip(value, limit):
    return str(value if value is not None else "").strip()[:limit]


def apply_edits(doc, payload):
    """Copy the posted basics, sections and photo switch into the saved CV; anything unknown is ignored.
    keep_before (sent when an AI optimisation is accepted) keeps the sections as they were, once, so the
    optimise page can show the CV before and after."""
    payload = payload if isinstance(payload, dict) else {}
    if payload.get("keep_before") and not doc.get("before_optimize"):
        doc["before_optimize"] = copy.deepcopy(doc["sections"])
    basics = payload.get("basics")
    if isinstance(basics, dict):
        for key in BASIC_FIELDS:
            if key in basics:
                doc["basics"][key] = _clip(basics[key], SHORT_MAX)
    sections = payload.get("sections")
    if isinstance(sections, dict):
        for key, section in all_sections().items():
            if key not in sections:
                continue
            value = sections[key]
            if section["kind"] in LIST_KINDS:
                fields = EDU_FIELDS if section["kind"] == "education" else ENTRY_FIELDS
                cleaned = []
                for entry in (value if isinstance(value, list) else [])[:ENTRIES_MAX]:
                    entry = entry if isinstance(entry, dict) else {}
                    cleaned.append({field: _clip(entry.get(field), LONG_MAX if field == "text" else SHORT_MAX)
                                    for field in fields})
                doc["sections"][key] = cleaned
            else:
                doc["sections"][key] = _clip(value, LONG_MAX)
    if "photo" in payload:
        doc["photo"] = bool(payload["photo"])
    if payload.get("study_track") in ("taught", "research"):
        doc["study_track"] = payload["study_track"]
    return doc


# ------------------------------------------------------------------ from the form to the CV page

def _lines(text):
    """One item per line; bullet marks typed at the start of a line are dropped."""
    items = []
    for line in str(text or "").splitlines():
        line = line.strip().lstrip("-*•·●▪").strip()
        if line:
            items.append(line)
    return items


def _date(entry):
    start, end = entry.get("start", "").strip(), entry.get("end", "").strip()
    return " – ".join(part for part in (start, end) if part)


def _pair(line):
    for mark in ("：", ":"):
        if mark in line:
            label, value = line.split(mark, 1)
            return [label.strip(), value.strip()]
    return ["", line]


def to_view(doc):
    """The CV in the shape the page (cv/sheet.html) shows; empty parts are left out."""
    english = doc.get("lang") == "en"
    purpose = doc.get("purpose", "job")
    basics = doc.get("basics") or {}
    stored = doc.get("sections") or {}
    intent = basics.get("intent", "").strip()
    if english:
        prefix = "Applying for: " if purpose == "study" else "Objective: "
    else:
        prefix = "申请方向：" if purpose == "study" else "求职意向："
    phone, email, city = (basics.get(key, "").strip() for key in ("phone", "email", "city"))
    gender = age = ""
    if purpose == "job":  # a study CV for applying abroad leaves these out
        gender = str(basics.get("gender", "")).strip()
        age = str(basics.get("age", "")).strip()
        age = age + "岁" if age.isdigit() else age
    view = {
        "name": basics.get("name", "").strip() or ("Your Name" if english else "你的名字"),
        "name_given": basics.get("name", "").strip(),
        "intent": prefix + intent if intent else "",
        "intent_short": intent,
        "phone": phone,
        "email": email,
        "city": city,
        "major": "",
        "contacts": [item for item in (gender, age, phone, email, city) if item],
        "sections": [],
    }
    for section in SECTIONS[purpose]:
        key, kind = section["key"], section["kind"]
        title = section["title_en"] if english else section["title"]
        value = stored.get(key)
        if kind == "education":
            entries = []
            for row in value or []:
                if not any(str(row.get(field, "")).strip() for field in EDU_FIELDS):
                    continue
                gpa = row.get("gpa", "").strip()
                if gpa[:1].isdigit():
                    gpa = "GPA " + gpa
                courses = row.get("courses", "").strip()
                entries.append({
                    "title": row.get("school", "").strip(),
                    "role": " · ".join(part for part in (row.get("major", "").strip(), row.get("degree", "").strip()) if part),
                    "date": _date(row),
                    "sub": gpa,
                    "bullets": [("Core modules: " if english else "主修课程：") + courses] if courses else [],
                })
                if not view["major"]:
                    view["major"] = row.get("major", "").strip()
            if entries:
                view["sections"].append({"key": key, "title": title, "kind": "entries", "entries": entries})
        elif kind == "entries":
            entries = []
            for row in value or []:
                if not any(str(row.get(field, "")).strip() for field in ENTRY_FIELDS):
                    continue
                entries.append({
                    "title": row.get("title", "").strip(),
                    "role": row.get("role", "").strip(),
                    "date": _date(row),
                    "sub": row.get("place", "").strip(),
                    "bullets": _lines(row.get("text")),
                })
            if entries:
                view["sections"].append({"key": key, "title": title, "kind": "entries", "entries": entries})
        elif kind == "pairs":
            pairs = [_pair(line) for line in _lines(value)]
            if pairs:
                view["sections"].append({"key": key, "title": title, "kind": "pairs", "pairs": pairs})
        elif kind == "lines":
            lines = _lines(value)
            if lines:
                view["sections"].append({"key": key, "title": title, "kind": "lines", "lines": lines})
        else:
            text = str(value or "").strip()
            if text:
                view["sections"].append({"key": key, "title": title, "kind": "text", "text": text})
    return view
