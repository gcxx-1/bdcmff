"""合并模块测试：顺序决定编号，两种顺序各验一次。"""

import shutil
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from engine import merge as mg

ROOT = BASE / "_work" / "mergetest"


def build() -> None:
    if ROOT.exists():
        shutil.rmtree(ROOT)
    f1 = ROOT / "文件夹1"
    f2 = ROOT / "文件夹2"
    f1.mkdir(parents=True)
    f2.mkdir(parents=True)
    for i in range(1, 6):
        (f1 / f"图片{i}.jpg").write_bytes(b"a" * 10)
    for i in range(1, 4):
        (f2 / f"文字{i}.txt").write_bytes(b"b" * 10)
    # 子目录里的也要收
    (f2 / "sub").mkdir()
    (f2 / "sub" / "文字4.txt").write_bytes(b"c" * 10)


def names(path: Path) -> list[str]:
    return sorted(p.name for p in path.iterdir() if p.is_file())


def main() -> None:
    build()
    f1, f2 = ROOT / "文件夹1", ROOT / "文件夹2"

    print("1) 顺序 A：文件夹1 → 文件夹2")
    files = mg.collect_files([f1, f2])
    print("   收集", len(files), "个：", [f["rel"] for f in files][:3], "...")
    assert len(files) == 9, len(files)
    # 夹内自然序：图片1..5 然后 文字1..4
    order = [Path(f["rel"]).name for f in files]
    assert order[:5] == [f"图片{i}.jpg" for i in range(1, 6)], order
    assert order[5:8] == [f"文字{i}.txt" for i in range(1, 4)], order

    out_a = ROOT / "outA"
    items = mg.plan(files, out_a, rename=True, prefix="自定义名称", start=1, digits=3)
    print("   重命名后：", items[0]["name"], "…", items[-1]["name"])
    assert items[0]["name"] == "自定义名称001.jpg", items[0]["name"]
    assert items[8]["name"] == "自定义名称009.txt", items[8]["name"]
    assert items[4]["name"] == "自定义名称005.jpg"

    st = mg.execute(items)
    print("   执行：", st)
    assert st["done"] == 9 and (out_a / "自定义名称009.txt").exists()

    print("2) 顺序 B：文件夹2 → 文件夹1（编号随顺序变化）")
    files_b = mg.collect_files([f2, f1])
    out_b = ROOT / "outB"
    items_b = mg.plan(files_b, out_b, rename=True, prefix="自定义名称", start=1, digits=3)
    print("   前一后：", items_b[0]["original"], "→", items_b[0]["name"],
          "|", items_b[-1]["original"], "→", items_b[-1]["name"])
    assert items_b[0]["original"].startswith("文字"), items_b[0]["original"]
    assert items_b[4]["original"] == "图片1.jpg", items_b[4]["original"]
    assert items_b[4]["name"] == "自定义名称005.jpg", items_b[4]["name"]
    assert items_b[3]["original"] == "文字4.txt", items_b[3]["original"]
    mg.execute(items_b)
    assert (out_b / "自定义名称006.jpg").exists()

    print("3) 不重命名：保留原名，同名加 _2")
    dup = ROOT / "dup"
    (dup / "a").mkdir(parents=True)
    (dup / "b").mkdir(parents=True)
    for d in ("a", "b"):
        (dup / d / "same.jpg").write_bytes(b"x")
    files_c = mg.collect_files([dup / "a", dup / "b"])
    items_c = mg.plan(files_c, ROOT / "outC")
    print("   ", [i["name"] for i in items_c])
    assert items_c[0]["name"] == "same.jpg"
    assert items_c[1]["name"] == "same_2.jpg"

    print("4) 起始编号与位数")
    items_d = mg.plan(files[:3], ROOT / "outD", rename=True, prefix="P", start=100, digits=4)
    print("   ", [i["name"] for i in items_d])
    assert items_d[0]["name"] == "P0100.jpg" and items_d[2]["name"] == "P0102.jpg"

    print("5) 目标目录位于来源内应被拒绝")
    assert mg.check_target(f1 / "inner", [f1]) != ""
    assert mg.check_target(ROOT / "ok", [f1, f2]) == ""

    print("\n合并测试通过")


if __name__ == "__main__":
    main()
