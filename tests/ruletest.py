"""规则匹配测试：区间、扩展名简写、中文分隔符、快捷方式。"""

import shutil
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from engine import delete as delmod

ROOT = BASE / "_work" / "ruletest"


def build() -> None:
    if ROOT.exists():
        shutil.rmtree(ROOT)
    d = ROOT / "文件夹1"
    d.mkdir(parents=True)
    for i in list(range(1, 13)) + [297, 298]:
        (d / f"{i:03d}.jpg").write_bytes(b"x")
    for n in ("index.html", "about.html", "2026-01-01.jpg", "sp-03.jpg", "sp-07.jpg"):
        (d / n).write_bytes(b"x")
    for n in ("百度.url", "某网站.url", "下载.lnk"):
        (d / n).write_text("shortcut", encoding="utf-8")


def names(pats: str) -> list[str]:
    cands = delmod.collect([ROOT / "文件夹1"], delmod.parse_rules(pats))
    return sorted(c["name"] for c in cands)


def main() -> None:
    build()

    print("1) 区间 001-010.jpg")
    got = names("001-010.jpg")
    assert got == [f"{i:03d}.jpg" for i in range(1, 11)], got
    print("   ", len(got), "个：001..010")

    print("2) 区间不含 011/012/297/298")
    assert "011.jpg" not in got and "297.jpg" not in got

    print("3) 反向区间 010-001 仍可用")
    assert names("010-001.jpg") == [f"{i:03d}.jpg" for i in range(1, 11)]

    print("4) 多段区间 297-298.jpg")
    assert names("297-298.jpg") == ["297.jpg", "298.jpg"]

    print("5) 带前缀的区间 sp-01-05.jpg")
    pre = names("sp-01-05.jpg")
    print("   ", pre)
    assert pre == ["sp-03.jpg"], pre

    print("6) 日期不该被当成区间 2026-01-01.jpg")
    assert names("2026-01-01.jpg") == ["2026-01-01.jpg"]

    print("7) 扩展名简写 .url 等价 *.url")
    assert names(".url") == ["某网站.url", "百度.url"]

    print("8) 快捷方式 .lnk")
    assert names("*.lnk") == ["下载.lnk"]

    print("9) 中文逗号分隔 *.html，*.url")
    both = names("*.html，*.url")
    print("   ", both)
    assert both == ["about.html", "index.html", "某网站.url", "百度.url"], both

    print("10) 顿号分隔 *.html、*.lnk")
    assert names("*.html、*.lnk") == ["about.html", "index.html", "下载.lnk"]

    print("11) 混合多行")
    mixed = names("*.html\n*.url\n297.jpg\n001-005.jpg")
    assert len(mixed) == 2 + 2 + 1 + 5, mixed

    print("12) 精确文件名大小写不敏感")
    assert names("INDEX.HTML") == ["index.html"]

    print("\n规则匹配测试通过")


if __name__ == "__main__":
    main()
