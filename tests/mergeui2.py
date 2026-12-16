"""合并面板：追加/移出来源、右键传入、输出目录默认值。"""

import shutil
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
import app as appl
appl.CONFIG_PATH = Path(__file__).resolve().parent / "test_config.json"
appl.CONFIG_PATH.unlink(missing_ok=True)   # 每个用例从干净配置开始
from ui import theme as T

appl.App.confirm = lambda self, *a, **k: True
T.dpi()

ROOT = BASE / "_work" / "mergeui2"
if ROOT.exists():
    shutil.rmtree(ROOT)
for name in ("003", "004", "005"):
    d = ROOT / name
    d.mkdir(parents=True)
    (d / "a.jpg").write_bytes(b"x")


def main():
    a = appl.App()
    a.show_tab("merge")
    p = a.panels["merge"]

    print("1) 追加来源")
    n = p.append_scope([ROOT / "003", ROOT / "004"])
    print("   加入", n, "个 | 列表:", [p.src.lst.get(i) for i in range(p.src.lst.size())])
    assert n == 2
    assert p.var_out.get() == str(ROOT), p.var_out.get()

    print("2) 重复追加不重复入列")
    assert p.append_scope([ROOT / "003"]) == 0
    assert len(p.scope) == 2

    print("3) 移除选中")
    p.src.lst.selection_set(0)
    p.src.remove()
    print("   剩余:", [x.name for x in p.scope])
    assert [x.name for x in p.scope] == ["004"]

    print("4) 右键传入（走 absorb）")
    a.absorb([str(ROOT / "005")])
    a.root.update()
    print("   当前页:", a.current, "| 来源:", [x.name for x in p.scope])
    assert a.current == "merge"
    assert [x.name for x in p.scope] == ["004", "005"]

    print("5) 资源管理器抓取不崩（无窗口时给提示）")
    from engine import explorer
    paths, why = explorer.selected_folders()
    print("   ", len(paths), "个 |", why or "取到")

    print("6) 右键菜单注册状态")
    from engine import shellmenu
    print("   registered:", shellmenu.is_registered())

    a.root.destroy()
    print("\n合并面板交互测试通过")


if __name__ == "__main__":
    main()
