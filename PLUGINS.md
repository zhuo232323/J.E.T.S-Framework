# 插件开发指南

插件是 `plugins/` 目录下的普通 Python 文件（`*.py`，以下划线开头的文件会被忽略）。
插件与主程序运行在同一进程内，**只加载你信任的插件**。

## 最小示例

```python
# plugins/my_plugin.py
"""示例：按关键词搜索一个本地 JSON 索引（不联网）。"""
NAME = "我的本地索引"
DESCRIPTION = "在本地 index.json 中做关键词匹配"

def search(query, limit=20, context=None):
    # query: 用户输入的关键词（已去除首尾空白，非空）
    # limit: 最多返回条数（1~100）
    # context: 可选字典，目前包含 {"library_dir": "<库目录>", "prefs": {...}}
    results = []
    for item in _load_local_index(context):
        if query.lower() in item["title"].lower():
            results.append({
                "title": item["title"],
                "subtitle": item.get("subtitle", ""),
                "path": item.get("rel", ""),   # 可选的库内相对路径或外部标记
            })
    return results[:limit]

def _load_local_index(context):
    return []
```

## 约定

| 项 | 说明 |
| --- | --- |
| `NAME` | 必需，字符串；非空，显示在插件选择框 |
| `DESCRIPTION` | 可选，字符串 |
| `search(query, limit=20, context=None)` | 必需，可调用；返回 `list[dict]`；每项至少含 `title`（字符串），可选 `subtitle`、`path` |
| 返回值 | 无结果返回 `[]`；不要返回 `None` |
| 异常 | 抛异常会被捕获并作为该插件的错误返回（`{ok: false, error: ...}`），不会带崩服务 |
| 限制 | `limit` 由服务端约束在 1~100；单次搜索应快速返回（建议 < 2 秒） |

## 行为边界

- **不联网**：示例与推荐插件只读本地文件。若你的插件访问网络，请自行确认目标接口公开、合规，并遵守其服务条款；
  本项目不提供、不接受绕过鉴权、访问控制或安全保护机制的插件。
- **不写库外文件**：只读或使用 `context["library_dir"]` 内的数据；不要把用户数据发到外部。
- **不提权、不执行外部命令**：插件不应启动子进程、动态安装依赖或修改系统设置。
- **不收集隐私**：不读取浏览器数据、cookie、账号口令或系统凭据。
- 插件不得包含任何面向成人的内容、链接或抓取逻辑。

## 调试

1. 把文件放入 `plugins/`（文件名不以 `_` 开头）。
2. 启动程序，在「插件」页确认列表中显示 `ok: true`；若 `ok: false`，查看 `error` 字段。
3. 也可以直接调用 `python -c "from jets.plugins import PluginManager; print(PluginManager('plugins').search('example_local_search', '关键词'))"`。

## 安全提示

插件加载器**不是沙箱**。请只安装来源可信的插件；在合并 PR 前维护者会审查插件是否满足上述边界。
