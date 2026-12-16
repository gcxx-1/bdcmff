"""面板里的新文件夹名：自动跟随 / 手动覆盖 / 还原。"""

import shutil
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
import app as appl
appl.CONFIG_PATH = Path(__file__).resolve().parent / "test_config.json"
appl.CONFIG_PATH.unlink(missing_ok=True)
from ui import theme as T

appl.App.confirm = lambda self, *a, **k: True
T.dpi()

ROOT = BASE / "_work" / "namegui"


def build():
    if ROOT.exists():
        shutil.rmtree(ROOT)
    for f in ("003", "004"):
        d = ROOT / "组A" / f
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


def main():
    build()
    a = appl.App()
    a.show_tab("merge")
    p = a.panels["merge"]

    print("1) 默认名取首夹")
    p.apply_scope([ROOT / "组A" / "003", ROOT / "组A" / "004"])
    print("   ", repr(p.var_name.get()))
    assert p.var_name.get() == "003"

    print("2) 手动改成「我的合集」，换来源也不丢")
    p.var_name.set("我的合集")
    a.root.update()
    assert p._name_auto is False
    p.apply_scope([ROOT / "组A" / "004", ROOT / "组A" / "003"])
    print("   ", repr(p.var_name.get()))
    assert p.var_name.get() == "我的合集"

    print("3) 合并到「我的合集」")
    p.var_group.set(True); p.var_purge.set(False)
    p.var_rename.set(True); p.var_prefix.set("P")
    p._paint()
    p.do_merge(); assert pump(a)
    out = ROOT / "组A" / "我的合集"
    got = sorted(x.name for x in out.iterdir()) if out.is_dir() else []
    print("   产出:", got[:3], "...", len(got))
    assert out.is_dir() and len(got) == 6, got

    print("4) 还原默认")
    p.reset_name()
    print("   ", repr(p.var_name.get()), "auto:", p._name_auto)
    assert p.var_name.get() == "004" and p._name_auto

    a.root.destroy()
    print("\n新文件夹名面板测试通过")


if __name__ == "__main__":
    main()
