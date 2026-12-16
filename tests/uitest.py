"""真实弹窗流程测试：不替换任何对话框，点真实按钮走完整路径。

盲区提醒：把所有对话框换成假对象的测试，永远不会发现"父窗口传错""忘了 show"
这类只在真弹窗暴露的问题。这里专门盯这一层，两个模块都覆盖。
"""

import hashlib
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
from ui.dialog import Confirm

ROOT = BASE / "_work" / "testroot"


def pump(a, sec=60):
    t0 = time.time()
    while time.time() - t0 < sec:
        a.root.update()
        if not a.busy:
            a.root.update()
            return True
        time.sleep(0.02)
    return False


def arm_click(a, accept=True, timeout=6.0):
    """show() 会阻塞在 wait_window，所以必须在调用前挂轮询器。"""
    state = {"hit": False, "deadline": time.time() + timeout}

    def poll():
        for w in a.root.winfo_children():
            if isinstance(w, Confirm):
                state["hit"] = True
                w._done(True if accept else None)
                return
        if time.time() < state["deadline"]:
            a.root.after(60, poll)

    a.root.after(60, poll)
    return state


def main():
    selftest.build()
    out = ROOT / "ui_out"
    if out.exists():
        shutil.rmtree(out)

    T.dpi()
    a = appl.App()
    a.cfg["layout"] = "folder"

    ex = a.panels["extract"]
    ex.apply_scope([ROOT / f"文件夹{i}" for i in range(1, 10)])
    ex.var_out.set(str(out))
    ex.var_depth.set("3")

    print("1) 解压 · 扫描（无弹窗）")
    ex.do_scan(); assert pump(a)
    assert ex.units

    print("2) 解压 · 执行（真实确认框，点确定）")
    st = arm_click(a, accept=True)
    ex.do_extract(False)
    assert st["hit"], "确认框没弹出来（按钮失效）"
    assert pump(a), "解压超时"
    files = [p for p in out.rglob("*") if p.is_file()]
    print("   落盘", len(files), "个；", ex.var_stats.get())
    assert len(files) >= 10

    print("3) 清理 · 统计")
    cl = a.panels["clean"]
    cl.apply_scope([ROOT / f"文件夹{i}" for i in range(1, 10)])
    cl.txt.delete("1.0", "end")
    cl.txt.insert("1.0", "*.tmp")
    cl.do_preview(); assert pump(a)
    assert cl.cands, "清理候选为空"

    print("4) 清理 · 清理（真实确认框，先点取消）")
    before = len(list(ROOT.rglob("*.tmp")))
    st = arm_click(a, accept=False)
    cl.do_delete()
    assert st["hit"], "确认框没弹出来"
    for _ in range(60):
        a.root.update(); time.sleep(0.02)
    after = len(list(ROOT.rglob("*.tmp")))
    print("   取消后 .tmp 数量:", before, "->", after)
    assert before == after, "点了取消却仍然删除了文件"

    print("5) 清理 · 清理（点确定）")
    st = arm_click(a, accept=True)
    cl.do_delete()
    assert st["hit"], "确认框没弹出来"
    assert pump(a), "清理超时"
    left = list(ROOT.rglob("*.tmp"))
    print("   剩余 .tmp:", len(left), "；", cl.var_stats.get())
    assert not left

    a.root.destroy()
    print("\n真实弹窗流程测试通过")


if __name__ == "__main__":
    main()
