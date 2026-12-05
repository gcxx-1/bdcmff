"""模态对话框：莱茵风格确认框 + 原生目录选择封装。"""

from __future__ import annotations

import tkinter as tk

from .theme import (CARD, F_H2, F_MONO_L, F_S, HAIR, INK, INK2, INK3, PAPER,
                    btn)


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


def pick_folders(root: tk.Misc, title: str) -> list | None:
    """系统原生多选文件夹窗口。None = 不可用，[] = 取消。"""
    from engine import picker
    top = bool(root.attributes("-topmost"))
    if top:
        root.attributes("-topmost", False)
    try:
        picked = picker.pick_folders(root.winfo_id(), title)
    except Exception:  # noqa: BLE001
        picked = None
    finally:
        if top:
            root.attributes("-topmost", True)
        try:
            root.lift()
            root.focus_force()
        except tk.TclError:
            pass
    return picked


class Frame(tk.Toplevel):
    """无边框模态框基类。"""

    def __init__(self, parent, w: int, h: int):
        owner = parent if hasattr(parent, "tk") else getattr(parent, "root", None)
        if owner is None or not hasattr(owner, "tk"):
            raise TypeError("Frame 需要一个 Tk 控件作为父窗口")
        super().__init__(owner)
        self._owner = owner
        self.result = None
        self.overrideredirect(True)
        self.configure(bg=HAIR)
        try:
            self.attributes("-topmost", True)
        except tk.TclError:
            pass
        self.geometry(f"{w}x{h}")
        shell = tk.Frame(self, bg=PAPER, highlightthickness=1, highlightbackground=HAIR)
        shell.pack(fill="both", expand=True)
        self.shell = shell
        self.bind("<Escape>", lambda e: self._done(None))

    def fit(self, min_h: int = 150, max_h: int = 680) -> None:
        """按内容实际需要的高度撑开，避免固定高度把底部按钮挤掉。"""
        self.update_idletasks()
        w = self.winfo_width() or self.winfo_reqwidth()
        h = max(min_h, min(self.winfo_reqheight(), max_h))
        self.geometry(f"{w}x{h}")
        self.update_idletasks()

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

        # 按钮行先 pack 到最底部，保证永远可见；正文再吸收剩余高度。
        row = tk.Frame(body, bg=PAPER)
        row.pack(fill="x", side="bottom", pady=(10, 0))
        b_ok = btn(row, ok_text, lambda: self._done(True), "danger" if danger else "solid")
        b_ok.pack(side="right")
        b_cancel = btn(row, "取消", lambda: self._done(None), "line")
        b_cancel.pack(side="right", padx=(0, 8))

        txt = tk.Text(body, bg=PAPER, fg=INK2, font=F_S, relief="flat", bd=0,
                      height=min(max(len(lines), 2), 18), wrap="word", highlightthickness=0,
                      spacing1=1, spacing3=2)
        txt.pack(fill="both", expand=True)
        txt.insert("1.0", "\n".join(lines))
        txt.configure(state="disabled")

        self.fit()
        self._center(parent)
        self.bind("<Return>", lambda e: self._done(True))
