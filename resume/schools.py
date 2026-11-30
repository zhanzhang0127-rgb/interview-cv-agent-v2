"""求学模板用的学校清单。

颜色是各校常用颜色的近似值，不是官方色号。校徽现在是页面里画的占位图：
拿到官方校徽文件后放进 static/schools/<id>.png（或 .svg），在这里填上 logo 字段即可。
"""

SCHOOLS = [
    {"id": "xjtlu", "zh": "西交利物浦大学", "en": "Xi'an Jiaotong-Liverpool University", "short": "XJTLU", "short_en": "XJTLU", "color": "#2d2a6e"},
    {"id": "liverpool", "zh": "利物浦大学", "en": "University of Liverpool", "short": "UoL", "short_en": "UoL", "color": "#1f3864"},
    {"id": "pku", "zh": "北京大学", "en": "Peking University", "short": "北大", "short_en": "PKU", "color": "#8b0012"},
    {"id": "thu", "zh": "清华大学", "en": "Tsinghua University", "short": "清华", "short_en": "THU", "color": "#660874"},
    {"id": "fudan", "zh": "复旦大学", "en": "Fudan University", "short": "复旦", "short_en": "FDU", "color": "#1d4b9a"},
    {"id": "zju", "zh": "浙江大学", "en": "Zhejiang University", "short": "浙大", "short_en": "ZJU", "color": "#003f88"},
    {"id": "sjtu", "zh": "上海交通大学", "en": "Shanghai Jiao Tong University", "short": "交大", "short_en": "SJTU", "color": "#a71e32"},
]
DEFAULT_SCHOOL = "xjtlu"
_BY_ID = {school["id"]: school for school in SCHOOLS}


def get(school_id):
    """The school with this id; an unknown id gives the default school (XJTLU)."""
    school = dict(_BY_ID.get(school_id) or _BY_ID[DEFAULT_SCHOOL])
    school.setdefault("logo", "")
    return school
