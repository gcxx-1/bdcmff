"""送回收站：优先调用 shell32 的 SHFileOperationW（FOF_ALLOWUNDO）。

任何异常都降级为「移动到隔离区」，绝不直接物理删除。
"""

from __future__ import annotations

import ctypes
import os
import shutil
import time
from ctypes import wintypes
from pathlib import Path

FO_DELETE = 3
FOF_SILENT = 0x0004
FOF_NOCONFIRMATION = 0x0010
FOF_ALLOWUNDO = 0x0040
FOF_NOERRORUI = 0x0400
FOF_WANTNUKEWARNING = 0x4000


class SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("wFunc", wintypes.UINT),
        ("pFrom", wintypes.LPCWSTR),
        ("pTo", wintypes.LPCWSTR),
        ("fFlags", ctypes.c_ushort),
        ("fAnyOperationsAborted", wintypes.BOOL),
        ("hNameMappings", ctypes.c_void_p),
        ("lpszProgressTitle", wintypes.LPCWSTR),
    ]


def _shell_delete(paths: list[str]) -> tuple[bool, str]:
    """一次调用批量送回收站。返回 (是否全部成功, 说明)。"""
    if not paths:
        return True, ""
    try:
        shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    except OSError as exc:
        return False, f"无法加载 shell32：{exc}"

    # SHFileOperation 要求以双 NUL 结尾的路径串
    buf = ctypes.create_unicode_buffer("\0".join(paths) + "\0\0")
    op = SHFILEOPSTRUCTW()
    op.hwnd = None
    op.wFunc = FO_DELETE
    op.pFrom = ctypes.cast(buf, wintypes.LPCWSTR)
    op.pTo = None
    op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI | FOF_WANTNUKEWARNING
    op.fAnyOperationsAborted = False
    op.hNameMappings = None
    op.lpszProgressTitle = None

    try:
        shell32.SHFileOperationW.argtypes = [ctypes.POINTER(SHFILEOPSTRUCTW)]
        shell32.SHFileOperationW.restype = ctypes.c_int
        ret = shell32.SHFileOperationW(ctypes.byref(op))
    except Exception as exc:  # noqa: BLE001
        return False, f"调用失败：{exc}"
    if ret != 0:
        return False, f"SHFileOperation 返回 {ret}"
    if op.fAnyOperationsAborted:
        return False, "操作被中断"
    return True, ""


def send_to_trash(paths: list[Path], quarantine: str | Path | None = None) -> list[tuple[Path, bool, str]]:
    """逐批送回收站；对仍存在的文件降级移动到隔离目录。"""
    results: list[tuple[Path, bool, str]] = []
    paths = [Path(p) for p in paths]
    if not paths:
        return results

    str_paths = [os.path.abspath(str(p)) for p in paths]
    ok, note = _shell_delete(str_paths)

    leftovers: list[Path] = []
    for p in paths:
        if p.exists():
            leftovers.append(p)
        else:
            results.append((p, True, "已送回收站"))

    if leftovers and quarantine:
        qroot = Path(quarantine) / time.strftime("%Y%m%d_%H%M%S")
        for p in leftovers:
            try:
                dest = qroot / p.name
                dest.parent.mkdir(parents=True, exist_ok=True)
                if dest.exists():
                    dest = qroot / f"{p.stem}_{abs(hash(str(p))) % 9999}{p.suffix}"
                shutil.move(str(p), str(dest))
                results.append((p, True, f"回收站失败，已移入隔离区 {dest}"))
            except OSError as exc:
                results.append((p, False, f"删除失败：{exc}"))
    else:
        for p in leftovers:
            results.append((p, False, note or "未能送入回收站"))

    return results
