"""模板清单：求职 10 套、求学 10 套。

每套模板只管样子，不含内容。样子由几项组合出来，页面按这些项加上样式类名：
- header：抬头的排法（名字、联系方式、照片、校徽放在哪）；
- heading：栏目标题的样式；
- layout：整页的排法（单栏、时间轴、侧栏、卡片）；
- deco：其他装饰（顶栏、渐变底、水印等）；
- font：无衬线 sans 或衬线 serif。
求职模板用自己的颜色；求学模板用所选学校的颜色。
ref 写明这套是照着哪里的版式做的，内容全部是虚构的示例学生。
"""

from . import sample, schools, store

PURPOSES = {"job": "求职", "study": "求学"}

TEMPLATES = [
    # ---------------------------------------------------------------- 求职：照着常见求职网站的版式
    {"id": "j01", "purpose": "job", "name": "绯红顶栏",
     "desc": "顶上一条红色色带，栏目标题带竖条，日期靠右。经历多、想写满一页时用。",
     "ref": "照着：超级简历「实习生通用简历模板」",
     "header": "left", "heading": "bar", "layout": "single", "deco": ["topband"], "font": "sans",
     "accent": "#b5223a", "accent2": "#e35d74"},
    {"id": "j02", "purpose": "job", "name": "淡紫居中",
     "desc": "浅紫渐变底，名字和栏目标题居中，两边配细线，看起来柔和，适合应届生。",
     "ref": "照着：超级简历「应届生通用简历模板」",
     "header": "center", "heading": "center", "layout": "single", "deco": ["gradient"], "font": "sans",
     "accent": "#4d57a8", "summary_first": True},
    {"id": "j03", "purpose": "job", "name": "红色时间轴",
     "desc": "时间单独放在左边一列，用圆点连成时间轴，经历的先后一眼看清。",
     "ref": "照着：超级简历「在职提升通用简历模板」",
     "header": "left", "heading": "bar", "layout": "timeline", "deco": ["topband"], "font": "sans",
     "accent": "#c0392b", "accent2": "#e8735f"},
    {"id": "j04", "purpose": "job", "name": "蓝色圆标 · 紧凑",
     "desc": "蓝色圆点标题，字号略小，个人总结放在最前，内容多也放得下。",
     "ref": "照着：超级简历「社会招聘通用简历模板」",
     "header": "left", "heading": "circle", "layout": "single", "deco": ["compact", "summarybox"], "font": "sans",
     "accent": "#2f6fd6", "summary_first": True},
    {"id": "j05", "purpose": "job", "name": "校招 · 照片右上",
     "desc": "名字大，求职意向做成标签，照片在右上角，适合校园招聘。",
     "ref": "照着：超级简历「2026系统集成工程师校招简历模板」",
     "header": "left", "heading": "circle", "layout": "single", "deco": ["intentbadge"], "font": "sans",
     "accent": "#1f5fa8"},
    {"id": "j06", "purpose": "job", "name": "红色三角",
     "desc": "照片在名字左边，栏目标题用红色三角加细线，干净利落。",
     "ref": "照着：超级简历「半导体工程师简历模板」",
     "header": "photo-left", "heading": "triangle", "layout": "single", "deco": [], "font": "sans",
     "accent": "#c62828"},
    {"id": "j07", "purpose": "job", "name": "蓝色顶栏 · 圆形照片",
     "desc": "蓝色渐变顶栏，圆形照片和名字居中，第一眼很醒目。",
     "ref": "照着：超级简历「3-5年经验Java开发工程师跳槽简历模板」",
     "header": "band-center", "heading": "center", "layout": "single", "deco": [], "font": "sans",
     "accent": "#1e56b0", "accent2": "#4f8ff0"},
    {"id": "j08", "purpose": "job", "name": "青绿细线",
     "desc": "顶部一条青绿细线，青绿圆点标题，照片在右，适合销售、运营岗位。",
     "ref": "照着：超级简历「销售主管求职简历」",
     "header": "left", "heading": "circle", "layout": "single", "deco": ["topline"], "font": "sans",
     "accent": "#178a85"},
    {"id": "j09", "purpose": "job", "name": "深青摘要框",
     "desc": "深青顶栏，个人总结放在最前面的浅灰框里，最先被看到。",
     "ref": "照着：超级简历「北京大学应届生简历模板」",
     "header": "left", "heading": "underline-circle", "layout": "single", "deco": ["topband", "summarybox"],
     "font": "sans", "accent": "#0f5f63", "accent2": "#2f8f8f", "summary_first": True},
    {"id": "j10", "purpose": "job", "name": "深蓝侧栏",
     "desc": "左边深蓝侧栏放照片、联系方式、技能和获奖，右边专讲经历。",
     "ref": "常见的双栏版式（很多简历网站都有）",
     "header": "sidebar", "heading": "underline", "layout": "sidebar", "deco": ["side-dark"], "font": "sans",
     "accent": "#203a5c", "side_keys": ["skills", "awards"]},

    # ---------------------------------------------------------------- 求学：抬头带学校校徽和校名
    {"id": "s01", "purpose": "study", "name": "校徽抬头 · 经典",
     "desc": "左上角是校徽和校名，名字居中，照片在右，圆点标题。",
     "ref": "照着：小红书上的北京大学简历示例",
     "header": "school", "heading": "circle", "layout": "single", "deco": [], "font": "sans"},
    {"id": "s02", "purpose": "study", "name": "校徽居中 · 正式",
     "desc": "校徽放在名字上方居中，衬线字体，标题居中，适合正式的学术申请。",
     "ref": "常见的学术简历版式",
     "header": "crest-center", "heading": "center-caps", "layout": "single", "deco": [], "font": "serif"},
    {"id": "s03", "purpose": "study", "name": "校色顶栏",
     "desc": "整条学校颜色的顶栏，放白色校徽和校名，下面是名字和联系方式。",
     "ref": "常见的高校简历版式",
     "header": "school-band", "heading": "underline", "layout": "single", "deco": [], "font": "sans"},
    {"id": "s04", "purpose": "study", "name": "学校正式版",
     "desc": "抬头居中放校徽和中英文校名，下面写“简历”二字；栏目标题加下划线，时间单独一列，像学校发的正式简历。",
     "ref": "照着：西交利物浦大学的示例简历",
     "header": "official", "heading": "underline-text", "layout": "datecol", "deco": [], "font": "serif"},
    {"id": "s05", "purpose": "study", "name": "英文学术",
     "desc": "名字居中，栏目标题全大写加横线，日期靠右，留学申请常用。",
     "ref": "照着：超级简历「留学申请研究生简历模板」",
     "header": "academic", "heading": "caps", "layout": "single", "deco": [], "font": "serif"},
    {"id": "s06", "purpose": "study", "name": "校徽水印",
     "desc": "页面右下角有一枚很淡的大校徽水印，标题用学校颜色的竖条。",
     "ref": "常见的高校简历版式",
     "header": "school", "heading": "bar", "layout": "single", "deco": ["watermark"], "font": "sans"},
    {"id": "s07", "purpose": "study", "name": "校色侧栏",
     "desc": "左边浅色侧栏放校徽、照片、联系方式、技能和语言成绩，右边写教育和科研。",
     "ref": "常见的双栏版式",
     "header": "sidebar", "heading": "underline", "layout": "sidebar", "deco": ["side-light"], "font": "sans",
     "side_keys": ["skills", "awards"]},
    {"id": "s08", "purpose": "study", "name": "科研时间轴",
     "desc": "时间单独放在左边一列连成时间轴，适合科研和项目经历多的同学。",
     "ref": "常见的学术简历版式",
     "header": "letterhead", "heading": "bar", "layout": "timeline", "deco": [], "font": "sans"},
    {"id": "s09", "purpose": "study", "name": "申请表式",
     "desc": "顶部是表格式的基本信息（姓名、学校、专业、申请方向），适合保研、夏令营和校内项目申请。",
     "ref": "参考：保研和夏令营的申请表",
     "header": "grid", "heading": "tag", "layout": "single", "deco": [], "font": "sans"},
    {"id": "s10", "purpose": "study", "name": "现代卡片",
     "desc": "每一栏放在浅色卡片里，学校做成小标签，看起来清爽。",
     "ref": "常见的现代版式",
     "header": "chip", "heading": "circle", "layout": "cards", "deco": [], "font": "sans"},
]
_BY_ID = {item["id"]: item for item in TEMPLATES}

