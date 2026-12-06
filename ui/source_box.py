"""来源文件夹选择框：三个模块共用的组件。

列表（支持 Ctrl / Shift 多选）+ 选择文件夹 / 抓取资源管理器 / 移除选中，
需要顺序的模块（合并）再加一行上移、下移。
"""

from __future__ import annotations

import tkinter as tk
from pathlib import Path

from engine import explorer
from ui import theme as T


class SourceBox(tk.Frame):
    def __init__(self, parent, host, zh: str = "来源文件夹", height: int = 3,
                 order: bool = False, on_change=None):
        super().__init__(parent, bg=T.PAPER)
        self.host = host
        self.zh = zh
        self.order = order
        self.on_change = on_change
        self.scope: list[Path] = []
        self.counts: dict[str, int] = {}

        T.micro(self, "SCOPE", zh)
        wrap = tk.Frame(self, bg=T.CARD, highlightthickness=1, highlightbackground=T.HAIR)
        wrap.pack(fill="x", pady=(2, 0))
        self.lst = tk.Listbox(wrap, height=height, bg=T.CARD, fg=T.INK, font=T.F_MONO_S,
                              relief="flat", bd=0, highlightthickness=0,
                              activestyle="none", exportselection=False,
                              selectmode="extended",
                              selectbackground=T.PAPER2, selectforeground=T.INK)
        sb = tk.Scrollbar(wrap, width=9, command=self.lst.yview, relief="flat", borderwidth=0,
                          troughcolor=T.CARD, bg=T.HAIR2, activebackground=T.HAIR)
        self.lst.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.lst.pack(side="left", fill="both", expand=True)

        row = tk.Frame(self, bg=T.PAPER)
        row.pack(fill="x", pady=(6, 0))
        self.b_pick = T.btn(row, "选择文件夹", self.pick, "line")
        self.b_pick.pack(side="left")
        self.b_grab = T.btn(row, "抓取资源管理器", self.grab, "ghost")
        self.b_grab.pack(side="left", padx=(8, 0))
        self.b_remove = T.btn(row, "移除选中", self.remove, "ghost")
        self.b_remove.pack(side="left", padx=(6, 0))

        self.row2 = None
        if order:
            self.row2 = tk.Frame(self, bg=T.PAPER)
            self.row2.pack(fill="x", pady=(6, 0))
            self.b_up = T.btn(self.row2, "↑ 上移", lambda: self.move(-1), "ghost")
            self.b_up.pack(side="left")
            self.b_down = T.btn(self.row2, "↓ 下移", lambda: self.move(1), "ghost")
            self.b_down.pack(side="left", padx=(6, 0))

    # ---------- 数据 ----------
    def set_scope(self, paths) -> None:
        seen: list[Path] = []
        for p in paths:
            p = Path(p)
            if p.is_file():
                p = p.parent
            if p.is_dir() and p not in seen:
                seen.append(p)
        self.scope = seen
        self.counts = {}
        self.refresh(notify=True)

    def append(self, paths, notify: bool = True) -> int:
        added = 0
        for p in paths:
            p = Path(p)
            if p.is_file():
                p = p.parent
            if p.is_dir() and p not in self.scope:
                self.scope.append(p)
                added += 1
        if added:
            self.refresh(notify=notify)
        return added

    def clear(self) -> None:
        self.scope = []
        self.counts = {}
        self.lst.delete(0, "end")
        if self.on_change:
            self.on_change()

    # ---------- 渲染 ----------
    def refresh(self, notify: bool = True) -> None:
        self.lst.delete(0, "end")
        for i, p in enumerate(self.scope, 1):
            n = self.counts.get(p.name)
            tail = f"  · {n} 个文件" if n else ""
            self.lst.insert("end", f"{i:>2}. {p.name}{tail}")
        if notify and self.on_change:
            self.on_change()

    def set_counts(self, counts: dict[str, int]) -> None:
        self.counts = counts
        self.refresh(notify=False)

    # ---------- 选择 ----------
    def pick(self) -> None:
        picked = self.host.pick_folders(f"选择{self.zh}（可 Ctrl / Shift 多选）")
        if picked is None:
            p = self.host.pick_dir(f"选择{self.zh}")
            if not p:
                return
            picked = [Path(p)]
        elif not picked:
            return
        before = len(self.scope)
        self.set_scope(list(self.scope) + [Path(p) for p in picked])
        self.host.log("ok", f"{self.zh}已设定：{len(self.scope)} 个"
                            f"（本次加入 {len(self.scope) - before}）")

    def grab(self) -> None:
        paths, why = explorer.selected_folders()
        if not paths:
            self.host.confirm("没取到文件夹",
                              [why or "先在资源管理器里选中文件夹。"], "知道了")
            return
        added = self.append(paths)
        if added:
            self.host.log("mute", "来自资源管理器：" + "、".join(p.name for p in paths[:4]))
        else:
            self.host.log("warn", "这些文件夹已经在列表里了")

    def remove(self) -> None:
        sel = self.lst.curselection()
        if not sel or not self.scope:
            self.host.log("warn", "先在上面的列表里点选一项（可多选）")
            return
        names = [self.scope[i].name for i in sel if i < len(self.scope)]
        for i in reversed(sorted(sel)):
            if i < len(self.scope):
                del self.scope[i]
        self.counts = {}
        self.refresh(notify=True)
        show = "、".join(names[:3]) + ("…" if len(names) > 3 else "")
        self.host.log("mute", f"已移除 {len(names)} 项：{show}；剩 {len(self.scope)} 个")

    def move(self, delta: int) -> None:
        if not self.scope:
            return
        sel = sorted(self.lst.curselection())
        if not sel:
            self.host.log("warn", "先在列表里点选要移动的项（可多选整块移动）")
            return
        if (delta < 0 and sel[0] == 0) or (delta > 0 and sel[-1] >= len(self.scope) - 1):
            return

        block = [self.scope[i] for i in sel]
        rest = [p for i, p in enumerate(self.scope) if i not in set(sel)]
        at = max(0, min(len(rest), sel[0] + delta))
        self.scope = rest[:at] + block + rest[at:]
        self.counts = {}
        self.refresh(notify=True)
        self.lst.selection_set(at, at + len(block) - 1)

    # ---------- 启用态 ----------
    def widgets(self) -> list:
        out = [self.b_pick, self.b_grab, self.b_remove]
        if self.order:
            out += [self.b_up, self.b_down]
        return out

    def set_enabled(self, on: bool) -> None:
        T.set_enabled(self.widgets(), on)
        try:
            self.lst.configure(state="normal" if on else "disabled")
        except tk.TclError:
            pass
