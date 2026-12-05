"""Bandizip 命令行后端：负责 zip 之外的所有格式（7z / rar / tar / gz / cab ...）。

实测要点：
  - 失败时退出码非 0（坏包 = 17），但个别错误只输出 ERROR: 而退出码仍为 0，
    所以成功必须同时满足「退出码 0」+「目标目录确实有文件」。
  - l -list:s 只输出条目名，无表头；目录条目以反斜杠结尾，可以直接计数。
  - 控制台输出是 UTF-8，个别环境可能是 GBK，解码时都试一遍。
"""

from __future__ import annotations

import subprocess
from pathlib import Path

CANDIDATES = [
    r"C:\Program Files\Bandizip\bz.exe",
    r"C:\Program Files (x86)\Bandizip\bz.exe",
]
CREATE_NO_WINDOW = 0x08000000
_bz_path: str | None | bool = False   # False = 还没查过


def find() -> str | None:
    global _bz_path
    if _bz_path is not False:
        return _bz_path  # type: ignore[return-value]
    for cand in CANDIDATES:
        if Path(cand).is_file():
            _bz_path = cand
            return cand
    # 退化：PATH 里找
    for name in ("bz.exe", "bz"):
        try:
            out = subprocess.run(["where", name], capture_output=True, timeout=5,
                                 creationflags=CREATE_NO_WINDOW)
            if out.returncode == 0:
                first = out.stdout.decode("gbk", "replace").splitlines()[0].strip()
                if Path(first).is_file():
                    _bz_path = first
                    return first
        except (OSError, subprocess.SubprocessError):
            pass
    _bz_path = None
    return None


def available() -> bool:
    return find() is not None


def _decode(raw: bytes) -> str:
    for enc in ("utf-8", "gbk"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def _run(args: list[str], timeout: int = 3600) -> tuple[int | None, str]:
    bz = find()
    if not bz:
        return None, "未找到 Bandizip（bz.exe）"
    try:
        proc = subprocess.run([bz, *args], capture_output=True, timeout=timeout,
                              stdin=subprocess.DEVNULL,
                              creationflags=CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired:
        return None, "执行超时"
    except OSError as exc:
        return None, f"启动失败：{exc}"
    return proc.returncode, _decode(proc.stdout) + _decode(proc.stderr)


def _summary(text: str) -> str:
    """优先取 ERROR 行，比"最后一行"更能说明问题。"""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    errs = [ln for ln in lines if "ERROR" in ln.upper()]
    if errs:
        return errs[-1][:200]
    keep = [ln for ln in lines if not ln.startswith(("bz ", "Copyright", "Extracting", "Creating"))]
    return (keep[-1] if keep else "")[:200]


def extract(archive: str | Path, dest: str | Path, password: str | None = None,
            timeout: int = 3600) -> tuple[bool, str]:
    """解压到 dest（已存在的文件覆盖）。成功返回 (True, 'N 个文件')。

    分卷只需指向第一卷（.001 / .part1.rar / .z01），Bandizip 会自己找后续卷。
    实测退出码：14 = 密码错误，15 = 需要密码。
    """
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    args = ["x", f"-o:{dest}", "-y", "-aoa"]
    if password:
        args.append(f"-p:{password}")
    args.append(str(archive))

    code, out = _run(args, timeout)
    if code is None:
        return False, out
    low = out.lower()
    if code == 14 or "invalid password" in low:
        return False, ("密码错误" if password else "需要密码")
    if code == 15 or "password required" in low:
        return False, "需要密码"
    if code == 2 and "cannot open archive" in low:
        return False, "无法打开：分卷不全或文件损坏"
    if code != 0:
        return False, f"退出码 {code}：{_summary(out)}"
    files = sum(1 for p in dest.rglob("*") if p.is_file())
    if files == 0:
        return False, f"没有解出文件：{_summary(out)}"
    return True, f"{files} 个文件"


def list_entries(archive: str | Path, password: str | None = None,
                 timeout: int = 120) -> tuple[int | None, str]:
    """列出条目数，同时把失败原因分门别类地带回来。

    返回 (条目数, 原因)。成功时原因为空串。
    """
    args = ["l", "-list:s"]
    if password:
        args.append(f"-p:{password}")
    args.append(str(archive))

    code, out = _run(args, timeout)
    if code is None:
        return None, out
    low = out.lower()
    # 没给密码时，l 命令也会回 "Invalid password"（而不是 Password required），
    # 所以要先看有没有提供密码，否则全被误判成「密码错误」。
    if code == 14 or "invalid password" in low:
        return None, ("密码错误" if password else "需要密码")
    if code == 15 or "password required" in low:
        return None, "需要密码"
    if code == 2 or "cannot open archive" in low:
        return None, "无法打开（分卷不全或损坏）"
    if code != 0:
        return None, _summary(out) or f"退出码 {code}"

    n = 0
    for line in out.splitlines():
        s = line.strip()
        if not s or s.endswith("\\"):
            continue
        if s.startswith(("bz ", "Copyright")):
            continue
        n += 1
    return (n or None), ("" if n else "空压缩包")


def count_entries(archive: str | Path, password: str | None = None) -> int | None:
    return list_entries(archive, password)[0]


def test(archive: str | Path, timeout: int = 3600) -> tuple[bool, str]:
    code, out = _run(["t", "-y", str(archive)], timeout)
    if code is None:
        return False, out
    if code != 0:
        return False, _summary(out) or f"退出码 {code}"
    return True, "ok"
