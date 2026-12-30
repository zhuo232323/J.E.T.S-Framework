# -*- coding: utf-8 -*-
"""通用文件树整理：内容去重、清理空目录、备份、回滚与删除备份。

只操作「内容完全相同」的重复文件（SHA-256）和空目录；不移动非重复文件、
不重命名目录、不改变目录层级。每次实际改动都会在 ``<root>/.jets-treefix/<时间戳>/``
写入 ``manifest.json`` 与可独立运行的 ``restore.py``，可在界面里一键回滚。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
from pathlib import Path

QUARANTINE_DIR = ".jets-treefix"
MAX_HASH_BYTES = 512 * 1024 * 1024   # 超过此大小的文件不参与内容去重
CHUNK = 1 << 20


class TreeFixError(ValueError):
    """文件树整理/备份操作失败（可直接展示给用户）。"""


def _is_hidden(name):
    return str(name).startswith(".")


def _walk_files(root):
    root = Path(root)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d != QUARANTINE_DIR and not _is_hidden(d))
        for name in sorted(filenames):
            path = Path(dirpath) / name
            if path.is_file() and not path.is_symlink():
                yield path


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(CHUNK)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _rel(path, root):
    try:
        return Path(path).relative_to(root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _inside(root, path):
    try:
        Path(path).resolve().relative_to(Path(root).resolve())
        return True
    except ValueError:
        return False


def human_size(num):
    value = float(num or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            if unit == "B":
                return "%d B" % int(value)
            return "%.1f %s" % (value, unit)
        value /= 1024.0
    return "%d B" % int(num or 0)


def _empty_dirs(root):
    """返回深层的空目录（不含任何文件的子树），按深度倒序。"""
    root = Path(root)
    found = []

    def walk(path):
        files_here = 0
        for entry in sorted(path.iterdir()):
            if entry.name == QUARANTINE_DIR:
                continue
            if entry.is_dir() and not entry.is_symlink():
                if _is_hidden(entry.name):
                    continue
                files_here += walk(entry)
            elif entry.is_file():
                files_here += 1
        if path != root and files_here == 0:
            found.append(path)
        return files_here

    walk(root)
    found.sort(key=lambda p: len(_rel(p, root).split("/")), reverse=True)
    return found


def _dir_has_files(path):
    for _dirpath, _dirnames, filenames in os.walk(path):
        if filenames:
            return True
    return False


def scan(root):
    """扫描重复文件与空目录（只读，不修改任何文件）。"""
    root = Path(root).resolve()
    if not root.is_dir():
        raise TreeFixError("库目录不存在：%s" % root)
    files = list(_walk_files(root))
    by_size = {}
    for path in files:
        try:
            size = path.stat().st_size
        except OSError:
            continue
        if 0 < size <= MAX_HASH_BYTES:
            by_size.setdefault(size, []).append(path)
    groups = []
    for size, paths in by_size.items():
        if len(paths) < 2:
            continue
        by_hash = {}
        for path in paths:
            try:
                digest = _sha256(path)
            except OSError:
                continue
            by_hash.setdefault(digest, []).append(path)
        for digest, same in by_hash.items():
            if len(same) < 2:
                continue
            # 保留层级最浅、路径最短（字典序最小）的一份
            same.sort(key=lambda p: (_rel(p, root).count("/"), _rel(p, root).lower()))
            groups.append({
                "sha256": digest,
                "size": size,
                "keep": _rel(same[0], root),
                "dupes": [_rel(p, root) for p in same[1:]],
                "count": len(same),
            })
    groups.sort(key=lambda g: (g["size"], g["sha256"]))
    dup_files = sum(g["count"] - 1 for g in groups)
    dup_bytes = sum(g["size"] * (g["count"] - 1) for g in groups)
    empties = _empty_dirs(root)
    return {
        "root": str(root),
        "scanned_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "duplicate_groups": groups,
        "empty_dirs": [_rel(p, root) for p in empties],
        "stats": {
            "files": len(files),
            "dup_groups": len(groups),
            "dup_files": dup_files,
            "dup_bytes": dup_bytes,
            "dup_bytes_human": human_size(dup_bytes),
            "empty_dirs": len(empties),
            "actions": dup_files + len(empties),
        },
    }


class _Backup:
    """一次整理操作的备份目录：隔离重复文件 + manifest + restore.py。"""

    def __init__(self, root):
        self.base = Path(root).resolve()
        self.stamp = time.strftime("%Y%m%d-%H%M%S")
        self.root = self.base / QUARANTINE_DIR / self.stamp
        suffix = 2
        while self.root.exists():
            self.stamp = "%s-%d" % (time.strftime("%Y%m%d-%H%M%S"), suffix)
            self.root = self.base / QUARANTINE_DIR / self.stamp
            suffix += 1
        self.bin = self.root / "quarantine"
        self.actions = []

    def move_file(self, source, rel):
        source = Path(source)
        target = self.bin / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(target))
        self.actions.append({"op": "move", "rel": rel, "quarantine": _rel(target, self.root)})

    def rmdir(self, path, rel):
        Path(path).rmdir()
        self.actions.append({"op": "rmdir", "rel": rel})

    def write(self, summary):
        self.root.mkdir(parents=True, exist_ok=True)
        manifest = {
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "library_root": str(self.base),
            "quarantine": str(self.bin),
            "actions": self.actions,
            "summary": summary,
            "tool": "jets-treefix",
        }
        (self.root / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        (self.root / "restore.py").write_text(
            _restore_source(self.base, self.root), encoding="utf-8")
        return str(self.root)


def _restore_source(base, root):
    """生成可独立运行的 restore.py（倒序撤销 manifest 里的动作）。"""
    return (
        "# -*- coding: utf-8 -*-\n"
        '"""自动生成的恢复脚本：把本备份目录隔离的文件移回原位、恢复被删除的空目录。"""\n'
        "import json\n"
        "import shutil\n"
        "import sys\n"
        "from pathlib import Path\n\n"
        "BASE = Path(__file__).resolve().parents[2]\n"
        "ROOT = Path(__file__).resolve().parent\n\n\n"
        "def main():\n"
        "    try:\n"
        "        sys.stdout.reconfigure(errors='replace')\n"
        "    except Exception:\n"
        "        pass\n"
        "    manifest = json.loads((ROOT / 'manifest.json').read_text(encoding='utf-8'))\n"
        "    actions = manifest.get('actions') or []\n"
        "    restored = skipped = errors = 0\n"
        "    for action in reversed(actions):\n"
        "        op = action.get('op')\n"
        "        rel = action.get('rel') or ''\n"
        "        if not rel or '..' in rel.replace('\\\\', '/').split('/'):\n"
        "            errors += 1\n"
        "            continue\n"
        "        target = BASE / rel\n"
        "        try:\n"
        "            if op == 'rmdir':\n"
        "                target.mkdir(parents=True, exist_ok=True)\n"
        "                restored += 1\n"
        "            elif op == 'move':\n"
        "                source = ROOT / (action.get('quarantine') or '')\n"
        "                if not source.is_file():\n"
        "                    skipped += 1\n"
        "                    continue\n"
        "                if target.exists():\n"
        "                    skipped += 1\n"
        "                    continue\n"
        "                target.parent.mkdir(parents=True, exist_ok=True)\n"
        "                shutil.move(str(source), str(target))\n"
        "                restored += 1\n"
        "            else:\n"
        "                skipped += 1\n"
        "        except OSError as exc:\n"
        "            errors += 1\n"
        "            print('恢复失败 %s: %s' % (rel, exc))\n"
        "    print('已恢复 %d 项，跳过 %d 项，失败 %d 项' % (restored, skipped, errors))\n"
        "    return 0 if errors == 0 else 1\n\n\n"
        "if __name__ == '__main__':\n"
        "    raise SystemExit(main())\n"
    )


def apply(root, dry_run=False):
    """执行整理：把重复文件隔离进备份目录、删除空目录。无工作时直接返回。"""
    root = Path(root).resolve()
    plan = scan(root)
    stats = plan["stats"]
    if not stats["actions"]:
        return {"applied": False, "root": str(root), "backup": "", "report": stats, "message": "文件树没有需要整理的内容"}
    if dry_run:
        return {"applied": False, "dry_run": True, "root": str(root), "backup": "", "report": stats,
                "message": "预览：将隔离 %d 个重复文件、清理 %d 个空目录" % (stats["dup_files"], stats["empty_dirs"])}
    backup = _Backup(root)
    moved = 0
    for group in plan["duplicate_groups"]:
        for rel in group["dupes"]:
            source = root / rel
            try:
                backup.move_file(source, rel)
                moved += 1
            except OSError:
                continue
    removed = 0
    for path in _empty_dirs(root):
        rel = _rel(path, root)
        try:
            backup.rmdir(path, rel)
            removed += 1
        except OSError:
            continue
    report = {
        "moved": moved,
        "moved_bytes": stats["dup_bytes"],
        "moved_bytes_human": human_size(stats["dup_bytes"]),
        "empty_removed": removed,
        "actions": moved + removed,
    }
    backup.write(report)
    return {"applied": True, "root": str(root), "backup": backup.stamp, "report": report,
            "message": "已隔离 %d 个重复文件、清理 %d 个空目录" % (moved, removed)}


def _backup_root(root):
    return Path(root).resolve() / QUARANTINE_DIR


def _check_name(name):
    text = str(name or "").strip()
    if not text or text in (".", "..") or "/" in text or "\\" in text or ":" in text:
        raise TreeFixError("备份名称不合法：%s" % name)
    return text


def list_backups(root):
    """列出备份（最新在前）；没有 manifest 的目录标记为不可回滚。"""
    base = _backup_root(root)
    out = []
    if not base.is_dir():
        return out
    for entry in sorted(base.iterdir(), key=lambda p: p.name, reverse=True):
        if not entry.is_dir() or _is_hidden(entry.name):
            continue
        manifest = {}
        manifest_path = entry / "manifest.json"
        try:
            parsed = json.loads(manifest_path.read_text(encoding="utf-8"))
            if isinstance(parsed, dict):
                manifest = parsed
        except (OSError, ValueError):
            manifest = {}
        size = 0
        for dirpath, _dirnames, filenames in os.walk(entry):
            for name in filenames:
                try:
                    size += (Path(dirpath) / name).stat().st_size
                except OSError:
                    pass
        actions = manifest.get("actions") or []
        out.append({
            "name": entry.name,
            "created_at": manifest.get("created_at") or "",
            "actions": len(actions),
            "summary": manifest.get("summary") or {},
            "rollbackable": bool(manifest),
            "size": size,
            "size_human": human_size(size),
            "has_restore": (entry / "restore.py").is_file(),
        })
    return out


def rollback(root, name):
    """撤销一次备份（倒序恢复被隔离文件、重建空目录）；全部成功后删除备份目录。"""
    name = _check_name(name)
    base = Path(root).resolve()
    entry = _backup_root(base) / name
    if not entry.is_dir():
        raise TreeFixError("备份不存在：%s" % name)
    manifest_path = entry / "manifest.json"
    if not manifest_path.is_file():
        raise TreeFixError("备份 %s 缺少 manifest.json，无法回滚（只能删除）" % name)
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise TreeFixError("备份 %s 的 manifest.json 无法读取：%s" % (name, exc))
    actions = manifest.get("actions") or []
    restored = skipped = 0
    errors = []
    for action in reversed(actions):
        op = action.get("op")
        rel = str(action.get("rel") or "").replace("\\", "/")
        if not rel or rel.startswith("/") or ".." in rel.split("/"):
            errors.append("非法路径：%s" % rel)
            continue
        target = base / rel
        if not _inside(base, target):
            errors.append("路径越界：%s" % rel)
            continue
        try:
            if op == "rmdir":
                target.mkdir(parents=True, exist_ok=True)
                restored += 1
            elif op == "move":
                source = entry / str(action.get("quarantine") or "")
                if not _inside(entry, source) or not source.is_file():
                    skipped += 1
                    errors.append("隔离文件缺失：%s" % rel)
                    continue
                if target.exists():
                    skipped += 1
                    errors.append("目标已存在，跳过：%s" % rel)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(source), str(target))
                restored += 1
            else:
                skipped += 1
                errors.append("未知动作：%s" % op)
        except OSError as exc:
            errors.append("恢复失败 %s：%s" % (rel, exc))
    removed = False
    if not errors and not skipped:
        shutil.rmtree(entry, ignore_errors=True)
        removed = not entry.exists()
    return {"ok": not errors, "name": name, "restored": restored, "skipped": skipped,
            "errors": errors, "removed": removed}


def delete_backup(root, name):
    """删除一个备份目录（不会动库里的文件）。"""
    name = _check_name(name)
    entry = _backup_root(root) / name
    if not entry.is_dir():
        raise TreeFixError("备份不存在：%s" % name)
    shutil.rmtree(entry)
    return {"ok": True, "name": name}
