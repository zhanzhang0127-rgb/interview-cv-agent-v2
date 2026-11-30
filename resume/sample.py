"""模板预览用的示例学生「陈思远」。人物、公司、项目和数字都是虚构的。

求职版只有中文；求学版有中文和英文，学校跟着所选的学校变。
每个栏目是一个 section：key 是栏目的种类，kind 决定怎么排：
entries（带标题、时间、要点的条目）、pairs（“标签：内容”）、lines（一行一条）、text（一段话）。
"""


def _entry(title, role, date, sub="", bullets=()):
    return {"title": title, "role": role, "date": date, "sub": sub, "bullets": list(bullets)}


def job_cv():
    return {
        "name": "陈思远",
        "intent": "求职意向：数据分析实习生 · 苏州 · 可实习 6 个月",
        "intent_short": "数据分析实习生",
        "phone": "138-0000-0000",
        "email": "chensiyuan@example.com",
        "city": "苏州",
        "major": "信息管理与信息系统",
        "contacts": ["138-0000-0000", "chensiyuan@example.com", "苏州"],
        "sections": [
            {"key": "education", "title": "教育背景", "kind": "entries", "entries": [
                _entry("西交利物浦大学", "信息管理与信息系统 · 本科", "2023.09 – 2027.06", "GPA 3.6/4.0",
                       ["主修课程：数据库原理、统计学、Python 数据分析、商业智能"]),
            ]},
            {"key": "intern", "title": "实习经历", "kind": "entries", "entries": [
                _entry("示例科技有限公司", "数据分析实习生", "2025.07 – 2025.09", "苏州", [
                    "用 SQL 按周汇总门店销售数据，整理成固定格式的周报，每周一交给运营组。",
                    "用 Python（pandas）清洗 3 个月的会员消费记录，找出复购率下降的 2 类商品，写成分析报告。",
                    "在 Tableau 里做了门店销售看板，运营同事可以按区域和时间筛选查看。",
                ]),
                _entry("示例咨询有限公司", "市场调研实习生", "2024.07 – 2024.08", "上海", [
                    "整理 6 家竞品的价格和促销信息，做成对比表格给项目组使用。",
                ]),
            ]},
            {"key": "project", "title": "项目经历", "kind": "entries", "entries": [
                _entry("校园二手书交易小程序用户调研", "课程项目 · 组长", "2025.03 – 2025.06", "", [
                    "带 4 人小组设计问卷，回收 212 份有效问卷，用 Excel 做描述统计和交叉分析。",
                    "发现大一学生最在意价格和交易地点，据此提出 3 条功能改进建议，课程报告得分 85。",
                ]),
                _entry("便利店销量预测", "课程项目 · 组员", "2024.10 – 2024.12", "", [
                    "负责整理 1 年的日销量数据并加入天气、节假日特征，模型在测试数据上的平均误差约 12%。",
                ]),
            ]},
            {"key": "campus", "title": "校园经历", "kind": "entries", "entries": [
                _entry("学生会宣传部", "干事", "2023.10 – 2024.06", "", [
                    "负责公众号推文的排版和配图，一学期完成 15 篇推文。",
                    "参与组织新生见面会的报名和签到。",
                ]),
            ]},
            {"key": "skills", "title": "技能证书", "kind": "pairs", "pairs": [
                ["技能", "Python（pandas）、SQL、Excel（数据透视表）、Tableau"],
                ["语言", "英语 CET-6（560 分）"],
                ["证书", "全国计算机等级考试二级"],
            ]},
            {"key": "awards", "title": "获奖荣誉", "kind": "lines", "lines": [
                "2024 年 校级学业优秀奖学金",
                "2024 年 校园数据分析大赛 三等奖",
            ]},
            {"key": "summary", "title": "个人总结", "kind": "text",
             "text": "做事细心，习惯用数据说明问题，希望在实习中把课堂上学的分析方法用到真实业务里。"},
        ],
    }


