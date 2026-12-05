"""解压：先解到临时目录，校验通过后原子改名，失败不留半成品。"""

from __future__ import annotations

import os
import shutil
import time
import uuid
import zipfile
from pathlib import Path

from . import bandizip
from .store import Manifest, make_key

TMP_PREFIX = ".extract_tmp_"


def plan(units: list[dict], out_root: str | Path) -> list[dict]:
    """只算不干：给每个可处理项生成目标路径和预计占用。

    目标由扫描阶段算好的 target_rel 决定，天然保留「文件夹内套文件夹」的层级。
    """
    out_root = Path(out_root)
    items = []
    for u in units:
        if u["status"] not in ("ok", "unverified"):
            continue
        arc = Path(u["archive"])
        target = out_root / u["target_rel"]
        items.append(
            {
                "folder": u["target_rel"],
                "label": u.get("label", ""),
                "archive": str(arc),
                "target": str(target),
                "rel": u["target_rel"],
                "depth": u.get("depth", 0),
                "uncompressed": u["uncompressed"],
                "entries": u["entries"],
                "encoding": u.get("encoding") or "utf-8",
                "format": u.get("format") or "zip",
                "volume": bool(u.get("volume")),
                "volume_parts": u.get("volume_parts", 1),
                "will": "skip_exists" if _nonempty(target) else "extract",
            }
        )
    return items


def extract_all(
    units: list[dict],
    out_root: str | Path,
    bridge=None,
    manifest: Manifest | None = None,
    dry: bool = False,
    retry: int = 1,
    password: str | None = None,
) -> dict:
    out_root = Path(out_root)
    if not dry:
        out_root.mkdir(parents=True, exist_ok=True)

    items = plan(units, out_root)
    stats = {"total": len(items), "done": 0, "skip_exists": 0, "skip_done": 0, "fail": 0, "files": 0, "bytes": 0}
    total = len(items) or 1

    for idx, item in enumerate(items, 1):
        arc = Path(item["archive"])
        try:
            size = arc.stat().st_size
            mtime = arc.stat().st_mtime
        except OSError:
            size, mtime = 0, 0.0

        if manifest and manifest.status(str(arc), size, mtime) == "done":
            stats["skip_done"] += 1
            if bridge:
                bridge.log(f"[{idx}/{total}] 已处理过，跳过：{item['folder']}", "mute")
                bridge.progress(idx, total)
            continue

        if item["will"] == "skip_exists":
            stats["skip_exists"] += 1
            if bridge:
                bridge.log(f"[{idx}/{total}] 目标已存在且非空，跳过：{item['folder']}", "warn")
                bridge.progress(idx, total)
            if manifest:
                manifest.put({"key": make_key(str(arc), size, mtime), "folder": item["folder"],
                              "archive": str(arc), "status": "skip_exists", "out": item["target"]})
            continue

        if dry:
            stats["done"] += 1
            if bridge:
                bridge.log(
                    f"[{idx}/{total}] 将解压 {item['folder']} → {item['target']}"
                    f"（{item['entries']} 个文件，{_mb(item['uncompressed'])}）",
                    "info",
                )
                bridge.progress(idx, total)
            continue

        ok, note = False, ""
        for attempt in range(retry + 1):
            ok, note = _extract_one(arc, Path(item["target"]), item["encoding"],
                                    item.get("format", "zip"), password,
                                    item.get("volume", False))
            if ok:
                break
            # 密码、缺卷、损坏这类问题重试多少次都一样，别浪费一遍全量解压
            if any(k in str(note) for k in ("密码", "缺少", "无法打开", "需要")):
                break
            if bridge and attempt < retry:
                bridge.log(f"    重试 {attempt + 1}/{retry}：{note}", "warn")

        if ok:
            stats["done"] += 1
            stats["files"] += note.get("files", 0)
            stats["bytes"] += item["uncompressed"]
            if bridge:
                bridge.log(
                    f"[{idx}/{total}] 完成 {item['folder']}：{note.get('files', 0)} 个文件，"
                    f"{note.get('dur', 0):.1f}s",
                    "ok",
                )
            if manifest:
                manifest.put({"key": make_key(str(arc), size, mtime), "folder": item["folder"],
                              "archive": str(arc), "status": "done", "out": item["target"],
                              "files": note.get("files", 0)})
        else:
            stats["fail"] += 1
            if bridge:
                bridge.log(f"[{idx}/{total}] 失败 {item['folder']}：{note}", "err")
            if manifest:
                manifest.put({"key": make_key(str(arc), size, mtime), "folder": item["folder"],
                              "archive": str(arc), "status": "failed", "out": item["target"], "note": note})

        if bridge:
            bridge.progress(idx, total)

    return stats


