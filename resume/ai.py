"""AI 润色：把学生写的一段内容改得更像简历的写法，只改说法，不改事实。

- 只发这一段文字、所在栏目和求职意向（或申请方向），不发姓名、电话、邮箱。
- 用 DeepSeek（OpenAI 兼容接口）；Key 来自设置页或环境变量 DEEPSEEK_API_KEY。
- 改写出现原文没有的数字，或加了“精通”“主导”这类夸大的词，就不用，请学生再试。
- 环境变量 V2_FAKE_AI=1 时用替身，不联网（浏览器走查用）；单元测试另外拦住所有网络请求。
"""

import json
import os
import re

import requests

from . import store

API_URL = "https://api.deepseek.com/chat/completions"
MODEL = "deepseek-chat"
TIMEOUT = 45
LINES_MAX = 12
NUMBER = re.compile(r"\d+(?:[.,]\d+)*%?")
STRONG_WORDS = ("精通", "主导", "领导", "全面负责", "资深", "专家", "带领团队", "顶尖", "卓越", "首创", "显著提升", "国际领先",
                "expert", "spearheaded", "led a team", "world-class", "pioneered", "groundbreaking")

SYSTEM = {
    "zh": (
        "你是简历润色助手。学生给你简历里一个栏目的几条内容，请改得更像简历的写法：每条以动词开头，"
        "简洁、具体，去掉口语。只改说法，不改事实：不要添加原文没有的数字、公司、工具、成果或职责；"
        "不要用“精通、主导、带领团队”这类夸大的词，除非原文就有。条数和原文一样，或者合并得更少。"
        "如果只有一段话，就还给一段话。只输出 JSON，例如 {\"lines\": [\"……\"]}。"
    ),
    "en": (
        "You polish CV wording. The student gives you the lines of one CV section. Rewrite them in CV style: "
        "start with a verb, be concise and concrete. Change the wording only, never the facts: add no numbers, "
        "companies, tools, results or duties that are not in the original, and no inflated words such as "
        "'expert' or 'spearheaded' unless the original has them. Keep the same number of lines or fewer. "
        "If there is one paragraph, return one paragraph. Output JSON only, for example {\"lines\": [\"...\"]}."
    ),
}


class PolishError(Exception):
    """Why there is no suggestion, in plain words; needs_key when the Key is missing."""

    def __init__(self, message, needs_key=False):
        super().__init__(message)
        self.needs_key = needs_key


def split_lines(text):
    lines = []
    for line in str(text or "").splitlines():
        line = line.strip().lstrip("-*•·●▪").strip()
        if line:
            lines.append(line)
    return lines


def _fake(lines, lang):
    """The stand-in used in browser walk-throughs: marks each line, adds nothing."""
    mark = "[AI] " if lang == "en" else "【AI】"
    return [mark + line for line in lines]


def chat_json(system, question, temperature=0.3, timeout=TIMEOUT):
    """Ask DeepSeek with this system prompt and question (a dict); the answer must be a JSON object."""
    key = store.api_key()
    if not key:
        raise PolishError("还没有填 AI 的 Key。", needs_key=True)
    payload = {
        "model": MODEL,
        "temperature": temperature,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(question, ensure_ascii=False)},
        ],
    }
    try:
        response = requests.post(API_URL, json=payload, timeout=timeout,
                                 headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    except requests.RequestException:
        raise PolishError("连不上 AI，请稍后再试。")
    if response.status_code == 401:
        raise PolishError("AI 的 Key 不对，请在设置里重新填。", needs_key=True)
    if response.status_code != 200:
        raise PolishError("AI 暂时没有回应，请稍后再试。")
    try:
        answer = json.loads(response.json()["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError, ValueError):
        raise PolishError("AI 返回的内容看不懂，请再试一次。")
    if not isinstance(answer, dict):
        raise PolishError("AI 返回的内容看不懂，请再试一次。")
    return answer


def _ask_model(lines, lang, section, target):
    result = chat_json(SYSTEM[lang], {"section": section, "target": target, "lines": lines}).get("lines")
    if not isinstance(result, list):
        raise PolishError("AI 返回的内容看不懂，请再试一次。")
    return [str(item) for item in result]


def check(original, suggestion):
    """Refuse a suggestion that invents numbers, inflates the wording or grows longer."""
    if not suggestion:
        raise PolishError("AI 没给出改写，请再试一次。")
    source, result = " ".join(original), " ".join(suggestion)
    if set(NUMBER.findall(result)) - set(NUMBER.findall(source)):
        raise PolishError("AI 的改写里出现了你没写过的数字，没有采用，请再试一次。")
    lowered_source, lowered_result = source.lower(), result.lower()
    if any(word in lowered_result and word not in lowered_source for word in STRONG_WORDS):
        raise PolishError("AI 的改写用了夸大的词，没有采用，请再试一次。")
    if len(suggestion) > len(original):
        raise PolishError("AI 的改写比原文多出了几条，没有采用，请再试一次。")


def polish(text, lang="zh", section="", target=""):
    """The polished lines for this text, or PolishError."""
    lang = "en" if lang == "en" else "zh"
    original = split_lines(text)[:LINES_MAX]
    if not original:
        raise PolishError("先写点内容，再让 AI 润色。")
    if os.environ.get("V2_FAKE_AI") == "1":
        suggestion = _fake(original, lang)
    else:
        suggestion = _ask_model(original, lang, section, target)
    suggestion = split_lines("\n".join(suggestion))
    check(original, suggestion)
    return suggestion
