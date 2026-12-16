"""跑全部测试。

    py tests/run_all.py               # 全部（缺 Bandizip 时自动跳过依赖它的用例）
    py tests/run_all.py --engine-only # 只跑纯引擎用例（不弹窗、不依赖 Bandizip）
    py tests/run_all.py guitest       # 只跑指定用例
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

GROUPS = {
    "engine": ["ruletest", "mergetest", "mergetest2", "nametest"],
    "gui": ["cleantest", "srcboxtest", "mergegui", "mergeui2", "namegui"],
    "bandizip": ["selftest", "voltest", "guitest", "uitest"],
}


def has_bandizip() -> bool:
    from engine import bandizip
    return bandizip.available()


def run_one(name: str) -> tuple[str, float, str]:
    t0 = time.time()
    # CI 的 Windows 控制台是 cp1252，子进程打印中文会炸；统一强制 UTF-8
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    proc = subprocess.run([sys.executable, str(HERE / f"{name}.py")],
                          cwd=str(ROOT), capture_output=True, timeout=300, env=env)
    out = (proc.stdout + proc.stderr).decode("utf-8", "replace")
    return ("PASS" if proc.returncode == 0 else "FAIL"), time.time() - t0, out


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    engine_only = "--engine-only" in sys.argv

    if args:
        names = [a.removesuffix(".py") for a in args]
    elif engine_only:
        names = list(GROUPS["engine"])
    else:
        names = GROUPS["engine"] + GROUPS["gui"] + GROUPS["bandizip"]
        if not has_bandizip():
            print("! 未检测到 Bandizip，跳过 7z/分卷相关用例：", ", ".join(GROUPS["bandizip"]))
            names = GROUPS["engine"] + GROUPS["gui"]

    failed = 0
    for n in names:
        state, dt, out = run_one(n)
        print(f"{state:5s} {n:12s} {dt:5.1f}s")
        if state == "FAIL":
            failed += 1
            tail = "\n".join(out.strip().splitlines()[-12:])
            print("      " + tail.replace("\n", "\n      "))

    print(f"\n{len(names) - failed}/{len(names)} 通过")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
