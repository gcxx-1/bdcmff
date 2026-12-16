"""新文件夹名：默认取首夹、可自定义、非法字符处理。"""

import shutil
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from engine import merge as mg

ROOT = BASE / "_work" / "nametest"


def build():
    if ROOT.exists():
        shutil.rmtree(ROOT)
    for parent, folders in (("组A", ("003", "004")), ("组B", ("005",))):
        for f in folders:
            d = ROOT / parent / f
            d.mkdir(parents=True)
            (d / "1.jpg").write_bytes(b"x")


def main():
    build()
    roots = [ROOT / "组A" / "003", ROOT / "组A" / "004"]

    print("1) 默认名 = 首个来源文件夹名")
    g = mg.plan_groups(roots, ROOT / "out")
    print("   ", g[0]["name"], "→", g[0]["target"])
    assert g[0]["name"] == "003"

    print("2) 自定义名（单组生效）")
    g = mg.plan_groups(roots, ROOT / "out", name="我的合集")
    print("   ", g[0]["name"])
    assert g[0]["name"] == "我的合集"

    print("3) 多组时忽略自定义名，各组按首夹命名")
    g = mg.plan_groups(roots + [ROOT / "组B" / "005"], ROOT / "out", name="我的合集")
    print("   ", [x["name"] for x in g])
    assert [x["name"] for x in g] == ["003", "005"]

    print("4) 非法字符被替换")
    g = mg.plan_groups(roots, ROOT / "out", name='合:集/测试?')
    print("   ", g[0]["name"])
    assert not any(ch in g[0]["name"] for ch in '<>:"/\\|?*')

    print("5) 空名退回首夹名")
    g = mg.plan_groups(roots, ROOT / "out", name="   ")
    assert g[0]["name"] == "003", g[0]["name"]

    print("6) 重名加序号")
    same = mg.plan_groups([ROOT / "组A" / "003"], ROOT / "out", name="X")
    assert same[0]["name"] == "X"
    two = mg.plan_groups([ROOT / "组A" / "003", ROOT / "组B" / "005"],
                         ROOT / "out", by_parent=True, name="X")
    assert [x["name"] for x in two] == ["003", "005"]

    print("\n新文件夹名测试通过")


if __name__ == "__main__":
    main()
