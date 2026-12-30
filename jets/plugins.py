# -*- coding: utf-8 -*-
"""插件式搜索：从 ``plugins/`` 目录加载简单的 Python 插件。

插件约定（见 ``plugins/example_local_search.py``）：

- 模块级 ``NAME``（必填，展示名）、``DESCRIPTION``（可选）；
- 函数 ``search(query, limit=20, context=None)``，返回列表，每项为
  ``{"title": "...", "subtitle": "...", "path": "..."}``；
- ``context`` 里会传入 ``{"library_dir": "<本地库绝对路径>"}``。

插件只在本机运行，框架不会把查询或文件路径发送到网络。
"""
from __future__ import annotations

import importlib.util
import traceback
from pathlib import Path

MAX_QUERY = 120
MAX_LIMIT = 50


class PluginError(ValueError):
    """插件不存在、加载失败或执行出错。"""


def _clean_limit(limit):
    try:
        value = int(limit)
    except (TypeError, ValueError):
        value = 20
    return max(1, min(MAX_LIMIT, value))


class PluginManager:
    def __init__(self, plugins_dir):
        self.dir = Path(plugins_dir)
        self._modules = {}

    def _module_files(self):
        if not self.dir.is_dir():
            return []
        out = []
        for path in sorted(self.dir.glob("*.py")):
            if path.name.startswith("_"):
                continue
            out.append(path)
        return out

    def _load(self, path):
        path = Path(path)
        try:
            mtime = path.stat().st_mtime
        except OSError as exc:
            raise PluginError("插件文件不可读：%s" % path.name)
        cached = self._modules.get(str(path))
        if cached and cached[0] == mtime:
            return cached[1]
        module_id = "jets_plugin_%s" % path.stem
        try:
            spec = importlib.util.spec_from_file_location(module_id, str(path))
            if spec is None or spec.loader is None:
                raise PluginError("无法加载插件：%s" % path.name)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
        except PluginError:
            raise
        except Exception as exc:  # noqa: BLE001 - 插件是外部代码，错误要转成可读提示
            raise PluginError("插件加载失败 %s：%s" % (path.name, exc))
        self._modules[str(path)] = (mtime, module)
        return module

    def _find(self, plugin_id):
        text = str(plugin_id or "").strip()
        if not text or "/" in text or "\\" in text or ".." in text:
            raise PluginError("插件标识不合法：%s" % plugin_id)
        for path in self._module_files():
            if path.stem == text:
                return path
        raise PluginError("插件不存在：%s" % plugin_id)

    def list(self):
        out = []
        for path in self._module_files():
            entry = {"id": path.stem, "name": path.stem, "description": "", "ok": True, "error": ""}
            try:
                module = self._load(path)
                entry["name"] = str(getattr(module, "NAME", "") or path.stem)
                entry["description"] = str(getattr(module, "DESCRIPTION", "") or "")
                if not callable(getattr(module, "search", None)):
                    entry["ok"] = False
                    entry["error"] = "缺少 search(query, limit=20, context=None) 函数"
            except PluginError as exc:
                entry["ok"] = False
                entry["error"] = str(exc)
            out.append(entry)
        return out

    def search(self, plugin_id, query, limit=20, context=None):
        text = str(query or "").strip()
        if not text:
            raise PluginError("请输入搜索关键词")
        if len(text) > MAX_QUERY:
            raise PluginError("搜索关键词过长（最多 %d 个字符）" % MAX_QUERY)
        path = self._find(plugin_id)
        module = self._load(path)
        func = getattr(module, "search", None)
        if not callable(func):
            raise PluginError("插件 %s 缺少 search 函数" % plugin_id)
        count = _clean_limit(limit)
        try:
            raw = func(text, limit=count, context=dict(context or {}))
        except Exception as exc:  # noqa: BLE001
            raise PluginError("插件 %s 执行失败：%s" % (plugin_id, exc))
        results = []
        for item in list(raw or [])[:count]:
            if not isinstance(item, dict):
                continue
            results.append({
                "title": str(item.get("title") or ""),
                "subtitle": str(item.get("subtitle") or ""),
                "path": str(item.get("path") or ""),
            })
        return {"plugin": plugin_id, "query": text, "results": results, "count": len(results),
                "error": ""}
