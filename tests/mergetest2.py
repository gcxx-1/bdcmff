"""合并新规则测试：默认名取首夹、按父目录分组、合并后删来源。"""

import shutil
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from engine import merge as mg

ROOT = BASE / "_work" / "merge2"


def build():
    if ROOT.exists():
        shutil.rmtree(ROOT)
    # 两组，各自父目录不同
    for parent, folders, n in (("组A", ["003", "004"], 2), ("组B", ["005", "006"], 3)):
        for f in folders:
            d = ROOT / parent / f
            d.mkdir(parents=True)
            for i in range(1, n + 1):
                (d / f"{f}_{i}.jpg").write_bytes(b"x")


def main():
    build()
    g1 = mg.plan_groups([ROOT / "组A" / "003", ROOT / "组A" / "004",
                         ROOT / "组B" / "005", ROOT / "组B" / "006"], ROOT, by_parent=True)
    print("1) 分组（按父目录）")
    for g in g1:
        print("   ", g["name"], "←", [r.name for r in g["roots"]], "→", g["target"])
    assert len(g1) == 2, len(g1)
    assert g1[0]["name"] == "003" and g1[1]["name"] == "005"

    print("2) 默认名 = 该组第一个来源文件夹名")
    assert g1[0]["target"].name == "003"

    print("3) 关闭分组 → 只生成一个")
    g2 = mg.plan_groups([ROOT / "组A" / "003", ROOT / "组A" / "004"], ROOT, by_parent=False)
    assert len(g2) == 1 and g2[0]["name"] == "003"

    print("4) 同名首夹不会互相覆盖")
    dup = ROOT / "组C" / "003"
    dup.mkdir(parents=True)
    (dup / "x.jpg").write_bytes(b"x")
    g3 = mg.plan_groups([ROOT / "组A" / "003", dup], ROOT, by_parent=True)
    print("   ", [g["name"] for g in g3])
    assert [g["name"] for g in g3] == ["003", "003_2"]

    print("5) 合并 + 删来源")
    files = mg.collect_files([str(g1[0]["roots"][0]), str(g1[0]["roots"][1])])
    items = mg.plan(files, g1[0]["target"], True, "P", 1, 3)
    st = mg.execute(items, move=True)
    print("   文件:", st, "| 目标:", g1[0]["target"])
    pr = mg.prune_empty([str(r) for r in g1[0]["roots"]], keep=[str(g1[0]["target"])])
    print("   清空目录:", pr)
    assert not (ROOT / "组A" / "003").exists(), "搬到别处后来源应清掉"
    left = sorted(p.name for p in g1[0]["target"].iterdir())
    print("   目标内容:", left)
    assert len(left) == 4, left

    print("5b) 原位合并：基准目录 = 首夹的父目录，目标恰好是首夹本身")
    build()
    g = mg.plan_groups([ROOT / "组A" / "003", ROOT / "组A" / "004"],
                       ROOT / "组A", by_parent=True)[0]
    print("   目标:", g["target"], "| 与首夹相同:", g["target"] == ROOT / "组A" / "003")
    assert g["target"] == ROOT / "组A" / "003"
    fl = mg.collect_files([str(r) for r in g["roots"]])
    it = mg.plan(fl, g["target"], True, "P", 1, 3)
    mg.execute(it, move=True)
    mg.prune_empty([str(r) for r in g["roots"]], keep=[str(g["target"])])
    assert not (ROOT / "组A" / "004").exists(), "第二个来源应被删"
    assert (ROOT / "组A" / "003").is_dir(), "目标本身必须保留"
    got = sorted(p.name for p in (ROOT / "组A" / "003").iterdir())
    print("   003 内容:", got)
    assert len(got) == 4, got

    print("6) 有残留时不删")
    d = ROOT / "组D" / "100"
    d.mkdir(parents=True)
    (d / "keep.txt").write_text("x")
    pr2 = mg.prune_empty([str(d)])
    print("   ", pr2)
    assert d.exists() and pr2["kept"]

    print("\n合并规则测试通过")


if __name__ == "__main__":
    main()