def _extract_one(arc: Path, target: Path, encoding: str, fmt: str = "zip",
                 password: str | None = None,
                 is_volume: bool = False) -> tuple[bool, object]:
    started = time.time()
    tmp = target.parent / f"{TMP_PREFIX}{uuid.uuid4().hex[:8]}"
    if tmp.exists():
        shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True, exist_ok=True)

    try:
        if fmt == "zip" and not is_volume:
            if _unzip_with_zipfile(arc, tmp, encoding, password, is_volume):
                pass
            else:
                ok, msg = bandizip.extract(arc, tmp, password)
                if not ok:
                    shutil.rmtree(tmp, ignore_errors=True)
                    return False, msg
        else:
            # 分卷、7z、rar 等全部交给 Bandizip
            ok, msg = bandizip.extract(arc, tmp, password)
            if not ok:
                shutil.rmtree(tmp, ignore_errors=True)
                return False, msg

        _flatten(tmp)

        files = sum(1 for p in tmp.rglob("*") if p.is_file())
        if target.exists():
            if _nonempty(target):
                shutil.rmtree(tmp, ignore_errors=True)
                return False, "目标目录已存在且非空"
            try:
                target.rmdir()
            except OSError:
                pass
        os.replace(tmp, target)
        return True, {"files": files, "dur": time.time() - started}
    except zipfile.BadZipFile as exc:
        shutil.rmtree(tmp, ignore_errors=True)
        return False, f"压缩包损坏：{exc}"
    except NotImplementedError as exc:
        shutil.rmtree(tmp, ignore_errors=True)
        return False, f"不支持的压缩方式（可能是 AES 加密）：{exc}"
    except RuntimeError as exc:
        shutil.rmtree(tmp, ignore_errors=True)
        return False, f"解压中断（常见于加密包）：{exc}"
    except OSError as exc:
        shutil.rmtree(tmp, ignore_errors=True)
        return False, f"磁盘错误：{exc}"
    except Exception as exc:  # noqa: BLE001
        shutil.rmtree(tmp, ignore_errors=True)
        return False, f"{type(exc).__name__}: {exc}"


def _unzip_with_zipfile(arc: Path, tmp: Path, encoding: str,
                        password: str | None, is_volume: bool) -> bool:
    """用标准库解 zip；遇到 AES / 密码问题返回 False 交给 Bandizip 兜底。"""
    pwd = None
    if password:
        for enc in ("utf-8", "gbk"):
            try:
                pwd = password.encode(enc)
                break
            except UnicodeEncodeError:
                continue
    try:
        with zipfile.ZipFile(arc, metadata_encoding=encoding) as zf:
            bad = zf.testzip()
            if bad is not None:
                raise RuntimeError(f"CRC 校验失败：{bad}")
            zf.extractall(tmp, pwd=pwd)
        return True
    except (RuntimeError, NotImplementedError, zipfile.BadZipFile):
        for p in tmp.iterdir():
            if p.is_dir():
                shutil.rmtree(p, ignore_errors=True)
            else:
                p.unlink(missing_ok=True)
        return False


def _flatten(root: Path, max_depth: int = 3) -> None:
    """如果解压出来只有一个顶层目录（典型：包内又套了一层同名文件夹），把它剥掉。"""
    for _ in range(max_depth):
        try:
            items = list(root.iterdir())
        except OSError:
            return
        if len(items) != 1 or not items[0].is_dir():
            return
        if items[0].name.upper() == "__MACOSX":
            return
        inner = items[0]
        staging = root.parent / f"{root.name}_lift{uuid.uuid4().hex[:4]}"
        try:
            inner.rename(staging)
            root.rmdir()
            staging.rename(root)
        except OSError:
            shutil.rmtree(staging, ignore_errors=True)
            return


def cleanup_tmp(out_root: str | Path) -> int:
    """清掉上次异常退出残留的临时目录。"""
    n = 0
    for p in Path(out_root).glob(f"{TMP_PREFIX}*"):
        if p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
            n += 1
    return n


def _nonempty(p: Path) -> bool:
    try:
        return p.is_dir() and any(p.iterdir())
    except OSError:
        return False


def _mb(n: int) -> str:
    return f"{n / 1048576:.1f} MB" if n >= 1048576 else f"{n / 1024:.0f} KB"
