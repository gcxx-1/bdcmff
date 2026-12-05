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


def plan(units: list[dict], out_root: str | Path, force: bool = False,
         layout: str = "flat") -> list[dict]:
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
                "folder": u.get("display") or u["target_rel"],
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
                "will": ("extract" if (force or layout == "flat")
                         else ("skip_exists" if _nonempty(target) else "extract")),
                "merge": force or layout == "flat",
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
    flatten: bool = False,
    force: bool = False,
    layout: str = "flat",
) -> dict:
    out_root = Path(out_root)
    if not dry:
        out_root.mkdir(parents=True, exist_ok=True)

    items = plan(units, out_root, force, layout)
    stats = {"total": len(items), "done": 0, "skip_exists": 0, "skip_done": 0, "fail": 0, "files": 0, "bytes": 0}
    total = len(items) or 1

    for idx, item in enumerate(items, 1):
        arc = Path(item["archive"])
        try:
            size = arc.stat().st_size
            mtime = arc.stat().st_mtime
        except OSError:
            size, mtime = 0, 0.0

        # 记录只是缓存，必须回看真实输出：用户可能已经把解压出来的东西删了。
        rec = manifest.get(str(arc), size, mtime) if manifest else None
        if not force and rec and rec.get("status") == "done":
            if _output_present(Path(item["target"]), rec.get("outputs")):
                stats["skip_done"] += 1
                if bridge:
                    bridge.log(f"[{idx}/{total}] 已解压过，跳过：{item['folder']}", "mute")
                    bridge.progress(idx, total)
                continue
            if bridge:
                bridge.log(f"[{idx}/{total}] 记录说做过，但输出已不在，重新解压：{item['folder']}",
                           "warn")
            stats["stale"] = stats.get("stale", 0) + 1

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
                                    item.get("volume", False), flatten,
                                    item.get("merge", False))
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
            if bridge and note.get("renamed"):
                sample = note["renamed"][0]
                bridge.log(f"    有 {len(note['renamed'])} 个名字 Windows 存不下，已替换：{sample}", "warn")
            if manifest:
                manifest.put({"key": make_key(str(arc), size, mtime), "folder": item["folder"],
                              "archive": str(arc), "status": "done", "out": item["target"],
                              "files": note.get("files", 0),
                              "outputs": note.get("outputs", [])})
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
                 is_volume: bool = False,
                 flatten: bool = False,
                 merge: bool = False) -> tuple[bool, object]:
    started = time.time()
    tmp = target.parent / f"{TMP_PREFIX}{uuid.uuid4().hex[:8]}"
    if tmp.exists():
        shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True, exist_ok=True)

    try:
        renamed: list[str] = []
        if fmt == "zip" and not is_volume:
            ok_zip, renamed = _unzip_with_zipfile(arc, tmp, encoding, password)
            if not ok_zip:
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

        if flatten:
            _flatten(tmp)

        outs = [str(p.relative_to(tmp)) for p in tmp.rglob("*") if p.is_file()][:300]
        files = len(outs)
        if target.exists():
            if _nonempty(target):
                if merge:
                    _merge_into(tmp, target)
                    shutil.rmtree(tmp, ignore_errors=True)
                    return True, {"files": files, "dur": time.time() - started,
                                  "renamed": renamed, "merged": True, "outputs": outs}
                shutil.rmtree(tmp, ignore_errors=True)
                return False, "目标目录已存在且非空"
            try:
                target.rmdir()
            except OSError:
                pass
        os.replace(tmp, target)
        return True, {"files": files, "dur": time.time() - started,
                      "renamed": renamed, "outputs": outs}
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
                        password: str | None) -> tuple[bool, list[str]]:
    """用标准库解 zip。返回 (是否成功, 被迫改名的条目)。

    刻意不用 extractall：它会按 Windows 规则把文件名里的非法字符改写成下划线，
    那就是"改名"。这里按条目原名写盘，只有真的写不进去时才降级改名并上报。
    """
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
            renamed = _extract_verbatim(zf, tmp, pwd)
        return True, renamed
    except (RuntimeError, NotImplementedError, zipfile.BadZipFile):
        for p in tmp.iterdir():
            if p.is_dir():
                shutil.rmtree(p, ignore_errors=True)
            else:
                p.unlink(missing_ok=True)
        return False, []


