"""原生 Windows 多选文件夹对话框。

用 COM 的 IFileOpenDialog + FOS_PICKFOLDERS + FOS_ALLOWMULTISELECT，
就是系统自带的「选择文件夹」窗口：Ctrl / Shift 多选、键盘操作、地址栏跳转，
全部由操作系统提供，不存在自绘弹窗的焦点与层级问题。

不依赖 pywin32，直接按 vtable 索引调用（IFileDialog / IFileOpenDialog 顺序固定）。
"""

from __future__ import annotations

import ctypes
from ctypes import POINTER, byref, c_uint, c_ulong, c_void_p, c_wchar_p, wintypes
from pathlib import Path

_ole32 = ctypes.WinDLL("ole32", use_last_error=True)

CLSID_FileOpenDialog = "{DC1C5A9C-E88A-4dde-A5A1-60F82A20AEF7}"
IID_IFileOpenDialog = "{D57C7288-D4AD-4768-BE02-9D969532D960}"

FOS_PICKFOLDERS = 0x00000020
FOS_ALLOWMULTISELECT = 0x00000200
FOS_FORCEFILESYSTEM = 0x00000040
FOS_PATHMUSTEXIST = 0x00000800

SIGDN_FILESYSPATH = 0x80058000
CLSCTX_INPROC_SERVER = 0x1
ERROR_CANCELLED = 0x800704C7

# vtable 索引（IUnknown 0-2）
_QI, _ADDREF, _RELEASE = 0, 1, 2
_SHOW = 3            # IModalWindow::Show
_SET_OPTIONS = 9     # IFileDialog::SetOptions
_GET_OPTIONS = 10
_SET_TITLE = 17
_GET_RESULTS = 27    # IFileOpenDialog::GetResults
_ARR_GET_COUNT = 7   # IShellItemArray::GetCount
_ARR_GET_ITEM_AT = 8
_ITEM_GET_DISPLAY = 5  # IShellItem::GetDisplayName

HRESULT = ctypes.c_long


def _code(hr: int) -> int:
    """HRESULT 转无符号，便于和 0x8007xxxx 比较。"""
    return hr & 0xFFFFFFFF


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", wintypes.BYTE * 8),
    ]


def _guid(text: str) -> GUID:
    g = GUID()
    _ole32.CLSIDFromString.argtypes = [wintypes.LPCWSTR, POINTER(GUID)]
    _ole32.CLSIDFromString.restype = HRESULT
    hr = _ole32.CLSIDFromString(text, byref(g))
    if hr < 0:
        raise OSError(f"CLSIDFromString 失败：{hr:#x}")
    return g


def _call(obj: c_void_p, index: int, restype, argtypes: list, *args):
    """按 vtable 索引调用 COM 方法。"""
    vtbl = ctypes.cast(obj, POINTER(POINTER(c_void_p)))[0]
    proto = ctypes.WINFUNCTYPE(restype, c_void_p, *argtypes)
    fn = proto(vtbl[index])
    return fn(obj, *args)


def _release(obj: c_void_p) -> None:
    try:
        _call(obj, _RELEASE, c_ulong, [])
    except Exception:  # noqa: BLE001
        pass


def available() -> bool:
    """只验 COM 管线通不通，不弹窗。"""
    ok, _ = _probe()
    return ok


