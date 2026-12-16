"""Bdcmff（批量整理台）—— 窗口外壳。

只负责：标题栏、模块切换、日志、进度、状态。
具体业务在 ui/panel_extract.py 与 ui/panel_clean.py 两个互不相干的模块里。
"""

from __future__ import annotations

import json
import queue
import sys
import threading
import time
import traceback
import tkinter as tk
from pathlib import Path

# 打包成 exe 后：配置/日志放在 exe 旁边，资源（图标）在 PyInstaller 的解包目录
FROZEN = bool(getattr(sys, "frozen", False))
RES = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
BASE = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent
sys.path.insert(0, str(RES))

from engine.store import Manifest
from ui import theme as T
from ui.dialog import Confirm, filedialog_dir, pick_folders
from ui.panel_clean import CleanPanel
from ui.panel_extract import ExtractPanel
from ui.panel_merge import MergePanel

CONFIG_PATH = BASE / "config.json"
WORK = BASE / "_work"

W_EXP, H_EXP = 468, 858
W_MIN, H_MIN = 306, 46

DEFAULTS = {
    "scope": [], "base": "", "out": "", "depth": 3,
    "flatten": False, "layout": "flat",
    "clean_scope": [], "clean_rules": "*.html\n*.url\n298.jpg", "clean_recursive": True,
    "merge_scope": [], "merge_out": "", "merge_rename": False, "merge_prefix": "合并",
    "merge_start": 1, "merge_digits": 3, "merge_recursive": True,
    "merge_group": True, "merge_purge": True, "merge_name": "", "shell_menu": True,
    "topmost": True, "geometry": "",
}


class Bridge:
    """引擎回调 → UI 队列。引擎里不 import tkinter。"""

    def __init__(self, q: queue.Queue):
        self.q = q

    def log(self, msg: str, level: str = "info") -> None:
        self.q.put(("log", (level, msg)))

    def progress(self, done: int, total: int) -> None:
        self.q.put(("prog", (done, total)))