LABELS = {
    "zh": {"name": "姓名", "intent": "申请方向", "phone": "电话", "email": "邮箱", "school": "学校",
           "major": "专业", "city": "城市", "basics": "基本信息", "doc": "个人简历", "title": "简　历",
           "photo": "照片"},
    "en": {"name": "Name", "intent": "Applying for", "phone": "Phone", "email": "Email", "school": "University",
           "major": "Major", "city": "City", "basics": "Personal Details", "doc": "Curriculum Vitae",
           "title": "Curriculum Vitae", "photo": "Photo"},
}


def get(template_id):
    return _BY_ID.get(template_id)


def for_purpose(purpose):
    return [item for item in TEMPLATES if item["purpose"] == purpose]


def read_state(args, purpose=None):
    """What the gallery and the preview show, from the address; anything unknown falls back.

    cv is set when the student came from the fill-in page to change the template of that CV.
    flow is "import" on the way of 导入简历 (the CV's own flow when cv is set), else "create"."""
    chosen = purpose or args.get("purpose", "job")
    cv_id = args.get("cv", "")
    doc = store.load_cv(cv_id) if cv_id else None
    flow = doc.get("flow") if doc else args.get("flow")
    return {
        "purpose": chosen if chosen in PURPOSES else "job",
        "lang": "en" if args.get("lang") == "en" else "zh",
        "school": schools.get(args.get("school", "")).get("id"),
        "photo": args.get("photo", "1") != "0",
        "cv": cv_id if doc else "",
        "flow": "import" if flow == "import" else "create",
    }


