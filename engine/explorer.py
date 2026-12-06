"""读取资源管理器当前选中的文件夹。

用于「打开应用后，直接把文件管理器里选中的文件夹当作来源」。
走 Shell.Application 自动化，失败时返回空列表和原因。
"""

from __future__ import annotations

from pathlib import Path


def selected_folders() -> tuple[list[Path], str]:
    try:
        import win32com.client  # noqa: F401
    except ImportError:
        return [], "未安装 pywin32，无法读取资源管理器选中项"

    try:
        shell = win32com.client.Dispatch("Shell.Application")
        windows = shell.Windows()
    except Exception as exc:  # noqa: BLE001
        return [], f"连接资源管理器失败：{exc}"

    found: list[Path] = []
    for w in windows:
        try:
            doc = w.Document
            base = doc.Folder.Self.Path
        except Exception:  # noqa: BLE001
            continue
        if not base:
            continue

        picked: list[Path] = []
        try:
            for item in doc.SelectedItems():
                p = Path(str(item.Path))
                if p.is_dir():
                    picked.append(p)
        except Exception:  # noqa: BLE001
            picked = []

        # 没有选中项时，退而取当前打开的目录本身
        if not picked:
            bp = Path(str(base))
            if bp.is_dir():
                picked = [bp]
        found.extend(picked)

    seen: list[Path] = []
    for p in found:
        if p not in seen:
            seen.append(p)
    if not seen:
        return [], "资源管理器里没有可用的文件夹（先打开一个目录或选中文件夹）"
    return seen, ""
