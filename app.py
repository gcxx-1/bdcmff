"""批量处理台 —— 悬浮窗应用入口。

形态：无边框、始终置顶、可拖动、可折叠的小面板。
视觉：莱茵生命档案界面语言 —— 纸面、1px 细线、等宽大写标签、序号、单点强调。
逻辑：UI 与 engine 通过 queue 通信，耗时操作全在后台线程。
"""

from __future__ import annotations

import ctypes
import json
from collections import Counter
import os
import queue
import sys
import threading
import time
import traceback
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

import tkinter as tk
from tkinter import font as tkfont

from engine import delete as delmod
from engine import extract as extmod
from engine import report, scan as scanmod
from engine import secrets as pwdb
from engine.store import Manifest

# ---------- 莱茵生命设计令牌 ----------
PAPER = "#EAEBE4"
PAPER2 = "#E7E0DC"
CARD = "#FCFCFC"
INK = "#0A0A0A"
INK2 = "#5C5C57"
INK3 = "#9C9C95"
HAIR = "#CFCFC7"
HAIR2 = "#DFDFD7"
SIGNAL = "#B8F23C"
AMBER = "#DE9E52"
RED = "#A8030F"

F_DISP = ("Microsoft YaHei UI", 16)
F_H2 = ("Microsoft YaHei UI", 10)
F_BODY = ("Microsoft YaHei UI", 9)
F_S = ("Microsoft YaHei UI", 8)
F_MONO = ("Consolas", 9)
F_MONO_S = ("Consolas", 8)
F_MONO_L = ("Consolas", 7)

W_EXP, H_EXP = 464, 762
W_MIN, H_MIN = 306, 48

CONFIG_PATH = BASE / "config.json"
WORK = BASE / "_work"
DEFAULTS = {
    "scope": [],
    "base": "",
    "out": "",
    "rules": "*.tmp,*.bak,Thumbs.db,desktop.ini",
    "keep": "",
    "depth": 3,
    "flatten": False,
    "layout": "flat",
    "topmost": True,
    "geometry": "",
}


def _dpi() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:  # noqa: BLE001
            pass


class Bridge:
    def __init__(self, q: queue.Queue):
        self.q = q

    def log(self, msg: str, level: str = "info") -> None:
        self.q.put(("log", (level, msg)))

    def progress(self, done: int, total: int) -> None:
        self.q.put(("prog", (done, total)))