def tint(color, amount):
    """Mix a #rrggbb colour with white: 0 keeps the colour, 1 gives white."""
    value = color.lstrip("#")
    red, green, blue = (int(value[index:index + 2], 16) for index in (0, 2, 4))
    return "#%02x%02x%02x" % tuple(round(part + (255 - part) * amount) for part in (red, green, blue))


def page_context(template, state, cv=None, photo_url=""):
    """Everything the A4 page needs to show this template: with the made-up student,
    or with a student's own CV when cv is given (see fields.to_view)."""
    study = template["purpose"] == "study"
    lang = state["lang"] if study else "zh"
    school = schools.get(state["school"]) if study else None
    if cv is None:
        cv = sample.study_cv(lang, school) if study else sample.job_cv()
    sections = list(cv["sections"])
    if template.get("summary_first"):
        sections.sort(key=lambda section: 0 if section["key"] == "summary" else 1)
    accent = school["color"] if study else template["accent"]
    accent2 = tint(accent, 0.35) if study else template.get("accent2", accent)
    colors = {"accent": accent, "accent2": accent2, "soft": tint(accent, 0.9), "line": tint(accent, 0.6)}
    side_keys = template.get("side_keys", [])
    classes = ["sheet", "tpl-" + template["id"], "head-" + template["header"], "h-" + template["heading"],
               "layout-" + template["layout"], "font-" + template["font"], "lang-" + lang]
    classes += ["deco-" + item for item in template["deco"]]
    if state["photo"]:
        classes.append("with-photo")
    if school and school.get("lockup"):
        classes.append("with-lockup")
    return {
        "t": template,
        "cv": cv,
        "school": school,
        "lang": lang,
        "photo": state["photo"],
        "photo_url": photo_url,
        "L": LABELS[lang],
        "sections": sections,
        "side_sections": [section for section in sections if section["key"] in side_keys],
        "main_sections": [section for section in sections if section["key"] not in side_keys],
        "sheet_class": " ".join(classes),
        "sheet_style": "--accent:%(accent)s;--accent-2:%(accent2)s;--soft:%(soft)s;--line:%(line)s;" % colors,
        "colors": colors,
    }
