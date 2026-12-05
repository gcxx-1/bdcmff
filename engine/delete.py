"""删除：按通配规则筛出文件，经保护闸校验后送回收站。

保护闸是硬编码的，不依赖配置，防止误伤程序自身与项目文件。
扫描范围 = 用户在界面上多选的那几个文件夹，递归到任意深度。
"""

from __future__ import annotations

import fnmatch
import os
import re
from pathlib import Path

from .recycle import send_to_trash
from .scan import SKIP_DIRS

BATCH_SIZE = 10
PROTECTED_DIRS = {"_work", ".workbuddy", "engine", ".git", "__pycache__"}
PROTECTED_FILES = {"app.py", "config.json", "启动程序.bat", "README.md"}


_SPLIT = re.compile(r"[,，、;；\n\r\t]+")


def parse_rules(text: str) -> list[str]:
    """拆规则。逗号、全角逗号、顿号、分号、换行都算分隔符。

    中文输入法下很容易打出"，"，只按 ASCII 逗号拆会把
    "*.html，*.url" 当成一个整体，结果一条都匹配不上。
    """
    out = []
    for part in _SPLIT.split(text or ""):
        part = part.replace("\u3000", " ").strip().strip("\"'")
        if part:
            out.append(part)
    return out


_RANGE = re.compile(r"^(?P<pre>[^\d]*)(?P<a>\d+)\s*[-~]\s*(?P<b>\d+)(?P<post>.*)$")


def matcher(pattern: str):
    """把一条规则编译成判定函数。支持三种写法：

        *.html        通配符（fnmatch）
        298.jpg       精确文件名
        001-010.jpg   数字区间（含端点，位数不限）
        .url          省略星号的扩展名，等价于 *.url
    """
    p = (pattern or "").strip().strip("\"'")
    if not p:
        return None

    if p.startswith(".") and "*" not in p and "?" not in p:
        p = "*" + p                       # .url → *.url

    if "*" not in p and "?" not in p:
        m = _RANGE.match(p)
        if m and not re.search(r"\d", m.group("post")):
            a, b = int(m.group("a")), int(m.group("b"))
            if a > b:
                a, b = b, a                  # 010-001 也照区间处理
            pre = m.group("pre").lower()
            post = m.group("post").lower()

            def in_range(name: str) -> bool:
                if not name.startswith(pre) or (post and not name.endswith(post)):
                    return False
                tail = name[len(pre): len(name) - len(post)] if post else name[len(pre):]
                return tail.isdigit() and a <= int(tail) <= b

            return in_range

    if "*" in p or "?" in p:
        low = p.lower()
        return lambda name: fnmatch.fnmatch(name, low)

    low = p.lower()
    return lambda name: name == low


def compile_rules(patterns: list[str]) -> list:
    return [m for m in (matcher(p) for p in patterns) if m]


def collect(
    roots: list[str | Path],
    patterns: list[str],
    keep: list[str] | None = None,
    max_depth: int = 8,
    recursive: bool = True,
    bridge=None,
) -> list[dict]:
    """只扫描不删除，候选一律带大小，便于人工确认。

    recursive=False 时只看文件夹第一层，不进子目录。
    """
    rules = compile_rules(patterns)
    keep_rules = compile_rules(keep or [])
    found: list[dict] = []
    roots = [Path(r) for r in roots]

    for ri, root in enumerate(roots):
        base_depth = len(root.parts)
        for cur, dirs, files in os.walk(root):
            curp = Path(cur)
            depth = len(curp.parts) - base_depth
            if depth >= max_depth or not recursive:
                dirs[:] = []
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
            for name in files:
                p = curp / name
                low = name.lower()
                if any(k(low) for k in keep_rules):
                    continue
                if not any(r(low) for r in rules):
                    continue
                if _protected(p, root):
                    continue
                try:
                    size = p.stat().st_size
                except OSError:
                    size = 0
                try:
                    rel = curp.relative_to(root)
                    where = root.name if str(rel) == "." else f"{root.name}\\{rel}"
                except ValueError:
                    where = root.name
                found.append({
                    "path": str(p),
                    "folder": where,
                    "name": name,
                    "depth": depth,
                    "bytes": size,
                })
        if bridge:
            bridge.progress(ri + 1, len(roots))
    return found


def execute(candidates: list[dict], bridge=None, quarantine: str | Path | None = None) -> dict:
    stats = {"total": len(candidates), "ok": 0, "fail": 0, "bytes": 0}
    total = len(candidates) or 1

    for start in range(0, len(candidates), BATCH_SIZE):
        batch = candidates[start:start + BATCH_SIZE]
        paths = [Path(c["path"]) for c in batch]
        results = send_to_trash(paths, quarantine)
        for path, ok, note in results:
            if ok:
                stats["ok"] += 1
                for c in batch:
                    if Path(c["path"]) == path:
                        stats["bytes"] += c["bytes"]
                if bridge:
                    bridge.log(f"  ✓ {path}", "ok")
            else:
                stats["fail"] += 1
                if bridge:
                    bridge.log(f"  ✗ {path} — {note}", "err")
        if bridge:
            bridge.progress(min(start + len(batch), total), total)

    return stats


def _protected(path: Path, root: Path) -> bool:
    """硬编码保护：越界路径、程序目录、自身文件一律不删。"""
    try:
        resolved = path.resolve()
        rel = resolved.relative_to(root.resolve())
    except (ValueError, OSError):
        return True

    parts = [p.lower() for p in rel.parts[:-1]]
    if any(part in PROTECTED_DIRS for part in parts):
        return True
    if rel.parts and rel.parts[0].lower() in {"_work", "engine"}:
        return True
    if len(rel.parts) == 1 and rel.name in PROTECTED_FILES:
        return True
    if path.is_symlink() or path.is_dir():
        return True
    return False


def group(candidates: list[dict]) -> list[dict]:
    """按文件名归组，用于"298.jpg × 87"这种汇总。"""
    buckets: dict[str, dict] = {}
    for c in candidates:
        key = c["name"].lower()
        b = buckets.setdefault(key, {"name": c["name"], "count": 0, "bytes": 0})
        b["count"] += 1
        b["bytes"] += c.get("bytes", 0)
    return sorted(buckets.values(), key=lambda x: (-x["count"], x["name"].lower()))


def total_size(candidates: list[dict]) -> int:
    return sum(c.get("bytes", 0) for c in candidates)


def human(n: int) -> str:
    if n >= 1073741824:
        return f"{n / 1073741824:.2f} GB"
    if n >= 1048576:
        return f"{n / 1048576:.1f} MB"
    if n >= 1024:
        return f"{n / 1024:.0f} KB"
    return f"{n} B"
