# 更新日志

本项目遵循 [语义化版本](https://semver.org/lang/zh-CN/)；格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)。

## [1.0.0] - 2026-12-30

首个公开版本：通用本地媒体库 HUD 框架。

### 新增

- `jets/core.py`：`App` 核心——本地库扫描、作品详情、媒体流/缩略图解析、偏好读写、文件树整理、插件调度、日志、启动自动整理。
- `jets/server.py`：本地 HTTP 服务（默认 `127.0.0.1`，端口 `0` 自动选择），提供
  `/api/status`、`/api/library`、`/api/library/album`、`/api/tree/scan`、`/api/tree/fix`、`/api/tree/backups`、
  `/api/tree/rollback`、`/api/tree/backup-delete`、`/api/prefs`、`/api/plugins`、`/api/plugins/search`、
  `/api/logs`、`/api/media`（支持 Range）、`/api/thumb`；统一 JSON 错误与 404/405/400 处理。
- `jets/treefix.py`：重复内容（SHA-256）与空目录整理；每次改动写入 `.jets-treefix/<时间戳>/` 备份与 `restore.py`；支持列出、回滚、删除备份。
- `jets/prefs.py`：偏好原子持久化（`library_dir`、`library_image`、`tree_auto`、`log_level`）。
- `jets/plugins.py` 与 `plugins/example_local_search.py`：插件加载与示例（纯本地文件名匹配，不联网）。
- `jets/app.py`、`start.py`、`start.cmd`：桌面窗口（pywebview 可选）或系统浏览器启动；`--no-window`、`--library`、`--port`、`--no-auto` 等参数。
- `jets/web/`：原生前端（库、文件树、插件、设置、日志五个页签；大图/缩略图/不显示三档）。
- 使用边界与声明：`README.md`、`NOTICE.md`、`CONTRIBUTING.md`、`SECURITY.md`、`CODE_OF_CONDUCT.md`、`ARCHITECTURE.md`、`PLUGINS.md`。
- 测试：`tests/` 共 50 项（偏好、文件树、插件、核心、HTTP 冒烟）。

### 说明

- 仅用于个人学习、研究与技术交流；不含任何第三方站点抓取、下载、鉴权绕过或规避安全保护的功能，也不附带此类内容、链接或凭据。
- 本项目按「现状」提供；声明不构成法律意见，不能保证免责。详见 `NOTICE.md`。
