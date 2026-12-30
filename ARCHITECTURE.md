# 架构说明

## 分层

```text
start.py               命令行入口（转交 jets.app.main）
jets/app.py            参数解析 → App → Server → （可选）桌面窗口；优雅退出
jets/server.py         线程化 HTTP 服务：静态页面、JSON API、媒体流；只监听 127.0.0.1
jets/core.py           App：设置/偏好、库扫描、媒体解析、整理、插件调度、日志
jets/prefs.py          偏好持久化（.jets/prefs.json，原子写）
jets/treefix.py        文件树整理：重复内容/空目录 → 备份 → 回滚/删除
jets/plugins.py        插件加载与搜索（plugins/*.py，子进程隔离？否，同进程）
jets/web/              原生 HTML/CSS/JS 前端（index.html、app.js、style.css），无构建步骤
plugins/               插件目录（示例：example_local_search.py）
tests/                 unittest；离线、临时目录
```

## 目录约定

| 路径 | 用途 | 是否提交 |
| --- | --- | --- |
| `library/`（默认） | 本地库：每个一级子目录是一个作品 | 否 |
| `.jets/` | 状态：`prefs.json`、缩略图缓存 `thumbs/` | 否 |
| `.jets-treefix/` | 整理备份：`<时间戳>/manifest.json`、`restore.py`、隔离文件 | 否 |
| `plugins/` | 插件源码 | 是 |
| `jets/web/` | 前端资源 | 是 |

## 请求流程

1. 浏览器/WebView 请求 `/` → `server.py` 读取 `jets/web/index.html`。
2. `app.js` 调 `/api/status`、`/api/library`、`/api/prefs` 等 JSON 接口。
3. `core.App` 处理：库扫描枚举一级子目录与媒体文件；`/api/media`、`/api/thumb` 经 `_safe_path` 规范化后
   只允许读取库目录内部；缩略图写入 `.jets/thumbs/` 缓存。
4. 整理：`/api/tree/scan` 只读扫描；`/api/tree/fix` 执行前先写备份（`treefix._Backup`），再移动/删除；
   每个动作记录在 `manifest.json`，并生成可直接运行的 `restore.py`；`/api/tree/rollback` 按记录逆序恢复。
5. 插件：`/api/plugins` 列出 `plugins/*.py`（要求 `NAME`、`search(query, limit=20, context=None)`）；
   `/api/plugins/search` 调用匹配插件并返回统一的结果结构。

## 关键设计

- **不联网**：核心与示例插件不发任何外部请求；本地服务只监听回环地址。
- **可回滚**：任何文件树改动都先备份；回滚失败会保留备份并返回原因。
- **优雅降级**：Pillow 缺失 → 缩略图接口退回原图；pywebview 缺失 → 系统浏览器；无 `webview` 时 CLI 可独立运行。
- **安全路径**：`_safe_path` 拒绝绝对路径、盘符、`..` 与解析后越出库目录的路径。
- **前端转义**：所有文件/用户内容进入 DOM 前经 `esc()`。

## 扩展点

- 插件：见 [PLUGINS.md](PLUGINS.md)。
- 图片显示档位：`prefs.IMAGE_MODES = ("large", "thumb", "none")`；前端 `renderLibrary()` 对应三档。
- 新增 API：在 `server.py` 的 `GET_PATHS` / `POST_PATHS` 中登记，并在对应 `_handle_get` / `_handle_post` 分支实现；
  `App` 新增方法后同步在 `jets/core.py` 写文档字符串。
