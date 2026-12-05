"""压缩格式识别：按文件头魔数优先，扩展名兜底。

覆盖面与 Bandizip 的可解压类型对齐（zip / 7z / rar / tar / gz / bz2 / xz / cab / wim / iso ...）。
"""

from __future__ import annotations

from pathlib import Path

from . import volumes

# Bandizip 可解压的常见后缀
SUPPORTED = {
    ".zip", ".zipx", ".7z", ".rar", ".alz", ".egg",
    ".tar", ".tgz", ".tbz", ".tbz2", ".txz",
    ".lzh", ".lha", ".iso", ".cab", ".wim", ".arj", ".gz", ".bz2", ".xz", ".z",
}

# 纯 zip 结构（可用 Python zipfile 直接读，能精细控制编码）
PY_ZIP = {".zip"}

_MAGIC: list[tuple[bytes, str]] = [
    (b"PK\x03\x04", "zip"),
    (b"PK\x05\x06", "zip"),
    (b"PK\x07\x08", "zip"),
    (b"7z\xbc\xaf\x27\x1c", "7z"),
    (b"Rar!\x1a\x07", "rar"),
    (b"BZh", "bz2"),
    (b"\x1f\x8b", "gz"),
    (b"\xfd7zXZ\x00", "xz"),
    (b"MSCF", "cab"),
    (b"ITSF", "chm"),
    (b"MSWIM", "wim"),
    (b"\x28\xb5\x2f\xfd", "zstd"),
]

# 这些后缀不需要读文件头
_NO_SNIFF = {".iso", ".tar", ".lzh", ".lha", ".arj", ".alz", ".egg"}


def sniff(path: str | Path) -> str | None:
    """只读前 8 字节判断类型。"""
    try:
        with Path(path).open("rb") as fh:
            head = fh.read(8)
    except OSError:
        return None
    for sig, fmt in _MAGIC:
        if head.startswith(sig):
            return fmt
    return None


def detect(path: str | Path) -> str | None:
    """返回格式名（zip/7z/rar/...），不支持的返回 None。"""
    p = Path(path)

    vol = volumes.parse(p)
    if vol:
        if vol["ext"]:
            return vol["ext"]
        # 形如 foo.001 的无后缀分卷：只能看第一卷的文件头
        return sniff(p) if vol["num"] == 1 else None

    suffix = p.suffix.lower()
    if suffix in _NO_SNIFF:
        return suffix.lstrip(".")
    magic = sniff(p)
    if magic:
        return magic
    if suffix in SUPPORTED:
        return suffix.lstrip(".")
    return None


def is_zip(path: str | Path) -> bool:
    return detect(path) == "zip"


def human_list() -> str:
    """给界面用：支持的后缀串。"""
    return " ".join(sorted(SUPPORTED))
