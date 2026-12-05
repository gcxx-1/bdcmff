"""扫描：在任意多个指定文件夹里，递归找出所有压缩包。

支持「文件夹内套文件夹」：压缩包在第几层都能找到，深度可配。
每个压缩包生成一个处理单元（unit），并预先算好它在输出目录里的落点。
"""

from __future__ import annotations

import os
import re
import zipfile
from pathlib import Path

from . import bandizip, formats, volumes

ZIP_EXTS = formats.PY_ZIP
SKIP_DIRS = {"输出", "output", "_work", ".workbuddy", "__MACOSX", "node_modules",
             ".git", "$RECYCLE.BIN", "System Volume Information"}

ENCODINGS = ("utf-8", "gbk", "cp950")


def natural_key(name: str) -> list:
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", name)]


def walk_dirs(base: str | Path, max_depth: int = 3):
    """遍历 base 下的目录，产出 (目录路径, 文件名列表)。超过 max_depth 不再下钻。"""
    base = Path(base)
    if not base.is_dir():
        return
    base_depth = len(base.parts)
    for cur, dirs, files in os.walk(base):
        curp = Path(cur)
        depth = len(curp.parts) - base_depth
        if depth >= max_depth:
            dirs[:] = []
        dirs[:] = sorted(
            (d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")),
            key=natural_key,
        )
        yield curp, files


def discover(base: str | Path, max_depth: int = 3) -> list[dict]:
    """列出 base 下所有「含 zip」的目录，给多选对话框用。"""
    base = Path(base)
    found = []
    for cur, files in walk_dirs(base, max_depth):
        zips = [f for f in files if Path(f).suffix.lower() in ZIP_EXTS]
        if not zips:
            continue
        try:
            size = sum((cur / z).stat().st_size for z in zips)
        except OSError:
            size = 0
        try:
            rel = cur.relative_to(base)
            rel_s = "." if str(rel) == "." else str(rel)
            depth = 0 if rel_s == "." else len(rel.parts)
        except ValueError:
            rel_s, depth = str(cur), 0
        found.append({
            "path": str(cur),
            "rel": rel_s,
            "name": cur.name,
            "zips": len(zips),
            "bytes": size,
            "depth": depth,
        })
    return found


def probe(archive: Path, fmt: str | None = None, is_volume: bool = False,
          password: str | None = None) -> dict:
    """探测一个压缩包：条目数、原始大小、是否加密、可用编码。

    zip 走 Python 标准库（能精细控制文件名编码）；
    其余格式（7z/rar/...）和所有分卷都走 Bandizip。
    加密包可能连目录都列不出来（Bandizip 会要密码），此时标记 unverified，
    交给解压阶段用密码判定，而不是直接判死。
    """
    fmt = (fmt or formats.detect(archive) or "").lower()
    info = {"format": fmt, "entries": 0, "uncompressed": 0,
            "encrypted": False, "encoding": None, "error": None,
            "unverified": False, "bad_password": False, "list_error": ""}

    if is_volume or fmt != "zip":
        if not fmt:
            info["error"] = "不认识的格式"
            return info
        if not bandizip.available():
            info["error"] = "需要 Bandizip 才能处理这种格式"
            return info
        n, why = bandizip.list_entries(archive, password)
        info["encoding"] = ""
        if n is not None:
            if password:
                info["encrypted"] = True      # 要密码才列得出来，说明是加密包
            info["entries"] = n
            return info
        info["list_error"] = why
        if why == "密码错误":
            info["bad_password"] = True
            info["encrypted"] = True
        else:
            info["unverified"] = True
        return info

    for enc in ENCODINGS:
        try:
            with zipfile.ZipFile(archive, metadata_encoding=enc) as zf:
                infos = zf.infolist()
                info["entries"] = sum(1 for i in infos if not i.is_dir())
                info["uncompressed"] = sum(max(i.file_size, 0) for i in infos)
                info["encrypted"] = any(i.flag_bits & 0x1 for i in infos)
                info["encoding"] = enc
                info["error"] = None
                return info
        except UnicodeDecodeError:
            continue
        except zipfile.BadZipFile as exc:
            info["error"] = f"不是有效的 zip（可能没下载完整）：{exc}"
            return info
        except NotImplementedError as exc:
            info["error"] = f"不支持的压缩方式：{exc}"
            return info
        except OSError as exc:
            info["error"] = f"读取失败：{exc}"
            return info
        except Exception as exc:  # noqa: BLE001
            info["error"] = f"{type(exc).__name__}: {exc}"
            return info
    info["error"] = "文件名编码无法识别"
    return info


def scan_roots(roots: list[str | Path], max_depth: int = 3, bridge=None,
               password: str | None = None,
               layout: str = "flat") -> tuple[list[dict], list[dict]]:
    """返回 (处理单元列表, 每个根目录的概况)。

    unit 字段：
      label       显示用路径（相对所选根目录，含根目录名）
      root        所属根目录
      archive     压缩包绝对路径
      target_rel  在输出目录下的相对落点
      status      ok / encrypted / bad_zip
    """
    roots = [Path(r) for r in roots]
    units: list[dict] = []
    root_stats: list[dict] = []

    names = [r.name for r in roots]
    labels = [n if names.count(n) == 1 else f"{n}_{i + 1}" for i, n in enumerate(names)]

    for ri, root in enumerate(roots):
        root_label = labels[ri]
        groups: dict[Path, list[Path]] = {}
        hints: dict[str, dict] = {}

        for cur, files in walk_dirs(root, max_depth):
            zips: list[Path] = []
            vol_groups: dict[tuple[str, str], list[tuple[int, Path, dict]]] = {}

            for f in files:
                pth = cur / f
                suf = pth.suffix.lower()
                vol = volumes.parse(pth)
                if vol:
                    key = (vol["base"].lower(), (vol["ext"] or "?").lower())
                    vol_groups.setdefault(key, []).append((vol["num"], pth, vol))
                    continue
                if suf in formats.SUPPORTED:
                    zips.append(pth)
                elif suf == "" and formats.detect(pth):
                    zips.append(pth)

            for _key, items in vol_groups.items():
                items.sort(key=lambda t: t[0])
                num, entry, vol = items[0]
                if vol["kind"] == "plain" and not vol["ext"]:
                    magic = formats.sniff(entry)
                    if not magic:
                        continue          # 不是压缩包，整组忽略
                    fmt = magic
                else:
                    fmt = vol["ext"]
                hints[str(entry)] = {
                    "fmt": fmt,
                    "volume": True,
                    "parts": len(items),
                    "missing_first": num != 1,
                }
                zips.append(entry)

            if zips:
                groups[cur] = zips

        count = 0
        for parent, zips in groups.items():
            try:
                rel_parent = parent.relative_to(root)
                rel_s = "." if str(rel_parent) == "." else str(rel_parent)
            except ValueError:
                rel_s = "."
            label_rel = Path(root_label) if rel_s == "." else Path(root_label) / rel_s
            # flat：不保留来源文件夹这一层，包内结构直接落到输出目录
            base_rel = (Path(".") if rel_s == "." else Path(rel_s)) \
                if layout == "flat" else label_rel

            for z in sorted(zips, key=lambda p: natural_key(p.name)):
                hint = hints.get(str(z), {})
                stem = volumes.display_name(z) if hint.get("volume") else z.stem
                target_rel = base_rel if len(zips) == 1 else base_rel / stem
                display_rel = label_rel if len(zips) == 1 else label_rel / stem
                meta = probe(z, hint.get("fmt"), hint.get("volume", False), password)
                if meta["error"]:
                    status = "bad_zip"
                elif hint.get("missing_first"):
                    status = "volume_missing"
                elif meta.get("bad_password"):
                    status = "bad_password"
                elif meta["unverified"]:
                    status = "unverified"
                else:
                    # 能列出目录就算可用；是否加密只是展示信息，不能拿来当门槛，
                    # 否则「密码正确、目录也列出来了」反而会被挡在解压队列外。
                    status = "ok"
                units.append({
                    "label": str(label_rel),
                    "display": str(display_rel),
                    "format": meta["format"],
                    "volume": bool(hint.get("volume")),
                    "volume_parts": hint.get("parts", 1),
                    "folder": z.parent.name if rel_s != "." else root_label,
                    "root": str(root),
                    "path": str(parent),
                    "archive": str(z),
                    "archive_bytes": z.stat().st_size if z.exists() else 0,
                    "entries": meta["entries"],
                    "uncompressed": meta["uncompressed"],
                    "encrypted": meta["encrypted"],
                    "encoding": meta["encoding"] or "",
                    "depth": 0 if rel_s == "." else len(Path(rel_s).parts),
                    "target_rel": str(target_rel),
                    "status": status,
                    "note": (meta["error"]
                             or ("缺少第一卷" if hint.get("missing_first") else "")
                             or meta.get("list_error", "")),
                })
                count += 1
                if bridge:
                    bridge.log(f"  [{meta['format'].upper()}] {target_rel}  ←  {z.name}",
                               "info" if status == "ok" else "warn")

        note = ""
        if not count:
            note = f"{max_depth} 层内没找到压缩包"
        root_stats.append({"root": str(root), "label": root_label, "found": count, "note": note})
        if bridge:
            bridge.log(f"[{root_label}] 找到 {count} 个压缩包" + (f" — {note}" if note else ""),
                       "ok" if count else "warn")

    return units, root_stats


def _is_pk(p: Path) -> bool:
    try:
        if not p.is_file() or p.stat().st_size < 4:
            return False
        with p.open("rb") as fh:
            return fh.read(2) == b"PK"
    except OSError:
        return False


def summarize(units: list[dict]) -> dict:
    return {
        "total": len(units),
        "ok": sum(1 for u in units if u["status"] == "ok"),
        "encrypted": sum(1 for u in units if u["status"] == "encrypted"),
        "review": sum(1 for u in units if u["status"] in ("bad_zip", "volume_missing")),
        "unverified": sum(1 for u in units if u["status"] == "unverified"),
        "bad_password": sum(1 for u in units if u["status"] == "bad_password"),
        "volumes": sum(1 for u in units if u.get("volume")),
        "uncompressed_bytes": sum(u["uncompressed"] for u in units),
        "archive_bytes": sum(u["archive_bytes"] for u in units),
        "max_depth": max((u["depth"] for u in units), default=0),
    }
