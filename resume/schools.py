"""求学模板用的学校清单。

- logo：校徽文件（static/ 下的路径）。西浦和利物浦用的是从完整标志里切出来的盾牌。
- lockup：完整标志（校徽加校名）。有的话，抬头直接用它，不再另外排校名。
- color：从校徽文件里读出来的主色。

文件来源（2026-11-30 下载，用户同意）：
北大、清华、复旦来自 Wikimedia Commons；浙大、上海交大来自英文维基百科；
西浦、利物浦来自中文维基百科。
"""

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


def get(school_id):
    """The school with this id; an unknown id gives the default school (XJTLU)."""
    school = dict(_BY_ID.get(school_id) or _BY_ID[DEFAULT_SCHOOL])
    school.setdefault("logo", "")
    school.setdefault("lockup", "")
    return school
