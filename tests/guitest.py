"""集成测试（模块化后）：解压面板 + 清理面板各走一遍，并验证互不干扰。"""

import shutil
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import app as appl
appl.CONFIG_PATH = Path(__file__).resolve().parent / "test_config.json"  # 测试不写真实配置
import selftest
from ui import theme as T

ROOT = BASE / "_work" / "testroot"


def pump(a, sec=90):
    t0 = time.time()
    while time.time() - t0 < sec:
        a.root.update()
        if not a.busy:
            a.root.update()
            return True
        time.sleep(0.02)
    return False


def main():
    selftest.build()
    out = ROOT / "ui_out"
    if out.exists():
        shutil.rmtree(out)

    appl.App.confirm = lambda self, *a, **k: True
    T.dpi()
    a = appl.App()
    a.cfg["layout"] = "folder"

    ex = a.panels["extract"]
    ex.apply_scope([ROOT / f"文件夹{i}" for i in range(1, 10)])
    ex.var_out.set(str(out))
    ex.var_depth.set("3")

    print("1) 解压面板 · 扫描")
    ex.do_scan(); assert pump(a)
    print("   ", ex.var_stats.get(), "| 单元", len(ex.units))
    assert len(ex.units) == 10, len(ex.units)
    assert "7z" in {u["format"] for u in ex.units}

    print("2) 解压面板 · 试运行")
    ex.do_extract(True); assert pump(a)
    assert not out.exists() or not any(out.rglob("*")), "试运行不应落盘"

    print("3) 解压面板 · 执行")
    ex.do_extract(False); assert pump(a)
    files = sorted(str(p.relative_to(out)) for p in out.rglob("*") if p.is_file())
    print("   ", ex.var_stats.get(), "| 落盘", len(files))
    assert "文件夹2\\子A\\wrapper\\inner.txt" in files, files
    assert "文件夹8\\wrapper\\7z内文件.txt" in files, files

    print("4) 清理面板 · 统计")
    cl = a.panels["clean"]
    cl.apply_scope([ROOT / f"文件夹{i}" for i in range(1, 10)])
    cl.txt.delete("1.0", "end")
    cl.txt.insert("1.0", "*.tmp\n*.bak\nThumbs.db")
    cl.do_preview(); assert pump(a)
    print("   ", cl.var_stats.get(), "| 候选", len(cl.cands))
    assert len(cl.cands) == 33, len(cl.cands)

    print("5) 清理面板 · 清理")
    cl.do_delete(); assert pump(a)
    left = [p for p in ROOT.rglob("*.tmp")]
    keep = list(ROOT.rglob("重要.docx"))
    print("   ", cl.var_stats.get(), "| 剩余 tmp", len(left), "| 保留 docx", len(keep))
    assert not left and len(keep) == 11

    print("6) 两个模块互不干扰")
    assert ex.scope and cl.scope
    assert ex.var_out.get() != str(ROOT), "解压输出目录被清理模块改动了"
    print("   解压范围", len(ex.scope), "· 清理范围", len(cl.scope), "（各自独立）")

    a.root.destroy()
    print("\nGUI 集成测试通过")


if __name__ == "__main__":
    main()