class App:
    def __init__(self) -> None:
        self.cfg = self._load_cfg()
        self.scope: list[Path] = [Path(p) for p in self.cfg.get("scope", []) if Path(p).is_dir()]
        self.units: list[dict] = []
        self.delete_cands: list[dict] = []
        self.busy = False
        self.collapsed = False
        self.pfrac = 0.0
        self.log_seq = 0
        self.q: queue.Queue = queue.Queue()

        self.root = tk.Tk()
        self.root.title("批量处理台")
        self.root.configure(bg=HAIR)
        self.root.overrideredirect(True)
        try:
            self.root.attributes("-topmost", bool(self.cfg.get("topmost", True)))
        except tk.TclError:
            pass

        self.manifest = Manifest(WORK / "manifest.jsonl")
        self.pwdbook = pwdb.PasswordBook(WORK / "passwords.json")
        self._last_pwd = ""
        (WORK / "reports").mkdir(parents=True, exist_ok=True)

        self.var_out = tk.StringVar(value=self.cfg.get("out", ""))
        self.var_rules = tk.StringVar(value=self.cfg.get("rules", DEFAULTS["rules"]))
        self.var_pwd = tk.StringVar(value="")
        self.var_scope = tk.StringVar(value="")
        self.var_status = tk.StringVar(value="待机")
        self.var_stats = tk.StringVar(value="")

        self._build()
        self.root.bind_all("<Button-1>", self._ensure_active, add="+")
        self._place()
        self._poll()
        self._refresh_scope_label()
        recent = self.pwdbook.items()
        if recent:
            self.var_pwd.set(recent[0]["pwd"])
        self._append("mute", "序列就绪 · 选择范围后按 01 扫描")

    # ================= 构建界面 =================
    def _build(self) -> None:
        self.shell = tk.Frame(self.root, bg=PAPER, highlightthickness=1,
                              highlightbackground=HAIR)
        self.shell.pack(fill="both", expand=True)

        self._build_head()

        self.body = tk.Frame(self.shell, bg=PAPER)
        self.body.pack(fill="both", expand=True, padx=18, pady=(12, 12))
        self.body.columnconfigure(0, weight=1)
        self.body.rowconfigure(16, weight=1)

        def g(w, row: int, pady=(0, 0), sticky="ew"):
            w.grid(row=row, column=0, sticky=sticky, pady=pady)
            return w

        # ---- 标题区 ----
        top = tk.Frame(self.body, bg=PAPER)
        g(top, 0)
        tk.Label(top, text="05 / ARCHIVE OPERATIONS", bg=PAPER, fg=INK3,
                 font=F_MONO_L).pack(anchor="w")
        tk.Label(top, text="批量处理台", bg=PAPER, fg=INK, font=F_DISP).pack(anchor="w", pady=(2, 0))

        g(self._hair(), 1, pady=(6, 0))

        # ---- 范围 ----
        g(self._micro("SCOPE", "扫描范围"), 2, pady=(8, 3))
        g(tk.Label(self.body, textvariable=self.var_scope, bg=PAPER, fg=INK2, font=F_BODY,
                   anchor="w", justify="left", wraplength=410), 3)

        row = tk.Frame(self.body, bg=PAPER)
        g(row, 4, pady=(6, 0))
        self.b_scope = self._btn(row, "选择范围", self._pick_scope, kind="line")
        self.b_scope.pack(side="left")
        tk.Label(row, text="深度", bg=PAPER, fg=INK3, font=F_S).pack(side="left", padx=(12, 4))
        self.var_depth = tk.StringVar(value=str(self.cfg.get("depth", 3)))
        dbox = tk.Frame(row, bg=CARD, highlightthickness=1, highlightbackground=HAIR)
        dbox.pack(side="left")
        self.e_depth = tk.Entry(dbox, textvariable=self.var_depth, width=3, justify="center",
                                relief="flat", bg=CARD, fg=INK, insertbackground=INK,
                                font=F_MONO_S, bd=0)
        self.e_depth.pack(padx=5, pady=3)
        tk.Label(row, text="层", bg=PAPER, fg=INK3, font=F_S).pack(side="left", padx=(4, 0))
        self.var_depth.trace_add("write", self._on_depth_change)
        self.e_depth.bind("<FocusOut>", self._commit_depth)
        self.e_depth.bind("<Return>", self._commit_depth)

        # ---- 输出 ----
        g(self._micro("OUTPUT", "输出目录"), 5, pady=(8, 3))
        out_box = tk.Frame(self.body, bg=CARD, highlightthickness=1, highlightbackground=HAIR)
        g(out_box, 6)
        tk.Entry(out_box, textvariable=self.var_out, relief="flat", bg=CARD, fg=INK,
                 insertbackground=INK, font=F_MONO_S, bd=0).pack(fill="x", padx=8, pady=5)
        row2 = tk.Frame(self.body, bg=PAPER)
        g(row2, 7, pady=(6, 0))
        self.b_out = self._btn(row2, "更改目录", self._pick_out, kind="line")
        self.b_out.pack(side="left")
        self.b_open = self._btn(row2, "打开输出", self._open_dir, kind="ghost")
        self.b_open.pack(side="left", padx=(8, 0))

        # ---- 规则 ----
        # ---- 解压密码 ----
        g(self._micro("PASSWORD", "解压密码（留空 = 无密码，仅本次运行有效）"), 8, pady=(8, 3))
        pwd_box = tk.Frame(self.body, bg=CARD, highlightthickness=1, highlightbackground=HAIR)
        g(pwd_box, 9)
        self.e_pwd = tk.Entry(pwd_box, textvariable=self.var_pwd, show="•", relief="flat",
                              bg=CARD, fg=INK, insertbackground=INK, font=F_MONO_S, bd=0)
        self.e_pwd.pack(side="left", fill="x", expand=True, padx=8, pady=5)
        self.pwd_pick = tk.Label(pwd_box, text="▾ 记忆", bg=CARD, fg=INK2, font=F_S,
                                 padx=6, cursor="hand2")
        self.pwd_pick.pack(side="right", padx=(0, 8))
        self.pwd_pick.bind("<Button-1>", lambda e: self._open_pwd_menu())
        self.pwd_toggle = tk.Label(pwd_box, text="显示", bg=CARD, fg=INK3, font=F_S,
                                   cursor="hand2")
        self.pwd_toggle.pack(side="right", padx=(0, 10))
        self.pwd_toggle.bind("<Button-1>", lambda e: self._toggle_pwd())

        g(self._micro("DELETE RULE", "删除规则（逗号分隔通配符）"), 10, pady=(8, 3))
        rule_box = tk.Frame(self.body, bg=CARD, highlightthickness=1, highlightbackground=HAIR)
        g(rule_box, 11)
        tk.Entry(rule_box, textvariable=self.var_rules, relief="flat", bg=CARD, fg=INK,
                 insertbackground=INK, font=F_MONO_S, bd=0).pack(fill="x", padx=8, pady=5)

        g(self._hair(), 12, pady=(8, 0))

        # ---- 操作条 ----
        self.actions = tk.Frame(self.body, bg=PAPER)
        g(self.actions, 13)
        self.b_scan = self._action(0, "01", "SCAN", "扫描", [("扫描", self.do_scan, "solid")])
        self.b_ext_dry = self._action(1, "02", "EXTRACT", "解压",
                                      [("试运行", lambda: self.do_extract(True), "ghost"),
                                       ("执行", lambda: self.do_extract(False), "line"),
                                       ("重解", lambda: self.do_extract(False, True), "ghost")])
        self.b_del_dry = self._action(2, "03", "DELETE", "清理",
                                      [("试运行", lambda: self.do_delete(True), "line"),
                                       ("执行", self.do_delete_run, "danger")])

        # ---- 进度 ----
        self.pbar = tk.Canvas(self.body, height=2, bg=HAIR2, highlightthickness=0, bd=0)
        g(self.pbar, 14, pady=(10, 0))
        self.pbar.bind("<Configure>", lambda e: self._draw_bar())

        # ---- 日志标题 ----
        lab = tk.Frame(self.body, bg=PAPER)
        g(lab, 15, pady=(7, 4))
        tk.Label(lab, text="LOG", bg=PAPER, fg=INK3, font=F_MONO_L).pack(side="left")
        tk.Label(lab, textvariable=self.var_stats, bg=PAPER, fg=INK3,
                 font=F_MONO_L).pack(side="right")

        # ---- 日志（吸掉剩余高度）----
        log_wrap = tk.Frame(self.body, bg=CARD, highlightthickness=1, highlightbackground=HAIR)
        g(log_wrap, 16, sticky="nsew")
        self.log = tk.Text(log_wrap, height=1, width=1, bg=CARD, fg=INK2, relief="flat",
                           font=F_MONO_S, wrap="word", padx=9, pady=7,
                           insertbackground=INK, state="disabled",
                           highlightthickness=0, borderwidth=0, spacing1=1, spacing3=1)
        sb = tk.Scrollbar(log_wrap, width=9, command=self.log.yview, relief="flat",
                          borderwidth=0, troughcolor=CARD, bg=HAIR2, activebackground=HAIR)
        self.log.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.log.pack(side="left", fill="both", expand=True)
        for tag, color in (("ok", INK), ("warn", AMBER), ("err", RED),
                           ("mute", INK3), ("info", INK2)):
            self.log.tag_configure(tag, foreground=color)

        # ---- 页脚 ----
        foot = tk.Frame(self.body, bg=PAPER)
        g(foot, 17, pady=(7, 0))
        self.dot = tk.Canvas(foot, width=10, height=10, bg=PAPER, highlightthickness=0)
        self.dot.pack(side="left")
        self.dot.create_oval(2, 2, 8, 8, fill=INK3, outline="")
        tk.Label(foot, textvariable=self.var_status, bg=PAPER, fg=INK2,
                 font=F_MONO_S).pack(side="left", padx=(6, 0))
        tk.Label(foot, text="RH LAB · LOCAL", bg=PAPER, fg=INK3,
                 font=F_MONO_L).pack(side="right")

    def _build_head(self) -> None:
        head = tk.Frame(self.shell, bg=PAPER, height=44)
        head.pack(fill="x")
        head.pack_propagate(False)
        self.head = head

        mark = tk.Canvas(head, width=22, height=22, bg=PAPER, highlightthickness=0)
        mark.create_line(6, 6, 16, 16, fill=INK, width=1)
        mark.create_line(16, 6, 6, 16, fill=INK, width=1)
        mark.create_rectangle(9, 9, 13, 13, outline=INK, width=1)
        mark.pack(side="left", padx=(14, 8))

        tk.Label(head, text="RHINE LAB", bg=PAPER, fg=INK, font=F_MONO_S).pack(side="left")
        tk.Label(head, text=" / BATCH OPS", bg=PAPER, fg=INK3, font=F_MONO_L).pack(side="left")

        self.btn_close = self._hud("✕", self._quit, danger=True)
        self.btn_collapse = self._hud("□", self._toggle_collapse)
        self.btn_pin = self._hud("TOP", self._toggle_topmost, active=True, width=3)

        for w in (head, mark):
            self._bind_drag(w)
        # 只给标题文字绑拖动。<Button-1> 与 <ButtonPress-1> 是同一个事件，
        # 若连三个按钮一起绑，会把它们的点击命令整个覆盖掉 —— 按钮就全失效。
        hud = {self.btn_close, self.btn_collapse, self.btn_pin}
        for child in head.winfo_children():
            if isinstance(child, tk.Label) and child not in hud:
                self._bind_drag(child)

        line = tk.Frame(self.shell, bg=HAIR, height=1)
        line.pack(fill="x", side="top")

    def _hud(self, text: str, cmd, danger: bool = False, active: bool = False,
             width: int = 2):
        fg = RED if danger else (INK if active else INK3)
        lbl = tk.Label(self.head, text=text, bg=PAPER, fg=fg,
                       font=("Consolas", 8 if width > 2 else 9),
                       width=width, height=1, highlightthickness=1,
                       highlightbackground=HAIR2 if not active else HAIR,
                       cursor="hand2")
        lbl.pack(side="right", padx=(0, 6), pady=0)
        lbl.bind("<Button-1>", lambda e: cmd())
        lbl.bind("<Enter>", lambda e: lbl.configure(bg=CARD,
                                                     highlightbackground=HAIR))
        lbl.bind("<Leave>", lambda e: lbl.configure(bg=PAPER,
                                                     highlightbackground=HAIR2 if not active else HAIR))
        return lbl

    def _micro(self, en: str, zh: str) -> tk.Frame:
        wrap = tk.Frame(self.body, bg=PAPER)
        tk.Label(wrap, text=en, bg=PAPER, fg=INK3, font=F_MONO_L).pack(side="left")
        tk.Label(wrap, text=" " + zh, bg=PAPER, fg=INK3, font=F_S).pack(side="left")
        return wrap

    def _hair(self) -> tk.Frame:
        return tk.Frame(self.body, bg=HAIR, height=1)

    def _btn(self, parent, text: str, cmd, kind: str = "line") -> tk.Label:
        style = {
            "solid": (INK, PAPER, "#262626", INK),
            "line": (CARD, INK, PAPER2, HAIR),
            "ghost": (PAPER, INK2, PAPER2, PAPER2),
            "danger": (CARD, RED, "#F6EAEA", "#D6C4C4"),
        }
        bg, fg, hover, border = style[kind]
        b = tk.Label(parent, text=text, bg=bg, fg=fg, font=F_S, padx=10, pady=4,
                     highlightthickness=1, highlightbackground=border, cursor="hand2")
        b.bind("<Button-1>", lambda e: cmd())
        b.bind("<Enter>", lambda e: b.configure(bg=hover) if b._enabled else None)
        b.bind("<Leave>", lambda e: b.configure(bg=bg) if b._enabled else None)
        b._enabled = True
        b._base = (bg, fg, border)
        return b

    def _action(self, idx: int, num: str, en: str, zh: str, buttons: list) -> list:
        if idx:
            tk.Frame(self.actions, bg=HAIR2, height=1).pack(fill="x")
        row = tk.Frame(self.actions, bg=PAPER, height=34)
        row.pack(fill="x")
        row.pack_propagate(False)
        tk.Label(row, text=num, bg=PAPER, fg=INK3, font=F_MONO_L, width=4).pack(side="left")
        tk.Label(row, text=en, bg=PAPER, fg=INK, font=F_MONO_S).pack(side="left")
        tk.Label(row, text=" " + zh, bg=PAPER, fg=INK2, font=F_S).pack(side="left")
        made = []
        for text, cmd, kind in reversed(buttons):
            b = self._btn(row, text, cmd, kind=kind)
            b.pack(side="right", padx=(6, 0) if made else 0)
            made.append(b)
        return made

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
        self.root.geometry(f"{W_EXP}x{H_EXP}+{max(20, sw - W_EXP - 36)}+{max(20, sh - H_EXP - 90)}")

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
        """无边框窗口偶尔拿不到键盘焦点，点一下时兜底抢回来。

        有模态框抓取时绝不能抢焦点 —— 否则会把主窗顶到最前，把对话框压到后面。
        """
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
            self.body.pack(fill="both", expand=True, padx=18, pady=(12, 12))
            self.root.geometry(f"{W_EXP}x{H_EXP}+{x}+{y}")
            self.collapsed = False
        else:
            self.body.pack_forget()
            self.root.geometry(f"{W_MIN}x{H_MIN}+{x}+{y}")
            self.collapsed = True

    def _toggle_topmost(self) -> None:
        cur = bool(self.root.attributes("-topmost"))
        self.root.attributes("-topmost", not cur)
        self.btn_pin.configure(fg=INK if not cur else INK3,
                               highlightbackground=HAIR if not cur else HAIR2)
        self.cfg["topmost"] = not cur
        self._save_cfg()

    def _quit(self) -> None:
        if self.busy and not Confirm(self.root, "任务进行中", ["当前仍有任务在跑。", "确定中断并退出？"],
                                     "退出").show():
            return
        self.cfg["geometry"] = self.root.geometry()
        self._save_cfg()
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

    def _save_cfg(self) -> None:
        self.cfg["scope"] = [str(p) for p in self.scope]
        self.cfg["out"] = self.var_out.get().strip()
        self.cfg["rules"] = self.var_rules.get().strip()
        try:
            CONFIG_PATH.write_text(json.dumps(self.cfg, ensure_ascii=False, indent=2),
                                   encoding="utf-8")
        except OSError:
            pass

    # ================= 范围选择 =================
    def _pick_scope(self) -> None:
        """系统原生多选文件夹窗口。"""
        from engine import picker
        top = bool(self.root.attributes("-topmost"))
        if top:
            self.root.attributes("-topmost", False)
        try:
            picked = picker.pick_folders(
                self.root.winfo_id(),
                "选择要处理的文件夹（按住 Ctrl 或 Shift 可多选）",
            )
        except Exception as exc:  # noqa: BLE001
            picked = None
            self._append("err", f"原生选择器异常：{type(exc).__name__}: {exc}")
        finally:
            if top:
                self.root.attributes("-topmost", True)
            try:
                self.root.lift()
                self.root.focus_force()
            except tk.TclError:
                pass

        if picked is None:
            self._append("warn", "原生选择器不可用，改用基准目录 + 自动收录")
            self._pick_scope_fallback()
            return
        if not picked:
            return
        self._apply_scope(picked)

    def _pick_scope_fallback(self) -> None:
        """兜底：选一个基准目录，自动收录其下所有含压缩包的文件夹。"""
        p = filedialog_dir(self.root, "选择基准目录（自动收录其中所有含压缩包的文件夹）")
        if not p:
            return
        found = scanmod.discover(p, self._depth())
        if not found:
            Confirm(self.root, "没有找到压缩包", [f"{p}", "", "这个目录下没有发现 .zip 文件。"],
                    "知道了", danger=False).show()
            return
        self._apply_scope([Path(it["path"]) for it in found])

    def _apply_scope(self, picked: list[Path]) -> None:
        seen: list[Path] = []
        for p in picked:
            p = Path(p)
            if p.is_dir() and p not in seen:
                seen.append(p)
        if not seen:
            return
        self.scope = seen
        self.units = []
        self.delete_cands = []
        self.cfg["base"] = str(seen[0].parent)
        if not self.var_out.get().strip():
            self.var_out.set(str(seen[0].parent / "输出"))
        self._refresh_scope_label()
        self._stats("")
        self._save_cfg()
        self._append("ok", f"范围已设定：{len(seen)} 个文件夹")

    def _open_pwd_menu(self) -> None:
        items = self.pwdbook.items()
        menu = tk.Menu(self.root, tearoff=0, font=F_S)
        if items:
            for it in items:
                menu.add_command(label=pwdb.mask(it["pwd"]),
                                 command=lambda p=it["pwd"]: self._use_pwd(p))
            menu.add_separator()
            sub = tk.Menu(menu, tearoff=0, font=F_S)
            for it in items:
                sub.add_command(label=pwdb.mask(it["pwd"]),
                                command=lambda c=it["cipher"]: self._forget_pwd(c))
            menu.add_cascade(label="删除某条", menu=sub)
            menu.add_command(label="清空全部记忆", command=self._clear_pwd)
        else:
            menu.add_command(label="（还没有记住密码）", state="disabled")
        menu.add_separator()
        menu.add_command(label="记住当前输入", command=self._remember_current)

        try:
            menu.tk_popup(self.pwd_pick.winfo_rootx() + 10,
                          self.pwd_pick.winfo_rooty() + 22)
        finally:
            menu.grab_release()

    def _use_pwd(self, pwd: str) -> None:
        self.var_pwd.set(pwd)
        self._append("mute", f"已填入记忆密码 {pwdb.mask(pwd)}")

    def _remember_current(self) -> None:
        pwd = self.var_pwd.get().strip()
        if not pwd:
            self._append("warn", "密码框是空的，没什么可记")
            return
        ok = self.pwdbook.remember(pwd)
        self._append("ok" if ok else "err", "已记住当前密码" if ok else "记住失败")

    def _forget_pwd(self, cipher: str) -> None:
        self.pwdbook.forget(cipher)
        self._append("mute", "已删除一条记忆")

    def _clear_pwd(self) -> None:
        self.pwdbook.clear()
        self._append("warn", "已清空全部密码记忆")

    def _toggle_pwd(self) -> None:
        hidden = self.e_pwd.cget("show") != ""
        self.e_pwd.configure(show="" if hidden else "•")
        self.pwd_toggle.configure(text="隐藏" if hidden else "显示", fg=INK2 if hidden else INK3)

    def _on_depth_change(self, *_args) -> None:
        v = self.var_depth.get()
        if v and not v.isdigit():
            self.var_depth.set("".join(ch for ch in v if ch.isdigit())[:2])

    def _commit_depth(self, _e=None) -> None:
        self.cfg["depth"] = self._depth()
        self.var_depth.set(str(self.cfg["depth"]))
        self._save_cfg()

    def _depth(self) -> int:
        try:
            n = int(self.var_depth.get())
        except (ValueError, AttributeError, tk.TclError):
            n = int(self.cfg.get("depth", 3))
        return max(1, min(n, 30))

    def _pick_out(self) -> None:
        p = filedialog_dir(self.root, "选择输出目录")
        if p:
            self.var_out.set(p)
            self._save_cfg()

    def _open_dir(self) -> None:
        p = self.var_out.get().strip()
        if p and Path(p).is_dir():
            os.startfile(p)  # noqa: S606
        elif p:
            Path(p).mkdir(parents=True, exist_ok=True)
            os.startfile(p)  # noqa: S606

    def _refresh_scope_label(self) -> None:
        if not self.scope:
            self.var_scope.set("未选择 · 点「选择范围」调出系统选择框，可 Ctrl / Shift 多选")
            return
        names = [p.name for p in self.scope]
        head = "、".join(names[:4]) + ("…" if len(names) > 4 else "")
        self.var_scope.set(f"{len(self.scope)} 个文件夹 · {head}")

    # ================= 任务 =================
    def _prepare(self) -> bool:
        if not self.scope:
            Confirm(self.root, "缺少范围", ["还没有选择扫描范围。", "请先点「选择范围」指定含压缩包的文件夹。"],
                    "知道了", danger=False).show()
            return False
        out = self.var_out.get().strip()
        if not out:
            out = str(self.scope[0].parent / "输出")
            self.var_out.set(out)
        for r in self.scope:
            try:
                Path(out).resolve().relative_to(r.resolve())
                if Path(out).resolve() == r.resolve():
                    Confirm(self.root, "目录冲突", ["输出目录不能等于扫描范围内的文件夹本身，",
                                              "否则解压结果会和源文件混在一起。"], "知道了",
                            danger=False).show()
                    return False
            except ValueError:
                pass
        return True

    def _start(self, label: str, fn, *args) -> None:
        if self.busy:
            return
        self.busy = True
        self._set_enabled(False)
        self.var_status.set(f"运行中 · {label}")
        self._set_dot(AMBER)
        self.pfrac = 0.0
        self._draw_bar()
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.log_seq = 0
        threading.Thread(target=self._worker, args=(label, fn, args), daemon=True).start()

    def _worker(self, label: str, fn, args) -> None:
        bridge = Bridge(self.q)
        t0 = time.time()
        try:
            fn(bridge, *args)
            self.q.put(("log", ("ok", f"{label} 完成 · {time.time() - t0:.1f}s")))
            self.q.put(("state", "ok"))
        except Exception as exc:  # noqa: BLE001
            self.q.put(("log", ("err", f"{label} 失败 · {type(exc).__name__}: {exc}")))
            self.q.put(("log", ("mute", traceback.format_exc(limit=3).strip())))
            self.q.put(("state", "err"))
        finally:
            self.q.put(("idle", None))

    def _poll(self) -> None:
        drained = 0
        try:
            while drained < 500:
                kind, payload = self.q.get_nowait()
                drained += 1
                if kind == "log":
                    self._append(payload[0], payload[1])
                elif kind == "prog":
                    done, total = payload
                    self.pfrac = (done / total) if total else 0.0
                    self._draw_bar()
                elif kind == "state":
                    self._set_dot(SIGNAL if payload == "ok" else RED)
                elif kind == "units":
                    self.units = payload
                    self._after_scan()
                elif kind == "extract_stats":
                    self._after_extract(payload)
                elif kind == "delete_cands":
                    self.delete_cands = payload
                    self._after_delete_dry(payload)
                elif kind == "delete_stats":
                    self._after_delete(payload)
                elif kind == "idle":
                    self.busy = False
                    self._set_enabled(True)
                    self.var_status.set("待机")
                    self._set_dot(INK3) if payload is None else None
        except queue.Empty:
            pass
        self.root.after(70, self._poll)

    def _set_enabled(self, on: bool) -> None:
        for b in (*self.b_scan, *self.b_ext_dry, *self.b_del_dry, self.b_scope,
                  self.b_out, self.b_open):
            b._enabled = on
            if on:
                bg, fg, border = b._base
                b.configure(fg=fg, bg=bg, highlightbackground=border, cursor="hand2")
            else:
                dim = HAIR2 if getattr(b, "_base", ("",))[0] == INK else "#F1F0EA"
                b.configure(bg=dim, fg=INK3, highlightbackground=HAIR2, cursor="arrow")
        for wid in (getattr(self, "e_depth", None), getattr(self, "e_pwd", None)):
            try:
                wid.configure(state="normal" if on else "disabled")
            except (AttributeError, tk.TclError):
                pass

    def _set_dot(self, color: str) -> None:
        self.dot.delete("all")
        self.dot.create_oval(2, 2, 8, 8, fill=color, outline="")

    def _draw_bar(self) -> None:
        try:
            self.pbar.delete("all")
            w = self.pbar.winfo_width() or 1
            if self.pfrac > 0:
                self.pbar.create_rectangle(0, 0, max(1, int(w * min(self.pfrac, 1.0))), 2,
                                           fill=INK, outline="")
        except tk.TclError:
            pass

    def _append(self, level: str, msg: str) -> None:
        self.log_seq += 1
        self.log.configure(state="normal")
        self.log.insert("end", f"{self.log_seq:03d} ", "mute")
        self.log.insert("end", msg + "\n", level)
        if int(self.log.index("end-1c").split(".")[0]) > 1500:
            self.log.delete("1.0", "300.0")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _stats(self, text: str) -> None:
        self.var_stats.set(text)

    # ================= 业务 =================
    def do_scan(self) -> None:
        if not self._prepare():
            return
        self._start("扫描", self._task_scan, [str(p) for p in self.scope],
                    self._depth(), self.var_pwd.get(),
                    self.cfg.get("layout", "flat"))

    def _task_scan(self, bridge: Bridge, roots: list[str], depth: int,
                   password: str = "", layout: str = "flat") -> None:
        if password:
            bridge.log("扫描时带上密码，可以校验它对不对", "mute")
        units, root_stats = scanmod.scan_roots(roots, depth, bridge, password or None, layout)
        self.q.put(("units", units))
        s = scanmod.summarize(units)
        report.write_csv(WORK / "reports" / "scan.csv", units)
        fmt = Counter(u.get("format", "?") for u in units)
        fmt_s = " ".join(f"{k.upper()}×{v}" for k, v in fmt.most_common())
        extra = f" · 待验证 {s['unverified']}" if s.get("unverified") else ""
        vol = f" · 分卷 {s['volumes']}" if s.get("volumes") else ""
        badp = f" · 密码错误 {s['bad_password']}" if s.get("bad_password") else ""
        bridge.log(f"合计 {s['total']} 个压缩包 · 可解压 {s['ok']}{extra}"
                   f" · 损坏 {s['review']}{vol}{badp} · 最深 {s['max_depth']} 层 · {fmt_s}",
                   "info")
        if s.get("bad_password"):
            bridge.log("密码不对：换一个密码再扫一次，或先看下面每项的 note", "err")
        empty = [r for r in root_stats if not r["found"]]
        for r in empty[:5]:
            bridge.log(f"  {r['label']}：{r['note']}", "warn")

    def _after_scan(self) -> None:
        s = scanmod.summarize(self.units)
        fmt = Counter(u.get("format", "?") for u in self.units)
        fmt_s = "/".join(f"{k.upper()}{v}" for k, v in fmt.most_common())
        self._stats(f"{s['total']} PKG · {s['ok']} OK · {fmt_s}")
        self._append("ok", f"可解压 {s['ok']} · 待验证 {s.get('unverified', 0)}"
                           f" · 密码错误 {s.get('bad_password', 0)}"
                           f" · 损坏 {s['review']} · 分卷 {s.get('volumes', 0)}")

    def do_extract(self, dry: bool, force: bool = False) -> None:
        if not self._prepare():
            return
        if not dry:
            s = scanmod.summarize(self.units) if self.units else {"ok": "?"}
            lines = [f"将解压 {s['ok']} 个压缩包到：",
                     self.var_out.get().strip() or str(self.scope[0].parent / "输出"), ""]
            if force:
                lines += ["重解模式：忽略已解压记录，", "已存在的内容会被包里的同名文件覆盖。"]
            elif self.cfg.get("layout", "flat") == "flat":
                lines.append("结果直接放进输出目录，同名文件会被覆盖。")
            else:
                lines.append("源文件夹全程只读，已存在的同名目录跳过。")
            if not Confirm(self.root, "重新解压" if force else "开始解压", lines,
                           "开始重解" if force else "开始解压").show():
                return
        self._last_pwd = self.var_pwd.get().strip()
        self._start("解压试运行" if dry else "解压", self._task_extract,
                    str(self.var_out.get().strip()), dry, self._depth(),
                    self.var_pwd.get(), force, self.cfg.get("layout", "flat"))

    def _task_extract(self, bridge: Bridge, out: str, dry: bool, depth: int,
                      password: str = "", force: bool = False,
                      layout: str = "flat") -> None:
        units = self.units
        if not units:
            bridge.log("尚未扫描，自动扫描一次", "mute")
            units, _ = scanmod.scan_roots([str(p) for p in self.scope], depth, bridge,
                                          password or None, layout)
            self.q.put(("units", units))
        if not dry:
            n = extmod.cleanup_tmp(out)
            if n:
                bridge.log(f"清理上次残留临时目录 {n} 个", "mute")
        items = extmod.plan(units, out)
        report.write_csv(WORK / "reports" / "extract_plan.csv", items)
        if password:
            bridge.log("已设置解压密码", "mute")
        stats = extmod.extract_all(units, out, bridge, self.manifest, dry=dry,
                                   password=password or None,
                                   flatten=bool(self.cfg.get("flatten", False)),
                                   force=force, layout=layout)
        self.q.put(("extract_stats", stats))

    def _after_extract(self, stats: dict) -> None:
        suffix = f" · 跳过已存在 {stats['skip_exists']}" if stats["skip_exists"] else ""
        stale = f" · 重解 {stats['stale']}" if stats.get("stale") else ""
        self._stats(f"OK {stats['done']} · FAIL {stats['fail']}{suffix}{stale}")
        if stats.get("done") and self._last_pwd:
            if self.pwdbook.remember(self._last_pwd):
                self._append("mute", f"密码 {pwdb.mask(self._last_pwd)} 已加入记忆")

    def do_delete(self, _dry: bool = True) -> None:
        if not self._prepare():
            return
        patterns = delmod.parse_rules(self.var_rules.get())
        if not patterns:
            Confirm(self.root, "规则为空", ["请先填写要删除的文件通配符。", "例如 *.tmp,*.bak"],
                    "知道了", danger=False).show()
            return
        self._start("删除试运行", self._task_delete_dry, [str(p) for p in self.scope], patterns,
                    delmod.parse_rules(self.cfg.get("keep", "")))

    def _task_delete_dry(self, bridge: Bridge, roots: list[str], patterns: list[str],
                         keep: list[str]) -> None:
        bridge.log(f"规则 {' '.join(patterns)}", "mute")
        cands = delmod.collect(roots, patterns, keep=keep, bridge=bridge)
        self.q.put(("delete_cands", cands))
        report.write_csv(WORK / "reports" / "delete_preview.csv", cands)
        bridge.log(f"命中 {len(cands)} 个文件 · {delmod.human(delmod.total_size(cands))}",
                   "ok" if cands else "mute")
        for c in cands[:24]:
            bridge.log(f"  {c['folder']}\\{c['name']}", "info")
        if len(cands) > 24:
            bridge.log(f"  其余 {len(cands) - 24} 个见 delete_preview.csv", "mute")

    def _after_delete_dry(self, cands: list[dict]) -> None:
        if cands:
            self._stats(f"CAND {len(cands)} · {delmod.human(delmod.total_size(cands))}")
            self._append("warn", "核对清单后按 03 执行，删除走回收站")
        else:
            self._stats("CAND 0")

    def do_delete_run(self) -> None:
        if not self.delete_cands:
            Confirm(self.root, "先试运行", ["删除前必须先跑一次试运行，", "确认清单无误后才能执行。"],
                    "知道了", danger=False).show()
            return
        n = len(self.delete_cands)
        size = delmod.human(delmod.total_size(self.delete_cands))
        preview = [f"{c['folder']}\\{c['name']}" for c in self.delete_cands[:6]]
        lines = [f"即将把 {n} 个文件（{size}）送入回收站：", ""] + preview
        if n > 6:
            lines.append(f"… 还有 {n - 6} 个")
        lines += ["", "删错可从回收站还原。"]
        if not Confirm(self.root, "确认删除", lines, "送入回收站", danger=True).show():
            return
        self._start("删除", self._task_delete, self.delete_cands)

    def _task_delete(self, bridge: Bridge, cands: list[dict]) -> None:
        stats = delmod.execute(cands, bridge, quarantine=WORK / "quarantine")
        self.q.put(("delete_stats", stats))

    def _after_delete(self, stats: dict) -> None:
        self.delete_cands = []
        self._stats(f"DEL {stats['ok']} · FAIL {stats['fail']}")
        self._append("ok", f"已回收 {delmod.human(stats['bytes'])}")

    def run(self) -> None:
        self.root.mainloop()


