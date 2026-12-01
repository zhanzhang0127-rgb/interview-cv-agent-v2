"""第 3 步「优化」的 AI 改写：按我们从样本里总结的求学简历规则，改写一段科研或实习经历。

- 规则在 resume/rules/：公共规则 + 申请类型（授课型硕士 / 研究型）的侧重 + 输出格式，拼成发给 AI 的说明。
- 只发这一段经历（标题、角色、时间、地点、要点）、申请方向和申请类型，不发姓名、电话、邮箱。
- 改写回来以后照样检查：出现原文没有的数字、夸大的词，或条数多太多，就不用。
- 科研和项目经历允许 AI 补全写法，补上的行带 added 标记，由学生决定留不留；实习只改写法。
"""

import os
from pathlib import Path

from . import ai

RULES = Path(__file__).resolve().parent / "rules"
TRACK_FILES = {"taught": "study_taught.md", "research": "study_research.md"}
TRACK_NAMES = {"taught": "授课型硕士", "research": "研究型硕士或博士"}
SECTION_NAMES = {"research": "科研经历（含项目）", "intern": "实习经历"}
ENRICH = ("research",)  # sections where AI may add how the work was done (marked as added)


def system_prompt(track):
    track = track if track in TRACK_FILES else "taught"
    parts = [(RULES / name).read_text(encoding="utf-8") for name in ("study_common.md", TRACK_FILES[track], "output.md")]
    return "\n\n".join(parts)


def question(entry, section, track, lang, target):
    """What is sent to the model: this entry only, no personal details."""
    when = " – ".join(part for part in (str(entry.get("start", "")).strip(), str(entry.get("end", "")).strip()) if part)
    return {
        "栏目": SECTION_NAMES.get(section, section),
        "可以补全写法": section in ENRICH,
        "标题": str(entry.get("title", "")).strip(),
        "角色": str(entry.get("role", "")).strip(),
        "时间": when,
        "地点": str(entry.get("place", "")).strip(),
        "原文要点": ai.split_lines(entry.get("text")),
        "申请方向": target,
        "申请类型": TRACK_NAMES.get(track, TRACK_NAMES["taught"]),
        "语言": "英文" if lang == "en" else "中文",
    }


def _fake(entry, section, lang):
    """The stand-in for walk-throughs: marks each line and, where allowed, adds one marked line."""
    mark = "[Opt] " if lang == "en" else "【优化】"
    lines = [{"text": mark + line, "added": False} for line in ai.split_lines(entry.get("text"))]
    if section in ENRICH:
        extra = ("[Added] Cleaned and analysed the data in Python" if lang == "en"
                 else "【AI 补充】使用 Python 清洗和分析数据，整理成图表")
        lines.append({"text": extra, "added": True})
    return {"lines": lines, "why": ["每条改成动词开头", "写出了用到的方法"],
            "ask": ["这段经历的数据量大约有多少？补上会更有说服力。"]}


def _clean(answer):
    lines = []
    for item in answer.get("lines") or []:
        if isinstance(item, dict):
            text, added = str(item.get("text", "")).strip(), bool(item.get("added"))
        else:
            text, added = str(item).strip(), False
        text = text.lstrip("-*•·●▪").strip()
        if text:
            lines.append({"text": text, "added": added})
    def short_list(key):
        return [str(item).strip() for item in (answer.get(key) or []) if str(item).strip()][:3]
    return {"lines": lines, "why": short_list("why"), "ask": short_list("ask")[:2]}


def check(entry, section, result):
    """Refuse an answer that invents numbers, inflates the wording or grows much longer."""
    original = ai.split_lines(entry.get("text"))
    lines = [line["text"] for line in result["lines"]]
    if not lines:
        raise ai.PolishError("AI 没给出改写，请再试一次。")
    source = " ".join([str(entry.get(key, "")) for key in ("title", "role", "start", "end", "place")] + original)
    joined = " ".join(lines)
    if set(ai.NUMBER.findall(joined)) - set(ai.NUMBER.findall(source)):
        raise ai.PolishError("AI 的改写里出现了你没写过的数字，没有采用，请再试一次。")
    if any(word in joined.lower() and word not in source.lower() for word in ai.STRONG_WORDS):
        raise ai.PolishError("AI 的改写用了夸大的词，没有采用，请再试一次。")
    # research may be filled out to 4 lines; an internship may be split into its tasks (a long line often holds several)
    limit = min(max(len(original) + 2, 4), 5) if section in ENRICH else min(max(len(original) + 1, 3), 5)
    if len(lines) > limit:
        raise ai.PolishError("AI 的改写比原文多出太多条，没有采用，请再试一次。")


def optimise(entry, section, track="taught", lang="zh", target=""):
    """The rewritten entry as {lines: [{text, added}], why: [...], ask: [...]}, or ai.PolishError."""
    lang = "en" if lang == "en" else "zh"
    if not ai.split_lines(entry.get("text")):
        raise ai.PolishError("这段经历还没有内容，先写几句再优化。")
    if os.environ.get("V2_FAKE_AI") == "1":
        answer = _fake(entry, section, lang)
    else:
        answer = ai.chat_json(system_prompt(track), question(entry, section, track, lang, target), timeout=60)
    result = _clean(answer)
    check(entry, section, result)
    return result
