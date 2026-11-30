"""第 3 步「下载」：把一页简历变成打印用的网页和 PDF。Word 版在 word.py。

- 打印用的网页（cv/print.html）：样式直接写在页面里，校徽和照片也换成内嵌的数据，
  这样页面不依赖网址，单独存成文件也能打开。
- PDF：用这台电脑上的 Edge 或 Chrome（无界面）打印这个网页。纸张 A4、不加页眉页脚，
  底色和色带照样打印（见 cv.css 最后一节）。
"""

import base64
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "static"

BROWSERS = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
)
IMAGE_TYPES = {".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
               ".webp": "image/webp"}
_SRC = re.compile(r'src="([^"]+)"')
_PHOTO_URL = re.compile(r"/cv/[0-9a-f]{12}/photo")
_NOT_IN_NAMES = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')


class ExportError(Exception):
    """A download that could not be made; the message is shown to the student as it is."""


def file_title(view, lang):
    """The name of the downloaded file without the extension, e.g. 林小雨_简历 or Siyuan_Chen_CV."""
    name = _NOT_IN_NAMES.sub(" ", view.get("name_given", "") or "").strip()
    name = re.sub(r"\s+", "_" if lang == "en" else "", name)[:40].strip("._ ")
    suffix = "CV" if lang == "en" else "简历"
    return name + "_" + suffix if name else suffix


def css_text():
    return (STATIC / "cv.css").read_text(encoding="utf-8")


def _data_uri(path):
    data = base64.b64encode(path.read_bytes()).decode("ascii")
    return "data:%s;base64,%s" % (IMAGE_TYPES[path.suffix.lower()], data)


def inline_images(html, photo_path=None):
    """Put the logos and the photo into the page itself, so nothing has to be fetched."""
    static_root = STATIC.resolve()

    def swap(match):
        url = match.group(1).replace("&amp;", "&").split("?", 1)[0]
        if url.startswith("/static/"):
            path = (STATIC / url[len("/static/"):]).resolve()
            if static_root in path.parents and path.is_file() and path.suffix.lower() in IMAGE_TYPES:
                return 'src="%s"' % _data_uri(path)
        elif _PHOTO_URL.fullmatch(url) and photo_path and Path(photo_path).suffix.lower() in IMAGE_TYPES:
            return 'src="%s"' % _data_uri(Path(photo_path))
        return match.group(0)

    return _SRC.sub(swap, html)


def find_browser():
    """Edge or Chrome on this computer; V2_PDF_BROWSER can name another Chromium browser."""
    chosen = os.environ.get("V2_PDF_BROWSER", "").strip()
    candidates = [chosen] if chosen else []
    candidates += list(BROWSERS)
    candidates += [shutil.which(name) or "" for name in ("msedge", "chrome", "google-chrome", "chromium")]
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return ""


def html_to_pdf(html, timeout=60):
    """Print the page to an A4 PDF with a headless browser and return the PDF bytes."""
    browser = find_browser()
    if not browser:
        raise ExportError("这台电脑上没有找到 Edge 或 Chrome，暂时生成不了 PDF。可以先下载 Word，或者用「打印」另存为 PDF。")
    work = Path(tempfile.mkdtemp(prefix="cv-v2-pdf-"))
    try:
        page = work / "cv.html"
        page.write_text(html, encoding="utf-8")
        out = work / "cv.pdf"
        command = [
            browser, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
            "--disable-extensions", "--user-data-dir=" + str(work / "profile"),
            "--no-pdf-header-footer", "--print-to-pdf=" + str(out), page.as_uri(),
        ]
        try:
            subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout,
                           check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            raise ExportError("生成 PDF 超时了，请再试一次。")
        except OSError:
            raise ExportError("打不开浏览器，暂时生成不了 PDF。可以先下载 Word。")
        if not out.is_file() or out.stat().st_size == 0:
            raise ExportError("PDF 没有生成出来，请再试一次。")
        return out.read_bytes()
    finally:
        shutil.rmtree(work, ignore_errors=True)