_ILLEGAL = '<>:"|?*'


def _sanitize(name: str) -> str:
    out = "".join("_" if ch in _ILLEGAL or ord(ch) < 32 else ch for ch in name)
    return out.rstrip(" .") or "_"


def _extract_verbatim(zf: zipfile.ZipFile, root: Path, pwd: bytes | None) -> list[str]:
    """按压缩包内的原名写盘。返回被降级改名的条目说明。

    例外只有一类：Windows 根本无法表达的字符（: * ? " < > | 与控制符）。
    这类名字直接交给系统会变成 NTFS 数据流或直接失败，只能替换并如实上报。
    """
    root_r = root.resolve()
    renamed: list[str] = []

    for info in zf.infolist():
        raw = info.filename
        if not raw or info.is_dir() or raw.endswith(("/", "\\")):
            continue

        parts = [p for p in raw.replace("\\", "/").split("/")
                 if p not in ("", ".", "..")]
        if not parts:
            continue

        leaf = parts[-1]
        impossible = (any(ch in _ILLEGAL or ord(ch) < 32 for ch in leaf)
                      or leaf != leaf.rstrip(" ."))

        if impossible:
            safe_parts = parts[:-1] + [_sanitize(leaf)]
            dest = root_r.joinpath(*safe_parts)
            dest.parent.mkdir(parents=True, exist_ok=True)
            _copy_entry(zf, info, dest, pwd)
            renamed.append(f"{raw} → {'/'.join(safe_parts)}")
            _restore_mtime(dest, info)
            continue

        dest = root_r.joinpath(*parts)
        try:
            dest.resolve().relative_to(root_r)          # 防目录穿越
        except ValueError:
            continue

        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            _copy_entry(zf, info, dest, pwd)
        except OSError:
            safe_parts = parts[:-1] + [_sanitize(leaf)]
            alt = root_r.joinpath(*safe_parts)
            alt.parent.mkdir(parents=True, exist_ok=True)
            _copy_entry(zf, info, alt, pwd)
            renamed.append(f"{raw} → {'/'.join(safe_parts)}")
            dest = alt

        _restore_mtime(dest, info)

    return renamed


def _copy_entry(zf: zipfile.ZipFile, info: zipfile.ZipInfo, dest: Path,
                pwd: bytes | None) -> None:
    with zf.open(info, pwd=pwd) as src, open(dest, "wb") as out:
        shutil.copyfileobj(src, out, 1024 * 256)


def _restore_mtime(dest: Path, info: zipfile.ZipInfo) -> None:
    """把压缩包里记录的时间还原到文件上。"""
    try:
        ts = time.mktime(tuple(info.date_time) + (0, 0, -1))
        os.utime(dest, (ts, ts))
    except (OverflowError, ValueError, OSError):
        pass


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


def _merge_into(tmp: Path, target: Path) -> None:
    """把临时目录里的内容合并进已有目录，同名覆盖。"""
    for src in list(tmp.rglob("*")):
        rel = src.relative_to(tmp)
        dst = target / rel
        if src.is_dir():
            dst.mkdir(parents=True, exist_ok=True)
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            os.replace(src, dst)


def _output_present(target: Path, outs: list[str] | None) -> bool:
    """本单元解出来的文件是否还有任意一个留在原地。"""
    if outs:
        try:
            return any((target / o).exists() for o in outs)
        except OSError:
            return False
    return _has_files(target)


def _has_files(p: Path) -> bool:
    """输出目录是否真的还有文件（只有空壳目录不算）。"""
    try:
        if not p.is_dir():
            return False
        return any(x.is_file() for x in p.rglob("*"))
    except OSError:
        return False


def _nonempty(p: Path) -> bool:
    try:
        return p.is_dir() and any(p.iterdir())
    except OSError:
        return False


def _mb(n: int) -> str:
    return f"{n / 1048576:.1f} MB" if n >= 1048576 else f"{n / 1024:.0f} KB"
