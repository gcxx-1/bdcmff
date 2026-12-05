"""分卷压缩包命名识别。

支持三类常见分卷：
  003.7z.001 / 003.7z.002          7-Zip、Bandizip 分卷
  相册.zip.001 / 相册.zip.002       zip 分卷
  片子.part1.rar / part2.rar        WinRAR 分卷
  片子.z01 … 片子.zip               经典 zip 分卷（最后一卷后缀是 .zip）

只有第一卷是"入口"，其余都是它的部件，解压时只需要指向第一卷。
"""

from __future__ import annotations

import re
from pathlib import Path

_ARCHIVE_EXT = r"7z|zip|zipx|rar|alz|egg|tar|cab|iso|lzh|lha"

_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(rf"^(?P<base>.+?)\.(?P<ext>{_ARCHIVE_EXT})\.(?P<num>\d{{3,4}})$", re.I), "multi"),
    (re.compile(r"^(?P<base>.+?)\.(?P<num>z\d{2})$", re.I), "zipclassic"),
    (re.compile(r"^(?P<base>.+?)\.part(?P<num>\d+)\.rar$", re.I), "rarpart"),
    (re.compile(r"^(?P<base>.+?)\.(?P<num>\d{3,4})$", re.I), "plain"),
]


def parse(path: str | Path) -> dict | None:
    """是分卷就返回 {base, ext, num, kind, is_first}，否则 None。"""
    name = Path(path).name
    for pattern, kind in _PATTERNS:
        m = pattern.match(name)
        if not m:
            continue
        d = m.groupdict()
        if kind == "zipclassic":
            num = int(d["num"][1:])
            ext = "zip"
        elif kind == "rarpart":
            num = int(d["num"])
            ext = "rar"
        else:
            num = int(d["num"])
            ext = (d.get("ext") or "").lower()
        return {
            "base": d["base"],
            "ext": ext,
            "num": num,
            "kind": kind,
            "is_first": num == 1,
        }
    return None


def display_name(path: str | Path) -> str:
    """去掉分卷编号和压缩后缀，得到干净名字：003.7z.001 → 003。"""
    p = Path(path)
    v = parse(p)
    if v:
        return v["base"]
    return p.stem


def group_key(info: dict) -> tuple[str, str]:
    return (info["base"].lower(), info["ext"].lower())
