# -*- coding: utf-8 -*-
"""文件树整理测试：扫描、整理、备份、回滚、删除、独立 restore.py。"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jets import treefix  # noqa: E402
from jets.treefix import TreeFixError  # noqa: E402


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


class TreeFixTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "lib"
        self.root.mkdir()
        _write(self.root / "albumA" / "001.jpg", b"A" * 100)
        _write(self.root / "albumA" / "dup.jpg", b"A" * 100)
        _write(self.root / "albumB" / "002.jpg", b"B" * 120)
        (self.root / "albumA" / "empty").mkdir(parents=True)
        (self.root / "empty2").mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_scan_finds_dupes_and_empties(self):
        plan = treefix.scan(self.root)
        self.assertEqual(len(plan["duplicate_groups"]), 1)
        group = plan["duplicate_groups"][0]
        self.assertEqual(group["keep"], "albumA/001.jpg")
        self.assertEqual(group["dupes"], ["albumA/dup.jpg"])
        self.assertEqual(group["count"], 2)
        self.assertEqual(group["size"], 100)
        self.assertIn("albumA/empty", plan["empty_dirs"])
        self.assertIn("empty2", plan["empty_dirs"])
        self.assertEqual(plan["stats"]["files"], 3)
        self.assertEqual(plan["stats"]["dup_files"], 1)
        self.assertEqual(plan["stats"]["actions"], 1 + len(plan["empty_dirs"]))

    def test_scan_missing_root(self):
        with self.assertRaises(TreeFixError):
            treefix.scan(self.root / "nope")

    def test_apply_dry_run_does_nothing(self):
        before = sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*"))
        result = treefix.apply(self.root, dry_run=True)
        self.assertFalse(result["applied"])
        self.assertTrue(result["dry_run"])
        after = sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*"))
        self.assertEqual(before, after)
        self.assertFalse((self.root / treefix.QUARANTINE_DIR).exists())

    def test_apply_creates_backup_and_manifest(self):
        result = treefix.apply(self.root)
        self.assertTrue(result["applied"])
        self.assertEqual(result["report"]["moved"], 1)
        self.assertTrue((self.root / "albumA" / "001.jpg").is_file())
        self.assertFalse((self.root / "albumA" / "dup.jpg").exists())
        self.assertTrue((self.root / "albumB" / "002.jpg").is_file())
        self.assertFalse((self.root / "empty2").exists())
        self.assertFalse((self.root / "albumA" / "empty").exists())
        backup = self.root / treefix.QUARANTINE_DIR / result["backup"]
        self.assertTrue((backup / "manifest.json").is_file())
        self.assertTrue((backup / "restore.py").is_file())
        self.assertTrue((backup / "quarantine" / "albumA" / "dup.jpg").is_file())
        manifest = json.loads((backup / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["tool"], "jets-treefix")
        self.assertEqual(manifest["summary"]["moved"], 1)
        self.assertEqual(manifest["summary"]["empty_removed"], 2)
        ops = [a["op"] for a in manifest["actions"]]
        self.assertEqual(ops.count("move"), 1)
        self.assertEqual(ops.count("rmdir"), 2)
        # 再次扫描应该干净
        again = treefix.scan(self.root)
        self.assertEqual(again["stats"]["actions"], 0)
        self.assertEqual(again["stats"]["files"], 2)

    def test_apply_no_work(self):
        self.root2 = Path(self.tmp.name) / "clean"
        (self.root2 / "a").mkdir(parents=True)
        _write(self.root2 / "a" / "one.jpg", b"x")
        result = treefix.apply(self.root2)
        self.assertFalse(result["applied"])
        self.assertEqual(result["backup"], "")
        self.assertFalse((self.root2 / treefix.QUARANTINE_DIR).exists())

    def test_list_backups_newest_first(self):
        treefix.apply(self.root)
        _write(self.root / "albumA" / "003.jpg", b"B" * 120)
        _write(self.root / "albumA" / "003b.jpg", b"B" * 120)
        treefix.apply(self.root)
        backups = treefix.list_backups(self.root)
        self.assertEqual(len(backups), 2)
        self.assertGreaterEqual(backups[0]["name"], backups[1]["name"])
        for item in backups:
            self.assertTrue(item["rollbackable"])
            self.assertTrue(item["has_restore"])
            self.assertGreater(item["actions"], 0)
            self.assertIn("created_at", item)
            self.assertIn("size_human", item)

    def test_rollback_restores_everything(self):
        treefix.apply(self.root)
        backups = treefix.list_backups(self.root)
        self.assertEqual(len(backups), 1)
        name = backups[0]["name"]
        result = treefix.rollback(self.root, name)
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["removed"])
        self.assertEqual(result["restored"], 3)
        self.assertTrue((self.root / "albumA" / "dup.jpg").is_file())
        self.assertEqual((self.root / "albumA" / "dup.jpg").read_bytes(), b"A" * 100)
        self.assertTrue((self.root / "albumA" / "empty").is_dir())
        self.assertTrue((self.root / "empty2").is_dir())
        self.assertEqual(treefix.list_backups(self.root), [])

    def test_rollback_missing_file_reports_error_and_keeps_backup(self):
        treefix.apply(self.root)
        name = treefix.list_backups(self.root)[0]["name"]
        backup = self.root / treefix.QUARANTINE_DIR / name
        (backup / "quarantine" / "albumA" / "dup.jpg").unlink()
        result = treefix.rollback(self.root, name)
        self.assertFalse(result["ok"])
        self.assertGreaterEqual(result["skipped"], 1)
        self.assertFalse(result["removed"])
        self.assertTrue(backup.is_dir())

    def test_delete_backup(self):
        treefix.apply(self.root)
        name = treefix.list_backups(self.root)[0]["name"]
        result = treefix.delete_backup(self.root, name)
        self.assertTrue(result["ok"])
        self.assertEqual(treefix.list_backups(self.root), [])
        self.assertFalse((self.root / "albumA" / "dup.jpg").exists())

    def test_bad_backup_name_rejected(self):
        for bad in ("", ".", "..", "../x", "a/b", "a\\b", "C:evil"):
            with self.assertRaises(TreeFixError):
                treefix.delete_backup(self.root, bad)
            with self.assertRaises(TreeFixError):
                treefix.rollback(self.root, bad)

    def test_missing_backup(self):
        with self.assertRaises(TreeFixError):
            treefix.rollback(self.root, "20990101-000000")
        with self.assertRaises(TreeFixError):
            treefix.delete_backup(self.root, "20990101-000000")

    def test_restore_script_runs(self):
        treefix.apply(self.root)
        name = treefix.list_backups(self.root)[0]["name"]
        script = self.root / treefix.QUARANTINE_DIR / name / "restore.py"
        proc = subprocess.run([sys.executable, str(script)], capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue((self.root / "albumA" / "dup.jpg").is_file())
        self.assertTrue((self.root / "empty2").is_dir())

    def test_hidden_dirs_ignored(self):
        hidden = self.root / ".hidden"
        _write(hidden / "x.jpg", b"A" * 100)
        plan = treefix.scan(self.root)
        self.assertEqual(plan["stats"]["files"], 3)  # 不统计 .hidden 下的文件
        all_rels = [p.relative_to(self.root).as_posix() for p in self.root.rglob("*")]
        self.assertNotIn(".hidden/x.jpg", plan["duplicate_groups"][0]["dupes"])


if __name__ == "__main__":
    unittest.main()
