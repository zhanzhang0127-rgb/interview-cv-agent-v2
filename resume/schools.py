"""求学模板用的学校清单。

- logo：校徽文件（static/ 下的路径）。西浦和利物浦用的是从完整标志里切出来的盾牌。
- lockup：完整标志（校徽加校名）。有的话，抬头直接用它，不再另外排校名。
- color：从校徽文件里读出来的主色。

文件来源（2026-11-30 下载，用户同意）：
北大、清华、复旦来自 Wikimedia Commons；浙大、上海交大来自英文维基百科；
西浦、利物浦来自中文维基百科。

不在清单里的学校（对话创建里学生自己说的）：id 写成 "custom:学校名"，抬头用写着简称的圆形标记和中性的颜色。
"""

import re

CUSTOM = "custom:"
NEUTRAL = "#24405c"
STOP_WORDS = ("of", "and", "the", "at", "for", "in")

SCHOOLS = [
    {"id": "xjtlu", "zh": "西交利物浦大学", "en": "Xi'an Jiaotong-Liverpool University", "short": "XJTLU", "short_en": "XJTLU",
     "color": "#00084d", "logo": "schools/xjtlu-emblem.svg", "lockup": "schools/xjtlu-lockup.svg"},
    {"id": "liverpool", "zh": "利物浦大学", "en": "University of Liverpool", "short": "UoL", "short_en": "UoL",
     "color": "#013b82", "logo": "schools/liverpool-emblem.svg", "lockup": "schools/liverpool-lockup.svg"},
    {"id": "pku", "zh": "北京大学", "en": "Peking University", "short": "北大", "short_en": "PKU",
     "color": "#9b0000", "logo": "schools/pku.svg"},
    {"id": "thu", "zh": "清华大学", "en": "Tsinghua University", "short": "清华", "short_en": "THU",
     "color": "#7d1a7a", "logo": "schools/thu.svg"},
    {"id": "fudan", "zh": "复旦大学", "en": "Fudan University", "short": "复旦", "short_en": "FDU",
     "color": "#0e419c", "logo": "schools/fudan.svg"},
    {"id": "zju", "zh": "浙江大学", "en": "Zhejiang University", "short": "浙大", "short_en": "ZJU",
     "color": "#004ea2", "logo": "schools/zju.svg"},
    {"id": "sjtu", "zh": "上海交通大学", "en": "Shanghai Jiao Tong University", "short": "交大", "short_en": "SJTU",
     "color": "#ad1730", "logo": "schools/sjtu.png"},
]
DEFAULT_SCHOOL = "xjtlu"
_BY_ID = {school["id"]: school for school in SCHOOLS}


ALIASES = {"xjtlu": ("西浦", "西交利物浦", "xjtlu"), "liverpool": ("利物浦", "uol", "liverpool"), "pku": ("北大", "pku"),
           "thu": ("清华", "thu"), "fudan": ("复旦", "fdu"), "zju": ("浙大", "zju"), "sjtu": ("上交", "上海交大", "交大", "sjtu")}


def find(name):
    """The listed school this name means (its full name, short form or a common nickname), or None."""
    text = re.sub(r"\s+", " ", str(name or "")).strip()
    lowered = text.lower()
    if not text:
        return None
    for school in SCHOOLS:  # 西交利物浦 before 利物浦
        if school["zh"] in text or school["en"].lower() in lowered:
            return school
    for school in SCHOOLS:
        if lowered in {school["short"].lower(), school["short_en"].lower()} | set(ALIASES.get(school["id"], ())):
            return school
    return None


def custom(name):
    """A school that is not in the list: its own name, a short form for the plain mark, a neutral colour."""
    name = re.sub(r"\s+", " ", str(name or "")).strip()[:40]
    words = [word for word in re.findall(r"[A-Za-z]+", name) if word.lower() not in STOP_WORDS]
    initials = "".join(word[0].upper() for word in words)[:5]
    if re.search(r"[一-鿿]", name):
        short = re.sub(r"(大学|学院|学校)$", "", name)[:2] or name[:2]
    else:
        short = initials or name[:3]
    return {"id": CUSTOM + name, "zh": name, "en": name, "short": short, "short_en": initials or short,
            "color": NEUTRAL, "logo": "", "lockup": ""}


def get(school_id):
    """The school with this id; an unknown id gives the default school (XJTLU)."""
    text = str(school_id or "")
    if text.startswith(CUSTOM) and text[len(CUSTOM):].strip():
        return custom(text[len(CUSTOM):])
    school = dict(_BY_ID.get(school_id) or _BY_ID[DEFAULT_SCHOOL])
    school.setdefault("logo", "")
    school.setdefault("lockup", "")
    return school
