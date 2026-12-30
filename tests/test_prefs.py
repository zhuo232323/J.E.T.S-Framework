# -*- coding: utf-8 -*-
"""偏好设置测试：默认值、持久化、清洗函数、容错。"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jets import prefs as prefs_mod  # noqa: E402
from jets.prefs import Prefs, clean_bool, clean_image_mode, clean_log_level, clean_text  # noqa: E402


class CleanTests(unittest.TestCase):
    def test_clean_image_mode(self):
        self.assertEqual(clean_image_mode("large"), "large")
        self.assertEqual(clean_image_mode("THUMB"), "thumb")
        self.assertEqual(clean_image_mode(" none "), "none")
        self.assertEqual(clean_image_mode("bad"), "large")
        self.assertEqual(clean_image_mode(None, "thumb"), "thumb")
        self.assertEqual(prefs_mod.IMAGE_MODES, ("large", "thumb", "none"))

    def test_clean_bool(self):
        self.assertTrue(clean_bool("1"))
        self.assertTrue(clean_bool("yes"))
        self.assertTrue(clean_bool(True))
        self.assertFalse(clean_bool("0"))
        self.assertFalse(clean_bool("off"))
        self.assertFalse(clean_bool(False))
        self.assertTrue(clean_bool("???", True))
        self.assertFalse(clean_bool("???", False))

    def test_clean_log_level(self):
        self.assertEqual(clean_log_level("info"), "INFO")
        self.assertEqual(clean_log_level("debug"), "DEBUG")
        self.assertEqual(clean_log_level("nope"), "INFO")
        self.assertEqual(clean_log_level(None, "WARNING"), "WARNING")

    def test_clean_text(self):
        self.assertEqual(clean_text("  abc  "), "abc")
        self.assertEqual(clean_text("   ", "fallback"), "fallback")
        self.assertEqual(clean_text(None), "")


class PrefsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / ".jets" / "prefs.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_defaults(self):
        store = Prefs(self.path)
        self.assertFalse(self.path.exists())
        data = store.all()
        self.assertEqual(data["library_dir"], "library")
        self.assertEqual(data["library_image"], "large")
        self.assertIs(data["tree_auto"], True)
        self.assertEqual(data["log_level"], "INFO")

    def test_set_persist_and_reload(self):
        store = Prefs(self.path)
        store.set("library_image", "thumb")
        store.set("tree_auto", False)
        store.set("log_level", "WARNING")
        store.set("library_dir", "D:/demo/lib")
        self.assertTrue(self.path.is_file())
        again = Prefs(self.path)
        data = again.all()
        self.assertEqual(data["library_image"], "thumb")
        self.assertFalse(data["tree_auto"])
        self.assertEqual(data["log_level"], "WARNING")
        self.assertEqual(data["library_dir"], "D:/demo/lib")

    def test_unknown_key_rejected(self):
        store = Prefs(self.path)
        with self.assertRaises(KeyError):
            store.set("token", "x")
        with self.assertRaises(KeyError):
            store.set("password", "x")

    def test_update_ignores_unknown(self):
        store = Prefs(self.path)
        store.update({"library_image": "none", "unknown": 1})
        data = store.all()
        self.assertEqual(data["library_image"], "none")
        self.assertNotIn("unknown", data)
        self.assertNotIn("unknown", store.path.read_text(encoding="utf-8"))

    def test_corrupt_file_falls_back(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("{not json", encoding="utf-8")
        store = Prefs(self.path)
        self.assertEqual(store.all()["library_image"], "large")
        store.set("library_image", "none")
        again = Prefs(self.path)
        self.assertEqual(again.all()["library_image"], "none")

    def test_unknown_keys_in_file_filtered(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text('{"library_image": "thumb", "evil": 1}', encoding="utf-8")
        store = Prefs(self.path)
        self.assertEqual(store.all()["library_image"], "thumb")
        self.assertNotIn("evil", store.all())

    def test_reset(self):
        store = Prefs(self.path)
        store.set("library_image", "none")
        data = store.reset()
        self.assertEqual(data["library_image"], "large")
        self.assertFalse(self.path.exists())


if __name__ == "__main__":
    unittest.main()
