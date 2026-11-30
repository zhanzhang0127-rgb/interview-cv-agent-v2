# 简历助手（新版 V2）

> **English summary.** A rebuilt, simpler CV maker for students, written from scratch. Every path starts with choosing a template: first the purpose (job application or study application), then one of ten templates for that purpose. Study templates carry the university's name and emblem and come in Chinese and English. The earlier interview-first prototype (V1) lives in its own repository. Current step: V2-02, the template gallery.

新版从头写，不沿用旧版的代码。现在做到 **V2-02：选模板**。

## 运行

双击 `start-v2.cmd`，浏览器会打开 http://127.0.0.1:5056 。
也可以自己运行：`python app.py`（需要 Flask，见 `requirements.txt`）。

## 现在有什么

- **先选用途：** 求职，或求学。
- **求职 10 套模板：** 照着常见求职网站的版式做，每套都写明照着的是哪一套。
- **求学 10 套模板：** 抬头带学校校徽和校名。可以换学校（西交利物浦大学、利物浦大学、北京大学、清华大学、复旦大学、浙江大学、上海交通大学），也可以换中文或英文。
- **照片：** 放不放由用户决定。
- **预览：** 点开任意一套看整页 A4，上方有「返回模板」。

示例里的学生、公司和数字都是虚构的。校徽现在是画出来的占位图，学校颜色是近似色。

## 文件

```
app.py                 程序入口：模板列表页 /templates、整页预览 /preview/<模板>
resume/catalog.py      模板清单（每套的抬头、标题、版式、装饰、颜色）
resume/schools.py      学校清单（中英文校名、简称、颜色、校徽文件）
resume/sample.py       虚构的示例学生（求职中文版；求学中英文版）
templates/gallery.html 模板列表页
templates/cv/page.html 一页 A4 简历，20 套模板共用
static/cv.css          简历样式；static/app.css 页面样式
tests/                 单元测试（pytest）
tools/shots.mjs        截图和检查（每套模板是否正好一页）
```

## 测试

```
python -m pytest
node tools/shots.mjs <输出文件夹> <工作文件夹> "mjob=measure:j01,j02~photo=1|794x1123"
```

`shots.mjs` 用无界面的 Edge 打开页面截图，并量每套模板的高度，超过一页 A4 会报出来。

## 许可证

公开前确定。
