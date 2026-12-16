"""合并面板测试：默认名、分组、删来源、重命名顺序。"""

import shutil
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
import app as appl
appl.CONFIG_PATH = Path(__file__).resolve().parent / "test_config.json"
from ui import theme as T

appl.App.confirm = lambda self, *a, **k: True
T.dpi()

ROOT = BASE / "_work" / "mergegui"
P, Q = ROOT / "组A", ROOT / "组B"


def build():
    if ROOT.exists():
        shutil.rmtree(ROOT)
    for parent, folders in ((P, ("003", "004")), (Q, ("005",))):
        for f in folders:
            d = parent / f
            d.mkdir(parents=True)
            for i in range(1, 4):
                (d / f"{f}-{i}.jpg").write_bytes(b"x")


def pump(a, sec=60):
    t0 = time.time()
    while time.time() - t0 < sec:
        a.root.update()
        if not a.busy:
            a.root.update()
            return True
        time.sleep(0.02)
    return False


def make_panel(a):
    a.show_tab("merge")
    p = a.panels["merge"]
    p.groups, p.counts = [], {}
    return p


def main():
    a = appl.App()

    build()
    p = make_panel(a)
    p.apply_scope([P / "003", P / "004"])
    p.var_rename.set(True); p.var_prefix.set("自定义名称")
    p.var_group.set(True); p.var_purge.set(False)
    p._paint()

    print("1) 同父目录 → 1 组，名字取首夹；输出目录跟随首夹所在目录")
    print("   输出基准:", p.var_out.get())
    assert p.var_out.get() == str(P), p.var_out.get()
    p.do_preview(); assert pump(a)
    print("   ", p.var_stats.get())
    assert len(p.groups) == 1
    assert p.groups[0]["group"]["target"] == P / "003"

    print("2) 反转顺序 → 名字跟着变")
    p.src.lst.selection_set(1); p.move(-1)
    p.do_preview(); assert pump(a)
    print("   首组:", p.groups[0]["group"]["name"],
          "| 首个映射:", p.groups[0]["items"][0]["original"], "→",
          p.groups[0]["items"][0]["name"])
    assert p.groups[0]["group"]["name"] == "004"
    assert p.groups[0]["items"][0]["original"] == "004-1.jpg"

    print("3) 两个父目录 → 2 个新文件夹")
    p.apply_scope([P / "003", P / "004", Q / "005"])
    p.do_preview(); assert pump(a)
    print("   基准仍是首夹所在目录:", p.var_out.get())
    assert p.var_out.get() == str(P)
    for g in p.groups:
        print("   ", g["group"]["name"], "→", g["group"]["target"])
    assert len(p.groups) == 2
    names = sorted(g["group"]["name"] for g in p.groups)
    assert names == ["003", "005"], names

    print("4) 合并并删除来源")
    p.var_purge.set(True); p._paint()
    p.do_merge(); assert pump(a)
    print("   ", p.var_stats.get())
    outs = sorted(str(x.relative_to(P)) for x in P.rglob("*") if x.is_file())
    print("   产出:", outs[:3], "...", len(outs))
    assert len(outs) == 9, outs
    assert not (P / "004").exists() and not (Q / "005").exists(), "来源应被删除"
    assert (P / "003").is_dir() and (P / "005").is_dir()

    print("5) 原位合并：基准 = 父目录，目标就是首夹自身")
    build()
    p = make_panel(a)
    p.apply_scope([P / "003", P / "004"])
    p.var_out.set(str(P))
    p.var_rename.set(False)
    p.var_group.set(True); p.var_purge.set(True)
    p._paint()
    p.do_merge(); assert pump(a)
    print("   ", p.var_stats.get())
    assert (P / "003").is_dir(), "目标必须保留"
    assert not (P / "004").exists(), "另一个来源应被删"
    got = sorted(x.name for x in (P / "003").iterdir())
    print("   003 内容:", got)
    assert len(got) == 6, got

    a.root.destroy()
    print("\n合并面板测试通过")


if __name__ == "__main__":
    main()
