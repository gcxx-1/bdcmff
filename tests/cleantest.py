import shutil, sys, time
from pathlib import Path
BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
import app as appl
appl.CONFIG_PATH = Path(__file__).resolve().parent / "test_config.json"  # 测试不写真实配置
from ui import theme as T

appl.App.confirm = lambda self, *a, **k: True
T.dpi()

ROOT = BASE / "_work" / "cleantest"
if ROOT.exists(): shutil.rmtree(ROOT)
for i in (1, 2, 3):
    d = ROOT / f"文件夹{i}"; (d / "sub").mkdir(parents=True)
    for name in ("001.jpg", "002.jpg"):
        (d / name).write_bytes(b"x" * 100)
    (d / "index.html").write_text("<html>")
    (d / "298.jpg").write_bytes(b"y" * 50)
    (d / "sub" / "extra.html").write_text("<html>")
    (d / "sub" / "003.jpg").write_bytes(b"z" * 80)

a = appl.App(); a.root.update()
a.show_tab("clean")
p = a.panels["clean"]
p.apply_scope([ROOT / f"文件夹{i}" for i in (1, 2, 3)])
print("范围:", len(p.scope), "个", flush=True)
print("规则:", p.rules(), flush=True)

p.do_preview()
for _ in range(400):
    a.root.update(); time.sleep(0.02)
    if not a.busy: break
print("递归统计:", p.var_stats.get(), "| 候选", len(p.cands), flush=True)

p.toggle_recursive()
p.do_preview()
for _ in range(400):
    a.root.update(); time.sleep(0.02)
    if not a.busy: break
print("只当前层:", p.var_stats.get(), "| 候选", len(p.cands), flush=True)

p.toggle_recursive()
p.do_preview()
for _ in range(400):
    a.root.update(); time.sleep(0.02)
    if not a.busy: break
p.do_delete()
for _ in range(400):
    a.root.update(); time.sleep(0.02)
    if not a.busy: break
print("清理结果:", p.var_stats.get(), flush=True)
left = sorted(str(x.relative_to(ROOT)) for x in ROOT.rglob("*") if x.is_file())
print("剩余:", left, flush=True)
a.root.destroy()
