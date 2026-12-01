"""第 3 步「优化」的评分：把学生的求学简历和 79 份样本的共同点逐项对照。

每一项检查都写明依据（样本里有多少份这样做），并告诉学生去哪一步补。
评分不调用 AI，填了什么就按什么算；分数 = 做到的项目权重 / 适用的项目权重。
两种申请类型的权重不同：授课型硕士更看重成绩、实习和技能；研究型更看重科研、导师和学术成果。
"""

import json
import re
import statistics
from pathlib import Path

RULES = Path(__file__).resolve().parent / "rules"
STATS = json.loads((RULES / "study_stats.json").read_text(encoding="utf-8"))
TRACKS = {"taught": "授课型硕士", "research": "研究型硕士或博士"}

WEIGHTS = {
    "taught": {"education": 12, "gpa": 12, "research": 10, "supervisor": 4, "bullets": 10, "verb_first": 10,
               "methods": 10, "results": 10, "length": 5, "first_person": 4, "skills": 8, "work": 8, "outputs": 4},
    "research": {"education": 10, "gpa": 8, "research": 18, "supervisor": 8, "bullets": 10, "verb_first": 8,
                 "methods": 12, "results": 10, "length": 4, "first_person": 4, "skills": 6, "work": 2, "outputs": 10},
}

ZH_VERBS = ("负责", "参与", "设计", "完成", "分析", "整理", "搭建", "开发", "撰写", "组织", "带领", "协助", "主持", "统计",
            "收集", "建立", "优化", "实现", "编写", "调研", "研究", "运用", "使用", "利用", "构建", "制作", "策划", "清洗",
            "标注", "比较", "绘制", "翻译", "汇报", "编辑", "测试", "训练", "推导", "计算", "观察", "记录", "访谈", "提出",
            "改进", "复现", "处理", "评估", "检验", "梳理", "总结", "讲解", "辅导", "指导", "管理", "运营", "策划", "执行",
            "跟进", "对接", "搜集", "归纳", "建模", "仿真", "实验", "制定", "推动", "完善", "协调", "带教", "举办", "发起",
            "主讲", "参加", "获得", "独立", "合作", "配合", "承担", "牵头", "审核", "校对", "录入", "核对", "撰稿", "拍摄",
            "汇总", "筛选", "核算", "排查", "维护", "部署", "推进", "复盘", "迭代", "抽取", "测量", "拟合", "预测", "评测",
            "检测", "调试", "上线", "整合", "提取", "量化", "汇集", "校准")
ZH_METHODS = ("Python", "python", "pandas", "R ", "R语言", "SPSS", "Stata", "MATLAB", "Matlab", "Excel", "SQL", "Tableau",
              "问卷", "访谈", "回归", "统计", "模型", "建模", "实验", "仿真", "机器学习", "深度学习", "神经网络", "算法", "聚类",
              "可视化", "爬虫", "文献", "编程", "代码", "数据库", "PCR", "光谱", "显微", "测序", "调研", "数据分析", "检验",
              "方差", "因子分析", "Java", "C++", "LaTeX", "PyTorch", "TensorFlow", "GIS", "CAD", "CFD", "有限元", "Origin",
              "NVivo", "Qualtrics", "A/B", "随机对照", "案例分析", "田野", "定性", "定量", "热力图", "词频", "情感分析",
              "ELISA", "Western", "细胞培养", "流式", "FlowJo", "电泳", "色谱", "质谱", "克隆", "转染", "测定",
              "后端", "前端", "接口", "API", "框架", "小程序", "网页", "Linux", "Git", "Docker", "服务器",
              "透视表", "函数", "图表", "抽样", "检索", "编码", "数据清洗", "爬取", "仪器", "传感器", "电路",
              "单片机", "PLC", "Simulink", "SolidWorks", "AutoCAD", "ArcGIS", "分类汇总")
ZH_RESULTS = ("完成", "形成", "得出", "发现", "报告", "发表", "投稿", "海报", "展示", "获得", "提升", "提高", "降低", "减少",
              "节省", "上线", "建立", "产出", "论文", "获奖", "采纳", "通过", "实现", "交付", "写成", "总结出", "找出",
              "识别", "证明", "验证", "揭示", "结论", "成果", "周报", "看板", "方案", "专利", "开源", "被引用", "录用")
