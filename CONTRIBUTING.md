# 贡献指南

感谢你愿意改进 **J.E.T.S Framework**。请在提交前阅读 [NOTICE.md](NOTICE.md) 与 [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)。

## 可以提交

- 缺陷修复、测试补充、文档改进、通用框架能力（本地库浏览、文件树整理、插件机制、跨平台兼容等）。
- 通用、**不联网**的示例插件（只读本地文件或使用公开、无访问限制的接口；默认关闭）。
- 性能、可访问性、界面细节改进。

## 禁止提交

- 任何第三方站点的内容、链接、抓取/下载/绕过鉴权/规避安全保护的代码或教程。
- 个人配置与隐私数据：`option.yml`、`.jets/`、`prefs.json`、`downloads/`、`logs/`、`memory/`、`videos/`、
  本机路径（如 `C:\Users\<name>`）、账号口令、令牌/密钥、订阅地址、cookie 等。
- 来源不明或权属不清的图片、视频、字体、二进制文件。
- 面向成人的内容或链接；本项目不面向未满 18 周岁者。

## 开发流程

1. Fork 并创建分支（如 `fix/tree-rollback`）。
2. 遵守 [ARCHITECTURE.md](ARCHITECTURE.md) 的分层；核心逻辑放 `jets/`，前端保持原生 HTML/CSS/JS、无构建步骤。
3. 新增/修改行为时同步更新 `tests/`（标准库 `unittest`，离线、可重复、只用临时目录）。
4. 本地检查：

   ```bash
   python -m unittest discover -s tests -v
   node --check jets/web/app.js
   ```

5. 提交信息使用祈使句并写清动机；一个 PR 只做一件事。
6. 提 PR 时填写模板，说明改了什么、如何验证、是否涉及数据/隐私。

## 代码风格

- Python 3.10+，标准库优先；4 空格缩进；公共函数写简短文档字符串。
- 不引入新的必需依赖；可选依赖（Pillow、pywebview）必须可缺省且缺省时功能优雅降级。
- 前端所有交互挂在稳定 `id` 上；用户输入进入 DOM 前必须转义（`esc()`）。
- 不要提交 `__pycache__/`、`.jets/`、`.jets-treefix/` 或本地库目录。

## 报告问题

- 普通缺陷/建议请用 Issue 模板；安全问题请按 [SECURITY.md](SECURITY.md) **私下**报告，不要公开披露细节。
