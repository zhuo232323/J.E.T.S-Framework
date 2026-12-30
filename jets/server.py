# -*- coding: utf-8 -*-
"""本地 HTTP 服务：提供 Web 界面与 JSON API。

默认只监听 127.0.0.1（本机回环），不访问任何外部网络。
"""
from __future__ import annotations

import json
import mimetypes
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from . import __version__ as VERSION
from .treefix import TreeFixError

WEB_DIR = Path(__file__).resolve().parent / "web"

GET_PATHS = (
    "/api/status",
    "/api/library",
    "/api/library/album",
    "/api/tree/scan",
    "/api/tree/backups",
    "/api/prefs",
    "/api/plugins",
    "/api/logs",
    "/api/media",
    "/api/thumb",
)
POST_PATHS = (
    "/api/tree/fix",
    "/api/tree/rollback",
    "/api/tree/backup-delete",
    "/api/prefs",
    "/api/plugins/search",
)
MAX_BODY = 1 << 20  # 1 MiB，足够放配置与搜索请求

STATIC_MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".txt": "text/plain; charset=utf-8",
}


class _ActiveTracker:
    """统计正在处理中的请求数，供 ``Server.stop`` 等待请求收尾。"""

    def __init__(self):
        self._count = 0
        self._cond = threading.Condition()

    def enter(self):
        with self._cond:
            self._count += 1

    def leave(self):
        with self._cond:
            self._count = max(0, self._count - 1)
            if self._count == 0:
                self._cond.notify_all()

    def wait_idle(self, timeout=5.0):
        deadline = time.monotonic() + timeout
        with self._cond:
            while self._count > 0:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                self._cond.wait(remaining)
            return True