EN_VERBS = set("""analyze analyse analyzed analysed assist assisted conduct conducted design designed develop developed
create created perform performed lead led manage managed coordinate coordinated organize organise organized organised
collect collected prepare prepared present presented write wrote build built implement implemented investigate
investigated examine examined evaluate evaluated review reviewed train trained teach taught tutor tutored mentor
mentored supervise supervised facilitate facilitated plan planned maintain maintained monitor monitored measure measured
test tested model modelled modeled code coded program programmed compile compiled synthesize synthesized identify
identified collaborate collaborated contribute contributed participate participated serve served support supported help
helped provide provided draft drafted edit edited translate translated record recorded interview interviewed survey
surveyed observe observed recruit recruited run ran operate operated establish established launch launched propose
proposed apply applied use used utilise utilised utilize utilized explore explored assess assessed compare compared
calculate calculated process processed clean cleaned visualise visualised visualize visualized map mapped optimise
optimised optimize optimized improve improved increase increased reduce reduced achieve achieved deliver delivered
generate generated produce produced publish published co-authored authored label labelled labeled annotate annotated
summarise summarised summarize summarized extract extracted quantify quantified simulate simulated replicate replicated
reproduce reproduced complete completed won earned received secured obtained wrote""".split())
EN_METHOD = re.compile(r"\b(python|pandas|numpy|matlab|spss|stata|sql|excel|tableau|java|c\+\+|latex|pytorch|tensorflow|"
                       r"r|regression|anova|t-test|statistic\w*|survey\w*|questionnaire\w*|interview\w*|focus group\w*|"
                       r"qualitative|quantitative|machine learning|deep learning|neural|model\w*|simulat\w*|algorithm\w*|"
                       r"cluster\w*|visuali[sz]\w*|literature review|experiment\w*|dataset\w*|data analysis|pcr|"
                       r"spectroscop\w*|microscop\w*|sequencing|gis|cad|nvivo|qualtrics|case stud\w*|fieldwork|"
                       r"elisa|western blot\w*|cell culture\w*|flow cytometry|flowjo|assay\w*|electrophoresis|"
                       r"chromatograph\w*|cloning|transfection|imaging|backend|back-end|frontend|front-end|database\w*|"
                       r"api\w*|framework\w*|web|mini-program|linux|git|docker|server\w*|pivot table\w*|"
                       r"coding|annotation|sampling|protocol\w*|sensor\w*|circuit\w*|solidworks|autocad|arcgis|"
                       r"spring boot|react|node\.js|mysql|javascript|html)\b", re.I)
EN_RESULT = re.compile(r"\b(result\w*|led to|leading to|improv\w*|increas\w*|reduc\w*|achiev\w*|award\w*|publish\w*|"
                       r"accepted|identif\w*|demonstrat\w*|discover\w*|found|showed|revealed|produc\w*|generat\w*|"
                       r"deliver\w*|presented|poster|report\w*|paper|manuscript|submitted|built|created|developed|"
                       r"designed|implemented|wrote|authored|dashboard|prototype|outcome|conclusion\w*)\b", re.I)
SUPERVISOR = re.compile(r"(导师|指导|教授|老师|研究员|课题组|实验室|supervis|advis|mentor|\bPI\b|Dr\.|Prof|\blab\b)", re.I)
COURSE_WORK = re.compile(r"(课程|课设|大作业|竞赛|比赛|挑战杯|建模|开源|course|class project|module project|competition|"
                         r"contest|hackathon|open[- ]source)", re.I)
FIRST_PERSON = re.compile(r"(我|\bI\b|\bmy\b|\bwe\b|\bour\b)")
PASSIVE = re.compile(r"^(?:\S+\s+){0,3}(was|were|will|is|are|has been|have been)\b", re.I)
SKILL_SECTIONS = ("skills",)
EXPERIENCE = ("research", "intern")


def lines_of(text):
    return [line.strip().lstrip("-*•·●▪").strip() for line in str(text or "").splitlines() if line.strip()]