def study_cv(lang, school):
    """The same student applying for a master's degree, at the chosen school."""
    if lang == "en":
        return {
            "name": "Siyuan Chen",
            "intent": "Applying for: MSc Data Science (entry in autumn 2027)",
            "intent_short": "MSc Data Science",
            "phone": "+86 138-0000-0000",
            "email": "chensiyuan@example.com",
            "city": "Suzhou, China",
            "major": "Information Management and Information Systems",
            "contacts": ["+86 138-0000-0000", "chensiyuan@example.com", "Suzhou, China"],
            "sections": [
                {"key": "education", "title": "Education", "kind": "entries", "entries": [
                    _entry(school["en"], "BSc Information Management and Information Systems",
                           "Sep 2023 – Jun 2027 (expected)", "GPA 3.6/4.0 (top 15% of the cohort)",
                           ["Core modules: Database Systems (88), Statistics (90), "
                            "Introduction to Machine Learning (87), Business Intelligence (89)"]),
                ]},
                {"key": "research", "title": "Research Experience", "kind": "entries", "entries": [
                    _entry("Summer Undergraduate Research Project", "Research Assistant", "Jun 2024 – Aug 2024",
                           "Topic: where and when campus shared bikes are parked (supervisor: Dr. Wang)", [
                               "Cleaned four weeks of parking records (about 20,000 rows) and clustered them by place and hour in Python.",
                               "Drew heat maps with two teammates and presented the results as a poster.",
                           ]),
                    _entry("Sentiment Classification of Food-delivery Reviews", "Course Project", "Mar 2025 – May 2025",
                           "Module: Introduction to Machine Learning", [
                               "Labelled 1,500 reviews and compared naive Bayes with logistic regression; report graded A.",
                           ]),
                ]},
                {"key": "publications", "title": "Presentations and Reports", "kind": "lines", "lines": [
                    "Poster: Where and When Campus Shared Bikes Are Parked. Undergraduate Research Showcase, Oct 2024.",
                    "Course report: Comparing Two Methods for Classifying Review Sentiment. May 2025.",
                ]},
                {"key": "intern", "title": "Professional Experience", "kind": "entries", "entries": [
                    _entry("Example Technology Co., Ltd.", "Data Analyst Intern", "Jul 2025 – Sep 2025", "Suzhou", [
                        "Wrote SQL queries that summed weekly store sales into a fixed report for the operations team.",
                        "Cleaned three months of member purchase records in pandas and found two product groups with falling repeat purchases.",
                    ]),
                ]},
                {"key": "awards", "title": "Honours and Awards", "kind": "lines", "lines": [
                    "University Academic Excellence Scholarship, 2024",
                    "Third Prize, Campus Data Analysis Competition, 2024",
                ]},
                {"key": "skills", "title": "Skills and Languages", "kind": "pairs", "pairs": [
                    ["Languages", "IELTS 7.0 (no band below 6.5); Mandarin (native)"],
                    ["Programming", "Python, R, SQL"],
                    ["Tools", "Tableau, LaTeX, Excel"],
                ]},
                {"key": "activities", "title": "Activities", "kind": "lines", "lines": [
                    "Publicity Officer, Students' Union, 2023 – 2024",
                ]},
            ],
        }
    return {
        "name": "陈思远",
        "intent": "申请方向：数据科学硕士（2027 年秋季入学）",
        "intent_short": "数据科学硕士",
        "phone": "138-0000-0000",
        "email": "chensiyuan@example.com",
        "city": "苏州",
        "major": "信息管理与信息系统",
        "contacts": ["138-0000-0000", "chensiyuan@example.com", "苏州"],
        "sections": [
            {"key": "education", "title": "教育背景", "kind": "entries", "entries": [
                _entry(school["zh"], "信息管理与信息系统 · 理学学士", "2023.09 – 2027.06（预计）",
                       "GPA 3.6/4.0（专业前 15%）",
                       ["核心课程：数据库原理（88）、统计学（90）、机器学习导论（87）、商业智能（89）"]),
            ]},
            {"key": "research", "title": "科研经历", "kind": "entries", "entries": [
                _entry("暑期本科生科研项目", "研究助理", "2024.06 – 2024.08",
                       "课题：校园共享单车停放的时空分布（指导老师：王老师）", [
                           "清洗 4 周的停放记录（约 2 万条），用 Python 按地点和时段做聚类分析。",
                           "和 2 名组员一起绘制热力图，在校内本科生科研展示会上做海报展示。",
                       ]),
                _entry("外卖评论的情感分类", "课程项目", "2025.03 – 2025.05", "课程：机器学习导论", [
                    "标注 1,500 条评论，比较朴素贝叶斯和逻辑回归两种方法，课程报告成绩为 A。",
                ]),
            ]},
            {"key": "publications", "title": "学术成果", "kind": "lines", "lines": [
                "海报：《校园共享单车停放的时空分布》，校内本科生科研展示会，2024 年 10 月",
                "课程报告：《两种评论情感分类方法的比较》，2025 年 5 月",
            ]},
            {"key": "intern", "title": "实习经历", "kind": "entries", "entries": [
                _entry("示例科技有限公司", "数据分析实习生", "2025.07 – 2025.09", "苏州", [
                    "用 SQL 按周汇总门店销售数据，整理成固定格式的周报交给运营组。",
                    "用 pandas 清洗 3 个月的会员消费记录，找出复购率下降的 2 类商品。",
                ]),
            ]},
            {"key": "awards", "title": "获奖荣誉", "kind": "lines", "lines": [
                "2024 年 校级学业优秀奖学金",
                "2024 年 校园数据分析大赛 三等奖",
            ]},
            {"key": "skills", "title": "技能与语言", "kind": "pairs", "pairs": [
                ["语言", "雅思 7.0（单项不低于 6.5）"],
                ["编程", "Python、R、SQL"],
                ["工具", "Tableau、LaTeX、Excel"],
            ]},
            {"key": "activities", "title": "课外活动", "kind": "lines", "lines": [
                "学生会宣传部 干事（2023 – 2024）",
            ]},
        ],
    }
