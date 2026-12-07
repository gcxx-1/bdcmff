"""合并：把多个文件夹里的文件汇总到一个新目录，可选统一重编号。

顺序即合并顺序：按用户在界面里排列的文件夹先后，逐夹取文件；
每个文件夹内部按自然序（序号识数，1 < 2 < 10）排列。
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from .scan import natural_key


def collect_files(roots: list[str | Path], recursive: bool = True,
                  skip_dirs: set[str] | None = None) -> list[dict]:
    """按给定顺序收集文件。返回 [{path, folder, rel, size}]。"""
    skip = skip_dirs or {"输出", "_work", ".git", "__MACOSX"}
    out: list[dict] = []

    for root in roots:
        root_p = Path(root)
        if not root_p.is_dir():
            continue
        base_depth = len(root_p.parts)

        for cur, dirs, files in os.walk(root_p):
            curp = Path(cur)
            depth = len(curp.parts) - base_depth
            if not recursive and depth >= 1:
                dirs[:] = []
            dirs[:] = sorted((d for d in dirs
                              if d not in skip and not d.startswith(".")),
                             key=natural_key)

            for name in sorted(files, key=natural_key):
                p = curp / name
                try:
                    if not p.is_file() or p.is_symlink():
                        continue
                    size = p.stat().st_size
                except OSError:
                    continue
                try:
                    rel = str(p.relative_to(root_p))
                except ValueError:
                    rel = name
                out.append({"path": str(p), "folder": root_p.name,
                            "rel": rel, "size": size})
    return out


def plan(files: list[dict], target: str | Path, rename: bool = False,
         prefix: str = "", start: int = 1, digits: int = 3) -> list[dict]:
    """算出每个文件的目标路径。重命名时按合并顺序连续编号。"""
    target_p = Path(target)
    used: set[str] = set()
    items: list[dict] = []

    for i, f in enumerate(files):
        src = Path(f["path"])
        ext = src.suffix
        if rename:
            stem = f"{prefix}{start + i:0{digits}d}"
        else:
            stem = src.stem

        name = f"{stem}{ext}"
        n = 2
        while name.lower() in used:
            name = f"{stem}_{n}{ext}"
            n += 1
        used.add(name.lower())

        items.append({
            "src": str(src),
            "dst": str(target_p / name),
            "name": name,
            "original": src.name,
            "folder": f["folder"],
            "rel": f["rel"],
            "size": f.get("size", 0),
        })
    return items


def safe_name(name: str, fallback: str = "合并") -> str:
    """清掉 Windows 不允许的字符，空则退回 fallback。"""
    bad = '<>:"/\\|?*'
    out = "".join("_" if ch in bad or ord(ch) < 32 else ch for ch in (name or ""))
    out = out.strip().rstrip(" .")
    return out or fallback


def plan_groups(roots: list[str | Path], base_dir: str | Path,
                by_parent: bool = True, name: str | None = None) -> list[dict]:
    """把来源分组，每组产出一个新文件夹。

    分组规则：同一父目录的算一组；组名取该组第一个来源文件夹的名字。
    关闭分组时全部并成一组。
    """
    roots_p = [Path(r) for r in roots if Path(r).is_dir()]
    if not roots_p:
        return []

    buckets: list[dict] = []
    if by_parent:
        index: dict[str, int] = {}
        for r in roots_p:
            key = str(r.parent).lower()
            if key not in index:
                index[key] = len(buckets)
                buckets.append({"parent": r.parent, "roots": []})
            buckets[index[key]]["roots"].append(r)
    else:
        buckets.append({"parent": Path(base_dir), "roots": roots_p})

    base = Path(base_dir)
    used: set[str] = set()
    groups = []
    for b in buckets:
        first = b["roots"][0]
        # 只有一组时才接受自定义名；多组各自按首夹命名，避免互相盖住
        want = safe_name(name, first.name) if (name and len(buckets) == 1) else first.name
        candidate = want
        n = 2
        while candidate.lower() in used:
            candidate = f"{want}_{n}"
            n += 1
        used.add(candidate.lower())
        groups.append({"parent": b["parent"], "roots": b["roots"],
                       "target": base / candidate, "name": candidate})
    return groups


def prune_empty(roots: list[str | Path], keep: list[str | Path] | None = None,
                bridge=None) -> dict:
    """把已经搬空的来源文件夹删掉。还有文件残留的保留，并回报。"""
    keep_set = {str(Path(k).resolve()).lower() for k in (keep or [])}
    removed, kept = 0, []

    for root in roots:
        root_p = Path(root)
        if not root_p.is_dir():
            continue
        if str(root_p.resolve()).lower() in keep_set:
            continue
        for cur, _dirs, _files in os.walk(root_p, topdown=False):
            try:
                Path(cur).rmdir()
                removed += 1
            except OSError:
                pass
        if root_p.exists():
            kept.append(root_p)
        else:
            removed += 1

    if bridge and kept:
        for r in kept[:5]:
            bridge.log(f"  {r.name} 里还有文件，未删除", "warn")
    return {"removed": removed, "kept": [str(k) for k in kept]}


def leftover_files(root: str | Path) -> int:
    try:
        return sum(1 for p in Path(root).rglob("*") if p.is_file())
    except OSError:
        return 0


def check_target(target: str | Path, roots: list[str | Path]) -> str:
    """返回空串表示可用，否则是拒绝理由。"""
    t = Path(target).resolve()
    for r in roots:
        rp = Path(r).resolve()
        if t == rp:
            return "目标目录不能是来源文件夹本身"
        try:
            t.relative_to(rp)
            return f"目标目录不能放在来源文件夹内（{rp.name}）"
        except ValueError:
            continue
    return ""


def execute(items: list[dict], bridge=None, move: bool = False) -> dict:
    stats = {"total": len(items), "done": 0, "fail": 0, "bytes": 0}
    total = len(items) or 1

    for idx, it in enumerate(items, 1):
        dst = Path(it["dst"])
        try:
            if Path(it["src"]).resolve() == dst.resolve():
                stats["done"] += 1        # 原地合并：文件已经就位
                stats["bytes"] += it.get("size", 0)
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            if move:
                shutil.move(it["src"], dst)
            else:
                shutil.copy2(it["src"], dst)
            stats["done"] += 1
            stats["bytes"] += it.get("size", 0)
        except OSError as exc:
            stats["fail"] += 1
            if bridge:
                bridge.log(f"  ✗ {it['original']} — {exc}", "err")
        if bridge and (idx % 25 == 0 or idx == total):
            bridge.progress(idx, total)
    return stats
