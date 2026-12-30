# -*- coding: utf-8 -*-
"""核心服务测试：库扫描、偏好、路径防护、文件树、插件搜索、自动整理。"""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jets.core import App  # noqa: E402
from jets.plugins import PluginError  # noqa: E402
from jets.treefix import TreeFixError  # noqa: E402


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


class CoreTests(unittest.TestCase):
    def setUp(self):
        self._old_no_auto = os.environ.pop("JETS_NO_AUTO", None)
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.lib = self.root / "library"
        self.lib.mkdir(parents=True)
        _write(self.lib / "albumA" / "001.jpg", b"A" * 64)
        _write(self.lib / "albumA" / "dup.jpg", b"A" * 64)
        _write(self.lib / "albumB" / "clip.mp4", b"fakevideo")
        _write(self.lib / "albumB" / "readme.txt", b"hi")
        self.plugins = self.root / "plugins"
        self.plugins.mkdir(parents=True)
        (self.plugins / "hello.py").write_text(
            'NAME = "Hello"\nDESCRIPTION = "demo"\n\n'
            'def search(query, limit=20, context=None):\n'
            '    return [{"title": query, "subtitle": str(context.get("library_dir", "")), "path": "x"}]\n',
            encoding="utf-8")
        self.app = App(root=self.root)

    def tearDown(self):
        self.app.shutdown()
        if self._old_no_auto is not None:
            os.environ["JETS_NO_AUTO"] = self._old_no_auto
        self.tmp.cleanup()

    def test_library_summary(self):
        data = self.app.library_summary()
        self.assertTrue(data["exists"])
        self.assertEqual(data["count"], 2)
        albums = {a["name"]: a for a in data["albums"]}
        self.assertEqual(albums["albumA"]["images"], 2)
        self.assertEqual(albums["albumA"]["videos"], 0)
        self.assertEqual(albums["albumB"]["videos"], 1)
        self.assertEqual(albums["albumB"]["other"], 1)
        self.assertTrue(albums["albumA"]["cover"].startswith("albumA/"))

    def test_album_items_and_safety(self):
        data = self.app.album_items("albumA")
        self.assertEqual(data["count"], 2)
        self.assertEqual(sorted(i["kind"] for i in data["items"]), ["image", "image"])
        for bad in ("", "../x", "..\\x", "/etc", "a/../../b", "C:/x"):
            with self.assertRaises(ValueError):
                self.app.album_items(bad)
        with self.assertRaises(ValueError):
            self.app.album_items("missing")

    def test_media_paths(self):
        path, mime = self.app.resolve_media("albumA/001.jpg", 0)
        self.assertTrue(path.is_file())
        self.assertEqual(mime, "image/jpeg")
        path2, mime2 = self.app.resolve_media("albumB/clip.mp4", 0)
        self.assertEqual(mime2, "video/mp4")
        with self.assertRaises(ValueError):
            self.app.resolve_media("missing.jpg", 0)

    def test_thumbnail(self):
        try:
            from PIL import Image  # noqa: F401
        except Exception:
            self.skipTest("未安装 Pillow，跳过缩略图测试")
        img = self.lib / "albumA" / "real.png"
        from PIL import Image
        Image.new("RGB", (800, 1200), (10, 120, 200)).save(img)
        path, mime = self.app.resolve_media("albumA/real.png", 200)
        self.assertEqual(mime, "image/jpeg")
        self.assertEqual(path.parent.name, "thumbs")
        self.assertTrue(path.is_file())
        with Image.open(path) as opened:
            self.assertLessEqual(opened.size[0], 200)
            self.assertLessEqual(opened.size[1], 800)

    def test_settings_and_save_prefs(self):
        data = self.app.settings()
        self.assertEqual(data["library_dir"], str(self.lib.resolve()))
        self.assertEqual(data["library_image"], "large")
        self.assertIs(data["tree_auto"], True)
        saved = self.app.save_prefs({"library_image": "none", "tree_auto": False, "log_level": "WARNING"})
        self.assertTrue(saved["ok"])
        self.assertEqual(self.app.settings()["library_image"], "none")
        self.assertIs(self.app.settings()["tree_auto"], False)
        self.assertEqual(self.app.settings()["log_level"], "WARNING")
        self.assertEqual(self.app.status()["library_image"], "none")
        with self.assertRaises(ValueError):
            self.app.save_prefs({"library_dir": str(self.root / "missing")})
        file_like = self.lib / "albumA" / "001.jpg"
        with self.assertRaises(ValueError):
            self.app.save_prefs({"library_dir": str(file_like)})
        # 非法图片档位回退到当前值（不报错、不写入非法值）
        result = self.app.save_prefs({"library_image": "huge"})
        self.assertIsInstance(result, dict)
        self.assertEqual(self.app.settings()["library_image"], "none")

    def test_change_library_dir(self):
        other = self.root / "otherlib"
        (other / "x").mkdir(parents=True)
        _write(other / "x" / "a.png", b"png")
        self.app.save_prefs({"library_dir": str(other)})
        self.assertEqual(self.app.library_dir, other.resolve())
        self.assertEqual(self.app.library_summary()["count"], 1)

    def test_tree_flow(self):
        plan = self.app.tree_scan()
        self.assertGreaterEqual(plan["stats"]["actions"], 1)
        result = self.app.tree_fix()
        self.assertTrue(result["applied"])
        backups = self.app.tree_backups()
        self.assertEqual(len(backups), 1)
        self.app.tree_rollback(backups[0]["name"])
        self.assertTrue((self.lib / "albumA" / "dup.jpg").is_file())
        self.assertEqual(self.app.tree_backups(), [])
        self.app.tree_fix()
        name = self.app.tree_backups()[0]["name"]
        self.app.tree_backup_delete(name)
        self.assertEqual(self.app.tree_backups(), [])
        self.assertTrue(any("文件树整理" in e["text"] for e in self.app.logs()))

    def test_plugins(self):
        items = {p["id"]: p for p in self.app.plugins_list()}
        self.assertIn("hello", items)
        self.assertTrue(items["hello"]["ok"])
        result = self.app.plugin_search("hello", "abc")
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["results"][0]["subtitle"], str(self.lib.resolve()))
        with self.assertRaises(PluginError):
            self.app.plugin_search("hello", "")
        with self.assertRaises(PluginError):
            self.app.plugin_search("nope", "abc")

    def test_logs(self):
        self.app.log("INFO", "hello-log")
        entries = self.app.logs(10)
        self.assertEqual(entries[-1]["text"], "hello-log")
        self.assertTrue(self.app.logs(1)[0]["text"] == "hello-log")
        self.assertTrue((self.root / ".jets" / "logs" / "jets.log").is_file())

    def test_start_auto_disabled_by_env(self):
        os.environ["JETS_NO_AUTO"] = "1"
        self.assertIsNone(self.app.start_auto(delay=0.01))

    def test_start_auto_applies_when_enabled(self):
        self.assertIsNotNone(self.app.start_auto(delay=0.05))
        self.app._auto_thread.join(timeout=8.0)
        self.assertFalse((self.lib / "albumA" / "dup.jpg").exists())
        self.assertEqual(len(self.app.tree_backups()), 1)
        self.assertTrue(any("启动自动整理完成" in e["text"] for e in self.app.logs()))

    def test_start_auto_respects_pref(self):
        self.app.save_prefs({"tree_auto": False})
        self.app.start_auto(delay=0.05)
        self.app._auto_thread.join(timeout=8.0)
        self.assertTrue((self.lib / "albumA" / "dup.jpg").is_file())
        self.assertTrue(any("启动自动整理已关闭" in e["text"] for e in self.app.logs()))

    def test_status(self):
        data = self.app.status()
        for key in ("version", "root", "library_dir", "library_ok", "albums", "tree",
                    "tree_auto", "library_image", "settings", "plugins"):
            self.assertIn(key, data)
        self.assertTrue(data["library_ok"])
        self.assertEqual(data["albums"], 2)
        self.assertEqual(data["plugins"], 1)


if __name__ == "__main__":
    unittest.main()
