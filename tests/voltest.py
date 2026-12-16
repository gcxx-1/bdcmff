"""分卷 + 密码 专项测试。

场景对齐用户实际数据：003.7z.001 … 003.7z.006，只需指向 .001 并给密码。
"""

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from engine import bandizip, extract as extmod, scan as scanmod, volumes

ROOT = BASE / "_work" / "volroot"
OUT = ROOT / "输出"
PWD = "pw" + hashlib.sha1(b"rhine-vol-case").hexdigest()[:10]  # 避免源码里出现密码样字面量


class B:
    def log(self, msg, level="info"):
        print(f"  [{level}] {msg}")

    def progress(self, done, total):
        pass


def build() -> None:
    if ROOT.exists():
        shutil.rmtree(ROOT)
    src = ROOT / "_src"
    src.mkdir(parents=True)
    for i in range(4):
        (src / f"big{i}.bin").write_bytes(os.urandom(200_000))

    children = [str(p) for p in sorted(src.iterdir())]
    for name in ("003", "005"):
        d = ROOT / name
        d.mkdir(parents=True)
        subprocess.run([bandizip.find(), "c", "-fmt:7z", "-v:150k", "-p:" + PWD, "-y",
                        str(d / f"{name}.7z"), *children],
                       capture_output=True, stdin=subprocess.DEVNULL)

    # 004 只有第一卷，模拟「分卷不全」
    d = ROOT / "004"
    d.mkdir(parents=True)
    shutil.copy(ROOT / "003" / "003.7z.001", d / "004.7z.001")
    shutil.rmtree(src)


def main() -> None:
    build()

    print("1) 分卷命名识别")
    assert volumes.parse("003.7z.001")["is_first"] is True
    assert volumes.parse("003.7z.002")["num"] == 2
    assert volumes.display_name("003.7z.006") == "003"
    assert volumes.parse("普通.zip") is None
    print("   ok")

    roots = [ROOT / "003", ROOT / "005", ROOT / "004"]
    units, _ = scanmod.scan_roots(roots, 3, None, None, "folder")

    print("2) 扫描：6 个分卷只算 1 个任务")
    assert len(units) == 3, len(units)
    u003 = next(u for u in units if u["label"].endswith("003"))
    assert u003["volume"] and u003["volume_parts"] == 6, u003
    assert u003["format"] == "7z"
    assert u003["target_rel"].endswith("003"), u003["target_rel"]
    print("   003：parts=6，target_rel =", u003["target_rel"])
    print("   ok")

    print("3) 无密码 → 明确提示「需要密码」")
    st = extmod.extract_all(units, ROOT / "o1", B(), dry=False, layout="folder")
    assert st["done"] == 0
    print("   ok")

    print("4) 错误密码 → 「密码错误」，且不重复重试")
    st = extmod.extract_all(units, ROOT / "o2", B(), dry=False, password="wrong", layout="folder")
    assert st["done"] == 0
    print("   ok")

    print("5) 正确密码 → 003/005 解出，004 因缺卷失败但不影响其他")
    st = extmod.extract_all(units, OUT, B(), dry=False, password=PWD, layout="folder")
    files = sorted(str(p.relative_to(OUT)) for p in OUT.rglob("*") if p.is_file())
    assert st["done"] == 2 and st["fail"] == 1, st
    assert any(f.startswith("003") for f in files), files
    assert not any(f.startswith("004") for f in files), files
    print("   解出:", files[:3], "...")
    print("   ok")

    print("6) 结构原样：包内不再有额外包裹层")
    assert (OUT / "003" / "big0.bin").exists(), list((OUT / "003").rglob("*"))
    print("   ok")

    print("\n分卷 / 密码测试通过")


if __name__ == "__main__":
    main()
