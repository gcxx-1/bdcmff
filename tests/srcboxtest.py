"""来源框多选 + 退出清空来源。"""

import json
import shutil
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
import app as appl
appl.CONFIG_PATH = Path(__file__).resolve().parent / "test_config.json"
appl.CONFIG_PATH.unlink(missing_ok=True)
from ui import theme as T

appl.App.confirm = lambda self, *a, **k: True
T.dpi()

ROOT = BASE / "_work" / "srcbox"
if ROOT.exists():
    shutil.rmtree(ROOT)
for n in ("a", "b", "c", "d", "e"):
    (ROOT / n).mkdir(parents=True)
    (ROOT / n / "1.jpg").write_bytes(b"x")


def main():
    a = appl.App()
    a.show_tab("merge")
    p = a.panels["merge"]

    print("1) 载入 5 个来源")
    p.apply_scope([ROOT / n for n in ("a", "b", "c", "d", "e")])
    print("   ", [p.src.lst.get(i) for i in range(p.src.lst.size())])
    assert len(p.scope) == 5

    print("2) 多选移除（选 1、3 两项）")
    p.src.lst.selection_clear(0, "end")
    p.src.lst.selection_set(1)
    p.src.lst.selection_set(3)
    print("   选中:", p.src.lst.curselection())
    p.src.remove()
    print("   剩余:", [x.name for x in p.scope])
    assert [x.name for x in p.scope] == ["a", "c", "e"], [x.name for x in p.scope]

    print("3) 多选整块上移")
    p.src.lst.selection_clear(0, "end")
    p.src.lst.selection_set(1, 2)
    p.src.move(-1)
    print("   新顺序:", [x.name for x in p.scope])
    assert [x.name for x in p.scope] == ["c", "e", "a"], [x.name for x in p.scope]

    print("4) 退出后来源清空（其余设置保留）")
    a.cfg["merge_prefix"] = "保留测试"
    a._quit()
    cfg = json.loads(appl.CONFIG_PATH.read_text(encoding="utf-8"))
    print("   merge_scope =", cfg.get("merge_scope"), "| prefix =", cfg.get("merge_prefix"))
    assert cfg.get("merge_scope") == []
    assert cfg.get("merge_prefix") == "保留测试"

    print("\n来源框测试通过")


if __name__ == "__main__":
    main()