class App:
    def __init__(self) -> None:
        self.cfg = self._load_cfg()
        self.busy = False
        self.collapsed = False
        self.pfrac = 0.0
        self.seq = 0
        self.q: queue.Queue = queue.Queue()

        self.root = tk.Tk()
        self.root.title("Bdcmff")
        self.root.configure(bg=T.HAIR)
        self.root.overrideredirect(True)
        try:
            self.root.iconbitmap(default=str(RES / "assets" / "icon.ico"))
        except tk.TclError:
            pass
        try:
            self.root.attributes("-topmost", bool(self.cfg.get("topmost", True)))
        except tk.TclError:
            pass

        self.manifest = Manifest(WORK / "manifest.jsonl")
        from engine.secrets import PasswordBook
        self.pwdbook = PasswordBook(WORK / "passwords.json")
        (WORK / "reports").mkdir(parents=True, exist_ok=True)

        self.var_status = tk.StringVar(value="待机")
        self._build()
        self.root.bind_all("<Button-1>", self._ensure_active, add="+")
        self._place()
        self._poll()
        self.log("mute", "模块已分开：解压 与 清理 各自独立范围与规则")
        if self.cfg.get("shell_menu", True):
            from engine import shellmenu
            # 每次都重写一遍：程序换目录后右键命令也能自动指向新位置
            # 打包后注册的是 exe 本身，源码运行注册的是 app.py
            target = Path(sys.executable) if FROZEN else BASE / "app.py"
            ok, msg = shellmenu.register(target, icon_path=RES / "assets" / "icon.ico")
            if not ok:
                self.log("warn", msg)

    # ================= 界面 =================
    def _build(self) -> None:
        self.shell = tk.Frame(self.root, bg=T.PAPER, highlightthickness=1,
                              highlightbackground=T.HAIR)
        self.shell.pack(fill="both", expand=True)

        self._build_head()

        body = tk.Frame(self.shell, bg=T.PAPER)
        body.pack(fill="both", expand=True)
        self.body_ref = body
        body.columnconfigure(0, weight=1)
        body.rowconfigure(5, weight=1)

        # 模块切换
        self.tabs = tk.Frame(body, bg=T.PAPER)
        self.tabs.grid(row=0, column=0, sticky="ew", padx=18, pady=(8, 0))
        self.tab_btns = {}
        for key, zh, en in (("extract", "解压", "EXTRACT"), ("clean", "清理", "CLEAN"),
                            ("merge", "合并", "MERGE")):
            f = tk.Frame(self.tabs, bg=T.PAPER, cursor="hand2")
            f.pack(side="left", padx=(0, 22))
            lab = tk.Label(f, text=zh, bg=T.PAPER, fg=T.INK3, font=T.F_H2)
            lab.pack(side="left")
            sub = tk.Label(f, text=" " + en, bg=T.PAPER, fg=T.INK3, font=T.F_MONO_L)
            sub.pack(side="left")
            ul = tk.Frame(f, bg=T.PAPER, height=2)
            ul.pack(fill="x", pady=(3, 0))
            for w in (f, lab, sub):
                w.bind("<Button-1>", lambda e, k=key: self.show_tab(k))
            self.tab_btns[key] = (lab, sub, ul)

        tk.Frame(body, bg=T.HAIR, height=1).grid(row=1, column=0, sticky="ew")

        # 面板容器
        self.stack = tk.Frame(body, bg=T.PAPER)
        self.stack.grid(row=2, column=0, sticky="nsew", padx=18, pady=(10, 0))
        self.panels = {
            "extract": ExtractPanel(self.stack, self),
            "clean": CleanPanel(self.stack, self),
            "merge": MergePanel(self.stack, self),
        }
        self.current = None

        # 进度
        self.pbar = tk.Canvas(body, height=2, bg=T.HAIR2, highlightthickness=0, bd=0)
        self.pbar.grid(row=3, column=0, sticky="ew", padx=18, pady=(12, 0))
        self.pbar.bind("<Configure>", lambda e: self._draw_bar())

        # 日志
        lab = tk.Frame(body, bg=T.PAPER)
        lab.grid(row=4, column=0, sticky="ew", padx=18, pady=(8, 4))
        tk.Label(lab, text="LOG", bg=T.PAPER, fg=T.INK3, font=T.F_MONO_L).pack(side="left")

        wrap = tk.Frame(body, bg=T.CARD, highlightthickness=1, highlightbackground=T.HAIR)
        wrap.grid(row=5, column=0, sticky="nsew", padx=18)
        self.logbox = tk.Text(wrap, height=1, width=1, bg=T.CARD, fg=T.INK2, relief="flat",
                              font=T.F_MONO_S, wrap="word", padx=9, pady=7,
                              insertbackground=T.INK, state="disabled",
                              highlightthickness=0, borderwidth=0, spacing1=1, spacing3=1)
        sb = tk.Scrollbar(wrap, width=9, command=self.logbox.yview, relief="flat",
                          borderwidth=0, troughcolor=T.CARD, bg=T.HAIR2, activebackground=T.HAIR)
        self.logbox.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.logbox.pack(side="left", fill="both", expand=True)
        for tag, color in (("ok", T.INK), ("warn", T.AMBER), ("err", T.RED),
                           ("mute", T.INK3), ("info", T.INK2)):
            self.logbox.tag_configure(tag, foreground=color)

        # 页脚
        foot = tk.Frame(body, bg=T.PAPER)
        foot.grid(row=6, column=0, sticky="ew", padx=18, pady=(7, 10))
        self.dot = tk.Canvas(foot, width=10, height=10, bg=T.PAPER, highlightthickness=0)
        self.dot.pack(side="left")
        self.dot.create_oval(2, 2, 8, 8, fill=T.INK3, outline="")
        tk.Label(foot, textvariable=self.var_status, bg=T.PAPER, fg=T.INK2,
                 font=T.F_MONO_S).pack(side="left", padx=(6, 0))
        from engine import __version__ as _ver
        tk.Label(foot, text=f"BDCMFF v{_ver}", bg=T.PAPER, fg=T.INK3,
                 font=T.F_MONO_L).pack(side="right")

        self.show_tab("extract")

    def _build_head(self) -> None:
        head = tk.Frame(self.shell, bg=T.PAPER, height=44)
        head.pack(fill="x")
        head.pack_propagate(False)
        self.head = head

        icon_png = RES / "assets" / "icon-256.png"
        self._logo = None
        if icon_png.is_file():
            try:
                self._logo = tk.PhotoImage(file=str(icon_png)).subsample(16)
                mark = tk.Label(head, image=self._logo, bg=T.PAPER, bd=0)
            except tk.TclError:
                self._logo = None
        if self._logo is None:
            mark = tk.Canvas(head, width=22, height=22, bg=T.PAPER, highlightthickness=0)
            mark.create_rectangle(5, 7, 17, 17, outline=T.INK, width=1)
            mark.create_line(5, 7, 9, 5, fill=T.INK, width=1)
        mark.pack(side="left", padx=(14, 8))

        brand = tk.Label(head, text="BDCMFF", bg=T.PAPER, fg=T.INK, font=T.F_MONO_S)
        brand.pack(side="left")
        sub = tk.Label(head, text=" / 批量整理台", bg=T.PAPER, fg=T.INK3, font=T.F_S)
        sub.pack(side="left")

        self.btn_close = self._hud("✕", self._quit, danger=True)
        self.btn_collapse = self._hud("□", self._toggle_collapse)
        self.btn_pin = self._hud("TOP", self._toggle_topmost, width=3)
        self.btn_pin.configure(fg=T.INK if self.cfg.get("topmost", True) else T.INK3)

        for w in (head, mark):
            self._bind_drag(w)
        hud = {self.btn_close, self.btn_collapse, self.btn_pin}
        for w in (brand, sub):
            if w not in hud:
                self._bind_drag(w)

        tk.Frame(self.shell, bg=T.HAIR, height=1).pack(fill="x", side="top")

    def _hud(self, text: str, cmd, danger: bool = False, width: int = 2):
        fg = T.RED if danger else T.INK3
        lbl = tk.Label(self.head, text=text, bg=T.PAPER, fg=fg,
                       font=("Consolas", 8 if width > 2 else 9), width=width, height=1,
                       highlightthickness=1, highlightbackground=T.HAIR2, cursor="hand2")
        lbl.pack(side="right", padx=(0, 6))
        lbl.bind("<Button-1>", lambda e: cmd())
        lbl.bind("<Enter>", lambda e: lbl.configure(bg=T.CARD, highlightbackground=T.HAIR))
        lbl.bind("<Leave>", lambda e: lbl.configure(bg=T.PAPER, highlightbackground=T.HAIR2))
        return lbl

    def show_tab(self, key: str) -> None:
        if self.current == key:
            return
        for k, panel in self.panels.items():
            if k == key:
                panel.pack(fill="both", expand=True)
            else:
                panel.pack_forget()
        for k, (lab, sub, ul) in self.tab_btns.items():
            active = k == key
            lab.configure(fg=T.INK if active else T.INK3)
            sub.configure(fg=T.INK2 if active else T.INK3)
            ul.configure(bg=T.INK if active else T.PAPER)
        self.current = key
        self.root.update_idletasks()

    # ================= 窗口行为 =================
    def _place(self) -> None:
        geo = self.cfg.get("geometry") or ""
        pos = ""
        if geo:
            import re
            m = re.search(r"[+-]\d+[+-]\d+$", geo)
            if m:
                pos = m.group(0)
        if pos:
            self.root.geometry(f"{W_EXP}x{H_EXP}{pos}")
            return
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.root.geometry(f"{W_EXP}x{H_EXP}+{max(20, sw - W_EXP - 36)}+{max(20, sh - H_EXP - 60)}")

    def _bind_drag(self, w) -> None:
        w.bind("<ButtonPress-1>", self._drag_start)
        w.bind("<B1-Motion>", self._drag_move)

    def _drag_start(self, e) -> None:
        self._dx = e.x_root - self.root.winfo_x()
        self._dy = e.y_root - self.root.winfo_y()
        try:
            self.root.focus_force()
        except tk.TclError:
            pass

    def _drag_move(self, e) -> None:
        self.root.geometry(f"+{e.x_root - self._dx}+{e.y_root - self._dy}")

    def _ensure_active(self, e=None) -> None:
        try:
            if self.root.grab_current() is not None:
                return
            w = getattr(e, "widget", None)
            if w is not None and hasattr(w, "winfo_toplevel"):
                try:
                    if w.winfo_toplevel() is not self.root:
                        return
                except tk.TclError:
                    return
            if self.root.focus_get() is None:
                self.root.focus_force()
        except (tk.TclError, KeyError):
            pass

    def _toggle_collapse(self) -> None:
        x, y = self.root.winfo_x(), self.root.winfo_y()
        if self.collapsed:
            self.body_ref.pack(fill="both", expand=True)
            self.root.geometry(f"{W_EXP}x{H_EXP}+{x}+{y}")
            self.collapsed = False
        else:
            self.body_ref.pack_forget()
            self.root.geometry(f"{W_MIN}x{H_MIN}+{x}+{y}")
            self.collapsed = True

    def _toggle_topmost(self) -> None:
        cur = bool(self.root.attributes("-topmost"))
        self.root.attributes("-topmost", not cur)
        self.btn_pin.configure(fg=T.INK if not cur else T.INK3)
        self.cfg["topmost"] = not cur
        self.save_cfg()

    def _quit(self) -> None:
        if self.busy and not Confirm(self.root, "任务进行中",
                                     ["当前仍有任务在跑。", "确定中断并退出？"], "退出").show():
            return
        self.cfg["geometry"] = self.root.geometry()
        self.cfg["merge_scope"] = []      # 合并来源不跨会话保留
        self.save_cfg()
        self.root.destroy()

    # ================= 配置 =================
    def _load_cfg(self) -> dict:
        cfg = dict(DEFAULTS)
        try:
            if CONFIG_PATH.exists():
                cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
        except Exception:  # noqa: BLE001
            pass
        return cfg

    def save_cfg(self) -> None:
        try:
            CONFIG_PATH.write_text(json.dumps(self.cfg, ensure_ascii=False, indent=2),
                                   encoding="utf-8")
        except OSError:
            pass

    # ================= 宿主接口（面板调用） =================
    def absorb(self, paths) -> None:
        """把资源管理器右键传来的文件夹加入合并来源。"""
        panel = self.panels["merge"]
        n = panel.append_scope([Path(p) for p in paths], note=False)
        self.show_tab("merge")
        try:
            self.root.lift()
            self.root.focus_force()
        except tk.TclError:
            pass
        if n:
            self.log("ok", f"来自资源管理器：加入 {n} 个文件夹（共 {len(panel.scope)} 个）")
        else:
            self.log("warn", "这些文件夹已经在来源列表里了")

    def confirm(self, title: str, lines: list, ok_text: str = "确定",
                danger: bool = False) -> bool:
        return bool(Confirm(self.root, title, lines, ok_text, danger).show())

    def pick_folders(self, title: str):
        return pick_folders(self.root, title)

    def pick_dir(self, title: str) -> str:
        return filedialog_dir(self.root, title)

    def log(self, level: str, msg: str) -> None:
        self.seq += 1
        self.logbox.configure(state="normal")
        self.logbox.insert("end", f"{self.seq:03d} ", "mute")
        self.logbox.insert("end", msg + "\n", level)
        if int(self.logbox.index("end-1c").split(".")[0]) > 1500:
            self.logbox.delete("1.0", "300.0")
        self.logbox.see("end")
        self.logbox.configure(state="disabled")

    def run(self, label: str, work, on_done=None) -> None:
        if self.busy:
            return
        self.busy = True
        self.var_status.set(f"运行中 · {label}")
        self._dot(T.AMBER)
        self.pfrac = 0.0
        self._draw_bar()
        for panel in self.panels.values():
            panel.set_enabled(False)
        self.logbox.configure(state="normal")
        self.logbox.delete("1.0", "end")
        self.logbox.configure(state="disabled")
        self.seq = 0
        threading.Thread(target=self._worker, args=(label, work, on_done), daemon=True).start()

    def _worker(self, label: str, work, on_done) -> None:
        bridge = Bridge(self.q)
        t0 = time.time()
        try:
            res = work(bridge)
            self.q.put(("done", (label, res, on_done, time.time() - t0, None)))
        except Exception as exc:  # noqa: BLE001
            self.q.put(("done", (label, None, None, time.time() - t0, exc)))

    def _poll(self) -> None:
        try:
            for _ in range(500):
                kind, payload = self.q.get_nowait()
                if kind == "log":
                    self.log(payload[0], payload[1])
                elif kind == "prog":
                    done, total = payload
                    self.pfrac = (done / total) if total else 0.0
                    self._draw_bar()
                elif kind == "done":
                    self._finish(*payload)
        except queue.Empty:
            pass
        self.root.after(70, self._poll)

    def _finish(self, label, res, on_done, elapsed, exc) -> None:
        self.busy = False
        for panel in self.panels.values():
            panel.set_enabled(True)
        self.var_status.set("待机")
        if exc is None:
            self.log("ok", f"{label} 完成 · {elapsed:.1f}s")
            self._dot(T.SIGNAL)
            if on_done:
                try:
                    on_done(res)
                except Exception as e:  # noqa: BLE001
                    self.log("err", f"回调失败 {type(e).__name__}: {e}")
        else:
            self.log("err", f"{label} 失败 · {type(exc).__name__}: {exc}")
            self.log("mute", traceback.format_exc(limit=3).strip())
            self._dot(T.RED)

    def _dot(self, color: str) -> None:
        self.dot.delete("all")
        self.dot.create_oval(2, 2, 8, 8, fill=color, outline="")

    def _draw_bar(self) -> None:
        try:
            self.pbar.delete("all")
            w = self.pbar.winfo_width() or 1
            if self.pfrac > 0:
                self.pbar.create_rectangle(0, 0, max(1, int(w * min(self.pfrac, 1.0))), 2,
                                           fill=T.INK, outline="")
        except tk.TclError:
            pass

    def run_loop(self) -> None:
        self.root.mainloop()


def main() -> None:
    T.dpi()
    argv = sys.argv[1:]

    if "--unregister-shell" in argv:
        from engine import shellmenu
        print(shellmenu.unregister()[1])
        return

    if "--selftest" in argv:
        app = App()
        app.root.after(1400, app.root.destroy)
        app.root.mainloop()
        print("selftest ok")
        return

    incoming = [argv[i + 1] for i, a in enumerate(argv)
                if a == "--add" and i + 1 < len(argv)]
    app = App()
    if incoming:
        app.root.after(150, lambda: app.absorb(incoming))
    app.run_loop()


if __name__ == "__main__":
    main()
