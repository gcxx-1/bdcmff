"""密码记忆：用 Windows DPAPI 加密后落盘。

DPAPI 的密钥绑定当前 Windows 用户账户，别的账户/别的机器拿到文件也解不开，
比明文 JSON 安全得多，也不需要用户再记一个主密码。
"""

from __future__ import annotations

import base64
import ctypes
import json
import time
from ctypes import POINTER, byref
from ctypes import wintypes
from pathlib import Path

CRYPTPROTECT_UI_FORBIDDEN = 0x01
MAX_ENTRIES = 20

_crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", POINTER(ctypes.c_char))]


def _to_blob(data: bytes):
    buf = ctypes.create_string_buffer(data, len(data))
    blob = DATA_BLOB(len(data), ctypes.cast(buf, POINTER(ctypes.c_char)))
    return blob, buf


def _from_blob(blob: DATA_BLOB) -> bytes:
    return ctypes.string_at(blob.pbData, blob.cbData)


def protect(text: str) -> str:
    if not text:
        return ""
    data, _hold = _to_blob(text.encode("utf-8"))
    out = DATA_BLOB()
    ok = _crypt32.CryptProtectData(
        byref(data), None, None, None, None, CRYPTPROTECT_UI_FORBIDDEN, byref(out)
    )
    if not ok:
        raise OSError(f"CryptProtectData 失败：{ctypes.get_last_error()}")
    try:
        return base64.b64encode(_from_blob(out)).decode("ascii")
    finally:
        _kernel32.LocalFree(out.pbData)


def unprotect(cipher: str) -> str:
    if not cipher:
        return ""
    raw = base64.b64decode(cipher)
    data, _hold = _to_blob(raw)
    out = DATA_BLOB()
    ok = _crypt32.CryptUnprotectData(
        byref(data), None, None, None, None, CRYPTPROTECT_UI_FORBIDDEN, byref(out)
    )
    if not ok:
        return ""
    try:
        return _from_blob(out).decode("utf-8", "replace")
    finally:
        _kernel32.LocalFree(out.pbData)


class PasswordBook:
    """密码本：只存密文，条目上限 20，最近用的排最前。"""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> list[dict]:
        if not self.path.exists():
            return []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return [d for d in data if isinstance(d, dict) and d.get("c")]
        except (OSError, json.JSONDecodeError):
            return []

    def _save(self, entries: list[dict]) -> None:
        try:
            self.path.write_text(json.dumps(entries, ensure_ascii=False, indent=2),
                                 encoding="utf-8")
        except OSError:
            pass

    def items(self) -> list[dict]:
        """返回 [{pwd, ts, cipher}]，已经解好密。"""
        out = []
        for e in self._load():
            pwd = unprotect(e["c"])
            if pwd:
                out.append({"pwd": pwd, "ts": e.get("ts", 0), "cipher": e["c"]})
        return out

    def remember(self, pwd: str) -> bool:
        pwd = (pwd or "").strip()
        if not pwd:
            return False
        entries = self._load()
        keep = [e for e in entries if unprotect(e["c"]) != pwd]
        try:
            cipher = protect(pwd)
        except OSError:
            return False
        keep.insert(0, {"c": cipher, "ts": int(time.time())})
        self._save(keep[:MAX_ENTRIES])
        return True

    def forget(self, cipher: str) -> None:
        self._save([e for e in self._load() if e.get("c") != cipher])

    def clear(self) -> None:
        self._save([])


def mask(pwd: str) -> str:
    """菜单里显示的掩码：长度 + 末两位。"""
    if len(pwd) <= 2:
        return "•" * len(pwd)
    tail = pwd[-2:]
    return f"{'•' * min(len(pwd) - 2, 8)}{tail}  ({len(pwd)} 位)"
