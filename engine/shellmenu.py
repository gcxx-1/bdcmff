"""资源管理器右键菜单注册（HKCU，仅当前用户，不需要管理员）。

注册后：
  右键文件夹        → 「用 Bdcmff 合并 / 清理」→ 启动并把该文件夹加入来源
  右键文件夹空白处  → 同上，取当前目录

两种运行方式都支持：
  源码运行 → pythonw.exe app.py --add "%1"
  打包 exe → Bdcmff.exe --add "%1"
"""

from __future__ import annotations

import sys
import winreg
from pathlib import Path

KEY_DIR = r"Software\Classes\Directory\shell\BatchArchiveTool"
KEY_BG = r"Software\Classes\Directory\Background\shell\BatchArchiveTool"
LABEL = "用 Bdcmff 合并 / 清理"


def _pythonw() -> str:
    exe = Path(sys.executable)
    if exe.name.lower() == "python.exe":
        cand = exe.with_name("pythonw.exe")
        if cand.is_file():
            return str(cand)
    return str(exe)


def command_for(app_path: str | Path, var: str = "%1") -> str:
    app = str(Path(app_path).resolve())
    if app.lower().endswith(".exe"):
        # 打包版：直接调用 exe，不经过 Python
        return f'"{app}" --add "{var}"'
    return f'"{_pythonw()}" "{app}" --add "{var}"'


def is_registered() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY_DIR + r"\command") as k:
            winreg.QueryValueEx(k, "")
        return True
    except OSError:
        return False


def register(app_path: str | Path, icon_path: str | Path | None = None) -> tuple[bool, str]:
    try:
        icon = str(Path(icon_path).resolve()) if icon_path else str(Path(app_path).resolve())
        for key_path, var in ((KEY_DIR, "%1"), (KEY_BG, "%V")):
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path) as k:
                winreg.SetValueEx(k, "", 0, winreg.REG_SZ, LABEL)
                winreg.SetValueEx(k, "Icon", 0, winreg.REG_SZ, icon)
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path + r"\command") as k:
                winreg.SetValueEx(k, "", 0, winreg.REG_SZ, command_for(app_path, var))
        return True, "已添加资源管理器右键菜单"
    except OSError as exc:
        return False, f"注册失败：{exc}"


def unregister() -> tuple[bool, str]:
    removed = 0
    for key_path in (KEY_DIR, KEY_BG):
        for sub in (r"\command", ""):
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key_path + sub)
                removed += 1
            except OSError:
                pass
    if removed:
        return True, "已移除右键菜单"
    return False, "右键菜单本来就不存在"
