# J.E.T.S Framework

> 一个**通用**的本地媒体库 HUD 框架：在桌面窗口或浏览器里浏览本地文件夹、整理文件树、通过插件扩展搜索入口。  
> 仅用于个人学习、研究与技术交流。

[![tests](https://github.com/zhuo232323/J.E.T.S-Framework/actions/workflows/tests.yml/badge.svg)](https://github.com/zhuo232323/J.E.T.S-Framework/actions/workflows/tests.yml)

## 使用边界（请先阅读 [NOTICE.md](NOTICE.md)）

- 本项目定位为**通用本地工具框架**（个人学习 / 参考用途），**不包含**任何第三方站点的抓取、下载、鉴权绕过或规避安全保护的功能，也不附带任何此类内容、链接或凭据。
- 请只处理你**拥有合法权利**的本地文件；**不传播**、不分发违法、侵权或敏感内容，**禁止**将本项目用于传播、分发或获取此类内容。
- 本仓库不面向未满 18 周岁者；详见 [NOTICE.md](NOTICE.md)。该声明**不构成法律意见**，也不能保证免责。
- 程序只监听本机回环地址（默认 `127.0.0.1`），默认不发起任何外部网络请求；插件由使用者自行编写与负责。

## 功能

- **本地媒体库**：扫描本地库目录，识别本子文件夹/图片/视频；「大图 / 缩略图 / 不显示」三档显示。
- **文件树整理**：查找重复内容（按 SHA-256）、清理空目录；所有改动写入 `.jets-treefix/<时间戳>/` 备份，可**回滚**或**删除**；支持启动后自动整理（可关闭）。
- **插件搜索**：`plugins/*.py` 即插即用；仓库自带一个纯本地示例插件（在库文件名中做关键词匹配），**不联网**。
- **本地 HTTP API + Web HUD**：`/api/status`、`/api/library`、`/api/tree/*`、`/api/plugins/*`、`/api/media`、`/api/thumb` 等。
- **零外部依赖运行**：可用标准库启动（无 Pillow 时 `/api/thumb` 退化为原图、`/api/media` 仍可流式播放）；有 Pillow 时自动生成缩略图；有 pywebview 时开桌面窗口，否则自动用系统浏览器打开。

## 快速开始

要求：Python **3.10+**（Windows 10/11、Linux、macOS 均可）。

```bash
# 1) 安装可选依赖（Pillow 缩略图；pywebview 桌面窗口）
pip install -r requirements.txt

# 2) 准备一个本地库目录（默认 ./library，每个子文件夹是一个作品）
#    例如 library/示例作品/001.jpg、library/示例作品/clip.mp4

# 3) 启动
python start.py
# 或 Windows 双击：start.cmd
# 只起本地服务、不开窗口：
python start.py --no-window
# 指定库目录 / 端口：
python start.py --library "D:\Pictures\MyLibrary" --port 8765
```

启动后终端会打印实际地址（默认自动挑选空闲端口，`--no-window` 下按 Ctrl+C 退出）。

常用参数：

| 参数 | 说明 |
| --- | --- |
| `--root DIR` | 项目根目录（默认 `start.py` 所在目录）；`.jets/` 状态与 `plugins/` 都在其下 |
| `--library DIR` | 本地库目录（覆盖设置里的 `library_dir`） |
| `--host HOST` | 监听地址，默认 `127.0.0.1`（请勿暴露到公网） |
| `--port N` | 监听端口；`0` 表示自动选择空闲端口 |
| `--no-window` | 只启动本地服务，不创建桌面窗口 |
| `--no-auto` | 本次启动不自动整理文件树（也可设环境变量 `JETS_NO_AUTO=1`） |

## 界面

| 页签 | 内容 |
| --- | --- |
| 本地库 | 三档图片显示（大图 / 缩略图 / 不显示）、打开作品查看图片与视频 |
| 文件树 | 扫描重复内容与空目录 → 执行整理；查看备份、**回滚**、**删除** |
| 插件 | 选择插件并搜索（示例插件只搜索本地库文件名） |
| 设置 | 库目录、图片显示档位、自动整理开关、日志级别 |
| 日志 | 查看运行日志 |

设置持久化在 `.jets/prefs.json`（不提交、不打包）；备份在 `.jets-treefix/`（不提交、不打包）。

## 数据与安全

- 仅监听 `127.0.0.1`；`/api/media`、`/api/thumb` 对路径做规范化与越界校验，不能读取库目录之外的文件。
- 不采集、不上传任何遥测数据；不包含任何账号、密钥或订阅地址。
- 插件在本地进程内执行，拥有与主程序相同的文件权限；**只运行你信任的插件**。
- 发现安全问题时请按 [SECURITY.md](SECURITY.md) 私下报告，不要公开披露可利用细节。

## 目录结构

```text
jets/           主程序包
  app.py        入口：参数解析、启动服务与窗口
  core.py       App 核心：设置、库扫描、媒体、整理、插件
  prefs.py      偏好持久化（原子写）
  treefix.py    文件树整理与备份 / 回滚
  plugins.py    插件加载与搜索
  server.py     本地 HTTP 服务（JSON API + 静态页面 + 媒体）
  web/          前端页面（原生 HTML/CSS/JS，无构建步骤）
plugins/        插件目录（示例：example_local_search.py）
tests/          标准库 unittest 测试
docs 见：ARCHITECTURE.md / PLUGINS.md / CREDITS.md / CHANGELOG.md
```

## 开发与测试

```bash
python -m unittest discover -s tests -v
node --check jets/web/app.js
```

测试离线、可重复，只使用临时目录；不访问外部网络。

## 贡献

欢迎提交问题与改进，请先阅读 [CONTRIBUTING.md](CONTRIBUTING.md) 与 [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)。
**禁止**提交任何个人配置、本地路径、密钥、订阅链接或来自第三方站点的内容/抓取代码。

## 许可

[MIT](LICENSE) © J.E.T.S Framework contributors。使用前请阅读 [NOTICE.md](NOTICE.md)。
