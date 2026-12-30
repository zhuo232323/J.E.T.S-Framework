# -*- coding: utf-8 -*-
"""界面偏好持久化：JSON 文件、线程安全、原子写。

只保存框架自身的少量设置；不保存账号、令牌或本机敏感配置。
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

IMAGE_MODES = ("large", "thumb", "none")
LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")

DEFAULTS = {
    "library_dir": "library",   # 本地库目录（相对仓库根或绝对路径）
    "library_image": "large",   # 库页图片显示：large / thumb / none
    "tree_auto": True,          # 启动后自动检查并整理文件树
    "log_level": "INFO",
}
ALLOWED = tuple(DEFAULTS)


def clean_image_mode(value, default="large"):
    text = str(value or "").strip().lower()
    if text in IMAGE_MODES:
        return text
    return default


def clean_bool(value, default=True):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value if value is not None else "").strip().lower()
    if text in ("1", "true", "yes", "on"):
        return True
    if text in ("0", "false", "no", "off"):
        return False
    return default


def clean_log_level(value, default="INFO"):
    text = str(value or "").strip().upper()
    return text if text in LOG_LEVELS else default


def clean_text(value, default=""):
    text = str(value if value is not None else "").strip()
    return text if text else default


class Prefs:
    """简单的键值偏好存储，写入时先写临时文件再替换。"""

    def __init__(self, path, defaults=None):
        self.path = Path(path)
        self.defaults = dict(defaults or DEFAULTS)
        self._lock = threading.RLock()
        self._values = {}
        self._load()

    def _load(self):
        with self._lock:
            data = {}
            try:
                raw = self.path.read_text(encoding="utf-8")
                parsed = json.loads(raw) if raw.strip() else {}
                if isinstance(parsed, dict):
                    data = {k: v for k, v in parsed.items() if k in self.defaults}
            except (OSError, ValueError):
                data = {}
            self._values = data

    def _save_locked(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(self._values, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    def get(self, key, default=None):
        with self._lock:
            if key in self._values:
                return self._values[key]
        if default is not None:
            return default
        return self.defaults.get(key)

    def set(self, key, value):
        if key not in self.defaults:
            raise KeyError("未知的偏好项：%s" % key)
        with self._lock:
            self._values[key] = value
            self._save_locked()

    def update(self, values):
        changed = {}
        for key, value in (values or {}).items():
            if key in self.defaults:
                changed[key] = value
        if not changed:
            return self.all()
        with self._lock:
            self._values.update(changed)
            self._save_locked()
        return self.all()

    def all(self):
        with self._lock:
            merged = dict(self.defaults)
            merged.update(self._values)
        return {k: merged.get(k, self.defaults.get(k)) for k in ALLOWED}

    def reset(self):
        with self._lock:
            self._values = {}
            try:
                self.path.unlink()
            except OSError:
                pass
        return self.all()


def now_text():
    return time.strftime("%Y-%m-%d %H:%M:%S")