def is_english(text):
    letters = re.findall(r"[A-Za-z]", text)
    return len(letters) > len(re.findall(r"[一-鿿]", text))


# Chinese bullets often open with a short phrase for the method or object ("用 SQL……", "基于……", "将结果……")
# and then the verb; that counts as starting with what was done, as long as a verb follows soon.
ZH_LEADS = ("用", "使用", "利用", "运用", "通过", "基于", "针对", "根据", "结合", "借助", "将", "把", "对", "为", "在", "从", "按")


def _en_verb(word):
    """A past or base form we know, any -ed word, or the -ing form of a known verb (ongoing work: "Measuring …")."""
    if word in EN_VERBS or (len(word) > 4 and word.endswith("ed")):
        return True
    stem = word[:-3] if word.endswith("ing") else ""
    return len(stem) > 2 and (stem in EN_VERBS or stem + "e" in EN_VERBS or stem[:-1] in EN_VERBS)


def verb_first(line):
    if is_english(line):
        match = re.match(r"[\"“(]*([A-Za-z][A-Za-z'-]*)", line)
        word = match.group(1).lower() if match else ""
        return bool(word) and not PASSIVE.match(line) and _en_verb(word)
    if line.startswith(ZH_VERBS):
        return True
    if line.startswith(ZH_LEADS):
        return any(verb in line[1:16] for verb in ZH_VERBS)
    return False


def has_method(line):
    return bool(EN_METHOD.search(line)) if is_english(line) else any(word in line for word in ZH_METHODS)


def has_result(line):
    return bool(EN_RESULT.search(line)) if is_english(line) else any(word in line for word in ZH_RESULTS)


def size(line):
    return len(line.split()) if is_english(line) else len(re.sub(r"\s", "", line))


def entries(doc, key):
    return [entry for entry in (doc["sections"].get(key) or [])
            if isinstance(entry, dict) and any(str(value).strip() for value in entry.values())]


def share(pair):
    return round(100 * pair[0] / pair[1])


