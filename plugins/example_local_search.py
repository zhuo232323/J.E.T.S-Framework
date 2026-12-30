# -*- coding: utf-8 -*-
"""示例插件：在本地库目录中按文件名搜索（纯本地，不联网）。

复制本文件改名为 ``my_plugin.py`` 即可作为新插件的起点。
"""
from __future__ import annotations

import os
from pathlib import Path

NAME = "本地文件搜索"
DESCRIPTION = "按文件名在本地库目录中搜索图片 / 视频 / 其它文件（示例插件，纯本地）"
_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".avif",
             ".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v", ".wmv", ".flv")


def search(query, limit=20, context=None):
    context = context or {}
    root = context.get("library_dir") or ""
    needle = str(query or "").strip().lower()
    if not needle or not root or not os.path.isdir(root):
        return []
    base = Path(root)
    found = []
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        for name in sorted(filenames):
            if not name.lower().endswith(_SUFFIXES):
                continue
            if needle not in name.lower():
                continue
            path = Path(dirpath) / name
            rel = path.relative_to(base).as_posix()
            album = rel.split("/")[0] if "/" in rel else "(根目录)"
            try:
                size = path.stat().st_size
            except OSError:
                size = 0
            found.append({
                "title": name,
                "subtitle": "%s · %.1f KB" % (album, size / 1024.0),
                "path": rel,
            })
            if len(found) >= limit:
                return found
    return found
