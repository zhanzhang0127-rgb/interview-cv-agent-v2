"""本机保存：简历、上传的照片、设置（AI 的 Key）。

都放在 data/ 下（不进 GitHub）；测试时用环境变量 CV_DATA_DIR 换成临时文件夹。
"""

import json
import os
import re
import secrets
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ID_RE = re.compile(r"^[0-9a-f]{12}$")
PHOTO_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
PHOTO_MAX_BYTES = 3 * 1024 * 1024


def data_dir():
    path = Path(os.environ.get("CV_DATA_DIR") or (ROOT / "data"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def _cv_dir():
    path = data_dir() / "cvs"
    path.mkdir(exist_ok=True)
    return path


def _write_json(path, value):
    """Write to a temporary file first, so a crash never leaves half a file."""
    handle, temporary = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(handle, "w", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=1)
    os.replace(temporary, path)


def new_id():
    return secrets.token_hex(6)


def valid_id(cv_id):
    return bool(ID_RE.match(cv_id or ""))


def load_cv(cv_id):
    if not valid_id(cv_id):
        return None
    path = _cv_dir() / (cv_id + ".json")
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def save_cv(doc):
    doc["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
    _write_json(_cv_dir() / (doc["id"] + ".json"), doc)


# ------------------------------------------------------------------ photo

def photo_file(cv_id):
    if not valid_id(cv_id):
        return None
    for extension in PHOTO_TYPES.values():
        path = _cv_dir() / (cv_id + "-photo" + extension)
        if path.is_file():
            return path
    return None


def save_photo(cv_id, data, mimetype):
    """Keep one photo per CV; returns an error in plain words, or ''."""
    if mimetype not in PHOTO_TYPES:
        return "照片要用 JPG、PNG 或 WebP 格式。"
    if len(data) > PHOTO_MAX_BYTES:
        return "照片不能超过 3 MB。"
    if not data:
        return "没有收到照片。"
    delete_photo(cv_id)
    (_cv_dir() / (cv_id + "-photo" + PHOTO_TYPES[mimetype])).write_bytes(data)
    return ""


def delete_photo(cv_id):
    path = photo_file(cv_id)
    if path:
        path.unlink()


# ------------------------------------------------------------------ settings

def load_settings():
    path = data_dir() / "settings.json"
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return {}


def save_settings(settings):
    _write_json(data_dir() / "settings.json", settings)


def api_key():
    """The DeepSeek key: from the environment, or the one typed into the settings page."""
    return (os.environ.get("DEEPSEEK_API_KEY") or load_settings().get("deepseek_api_key") or "").strip()