def filedialog_dir(parent, hint: str) -> str:
    from tkinter import filedialog
    top = bool(parent.attributes("-topmost"))
    if top:
        parent.attributes("-topmost", False)
    try:
        return filedialog.askdirectory(parent=parent, title=hint, mustexist=True) or ""
    finally:
        if top:
            parent.attributes("-topmost", True)


class Frame(tk.Toplevel):
    """莱茵风格的模态框基类。"""

    def __init__(self, parent, w: int, h: int):
        # 允许误传 App 对象：tk.Toplevel 只认控件，非控件会 AttributeError，
        # 而这种异常发生在按钮回调里会静默吞掉，表现为"按钮没反应"。
        owner = parent if hasattr(parent, "tk") else getattr(parent, "root", None)
        if owner is None or not hasattr(owner, "tk"):
            raise TypeError("Frame 需要一个 Tk 控件作为父窗口")
        super().__init__(owner)
        self._owner = owner
        self.result = None
        self.overrideredirect(True)
        self.configure(bg=HAIR)
        self.attributes("-topmost", True)
        self.geometry(f"{w}x{h}")
        sh = tk.Frame(self, bg=PAPER, highlightthickness=1, highlightbackground=HAIR)
        sh.pack(fill="both", expand=True)
        self.shell = sh
        self.bind("<Escape>", lambda e: self._done(None))

    def _center(self, parent=None, dy: int = 0) -> None:
        parent = parent if (parent is not None and hasattr(parent, "winfo_rootx")) else self._owner
        self.update_idletasks()
        w, h = self.winfo_width(), self.winfo_height()
        px, py = parent.winfo_rootx(), parent.winfo_rooty()
        pw, ph = parent.winfo_width(), parent.winfo_height()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        x = min(max(8, px + (pw - w) // 2), max(8, sw - w - 8))
        y = min(max(8, py + (ph - h) // 2 + dy), max(8, sh - h - 48))
        self.geometry(f"{w}x{h}+{x}+{y}")

    def _done(self, value) -> None:
        self.result = value
        try:
            if self.grab_current() == self:
                self.grab_release()
        except tk.TclError:
            pass
        try:
            self.destroy()
        except tk.TclError:
            pass

    def show(self):
        # overrideredirect 窗口必须等它真的可见，grab 才拿得到，否则 TclError 后
        # 模态失效、主窗照常接收点击，层叠就乱了。
        self.update_idletasks()
        self.deiconify()
        self.lift()
        try:
            self.attributes("-topmost", True)
        except tk.TclError:
            pass
        try:
            self.wait_visibility()
        except tk.TclError:
            pass
        try:
            self.grab_set()
        except tk.TclError:
            pass
        try:
            self.focus_force()
        except tk.TclError:
            pass
        self.wait_window(self)
        return self.result


class Confirm(Frame):
    def __init__(self, parent, title: str, lines: list[str], ok_text: str,
                 danger: bool = False):
        super().__init__(parent, 400, 232)
        body = tk.Frame(self.shell, bg=PAPER)
        body.pack(fill="both", expand=True, padx=20, pady=16)

        tk.Label(body, text="CONFIRM", bg=PAPER, fg=INK3, font=F_MONO_L).pack(anchor="w")
        tk.Label(body, text=title, bg=PAPER, fg=INK, font=F_H2).pack(anchor="w", pady=(2, 6))
        tk.Frame(body, bg=HAIR, height=1).pack(fill="x", pady=(0, 8))

        txt = tk.Text(body, bg=PAPER, fg=INK2, font=F_S, relief="flat", bd=0,
                      height=max(2, min(len(lines), 8)), wrap="word", highlightthickness=0)
        txt.pack(fill="both", expand=True)
        txt.insert("1.0", "\n".join(lines))
        txt.configure(state="disabled")

        row = tk.Frame(body, bg=PAPER)
        row.pack(fill="x", pady=(8, 0))
        b_ok = _mk_btn(row, ok_text, lambda: self._done(True), "danger" if danger else "solid")
        b_ok.pack(side="right")
        b_cancel = _mk_btn(row, "取消", lambda: self._done(None), "line")
        b_cancel.pack(side="right", padx=(0, 8))
        self._center(parent)
        self.bind("<Return>", lambda e: self._done(True))


def _mk_btn(parent, text: str, cmd, kind: str = "line") -> tk.Label:
    style = {
        "solid": (INK, PAPER, "#262626", INK),
        "line": (CARD, INK, PAPER2, HAIR),
        "ghost": (PAPER, INK2, PAPER2, PAPER2),
        "danger": (CARD, RED, "#F6EAEA", "#D6C4C4"),
    }
    bg, fg, hover, border = style[kind]
    b = tk.Label(parent, text=text, bg=bg, fg=fg, font=F_S, padx=12, pady=5,
                 highlightthickness=1, highlightbackground=border, cursor="hand2")
    b.bind("<Button-1>", lambda e: cmd())
    b.bind("<Enter>", lambda e: b.configure(bg=hover))
    b.bind("<Leave>", lambda e: b.configure(bg=bg))
    return b


def main() -> None:
    _dpi()
    if "--selftest" in sys.argv:
        a = App()
        a.root.after(1200, a.root.destroy)
        a.root.mainloop()
        print("selftest ok")
        return
    App().run()


if __name__ == "__main__":
    main()
