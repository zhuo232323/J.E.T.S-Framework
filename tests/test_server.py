# -*- coding: utf-8 -*-
"""本地 HTTP 服务冒烟测试：静态页面、JSON API、文件树、媒体流、错误码。"""
import json
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jets.core import App  # noqa: E402
from jets.server import Server  # noqa: E402


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.lib = self.root / "library"
        _write(self.lib / "albumA" / "001.jpg", b"A" * 64)
        _write(self.lib / "albumA" / "dup.jpg", b"A" * 64)
        _write(self.lib / "albumB" / "clip.mp4", b"0123456789")
        _write(self.root / "plugins" / "hello.py",
               b'NAME = "Hello"\nDESCRIPTION = "demo"\n\n'
               b'def search(query, limit=20, context=None):\n'
               b'    return [{"title": query, "subtitle": "s", "path": "p"}]\n')
        self.app = App(root=self.root)
        self.server = Server(self.app, port=0).start()
        self.base = self.server.url.rstrip("/")

    def tearDown(self):
        self.server.stop()
        self.app.shutdown()
        self.tmp.cleanup()

    def request(self, path, method="GET", body=None, headers=None):
        data = None
        hdrs = dict(headers or {})
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as res:
                return res.status, dict(res.headers), res.read()
        except urllib.error.HTTPError as exc:
            return exc.code, dict(exc.headers), exc.read()

    def get_json(self, path):
        status, _headers, raw = self.request(path)
        return status, json.loads(raw.decode("utf-8"))

    def post_json(self, path, body):
        status, _headers, raw = self.request(path, method="POST", body=body)
        return status, json.loads(raw.decode("utf-8"))

    def test_static_files(self):
        status, headers, raw = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers.get("Content-Type", ""))
        self.assertIn("J.E.T.S Framework", raw.decode("utf-8"))
        status, headers, raw = self.request("/web/app.js")
        self.assertEqual(status, 200)
        self.assertIn("javascript", headers.get("Content-Type", ""))
        self.assertIn("loadLibrary", raw.decode("utf-8"))
        status, _headers, raw = self.request("/web/style.css")
        self.assertEqual(status, 200)
        self.assertIn("--bg", raw.decode("utf-8"))
        status, _headers, _raw = self.request("/favicon.ico")
        self.assertEqual(status, 204)
        status, _headers, raw = self.request("/nope.js")
        self.assertEqual(status, 404)
        self.assertFalse(json.loads(raw.decode("utf-8"))["ok"])

    def test_status_and_library(self):
        status, data = self.get_json("/api/status")
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertTrue(data["library_ok"])
        self.assertEqual(data["albums"], 2)
        self.assertEqual(data["plugins"], 1)
        status, data = self.get_json("/api/library")
        self.assertEqual(status, 200)
        self.assertEqual(data["count"], 2)
        names = {a["name"] for a in data["albums"]}
        self.assertEqual(names, {"albumA", "albumB"})
        status, data = self.get_json("/api/library/album?rel=albumA")
        self.assertEqual(status, 200)
        self.assertEqual(data["count"], 2)
        status, data = self.get_json("/api/library/album?rel=missing")
        self.assertEqual(status, 400)
        self.assertFalse(data["ok"])
        status, data = self.get_json("/api/library/album?rel=../x")
        self.assertEqual(status, 400)

    def test_prefs(self):
        status, data = self.get_json("/api/prefs")
        self.assertEqual(status, 200)
        self.assertEqual(data["settings"]["library_image"], "large")
        status, data = self.post_json("/api/prefs", {"library_image": "thumb", "tree_auto": False})
        self.assertEqual(status, 200)
        self.assertEqual(data["settings"]["library_image"], "thumb")
        self.assertIs(data["settings"]["tree_auto"], False)
        status, data = self.post_json("/api/prefs", {"library_dir": str(self.root / "missing")})
        self.assertEqual(status, 400)
        self.assertFalse(data["ok"])
        self.assertIn("不存在", data["error"])
        status, data = self.post_json("/api/prefs", [1, 2])
        self.assertEqual(status, 400)

    def test_tree_flow(self):
        status, data = self.get_json("/api/tree/scan")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(data["scan"]["stats"]["actions"], 1)
        status, data = self.get_json("/api/tree/backups")
        self.assertEqual(status, 200)
        self.assertEqual(data["backups"], [])
        status, data = self.post_json("/api/tree/fix", {})
        self.assertEqual(status, 200)
        self.assertTrue(data["applied"])
        backup = data["backup"]
        status, data = self.get_json("/api/tree/backups")
        self.assertEqual(len(data["backups"]), 1)
        self.assertEqual(data["backups"][0]["name"], backup)
        status, data = self.post_json("/api/tree/rollback", {"name": backup})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"], data)
        self.assertTrue((self.lib / "albumA" / "dup.jpg").is_file())
        status, data = self.get_json("/api/tree/backups")
        self.assertEqual(data["backups"], [])
        self.post_json("/api/tree/fix", {})
        name = self.get_json("/api/tree/backups")[1]["backups"][0]["name"]
        status, data = self.post_json("/api/tree/backup-delete", {"name": name})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        status, data = self.post_json("/api/tree/rollback", {"name": "../evil"})
        self.assertEqual(status, 400)
        self.assertFalse(data["ok"])

    def test_media_and_range(self):
        status, headers, raw = self.request("/api/media?rel=albumA/001.jpg")
        self.assertEqual(status, 200)
        self.assertEqual(raw, b"A" * 64)
        self.assertEqual(headers.get("Content-Type"), "image/jpeg")
        self.assertEqual(headers.get("Accept-Ranges"), "bytes")
        status, headers, raw = self.request("/api/media?rel=albumB/clip.mp4",
                                            headers={"Range": "bytes=2-5"})
        self.assertEqual(status, 206)
        self.assertEqual(raw, b"2345")
        self.assertEqual(headers.get("Content-Range"), "bytes 2-5/10")
        status, _headers, _raw = self.request("/api/media?rel=missing.jpg")
        self.assertEqual(status, 400)
        status, headers, raw = self.request("/api/thumb?rel=albumA/001.jpg&w=120")
        self.assertEqual(status, 200)
        self.assertTrue(headers.get("Content-Type", "").startswith("image/"))

    def test_plugins(self):
        status, data = self.get_json("/api/plugins")
        self.assertEqual(status, 200)
        self.assertEqual([p["id"] for p in data["plugins"]], ["hello"])
        status, data = self.post_json("/api/plugins/search", {"plugin": "hello", "query": "abc"})
        self.assertEqual(status, 200)
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["title"], "abc")
        status, data = self.post_json("/api/plugins/search", {"plugin": "hello", "query": "  "})
        self.assertEqual(status, 400)
        status, data = self.post_json("/api/plugins/search", {"plugin": "nope", "query": "abc"})
        self.assertEqual(status, 400)

    def test_logs(self):
        status, data = self.get_json("/api/logs")
        self.assertEqual(status, 200)
        self.assertTrue(data["logs"])
        status, data = self.get_json("/api/logs?limit=1")
        self.assertEqual(len(data["logs"]), 1)

    def test_methods_and_unknown(self):
        status, raw = self.request("/api/tree/fix")[0], self.request("/api/tree/fix")[2]
        self.assertEqual(status, 405)
        self.assertIn("POST", json.loads(raw.decode("utf-8"))["error"])
        status, raw = self.request("/api/status", method="POST", body={})[0], self.request(
            "/api/status", method="POST", body={})[2]
        self.assertEqual(status, 405)
        status, _headers, raw = self.request("/api/nope")
        self.assertEqual(status, 404)
        status, _headers, raw = self.request("/api/nope", method="POST", body={})
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
