# -*- coding: utf-8 -*-
"""程序入口：启动本地服务与（可选）桌面窗口。

用法::

    python start.py                 # 有 pywebview 时开桌面窗口，否则用系统浏览器
    python start.py --no-window     # 只起本地服务（适合调试 / 无图形环境）
    python start.py --library D:\\Pictures\\MyLibrary
"""
from __future__ import annotations

import argparse
import os
import sys
import time
import webbrowser

from . import __version__ as VERSION
from .core import App
from .server import Server


def _wait_forever():
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="jets",
        description="J.E.T.S Framework —— 本地媒体库 HUD 框架（学习 / 参考用途，仅本地运行）",
    )
    parser.add_argument("--root", default=None, help="项目根目录（默认当前包所在目录）")
    parser.add_argument("--library", default=None, help="本地库目录（覆盖设置里的 library_dir）")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址（默认仅本机 127.0.0.1）")
    parser.add_argument("--port", type=int, default=0, help="监听端口（0=自动选择空闲端口）")
    parser.add_argument("--no-window", action="store_true", help="不创建桌面窗口，只启动本地服务")
    parser.add_argument("--no-auto", action="store_true", help="本次启动不自动整理文件树")
    args = parser.parse_args(argv)

    if args.no_auto:
        os.environ["JETS_NO_AUTO"] = "1"

    app = App(root=args.root, library_dir=args.library)
    server = Server(app, host=args.host, port=args.port).start()
    url = server.url
    print("J.E.T.S Framework %s 已启动：%s" % (VERSION, url))
    print("本地库目录：%s" % app.library_dir)
    app.start_auto()

    try:
        if args.no_window or os.environ.get("JETS_NO_WINDOW") == "1":
            _wait_forever()
        else:
            try:
                import webview  # type: ignore
            except Exception:  # noqa: BLE001 - pywebview 是可选依赖
                print("[提示] 未安装 pywebview，已改用系统浏览器打开；按 Ctrl+C 退出。")
                print("       需要桌面窗口时安装：pip install -r requirements.txt")
                webbrowser.open(url)
                _wait_forever()
            else:
                webview.create_window("J.E.T.S Framework", url, width=1180, height=820,
                                      min_size=(920, 640))
                webview.start()
    except KeyboardInterrupt:
        pass
    finally:
        app.shutdown()
        server.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
