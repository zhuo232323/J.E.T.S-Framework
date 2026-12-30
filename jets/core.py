# -*- coding: utf-8 -*-
"""核心服务：本地库扫描、文件树整理、偏好设置、插件搜索、内存日志。

只读本地目录，不访问网络；所有写操作都限制在本地库目录与 ``.jets/`` 状态目录内。
"""
from __future__ import annotations

import hashlib
import os
import threading
import time
from collections import deque
from pathlib import Path

from . import __version__ as VERSION
from . import treefix
from .plugins import PluginError, PluginManager
from .prefs import (Prefs, clean_bool, clean_image_mode, clean_log_level,
                    clean_text, now_text)

ROOT = Path(__file__).resolve().parents[1]

IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".avif")
VIDEO_SUFFIXES = (".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v", ".wmv", ".flv")
LOG_MAX = 400


def media_kind(name):
    suffix = Path(str(name)).suffix.lower()
    if suffix in IMAGE_SUFFIXES:
        return "image"
    if suffix in VIDEO_SUFFIXES:
        return "video"
    return "other"


def _walk_media(root):
    root = Path(root)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        for name in sorted(filenames):
            path = Path(dirpath) / name
            if path.is_file() and not path.is_symlink():
                yield path


class App:
    def __init__(self, root=None, library_dir=None):
        self.root = Path(root).resolve() if root else ROOT
        self.state_dir = self.root / ".jets"
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.prefs = Prefs(self.state_dir / "prefs.json")
        self.plugins = PluginManager(self.root / "plugins")
        self._lock = threading.RLock()
        self._logs = deque(maxlen=LOG_MAX)
        self._stop = threading.Event()
        self._auto_thread = None
        if library_dir is not None:
            self.prefs.set("library_dir", str(Path(library_dir).resolve()))
        self.log("INFO", "J.E.T.S Framework %s 已启动" % VERSION)

    # ------------------------------------------------------------ 日志
    def log(self, level, text):
        level = clean_log_level(level, "INFO")
        entry = {"time": now_text(), "level": level, "text": str(text or "")}
        with self._lock:
            self._logs.append(entry)
        try:
            log_dir = self.state_dir / "logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            with open(log_dir / "jets.log", "a", encoding="utf-8") as fh:
                fh.write("%s [%s] %s\n" % (entry["time"], level, entry["text"]))
        except OSError:
            pass
        return entry

    def logs(self, limit=150):
        try:
            count = max(1, min(LOG_MAX, int(limit)))
        except (TypeError, ValueError):
            count = 150
        with self._lock:
            return list(self._logs)[-count:]

    # ------------------------------------------------------------ 设置
    @property
    def library_dir(self):
        raw = self.prefs.get("library_dir") or "library"
        path = Path(str(raw))
        if not path.is_absolute():
            path = self.root / path
        return path.resolve()

    def settings(self):
        data = dict(self.prefs.all())
        data["library_dir"] = str(self.library_dir)
        data["library_ok"] = self.library_dir.is_dir()
        data["root"] = str(self.root)
        data["version"] = VERSION
        return data

    def save_prefs(self, values):
        if not isinstance(values, dict):
            raise ValueError("请求体必须是对象")
        cleaned = {}
        if "library_dir" in values:
            raw = clean_text(values.get("library_dir"))
            if not raw:
                raise ValueError("库目录不能为空")
            path = Path(raw)
            if not path.is_absolute():
                path = self.root / path
            path = path.resolve()
            if not path.exists():
                raise ValueError("库目录不存在：%s" % path)
            if not path.is_dir():
                raise ValueError("库目录不是文件夹：%s" % path)
            cleaned["library_dir"] = str(path)
        if "library_image" in values:
            cleaned["library_image"] = clean_image_mode(values.get("library_image"),
                                                        clean_image_mode(self.prefs.get("library_image")))
        if "tree_auto" in values:
            cleaned["tree_auto"] = clean_bool(values.get("tree_auto"), clean_bool(self.prefs.get("tree_auto"), True))
        if "log_level" in values:
            cleaned["log_level"] = clean_log_level(values.get("log_level"), clean_log_level(self.prefs.get("log_level")))
        old_dir = str(self.library_dir)
        if cleaned:
            self.prefs.update(cleaned)
        if cleaned.get("library_dir") and cleaned["library_dir"] != old_dir:
            self.log("INFO", "库目录已更新：%s" % cleaned["library_dir"])
        self.log("INFO", "配置已保存")
        return {"ok": True, "prefs": self.prefs.all(), "settings": self.settings()}

    # ------------------------------------------------------------ 本地库
    def _safe_path(self, rel):
        text = str(rel or "").replace("\\", "/").strip()
        if not text:
            raise ValueError("缺少路径参数")
        if text.startswith("/") or ":" in text or ".." in text.split("/"):
            raise ValueError("非法路径：%s" % rel)
        target = (self.library_dir / text).resolve()
        try:
            target.relative_to(self.library_dir)
        except ValueError:
            raise ValueError("路径越界：%s" % rel)
        return target, text.strip("/")

    def _rel(self, path):
        try:
            return Path(path).resolve().relative_to(self.library_dir).as_posix()
        except ValueError:
            return Path(path).as_posix()

    def library_summary(self):
        lib = self.library_dir
        albums = []
        if lib.is_dir():
            for entry in sorted(lib.iterdir(), key=lambda p: p.name.lower()):
                if not entry.is_dir() or entry.name.startswith("."):
                    continue
                images = videos = other = 0
                size = 0
                cover = ""
                for path in _walk_media(entry):
                    kind = media_kind(path.name)
                    if kind == "image":
                        images += 1
                    elif kind == "video":
                        videos += 1
                    else:
                        other += 1
                    if not cover and kind in ("image", "video"):
                        cover = self._rel(path)
                    try:
                        size += path.stat().st_size
                    except OSError:
                        pass
                if images + videos + other == 0:
                    continue
                albums.append({
                    "name": entry.name, "rel": entry.name,
                    "images": images, "videos": videos, "other": other,
                    "cover": cover, "size": size, "size_human": treefix.human_size(size),
                })
        return {"library_dir": str(lib), "exists": lib.is_dir(), "albums": albums, "count": len(albums)}

    def album_items(self, rel):
        target, safe_rel = self._safe_path(rel)
        if not target.is_dir():
            raise ValueError("本子/目录不存在：%s" % safe_rel)
        items = []
        for path in _walk_media(target):
            kind = media_kind(path.name)
            try:
                stat = path.stat()
            except OSError:
                continue
            items.append({
                "name": path.name, "rel": self._rel(path), "kind": kind,
                "size": stat.st_size, "size_human": treefix.human_size(stat.st_size),
                "mtime": int(stat.st_mtime),
            })
        return {"rel": safe_rel, "name": target.name, "items": items, "count": len(items)}

    def media_path(self, rel):
        target, safe_rel = self._safe_path(rel)
        if not target.is_file():
            raise ValueError("文件不存在：%s" % safe_rel)
        return target

    def resolve_media(self, rel, width=0):
        """返回 (Path, mime)。width>0 且为图片时尝试用 Pillow 生成缩略图（失败回退原图）。"""
        path = self.media_path(rel)
        suffix = path.suffix.lower()
        mime = "application/octet-stream"
        if suffix in (".jpg", ".jpeg"):
            mime = "image/jpeg"
        elif suffix == ".png":
            mime = "image/png"
        elif suffix == ".webp":
            mime = "image/webp"
        elif suffix == ".gif":
            mime = "image/gif"
        elif suffix == ".bmp":
            mime = "image/bmp"
        elif suffix == ".avif":
            mime = "image/avif"
        elif suffix == ".mp4":
            mime = "video/mp4"
        elif suffix == ".webm":
            mime = "video/webm"
        elif suffix == ".mkv":
            mime = "video/x-matroska"
        elif suffix == ".mov":
            mime = "video/quicktime"
        if not width or suffix not in IMAGE_SUFFIXES:
            return path, mime
        try:
            from PIL import Image
        except Exception:  # noqa: BLE001 - Pillow 是可选依赖
            return path, mime
        try:
            stat = path.stat()
            key = hashlib.sha1(("%s|%d|%d|%d" % (rel, stat.st_size, int(stat.st_mtime), int(width))).encode("utf-8")).hexdigest()
            thumbs = self.state_dir / "thumbs"
            thumbs.mkdir(parents=True, exist_ok=True)
            cache = thumbs / (key + ".jpg")
            if not cache.is_file():
                with Image.open(path) as img:
                    img = img.convert("RGB")
                    img.thumbnail((int(width), int(width) * 4))
                    img.save(cache, "JPEG", quality=82)
            return cache, "image/jpeg"
        except Exception:  # noqa: BLE001 - 缩略图失败不影响查看原图
            return path, mime

    # ------------------------------------------------------------ 文件树维护
    def tree_scan(self):
        return treefix.scan(self.library_dir)

    def tree_fix(self):
        with self._lock:
            result = treefix.apply(self.library_dir)
            if result.get("applied"):
                self.log("INFO", "文件树整理完成：%s（备份 %s）" % (result.get("message"), result.get("backup")))
            else:
                self.log("INFO", "文件树整理：%s" % result.get("message"))
            return result

    def tree_backups(self):
        if not self.library_dir.is_dir():
            return []
        return treefix.list_backups(self.library_dir)

    def tree_rollback(self, name):
        with self._lock:
            result = treefix.rollback(self.library_dir, name)
            if result.get("ok"):
                self.log("INFO", "已回滚备份 %s（恢复 %d 项）" % (name, result.get("restored", 0)))
            else:
                self.log("WARNING", "回滚备份 %s 未完全成功：%s" % (name, "；".join(result.get("errors") or [])))
            return result

    def tree_backup_delete(self, name):
        with self._lock:
            result = treefix.delete_backup(self.library_dir, name)
            self.log("INFO", "已删除备份 %s" % name)
            return result

    # ------------------------------------------------------------ 插件
    def plugins_list(self):
        return self.plugins.list()

    def plugin_search(self, plugin_id, query, limit=20):
        context = {"library_dir": str(self.library_dir)}
        return self.plugins.search(plugin_id, query, limit=limit, context=context)

    # ------------------------------------------------------------ 状态与自动整理
    def status(self):
        lib = self.library_dir
        summary = self.library_summary()
        versions = {}
        try:
            versions = treefix.scan(lib)["stats"] if lib.is_dir() else {}
        except TreeFixError:
            versions = {}
        versions.pop("files", None)
        return {
            "version": VERSION,
            "root": str(self.root),
            "library_dir": str(lib),
            "library_ok": lib.is_dir(),
            "albums": summary["count"],
            "tree": versions,
            "tree_auto": clean_bool(self.prefs.get("tree_auto"), True),
            "library_image": clean_image_mode(self.prefs.get("library_image")),
            "settings": self.settings(),
            "plugins": len(self.plugins_list()),
        }

    def start_auto(self, delay=3.0):
        """启动后延时检查文件树；有需要整理的内容时自动执行（可在设置里关闭）。"""
        if os.environ.get("JETS_NO_AUTO") == "1":
            self.log("INFO", "已通过环境变量 JETS_NO_AUTO=1 关闭启动自动整理")
            return None
        if self._auto_thread is not None and self._auto_thread.is_alive():
            return self._auto_thread

        def worker():
            if self._stop.wait(max(0.0, float(delay))):
                return
            if not clean_bool(self.prefs.get("tree_auto"), True):
                self.log("INFO", "启动自动整理已关闭（设置项 tree_auto）")
                return
            if not self.library_dir.is_dir():
                self.log("WARNING", "启动自动整理跳过：库目录不存在 %s" % self.library_dir)
                return
            try:
                plan = treefix.scan(self.library_dir)
                if not plan["stats"]["actions"]:
                    self.log("INFO", "启动自动整理：文件树无需处理")
                    return
                result = self.tree_fix()
                if result.get("applied"):
                    self.log("INFO", "启动自动整理完成：%s" % result.get("message"))
            except Exception as exc:  # noqa: BLE001 - 后台线程不能把异常抛给主流程
                self.log("WARNING", "启动自动整理失败：%s" % exc)

        self._auto_thread = threading.Thread(target=worker, name="jets-tree-auto", daemon=True)
        self._auto_thread.start()
        return self._auto_thread

    def shutdown(self):
        self._stop.set()


# 兼容：treefix.TreeFixError 在状态汇总里捕获
TreeFixError = treefix.TreeFixError