def _probe() -> tuple[bool, str]:
    initialized = False
    try:
        hr = _ole32.CoInitialize(None)
        initialized = hr >= 0
        if hr not in (0, 1) and hr != -2147417850:  # S_FALSE / RPC_E_CHANGED_MODE
            if hr < 0:
                return False, f"CoInitialize {hr:#x}"
        _ole32.CoCreateInstance.argtypes = [
            POINTER(GUID), c_void_p, wintypes.DWORD, POINTER(GUID), POINTER(c_void_p)
        ]
        _ole32.CoCreateInstance.restype = HRESULT
        p = c_void_p()
        hr = _ole32.CoCreateInstance(
            byref(_guid(CLSID_FileOpenDialog)), None, CLSCTX_INPROC_SERVER,
            byref(_guid(IID_IFileOpenDialog)), byref(p),
        )
        if hr < 0 or not p:
            return False, f"CoCreateInstance {hr:#x}"
        try:
            _call(p, _SET_OPTIONS, HRESULT, [c_uint],
                  FOS_PICKFOLDERS | FOS_ALLOWMULTISELECT | FOS_FORCEFILESYSTEM)
            got = c_uint()
            _call(p, _GET_OPTIONS, HRESULT, [POINTER(c_uint)], byref(got))
            if not got.value & FOS_ALLOWMULTISELECT:
                return False, "多选选项没生效"
            return True, "ok"
        finally:
            _release(p)
    except Exception as exc:  # noqa: BLE001
        return False, f"{type(exc).__name__}: {exc}"
    finally:
        if initialized:
            try:
                _ole32.CoUninitialize()
            except Exception:  # noqa: BLE001
                pass


def pick_folders(owner_hwnd: int = 0, title: str = "选择文件夹") -> list[Path] | None:
    """弹出系统原生多选文件夹窗口。

    返回：list[Path] = 用户选的目录；[] = 用户取消；None = 该接口不可用。
    """
    hr = _ole32.CoInitialize(None)
    initialized = hr >= 0
    if hr < 0 and hr != -2147417850:      # RPC_E_CHANGED_MODE 可继续
        return None
    try:
        _ole32.CoCreateInstance.argtypes = [
            POINTER(GUID), c_void_p, wintypes.DWORD, POINTER(GUID), POINTER(c_void_p)
        ]
        _ole32.CoCreateInstance.restype = HRESULT

        p = c_void_p()
        hr = _ole32.CoCreateInstance(
            byref(_guid(CLSID_FileOpenDialog)), None, CLSCTX_INPROC_SERVER,
            byref(_guid(IID_IFileOpenDialog)), byref(p),
        )
        if hr < 0 or not p:
            return None

        try:
            _call(p, _SET_OPTIONS, HRESULT, [c_uint],
                  FOS_PICKFOLDERS | FOS_ALLOWMULTISELECT | FOS_FORCEFILESYSTEM
                  | FOS_PATHMUSTEXIST)
            _call(p, _SET_TITLE, HRESULT, [c_wchar_p], title)

            hr = _call(p, _SHOW, HRESULT, [c_void_p], c_void_p(owner_hwnd))
            if _code(hr) == ERROR_CANCELLED:
                return []
            if hr < 0:
                return None

            arr = c_void_p()
            hr = _call(p, _GET_RESULTS, HRESULT, [POINTER(c_void_p)], byref(arr))
            if hr < 0 or not arr:
                return []

            try:
                count = c_uint()
                _call(arr, _ARR_GET_COUNT, HRESULT, [POINTER(c_uint)], byref(count))
                picked: list[Path] = []
                for i in range(count.value):
                    item = c_void_p()
                    hr = _call(arr, _ARR_GET_ITEM_AT, HRESULT,
                               [c_uint, POINTER(c_void_p)], i, byref(item))
                    if hr < 0 or not item:
                        continue
                    try:
                        buf = c_void_p()
                        hr = _call(item, _ITEM_GET_DISPLAY, HRESULT,
                                   [c_uint, POINTER(c_void_p)], SIGDN_FILESYSPATH, byref(buf))
                        if hr >= 0 and buf.value:
                            try:
                                picked.append(Path(ctypes.wstring_at(buf.value)))
                            finally:
                                _ole32.CoTaskMemFree(buf)
                    finally:
                        _release(item)
                return picked
            finally:
                _release(arr)
        finally:
            _release(p)
    except Exception:  # noqa: BLE001
        return None
    finally:
        if initialized:
            try:
                _ole32.CoUninitialize()
            except Exception:  # noqa: BLE001
                pass


if __name__ == "__main__":
    print(_probe())
