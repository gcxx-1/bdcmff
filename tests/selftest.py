"""引擎自测：造一套「文件夹内套文件夹」的样本，跑扫描/解压/删除全流程。"""

from __future__ import annotations

import shutil
import sys
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from engine import bandizip
from engine import delete as delmod
from engine import extract as extmod
from engine import scan as scanmod
from engine.store import Manifest
from engine.store import Manifest


class B:
    def log(self, msg, level="info"):
        print(f"  [{level}] {msg}")

    def progress(self, done, total):
        pass


ROOT = BASE / "_work" / "testroot"
OUT = ROOT / "输出"
JUNK = ("临时.tmp", "备份.bak", "Thumbs.db")
KEEP = "重要.docx"


def make_zip(path: Path, files: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, text in files.items():
            zf.writestr(name, text)


def gbk_zip(path: Path) -> None:
    """不带 UTF-8 标志、文件名为 GBK 字节的 zip（资源管理器压出来的那种）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("AAAA.txt", "gbk content")
    raw = path.read_bytes().replace(b"AAAA.txt", "测试.txt".encode("gbk"))
    path.write_bytes(raw)


def make_7z(path: Path, files: dict[str, str]) -> None:
    """用 Bandizip 造 7z（Python 标准库造不出来）。"""
    import uuid
    src = path.parent / f".src_{uuid.uuid4().hex[:6]}"
    src.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        f = src / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    # 只压 tmp 下的子项，避免临时目录名变成包内的顶层目录
    children = [str(p) for p in sorted(src.iterdir())]
    code, out = bandizip._run(["c", "-fmt:7z", "-y", str(path), *children], 120)
    shutil.rmtree(src, ignore_errors=True)
    assert code == 0, f"造 7z 失败：{out}"


def junk(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name in JUNK:
        (folder / name).write_text("x", encoding="utf-8")
    (folder / KEEP).write_text("x", encoding="utf-8")


def build() -> None:
    """结构：部分压缩包在根层，部分在子文件夹，最深 3 层。"""
    if ROOT.exists():
        shutil.rmtree(ROOT)
    ROOT.mkdir(parents=True)

    # 1 根层单包
    f = ROOT / "文件夹1"
    junk(f)
    make_zip(f / "待解压文件1.zip",
             {"报告.txt": "hello", "数据.csv": "1,2,3",
              "报告 2026-01-01 [v2].txt": "keep original name"})

    # 2 根层有包 + 两个子文件夹各一个包
    f = ROOT / "文件夹2"
    junk(f)
    make_zip(f / "根层.zip", {"root.txt": "r"})
    junk(f / "子A")
    make_zip(f / "子A" / "a.zip", {"wrapper/inner.txt": "nested"})
    junk(f / "子B")
    make_zip(f / "子B" / "b.zip", {"x/y/z.txt": "deep"})

    # 3 三层嵌套
    f = ROOT / "文件夹3"
    deep = f / "多层" / "更深"
    junk(deep)
    make_zip(deep / "深包.zip", {"a.txt": "1", "b.txt": "2"})

    # 4 没有包
    junk(ROOT / "文件夹4")

    # 5 同目录两个包
    f = ROOT / "文件夹5"
    junk(f)
    make_zip(f / "x1.zip", {"x1.txt": "1"})
    make_zip(f / "x2.zip", {"x2.txt": "2"})

    # 6 坏包
    f = ROOT / "文件夹6"
    junk(f)
    (f / "坏包.zip").write_bytes(b"not a zip at all")

    # 7 GBK 包名/文件名
    f = ROOT / "文件夹7"
    junk(f)
    gbk_zip(f / "待解压文件7.zip")

    # 8 7z（含一层包裹目录，验证展平）
    f = ROOT / "文件夹8"
    junk(f)
    make_7z(f / "待解压8.7z", {"wrapper/7z内文件.txt": "seven", "wrapper/sub/n.txt": "n"})

    # 9 深度 4 的包：depth=3 时应扫不到，depth=5 时应扫到
    deep4 = ROOT / "文件夹9" / "甲" / "乙" / "丙" / "丁"
    junk(deep4)
    make_zip(deep4 / "深4.zip", {"deep.txt": "d"})


def main() -> None:
    build()
    b = B()
    roots = [ROOT / f"文件夹{i}" for i in range(1, 10)]

    print("\n=== 1. 发现（多选对话框的数据源）===")
    for it in scanmod.discover(ROOT, 6):
        print(f"  {it['rel']:<28} {it['zips']} 包  {delmod.human(it['bytes'])}  depth={it['depth']}")

    print("\n=== 2. 扫描（9 个根目录，深度 3）===")
    units3, _ = scanmod.scan_roots(roots, 3, b, None, "folder")
    print(f"  depth=3 命中 {len(units3)} 个")
    assert not any("深4" in u["archive"] for u in units3), "深度 3 不该扫到第 4 层"

    print("\n=== 2b. 扫描（深度 5）===")
    units, rstats = scanmod.scan_roots(roots, 5, b, None, "folder")
    for u in units:
        print(f"  {u['label']:<26} d={u['depth']} {u['format']:<4} {u['status']:<9} ← {Path(u['archive']).name}")
    assert any(u["format"] == "7z" for u in units), "没扫到 7z"
    assert any("深4" in u["archive"] for u in units), "深度 5 应扫到第 4 层"
    s = scanmod.summarize(units)
    print(f"  → {s['total']} 包，可解压 {s['ok']}，加密 {s['encrypted']}，损坏 {s['review']}")

    print("\n=== 3. 解压执行（含 7z）===")
    stats = extmod.extract_all(units, OUT, b, layout="folder")
    print(f"  → {stats}")
    for p in sorted(OUT.rglob("*")):
        if p.is_file():
            print(f"    {p.relative_to(OUT)}")

    print("\n=== 4. 重跑（应全跳过）===")
    st2 = extmod.extract_all(units, OUT, b, layout="folder")
    print(f"  → done={st2['done']} skip_exists={st2['skip_exists']}")

    seven = [p for p in OUT.rglob("7z内文件.txt")]
    print(f"  → 7z 解出：{[str(x.relative_to(OUT)) for x in seven]}")
    assert seven, "7z 没有解出文件"

    print("\n=== 4b. 记录与现实不一致时，应重新解压 ===")
    mpath = BASE / "_work" / "manifest_selftest.jsonl"
    mpath.unlink(missing_ok=True)
    man = Manifest(mpath)
    one = [u for u in units if u["label"] == "文件夹1"]
    shutil.rmtree(OUT / "文件夹1", ignore_errors=True)
    s1 = extmod.extract_all(one, OUT, b, man, layout="folder")
    print(f"  首次 done={s1['done']}")
    shutil.rmtree(OUT / "文件夹1", ignore_errors=True)
    s2 = extmod.extract_all(one, OUT, b, man, layout="folder")
    print(f"  删掉输出后重跑 done={s2['done']} stale={s2.get('stale')}")
    assert s1["done"] == 1 and s2["done"] == 1, (s1, s2)
    assert (OUT / "文件夹1").exists()

    print("\n=== 4c. 只删一个文件：普通跳过，重解模式补齐 ===")
    victim = OUT / "文件夹1" / "数据.csv"
    victim.unlink()
    s3 = extmod.extract_all(one, OUT, b, man, layout="folder")
    s4 = extmod.extract_all(one, OUT, b, man, layout="folder", force=True)
    print(f"  普通 done={s3['done']} skip={s3['skip_done']} | 重解 done={s4['done']}")
    assert s3["done"] == 0 and s4["done"] == 1
    assert (OUT / "文件夹1" / "数据.csv").exists()

    print("\n=== 4d. 平铺布局：输出目录里只有包内内容 ===")
    # 造一个"包内只有 111"的样本
    flat_root = BASE / "_work" / "flatsample"
    if flat_root.exists():
        shutil.rmtree(flat_root)
    (flat_root / "文件夹1").mkdir(parents=True)
    with zipfile.ZipFile(flat_root / "文件夹1" / "压缩包1.zip", "w") as zf:
        zf.writestr("111", "payload")
    funits, _ = scanmod.scan_roots([flat_root / "文件夹1"], 3, None, None, "flat")
    print("   target_rel =", [u["target_rel"] for u in funits])
    fout = flat_root / "out"
    extmod.extract_all(funits, fout, b, layout="flat")
    tree = sorted(str(p.relative_to(fout)) for p in fout.rglob("*"))
    print("   输出树:", tree)
    assert tree == ["111"], tree

    print("\n=== 5. 删除 ===")
    pats = delmod.parse_rules("*.tmp,*.bak,Thumbs.db")
    cands = delmod.collect(roots, pats, bridge=b)
    print(f"  → 命中 {len(cands)} 个，{delmod.human(delmod.total_size(cands))}")
    assert KEEP not in [c["name"] for c in cands], "白名单文件被误命中"
    st = delmod.execute(cands, b, quarantine=BASE / "_work" / "quarantine")
    print(f"  → {st}")
    left = [p for p in ROOT.rglob("*") if p.name in JUNK and not str(p).startswith(str(ROOT / "输出"))]
    keep = list(ROOT.rglob(KEEP))
    print(f"  残留 {len(left)}（期望 0） · 保留 {len(keep)} 个 {KEEP}")


if __name__ == "__main__":
    main()
