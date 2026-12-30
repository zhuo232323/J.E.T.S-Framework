# -*- coding: utf-8 -*-
"""插件加载与搜索测试。"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from jets.plugins import PluginError, PluginManager  # noqa: E402

GOOD_PLUGIN = '''
NAME = "测试插件"
DESCRIPTION = "仅用于单元测试"

def search(query, limit=20, context=None):
    out = []
    for i in range(5):
        out.append({"title": "%s-%d" % (query, i), "subtitle": "sub", "path": "p/%d.txt" % i})
    return out[:limit]
'''

NO_SEARCH_PLUGIN = 'NAME = "没有搜索"\n'

BROKEN_PLUGIN = 'NAME = "坏插件"\ndef search(:\n'


class PluginTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name) / "plugins"
        self.dir.mkdir()
        (self.dir / "good.py").write_text(GOOD_PLUGIN, encoding="utf-8")
        (self.dir / "nosearch.py").write_text(NO_SEARCH_PLUGIN, encoding="utf-8")
        (self.dir / "broken.py").write_text(BROKEN_PLUGIN, encoding="utf-8")
        (self.dir / "_private.py").write_text(GOOD_PLUGIN, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_list(self):
        manager = PluginManager(self.dir)
        items = {item["id"]: item for item in manager.list()}
        self.assertEqual(sorted(items), ["broken", "good", "nosearch"])
        self.assertTrue(items["good"]["ok"])
        self.assertEqual(items["good"]["name"], "测试插件")
        self.assertEqual(items["good"]["description"], "仅用于单元测试")
        self.assertFalse(items["nosearch"]["ok"])
        self.assertIn("search", items["nosearch"]["error"])
        self.assertFalse(items["broken"]["ok"])
        self.assertTrue(items["broken"]["error"])

    def test_search(self):
        manager = PluginManager(self.dir)
        result = manager.search("good", "abc", limit=3)
        self.assertEqual(result["plugin"], "good")
        self.assertEqual(result["count"], 3)
        self.assertEqual(result["results"][0]["title"], "abc-0")
        self.assertEqual(result["results"][0]["path"], "p/0.txt")

    def test_search_errors(self):
        manager = PluginManager(self.dir)
        with self.assertRaises(PluginError):
            manager.search("good", "   ")
        with self.assertRaises(PluginError):
            manager.search("good", "x" * 500)
        with self.assertRaises(PluginError):
            manager.search("missing", "abc")
        with self.assertRaises(PluginError):
            manager.search("../good", "abc")
        with self.assertRaises(PluginError):
            manager.search("broken", "abc")

    def test_missing_plugins_dir(self):
        manager = PluginManager(Path(self.tmp.name) / "none")
        self.assertEqual(manager.list(), [])

    def test_repo_example_plugin(self):
        manager = PluginManager(ROOT / "plugins")
        items = {item["id"]: item for item in manager.list()}
        self.assertIn("example_local_search", items)
        self.assertTrue(items["example_local_search"]["ok"])
        result = manager.search("example_local_search", "找不到的关键词 xyz", context={"library_dir": self.tmp.name})
        self.assertEqual(result["count"], 0)


if __name__ == "__main__":
    unittest.main()