def score(doc, track="taught"):
    """Every check with its evidence, the total score and a verdict; None for CVs that are not study CVs."""
    if doc.get("purpose") != "study":
        return None
    track = track if track in WEIGHTS else "taught"
    weights = WEIGHTS[track]
    education = entries(doc, "education")
    research = entries(doc, "research")
    work = entries(doc, "intern")
    experience = research + work
    lines = [line for entry in experience for line in lines_of(entry.get("text"))]
    research_lines = [line for entry in research for line in lines_of(entry.get("text"))] or lines
    first = education[0] if education else {}
    checks = []

    def add(key, passed, title, evidence, fix, step, applicable=True):
        checks.append({"id": key, "title": title, "passed": bool(passed), "applicable": applicable,
                       "weight": weights[key], "evidence": evidence, "fix": fix, "step": step})

    add("education", all(str(first.get(field, "")).strip() for field in ("school", "major", "degree"))
        and (first.get("start") or first.get("end")),
        "教育背景写全：学校、专业、学位、时间",
        "%d 份申请简历中 %d 份把教育背景放在最前面" % (STATS["education_first"][1], STATS["education_first"][0]),
        "补全教育经历", "education")
    add("gpa", any(str(entry.get("gpa", "")).strip() for entry in education), "写了 GPA 或成绩",
        "大学发布的申请范例中 %d%% 写了 GPA，国内申请者 %d%% 还写了排名" % (share(STATS["gpa_in_examples"]),
                                                          share(STATS["rank_in_china_applicants"])),
        "填写 GPA", "education")
    add("research", research, "有科研或项目经历",
        "申请简历中 %d%% 有科研经历" % share(STATS["research"]), "添加一段科研或项目", "research")
    # course projects and competitions often have no supervisor; only research entries are asked for one
    studies = [entry for entry in research
               if not COURSE_WORK.search(str(entry.get("title", "")) + " " + str(entry.get("role", "")))]
    add("supervisor", any(SUPERVISOR.search(" ".join(str(v) for v in entry.values())) for entry in studies),
        "科研经历写了导师或指导老师",
        "有科研经历的申请简历中 %d%% 写了导师或课题组" % share(STATS["supervisor"]), "在角色或内容里写上导师", "research",
        applicable=bool(studies))
    add("bullets", experience and all(len(lines_of(entry.get("text"))) >= 2 for entry in experience),
        "每段经历至少两条要点",
        "申请范例的 %d 段经历中 %d%% 写了两条以上" % (STATS["entries_two_plus_in_examples"][1],
                                                share(STATS["entries_two_plus_in_examples"])),
        "给经历多写一条", "research" if research else "intern",
        applicable=bool(experience))
    verb_share = sum(map(verb_first, lines)) / len(lines) if lines else 0
    add("verb_first", verb_share >= 0.7, "要点用动词开头",
        "样本的 %d 条要点中 %d%% 用动词开头" % (STATS["bullets_total"], round(100 * STATS["verb_first_share"])),
        "用 AI 优化", "optimize", applicable=bool(lines))
    method_share = sum(map(has_method, research_lines)) / len(research_lines) if research_lines else 0
    add("methods", method_share >= 0.4, "写出用到的方法或工具",
        "录取者和国内申请者的 %d 条要点中 %d%% 写了方法或工具" % (STATS["strong_bullets"], round(100 * STATS["method_share_strong"])),
        "用 AI 优化", "optimize", applicable=bool(research_lines))
    result_share = sum(map(has_result, lines)) / len(lines) if lines else 0
    add("results", result_share >= 0.4, "写出结果或产出",
        "录取者和国内申请者的 %d 条要点中 %d%% 写了结果或产出" % (STATS["strong_bullets"], round(100 * STATS["result_share_strong"])),
        "用 AI 优化", "optimize", applicable=bool(lines))
    sizes = [size(line) for line in lines]
    middle = statistics.median(sizes) if sizes else 0
    english = doc.get("lang") == "en"
    low, high = (8, 30) if english else (15, 60)
    add("length", low <= middle <= high, "每条长短合适",
        "样本的 %d 条要点每条中位数约 %d 个英文词" % (STATS["bullets_total"], round(STATS["words_median"])),
        "用 AI 优化", "optimize", applicable=bool(lines))
    add("first_person", not any(FIRST_PERSON.search(line) for line in lines), "不用“我”",
        "有要点的样本中 %d%% 不用第一人称" % share(STATS["no_first_person"]), "用 AI 优化", "optimize",
        applicable=bool(lines))
    add("skills", any(line for line in lines_of(doc["sections"].get("skills"))), "写了技能和语言",
        "申请简历中 %d%% 有技能栏" % share(STATS["skills"]), "填写技能与语言", "skills")
    add("work", work, "有实习或工作经历", "申请简历中 %d%% 有实习或工作经历" % share(STATS["work"]), "添加实习经历", "intern")
    add("outputs", lines_of(doc["sections"].get("awards")) or lines_of(doc["sections"].get("publications")),
        "写了获奖或学术成果",
        "申请简历中 %d%% 写了获奖，%d%% 写了学术成果" % (share(STATS["awards"]), share(STATS["publications"])),
        "填写获奖或学术成果", "awards")

    applicable = [check for check in checks if check["applicable"]]
    total = sum(check["weight"] for check in applicable)
    earned = sum(check["weight"] for check in applicable if check["passed"])
    points = round(100 * earned / total) if total else 0
    if points >= 85:
        verdict = "写得不错，可以直接下载"
    elif points >= 65:
        verdict = "建议优化几处再下载"
    else:
        verdict = "建议先补充内容，再用 AI 优化"
    return {"score": points, "verdict": verdict, "track": track, "track_name": TRACKS[track],
            "checks": checks, "basis": STATS["application"], "total_samples": STATS["total"]}


def items(doc):
    """The entries AI can optimise: research and internship entries that have some text."""
    out = []
    names = {"research": "科研经历", "intern": "实习经历"}
    for key in EXPERIENCE:
        for index, entry in enumerate(doc["sections"].get(key) or []):
            if isinstance(entry, dict) and lines_of(entry.get("text")):
                out.append({"section": key, "index": index, "section_name": names[key],
                            "title": entry.get("title", "").strip() or names[key],
                            "role": entry.get("role", "").strip(), "lines": lines_of(entry.get("text"))})
    return out
