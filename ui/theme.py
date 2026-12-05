"""UI 基础：设计令牌与控件工厂（莱茵生命档案语言）。"""

from __future__ import annotations

import ctypes
import tkinter as tk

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

KINDS = {
    "solid": (INK, PAPER, "#262626", INK),
    "line": (CARD, INK, PAPER2, HAIR),
    "ghost": (PAPER, INK2, PAPER2, PAPER2),
    "danger": (CARD, RED, "#F6EAEA", "#D6C4C4"),
}


def dpi() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:  # noqa: BLE001
            pass


def btn(parent, text: str, cmd, kind: str = "line") -> tk.Label:
    """1px 描边按钮。带 _enabled/_base，供禁用态还原。"""
    bg, fg, hover, border = KINDS[kind]
    b = tk.Label(parent, text=text, bg=bg, fg=fg, font=F_S, padx=10, pady=4,
                 highlightthickness=1, highlightbackground=border, cursor="hand2")
    b.bind("<Button-1>", lambda e: cmd() if b._enabled else None)
    b.bind("<Enter>", lambda e: b.configure(bg=hover) if b._enabled else None)
    b.bind("<Leave>", lambda e: b.configure(bg=bg) if b._enabled else None)
    b._enabled = True
    b._base = (bg, fg, border)
    return b


def hair(parent, pady=(0, 0)) -> tk.Frame:
    f = tk.Frame(parent, bg=HAIR, height=1)
    f.pack(fill="x", pady=pady)
    return f


def micro(parent, en: str, zh: str = "", pady=(0, 0)) -> tk.Frame:
    wrap = tk.Frame(parent, bg=PAPER)
    wrap.pack(fill="x", pady=pady)
    tk.Label(wrap, text=en, bg=PAPER, fg=INK3, font=F_MONO_L).pack(side="left")
    if zh:
        tk.Label(wrap, text=" " + zh, bg=PAPER, fg=INK3, font=F_S).pack(side="left")
    return wrap


def box(parent):
    """输入框的 1px 外框容器。"""
    f = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=HAIR)
    f.pack(fill="x")
    return f


def entry(parent, var, show: str = "") -> tk.Entry:
    e = tk.Entry(parent, textvariable=var, relief="flat", bg=CARD, fg=INK,
                 insertbackground=INK, font=F_MONO_S, bd=0, show=show)
    e.pack(fill="x", padx=8, pady=5)
    return e


def action_row(parent, idx: int, num: str, en: str, zh: str, buttons: list,
               sep: bool = True) -> list:
    """档案式操作条：序号 + 英文 + 中文 + 右侧按钮组。"""
    if sep and idx:
        tk.Frame(parent, bg=HAIR2, height=1).pack(fill="x")
    row = tk.Frame(parent, bg=PAPER, height=34)
    row.pack(fill="x")
    row.pack_propagate(False)
    tk.Label(row, text=num, bg=PAPER, fg=INK3, font=F_MONO_L, width=4).pack(side="left")
    tk.Label(row, text=en, bg=PAPER, fg=INK, font=F_MONO_S).pack(side="left")
    tk.Label(row, text=" " + zh, bg=PAPER, fg=INK2, font=F_S).pack(side="left")
    made = []
    for text, cmd, kind in reversed(buttons):
        b = btn(row, text, cmd, kind=kind)
        b.pack(side="right", padx=(6, 0) if made else 0)
        made.append(b)
    return made


def set_enabled(widgets, on: bool) -> None:
    for b in widgets:
        if not hasattr(b, "_base"):
            continue
        b._enabled = on
        if on:
            bg, fg, border = b._base
            b.configure(fg=fg, bg=bg, highlightbackground=border, cursor="hand2")
        else:
            dim = HAIR2 if b._base[0] == INK else "#F1F0EA"
            b.configure(bg=dim, fg=INK3, highlightbackground=HAIR2, cursor="arrow")
