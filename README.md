# 简历助手（新版 V2）

> **English summary.** A rebuilt, simpler CV maker for students, written from scratch. The home page offers three ways to start; "create now" is built: pick a purpose (job or study) and one of ten templates, then fill the CV in step by step on the left while the chosen template updates on the right. Study templates carry the university's logo and come in Chinese and English. Entries can be polished by AI (DeepSeek); a suggestion replaces the text only when the student accepts it, and suggestions that add numbers or inflated words are refused. The earlier interview-first prototype (V1) lives in its own repository.

## 运行

双击 `start-v2.cmd`，浏览器会打开 http://127.0.0.1:5056 。
也可以自己运行：`python app.py`（需要 Flask 和 requests，见 `requirements.txt`）。

AI 润色要用 DeepSeek 的 Key：在页面右上角「AI 设置」里填，或者设环境变量 `DEEPSEEK_API_KEY`。

## 现在能用的：现在直接创建

1. **选模板：** 先选求职或求学，再从 10 套模板里挑。求学模板可以换学校（西交利物浦大学、利物浦大学、北京大学、清华大学、复旦大学、浙江大学、上海交通大学）和中英文。点开预览，点「用这套模板」。
2. **填写：** 左边一步一步填，每一步只填一块：
   - 求职：基本信息、教育经历、实习经历、项目经历、校园经历、技能证书、获奖荣誉、自我评价；
   - 求学：基本信息、教育经历、科研经历、学术成果、实习经历、获奖荣誉、技能与语言、课外活动。

   右边实时显示选好的模板。改动自动保存。可以上传照片，放不放由自己定。填到一半可以换模板，内容不丢。
3. **AI 润色：** 每段经历和自我评价旁边有「AI 润色」。只发这一段文字和栏目名，不发姓名、电话、邮箱。AI 给出改写，点「采用」才替换；改写里出现原文没有的数字或夸大的词，就不采用。
4. **下载：** 下一步做。

## 数据放在哪

简历、照片和 Key 都存在本机的 `data/` 里（不进 GitHub）。

## 文件

```
app.py                   程序入口和全部页面地址
resume/catalog.py        模板清单（每套的抬头、标题、版式、装饰、颜色）
resume/schools.py        学校清单（校名、校徽、颜色）
resume/fields.py         每种用途要填的栏目；把填的内容排成简历
resume/ai.py             AI 润色和检查
resume/store.py          保存简历、照片和设置
resume/sample.py         模板预览用的虚构学生
templates/               首页、模板页、填写页、AI 设置、一页简历（cv/sheet.html）
static/                  页面样式、填写页脚本、校徽（static/schools/）
tests/                   单元测试（pytest，不联网）
tools/shots.mjs          截图和检查（每套模板是否正好一页）
tools/walk_fill.mjs      浏览器走查：从选模板到填写、AI 润色、换模板
```

## 测试

```
python -m pytest
node tools/walk_fill.mjs <截图文件夹> <工作文件夹>
```

测试不联网，AI 用假的回答；走查用替身 AI（`V2_FAKE_AI=1`）和空的数据文件夹。

## 许可证

公开前确定。校徽来自 Wikimedia Commons 和维基百科，使用条件在公开前一并确定。
