# 致谢与第三方组件

## 第三方组件（可选依赖）

| 组件 | 用途 | 许可 | 备注 |
| --- | --- | --- | --- |
| [Pillow](https://python-pillow.org/) | 生成缩略图（`/api/thumb`） | MIT-CMU（HPND） | 可选；未安装时缩略图接口退回原图 |
| [pywebview](https://pywebview.flowrl.com/) | 桌面窗口（Windows WebView2 / GTK / Cocoa） | BSD-3-Clause | 可选；未安装时使用系统浏览器 |

以上组件不随本仓库分发，由使用者通过 `pip install -r requirements.txt` 自行安装，遵循各自许可。

## 其他参考

- 前端不依赖任何第三方 JS/CSS 库（原生 HTML/CSS/JS，无构建步骤）。
- 本仓库**不包含**任何第三方站点的代码、内容、图片、视频或数据。
- 本仓库的文档结构与合规检查思路参考了通用开源项目实践；无上游代码复制。

## 贡献者

感谢所有提交 issue、PR 与改进建议的贡献者（见 GitHub 贡献者列表）。