class _Handler(BaseHTTPRequestHandler):
    server_version = "JetsFramework/" + VERSION
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # 静默访问日志，避免污染终端
        pass

    @property
    def app(self):
        return self.server.app

    def _tracked(self, handler):
        tracker = getattr(self.server, "tracker", None)
        if tracker is not None:
            tracker.enter()
        try:
            handler()
        finally:
            if tracker is not None:
                tracker.leave()

    # ------------------------------------------------------------ 响应
    def _send(self, status, body=b"", ctype="text/plain; charset=utf-8", headers=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if body and self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status, payload):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send(status, data, "application/json; charset=utf-8")

    def _error(self, status, message):
        self._json(status, {"ok": False, "error": str(message)})

    # ------------------------------------------------------------ GET
    def do_GET(self):
        self._tracked(self._handle_get)

    def _handle_get(self):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        query = parse_qs(parsed.query)
        try:
            if path in ("/", "/index.html"):
                return self._static("index.html")
            if path.startswith("/web/"):
                return self._static(path[len("/web/"):])
            if path == "/favicon.ico":
                return self._send(204)
            if path in POST_PATHS and path not in GET_PATHS:
                return self._error(405, "方法不允许：该接口只支持 POST")
            if path not in GET_PATHS:
                return self._error(404, "未找到接口：%s" % path)
            if path == "/api/status":
                return self._json(200, {"ok": True, **self.app.status()})
            if path == "/api/library":
                return self._json(200, {"ok": True, **self.app.library_summary()})
            if path == "/api/library/album":
                rel = (query.get("rel") or [""])[0]
                return self._json(200, {"ok": True, **self.app.album_items(rel)})
            if path == "/api/tree/scan":
                return self._json(200, {"ok": True, "scan": self.app.tree_scan()})
            if path == "/api/tree/backups":
                return self._json(200, {"ok": True, "backups": self.app.tree_backups()})
            if path == "/api/prefs":
                return self._json(200, {"ok": True, "prefs": self.app.prefs.all(),
                                        "settings": self.app.settings()})
            if path == "/api/plugins":
                return self._json(200, {"ok": True, "plugins": self.app.plugins_list()})
            if path == "/api/logs":
                raw_limit = (query.get("limit") or ["150"])[0]
                try:
                    limit = int(raw_limit)
                except (TypeError, ValueError):
                    limit = 150
                return self._json(200, {"ok": True, "logs": self.app.logs(limit)})
            if path == "/api/media":
                rel = (query.get("rel") or [""])[0]
                return self._media(rel, 0)
            if path == "/api/thumb":
                rel = (query.get("rel") or [""])[0]
                raw_w = (query.get("w") or ["320"])[0]
                try:
                    width = int(raw_w)
                except (TypeError, ValueError):
                    width = 320
                return self._media(rel, max(0, min(1600, width)))
        except (ValueError, TreeFixError) as exc:
            return self._error(400, str(exc))
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception as exc:  # noqa: BLE001 - 本地服务兜底，返回可读错误
            return self._error(500, "服务器内部错误：%s" % exc)

    do_HEAD = do_GET

    # ------------------------------------------------------------ POST
    def do_POST(self):
        self._tracked(self._handle_post)

    def _handle_post(self):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        if path in GET_PATHS and path not in POST_PATHS:
            return self._error(405, "方法不允许：该接口只支持 GET")
        if path not in POST_PATHS:
            return self._error(404, "未找到接口：%s" % path)
        try:
            body = self._read_json()
            if path == "/api/tree/fix":
                result = self.app.tree_fix()
                return self._json(200, {"ok": True, **result})
            if path == "/api/tree/rollback":
                result = self.app.tree_rollback(body.get("name"))
                return self._json(200, dict(result))
            if path == "/api/tree/backup-delete":
                result = self.app.tree_backup_delete(body.get("name"))
                return self._json(200, dict(result))
            if path == "/api/prefs":
                return self._json(200, self.app.save_prefs(body))
            if path == "/api/plugins/search":
                result = self.app.plugin_search(body.get("plugin"), body.get("query"),
                                                limit=body.get("limit", 20))
                return self._json(200, {"ok": True, **result})
        except (ValueError, TreeFixError) as exc:
            return self._error(400, str(exc))
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception as exc:  # noqa: BLE001
            return self._error(500, "服务器内部错误：%s" % exc)

    # ------------------------------------------------------------ 内部工具
    def _read_json(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise ValueError("Content-Length 不合法")
        if length < 0 or length > MAX_BODY:
            self.close_connection = True
            raise ValueError("请求体过大（最多 %d 字节）" % MAX_BODY)
        raw = self.rfile.read(length) if length else b""
        if not raw.strip():
            return {}
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            raise ValueError("请求体不是合法 JSON")
        if not isinstance(data, dict):
            raise ValueError("请求体必须是 JSON 对象")
        return data

    def _static(self, name):
        rel = str(name or "").replace("\\", "/")
        if rel.startswith("/") or ".." in rel.split("/") or ":" in rel:
            return self._error(404, "文件不存在")
        web = WEB_DIR.resolve()
        target = (web / rel).resolve()
        try:
            target.relative_to(web)
        except ValueError:
            return self._error(404, "文件不存在")
        if not target.is_file():
            return self._error(404, "文件不存在")
        try:
            data = target.read_bytes()
        except OSError:
            return self._error(404, "文件不存在")
        mime = STATIC_MIME.get(target.suffix.lower())
        if not mime:
            mime = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            if mime.startswith("text/"):
                mime += "; charset=utf-8"
        return self._send(200, data, mime)

    def _media(self, rel, width):
        path, mime = self.app.resolve_media(rel, width)
        try:
            size = path.stat().st_size
        except OSError:
            return self._error(404, "文件不存在")
        start, end, status = 0, size - 1, 200
        rng = self.headers.get("Range")
        if rng and rng.startswith("bytes="):
            spec = rng[6:].split(",")[0].strip()
            try:
                if spec.startswith("-"):
                    count = int(spec[1:])
                    start = max(0, size - count)
                elif "-" in spec:
                    left, right = spec.split("-", 1)
                    start = int(left) if left else 0
                    if right:
                        end = min(size - 1, int(right))
                if start > end or start >= size:
                    raise ValueError
                status = 206
            except ValueError:
                return self._send(416, b"", "text/plain; charset=utf-8",
                                  {"Content-Range": "bytes */%d" % size})
        length = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        if status == 206:
            self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
        self.end_headers()
        if self.command == "HEAD":
            return
        try:
            with open(path, "rb") as fh:
                fh.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = fh.read(min(65536, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass


class Server:
    """本机 HTTP 服务；``port=0`` 时由系统分配空闲端口。"""

    def __init__(self, app, host="127.0.0.1", port=0):
        self.app = app
        self.host = str(host or "127.0.0.1")
        self.port = int(port)
        self._httpd = None
        self._thread = None
        self._tracker = _ActiveTracker()

    def start(self):
        if self._httpd is not None:
            return self
        httpd = ThreadingHTTPServer((self.host, self.port), _Handler)
        httpd.daemon_threads = True
        httpd.app = self.app
        httpd.tracker = self._tracker
        self._httpd = httpd
        self.port = httpd.server_address[1]
        self._thread = threading.Thread(target=httpd.serve_forever, name="jets-http", daemon=True)
        self._thread.start()
        return self

    @property
    def url(self):
        host = "127.0.0.1" if self.host in ("0.0.0.0", "::", "") else self.host
        return "http://%s:%d/" % (host, self.port)

    def stop(self):
        httpd, self._httpd = self._httpd, None
        if httpd is not None:
            try:
                httpd.shutdown()
            except Exception:  # noqa: BLE001
                pass
            # 等正在处理的请求写完响应并关闭文件，避免 Windows 上立即清理时文件被占用。
            self._tracker.wait_idle(5.0)
            try:
                httpd.server_close()
            except Exception:  # noqa: BLE001
                pass
        thread, self._thread = self._thread, None
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)
