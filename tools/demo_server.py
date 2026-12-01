"""演示：单独启动一份程序（端口 5057、单独的数据文件夹，不碰 data/），放进三份虚构学生的完整初稿。

点「AI 优化」时，返回事先按规则写好的改写（demo_cases.json：Claude 拿 optimize.system_prompt 和
optimize.question 按 resume/rules 写出），不调用 DeepSeek；其余都是产品本身：评分、AI 补充的标记、
删行、采用、优化前后对照、预览、下载。
另有一份“AI 不守规则”的演示简历：它的改写编了数字或用了夸大的词，会被程序拦住。

用法：python tools/demo_server.py [demo_cases.json 的路径]
"""
import copy
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(r"D:\PSP303-Lab\产品迭代记录\演示\demo_cases.json")
DATA = Path(tempfile.gettempdir()) / "cv-v2-demo"
PORT = 5057

shutil.rmtree(DATA, ignore_errors=True)
os.environ["CV_DATA_DIR"] = str(DATA)
os.environ.pop("V2_FAKE_AI", None)
os.environ.pop("DEEPSEEK_API_KEY", None)
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from resume import ai, catalog, fields, store  # noqa: E402

data = json.loads(CASES.read_text(encoding="utf-8"))
answers = {}  # entry title -> the rewrite to return
demos = []


def add_cv(case, label):
    doc = fields.new_cv(catalog.get(case["template"]), case["school"], case["lang"], False)
    doc["study_track"] = case["track"]
    fields.apply_edits(doc, case["draft"])
    store.save_cv(doc)
    demos.append((label, doc["id"]))
    return doc


for case in data["cases"]:
    for entry in case["entries"]:
        answers[case["draft"]["sections"][entry["section"]][entry["index"]]["title"]] = entry["answer"]
    add_cv(case, case["title"])

# A CV whose AI answers break the rules: the program refuses them.
first = next(case for case in data["cases"] if case["id"] == "case1")
broken = copy.deepcopy(first)
intern = broken["draft"]["sections"]["intern"][0]
broken["draft"]["sections"]["research"] = []
broken["draft"]["sections"]["intern"] = []
for bad in data["bad_answers"][:2]:
    entry = dict(intern, title="%s（演示：AI %s）" % (intern["title"], bad["title"]))
    broken["draft"]["sections"]["intern"].append(entry)
    answers[entry["title"]] = bad["answer"]
add_cv(broken, "演示：AI 不守规则时，程序会拦住")

# a placeholder key so the page offers AI 优化; it is never sent anywhere (the AI call below is replaced)
store.save_settings({"deepseek_api_key": "demo-placeholder"})


def demo_answer(system, question, temperature=0.3, timeout=45):
    answer = answers.get(question.get("标题"))
    if answer is None:
        raise ai.PolishError("演示里没有准备这段经历的改写。")
    return copy.deepcopy(answer)


ai.chat_json = demo_answer

import app as webapp  # noqa: E402  (creates the Flask app with the demo data folder)

print("演示已启动（数据在 %s）：" % DATA)
for label, cv_id in demos:
    print("  %s\n    http://127.0.0.1:%d/cv/%s/optimize" % (label, PORT, cv_id))
sys.stdout.flush()
webapp.app.run(host="127.0.0.1", port=PORT, debug=False)
