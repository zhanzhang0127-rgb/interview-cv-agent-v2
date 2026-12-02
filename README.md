# 简历助手（新版 V2）

> **English summary.** A rebuilt, simpler CV maker for students, written from scratch. The home page offers three ways to start, all built. "New CV": pick a purpose (job or study) and one of ten templates, then fill the CV in step by step on the left while the chosen template updates on the right. "Import CV": pick a template, then import a PDF, Word (.docx), TXT or Markdown file, or paste any text; the text is split into the template's sections on the student's machine (no AI), and anything not recognised is listed for the student to place. Study templates carry the university's logo and come in Chinese and English. Entries can be polished by AI (DeepSeek); a suggestion replaces the text only when the student accepts it, and suggestions that add numbers or inflated words are refused. For study CVs, an optimisation step scores the CV against patterns found in 79 public CVs and rewrites entries with our own rule set (one for taught master's, one for research degrees); once a rewrite is accepted, the preview can switch between the CV before and after optimisation. The last step shows the CV as it will be saved and downloads it as a one-page A4 PDF (printed by the computer's Edge or Chrome) or as an editable Word file laid out like the chosen template, or prints it. "Chat": one page with a conversation on the left and the CV on the right. A fixed script asks what the CV is for, lets the student pick a template inside the conversation, then asks for the basics, education and each section in turn; AI only turns what the student says about an experience into a CV entry (and asks one follow-up question when the dates or the work itself are missing), each entry is written into the CV only after the student confirms it, written entries can be changed later, and when the student has nothing for a section the conversation offers one or two prompts before skipping it. The earlier interview-first prototype (V1) lives in its own repository.

## 运行

双击 `start-v2.cmd`，浏览器会打开 http://127.0.0.1:5056 。
也可以自己运行：`python app.py`（需要 Flask、requests 和 python-docx，见 `requirements.txt`）。
下载 PDF 要用这台电脑上的 Edge 或 Chrome；都没有时可以下载 Word，或者用「打印」另存为 PDF。

AI 润色要用 DeepSeek 的 Key：在页面右上角「AI 设置」里填，或者设环境变量 `DEEPSEEK_API_KEY`。

## 现在能用的：三个入口

首页有三个入口：**新建简历**、**导入简历**、**对话创建**。前两个是四步：选模板 → 填写（或导入）→ 优化 → 下载；对话创建在一个页面里完成（见下面最后一节）。

1. **选模板：** 先选求职或求学，再从 10 套模板里挑。求学模板可以换学校（西交利物浦大学、利物浦大学、北京大学、清华大学、复旦大学、浙江大学、上海交通大学）和中英文。点开预览，点「用这套模板」。
2. **填写：** 左边一步一步填，每一步只填一块：
   - 求职：基本信息、教育经历、实习经历、项目经历、校园经历、技能证书、获奖荣誉、自我评价；
   - 求学：基本信息、教育经历、科研经历、学术成果、实习经历、获奖荣誉、技能与语言、课外活动。

   右边实时显示选好的模板。改动自动保存。可以上传照片，放不放由自己定。填到一半可以换模板，内容不丢。

   **导入简历时，这一步是「导入」：**
   - 拖入或选择 PDF、Word（.docx）、TXT、Markdown 文件（不超过 8 MB），或者直接粘贴任何文字。
   - 程序在本机按标题、日期和常见写法拆成栏目，不调用 AI，也不发到网上：姓名、电话、邮箱、教育（GPA、课程）、每段经历的名称、角色、时间、地点和要点，以及获奖、技能、学术成果、课外活动。
   - PDF 里被页边截断的行按位置接回去：缩在项目符号文字下面的行属于这一条；Word 导出的 PDF 每段末尾有空格，没有空格的宽行接下一行。不写日期的项目按名称分开；一段放不下的内容不截掉，退回给学生放。
   - 导入以后先到「导入结果」：每个栏目认出了多少；认不出来的内容不丢，预选一个最可能的栏目，点「放入」或「忽略」；可以查看原文。再一步一步核对修改，和新建简历的填写页一样。
   - 旧版 .doc、扫描件、加密 PDF、读出来是乱码的 PDF（字体没带文字信息，多见于 LaTeX），会提示改用 .docx 或粘贴文字。
3. **AI 润色：** 每段经历和自我评价旁边有「AI 润色」。只发这一段文字和栏目名，不发姓名、电话、邮箱。AI 给出改写，点「采用」才替换；改写里出现原文没有的数字或夸大的词，就不采用。
4. **优化（求学简历）：** 填完点「下一步：优化」。
   - **评分：** 把简历和 79 份样本的共同点逐项对照（样本和统计在本机的产品迭代记录里），每一项写明依据；没做到的点一下回到对应的填写步骤。
   - **AI 优化：** 按我们从样本里总结的规则改写每段科研和实习经历：每条写出做了什么、怎么做、做出了什么，原文里的信息一个不丢。规则在 `resume/rules/`，分「授课型硕士」和「研究型硕士或博士」两套。
   - **优化前 / 优化后：** 采用过一次以后，预览上方可以切换，看整页简历改之前和改之后的样子。
   - **底线：** 学校、成绩、公司、时间和数字不改不编；科研和项目经历可以补全写法，补上的行标「AI 补充」，留不留由学生决定。
   - **自己改：** 每段经历也可以自己改写；AI 给出的每一行都能先改再采用。
   - **求职简历：** 优化规则还没做，优化页写“即将推出”。
5. **下载：** 优化页点「下一步：下载」。下载页左边是下载以后的样子，右边下载 PDF（一页 A4）或 Word（按所选模板排，可以接着改），也可以直接打印。超过一页、选了放照片却没上传时会提示。

### 对话创建

一个页面：左边对话，右边实时预览，下载 PDF、Word 和打印都在预览上方，不跳页。
- **问什么由脚本定**（`resume/chat.py`）：先问求职还是留学；留学再问学校和简历语言；在对话里选模板（4 套小图，「看全部」看 10 套，之后随时能换）；再问姓名、性别和年龄（只问求职，可以不写）、电话、邮箱、城市、照片、求职意向或申请方向（留学再问授课型还是研究型）；然后是教育（成绩、课程），按用途问各栏经历，最后完成。
- **AI 只做两件事：** 把学生说的一段经历整理成简历条目（规则在 `resume/rules/chat_entry.md`）；缺最关键的信息（时间、做了什么）时追问一句。求职简历的自我评价可以请 AI 按已写好的内容起草（`chat_summary.md`）。发给 AI 的只有这一段经历、栏目和方向，不发姓名、电话、邮箱；整理结果照样检查，不能出现学生没说过的数字和夸大的词。
- **先确认再写进简历：** 每段整理好后给学生看，点「对，写进简历」才写；可以「改一下」（直接说要改什么），也可以「不要了」。写好的段落随时可以点「改这段」回来改。
- **没有经历时：** 学生说“没有”，先给一两个提示帮他想起来（课程大作业、比赛、社团、兼职……），还是没有再跳过这一栏。
- **学校不在清单里：** 抬头用写着学校简称的圆形标记和中性的颜色，不会借用别的学校的校徽。
- **没有 AI 的 Key 也能用：** 经历按原话记下。对话存在简历里，关掉再打开还能接着聊。
- **随时直接提要求**（`resume/chat_tools.py`）：机器人有一套工具，比如“把实习的时间改成……”“删掉第二条获奖”“电话改成……”“我还想补一段项目”“把这些改成中文的”“换个蓝色的模板”“优化第一段科研经历”“下载 PDF”。改文字的先给卡片确认；换模板、跳转、下载直接做；删除和改基本信息直接做，可以撤销。常见说法用规则认，不需要 AI；认不出的交给 AI（`rules/chat_tools.md`），AI 只能从这些工具里挑一个。没有 Key 时提示去「AI 设置」填。整份翻译按 `rules/chat_translate.md`，翻完检查结构和数字。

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
resume/importer.py       导入：读 PDF、Word、TXT、Markdown；在本机拆成栏目；放入没认出来的内容
resume/chat.py           对话创建：问题脚本、每一步怎么理解回答、请 AI 整理经历、确认后写进简历
resume/chat_tools.py     对话创建的工具：在对话里随时提要求（改内容、改语言、换模板、跳转、下载、优化）
resume/review.py         优化：和样本逐项对照的评分
resume/optimize.py       优化：按规则让 AI 改写一段经历，并检查改写
resume/rules/            优化规则（求学：公共规则、授课型、研究型、输出格式）和样本统计；对话创建的规则（chat_entry.md、chat_summary.md、chat_tools.md、chat_translate.md）
resume/export.py         下载：打印用的页面、用 Edge 或 Chrome 生成 PDF、文件名
resume/word.py           下载：按模板排的 Word 版（python-docx）
templates/               首页、模板页、导入页、填写页、优化页、下载页、对话页（chat.html）、AI 设置、一页简历（cv/sheet.html）、打印页（cv/print.html）
static/                  页面样式、各页脚本、校徽（static/schools/，Word 用的 PNG 在 static/schools/png/）
tests/                   单元测试（pytest，不联网）；tests/fixtures/ 里是测导入用的虚构简历：自己模板导出的两份 PDF，
                         一份照常见 Word 简历版式写的 .docx 和它导出的 PDF（make_word_style.py 生成）
tools/shots.mjs          截图和检查（每套模板是否正好一页）
tools/walk_fill.mjs      浏览器走查：从选模板到填写、AI 润色、换模板
tools/walk_download.mjs  浏览器走查：首页到下载，真的点下载 PDF 和 Word
tools/walk_optimize.mjs  浏览器走查：优化页的评分、AI 优化、采用、换申请类型
tools/walk_import.mjs    浏览器走查：首页 → 导入简历 → 粘贴、放入 → 导入 PDF → 核对 → 优化（自己改）→ 下载
tools/walk_chat.mjs      浏览器走查：首页 → 对话创建 → 选模板 → 基本信息 → 各栏经历（追问、改一下、没有时的提示）→ 完成 → 改这段
tools/logo_png.mjs       把 SVG 校徽画成 PNG（Word 不认 SVG）
tools/demo_server.py     演示：另开一份程序（端口 5057、临时数据），放进虚构学生的完整初稿和事先按规则写好的改写，以及两段完整的对话
```

## 测试

```
python -m pytest
node tools/walk_fill.mjs <截图文件夹> <工作文件夹>
node tools/walk_download.mjs <截图文件夹> <工作文件夹>
node tools/walk_optimize.mjs <截图文件夹> <工作文件夹>
node tools/walk_import.mjs <截图文件夹> <工作文件夹>
node tools/walk_chat.mjs <截图文件夹> <工作文件夹>
```

测试不联网，AI 用假的回答；其中一项会用这台电脑上的 Edge 真的生成一份 PDF（没有 Edge 或 Chrome 时跳过）。走查用替身 AI（`V2_FAKE_AI=1`）和空的数据文件夹。

## 许可证

还没有选定。校徽来自 Wikimedia Commons 和维基百科，归各学校所有。
