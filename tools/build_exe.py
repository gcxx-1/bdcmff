"""用 PyInstaller 打成单文件 exe（可选）。

    pip install -r requirements-dev.txt
    py tools/build_exe.py

产物：dist/Bdcmff.exe（双击即用，不需要用户装 Python）
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    icon = ROOT / "assets" / "icon.ico"
    if not icon.is_file():
        print("缺少图标，先运行：py tools/make_icon.py")
        return 1

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean",
        "--onefile", "--windowed",
        "--name", "Bdcmff",
        "--icon", str(icon),
        "--add-data", f"{ROOT / 'assets'};assets",
        "--collect-submodules", "engine",
        "--collect-submodules", "ui",
        "--hidden-import", "win32com.client",
        str(ROOT / "app.py"),
    ]
    print(" ".join(cmd))
    return subprocess.call(cmd, cwd=str(ROOT))


if __name__ == "__main__":
    raise SystemExit(main())
