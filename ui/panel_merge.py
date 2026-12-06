"""合并模块：把多个文件夹汇总成若干新文件夹。

三条规则：
  1. 新文件夹默认叫「该组第一个来源文件夹的名字」；
  2. 可勾选「按父目录分组」——同父目录一组一个输出，于是能一次生成多个新文件夹；
  3. 可勾选「合并后删除来源」——文件搬走、空目录自动清掉，仍有残留的保留并告警。
"""

from __future__ import annotations

import tkinter as tk
from pathlib import Path

from engine import merge as mgmod
from engine import report
from ui import theme as T

WORK = Path(__file__).resolve().parent.parent / "_work"


class MergePanel(tk.Frame):
    TITLE = "合并"
    SUB = "MERGE"

    def __init__(self, parent, host):
        super().__init__(parent, bg=T.PAPER)
        self.host = host
        self.scope: list[Path] = []
        self.groups: list[dict] = []
        self.counts: dict[str, int] = {}

        self.var_stats = tk.StringVar(value="")
        self.var_out = tk.StringVar(value=host.cfg.get("merge_out", ""))
        self.var_rename = tk.BooleanVar(value=bool(host.cfg.get("merge_rename", False)))
        self.var_prefix = tk.StringVar(value=host.cfg.get("merge_prefix", "合并"))
        self.var_start = tk.StringVar(value=str(host.cfg.get("merge_start", 1)))
        self.var_digits = tk.StringVar(value=str(host.cfg.get("merge_digits", 3)))
        self.var_group = tk.BooleanVar(value=bool(host.cfg.get("merge_group", True)))
        self.var_purge = tk.BooleanVar(value=bool(host.cfg.get("merge_purge", True)))
        self.var_recursive = tk.BooleanVar(value=bool(host.cfg.get("merge_recursive", True)))
        self.var_preview = tk.StringVar(value="")

        self._build()
        self.scope = [Path(p) for p in host.cfg.get("merge_scope", []) if Path(p).is_dir()]
        self._refresh_list()
        self._paint()
        for v in (self.var_prefix, self.var_start, self.var_digits):
            v.trace_add("write", lambda *_: self._update_preview())
        self._update_preview()

    # ---------- 界面 ----------
    def _build(self) -> None:
        T.micro(self, "SCOPE", "来源文件夹（序号即合并顺序，预览后显示各自文件数）")
        lw = tk.Frame(self, bg=T.CARD, highlightthickness=1, highlightbackground=T.HAIR)
        lw.pack(fill="x", pady=(2, 0))
        self.lst = tk.Listbox(lw, height=4, bg=T.CARD, fg=T.INK, font=T.F_MONO_S,
                              relief="flat", bd=0, highlightthickness=0,
                              activestyle="none", exportselection=False, selectmode="browse",
                              selectbackground=T.PAPER2, selectforeground=T.INK)
        sb = tk.Scrollbar(lw, width=9, command=self.lst.yview, relief="flat", borderwidth=0,
                          troughcolor=T.CARD, bg=T.HAIR2, activebackground=T.HAIR)
        self.lst.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.lst.pack(side="left", fill="both", expand=True)

        row = tk.Frame(self, bg=T.PAPER)
        row.pack(fill="x", pady=(6, 0))
        self.b_scope = T.btn(row, "选择文件夹", self.pick_scope, "line")
        self.b_scope.pack(side="left")
        self.b_grab = T.btn(row, "抓取资源管理器", self.grab_explorer, "ghost")
        self.b_grab.pack(side="left", padx=(8, 0))
        self.b_remove = T.btn(row, "移除选中", self.remove_selected, "ghost")
        self.b_remove.pack(side="left", padx=(6, 0))

        row2 = tk.Frame(self, bg=T.PAPER)
        row2.pack(fill="x", pady=(6, 0))
        self.b_up = T.btn(row2, "↑ 上移", lambda: self.move(-1), "ghost")
        self.b_up.pack(side="left")
        self.b_down = T.btn(row2, "↓ 下移", lambda: self.move(1), "ghost")
        self.b_down.pack(side="left", padx=(6, 0))
        self.b_group = T.btn(row2, "", self.toggle_group, "ghost")
        self.b_group.pack(side="left", padx=(10, 0))

        T.micro(self, "RENAME", "重命名（可选，每组从头编号）", pady=(10, 3))
        r1 = tk.Frame(self, bg=T.PAPER)
        r1.pack(fill="x")
        self.b_rename = T.btn(r1, "", self.toggle_rename, "ghost")
        self.b_rename.pack(side="left")
        tk.Label(r1, text="前缀", bg=T.PAPER, fg=T.INK3, font=T.F_S).pack(side="left", padx=(10, 4))
        pbox = tk.Frame(r1, bg=T.CARD, highlightthickness=1, highlightbackground=T.HAIR)
        pbox.pack(side="left")
        self.e_prefix = tk.Entry(pbox, textvariable=self.var_prefix, width=10, relief="flat",
                                 bg=T.CARD, fg=T.INK, insertbackground=T.INK,
                                 font=T.F_MONO_S, bd=0)
        self.e_prefix.pack(padx=5, pady=3)
        tk.Label(r1, text="起始", bg=T.PAPER, fg=T.INK3, font=T.F_S).pack(side="left", padx=(10, 3))
        sbox = tk.Frame(r1, bg=T.CARD, highlightthickness=1, highlightbackground=T.HAIR)
        sbox.pack(side="left")
        self.e_start = tk.Entry(sbox, textvariable=self.var_start, width=4, justify="center",
                                relief="flat", bg=T.CARD, fg=T.INK, insertbackground=T.INK,
                                font=T.F_MONO_S, bd=0)
        self.e_start.pack(padx=4, pady=3)
        tk.Label(r1, text="位", bg=T.PAPER, fg=T.INK3, font=T.F_S).pack(side="left", padx=(6, 3))
        wbox = tk.Frame(r1, bg=T.CARD, highlightthickness=1, highlightbackground=T.HAIR)
        wbox.pack(side="left")
        self.e_digits = tk.Entry(wbox, textvariable=self.var_digits, width=2, justify="center",
                                 relief="flat", bg=T.CARD, fg=T.INK, insertbackground=T.INK,
                                 font=T.F_MONO_S, bd=0)
        self.e_digits.pack(padx=4, pady=3)

        tk.Label(self, textvariable=self.var_preview, bg=T.PAPER, fg=T.INK3, font=T.F_S,
                 anchor="w", justify="left", wraplength=404).pack(fill="x", pady=(5, 0))

        T.micro(self, "OUTPUT", "输出基准目录（新文件夹建在这里）", pady=(10, 3))
        obox = T.box(self)
        T.entry(obox, self.var_out)
        orow = tk.Frame(self, bg=T.PAPER)
        orow.pack(fill="x", pady=(6, 0))
        self.b_out = T.btn(orow, "选择目录", self.pick_out, "line")
        self.b_out.pack(side="left")
        self.b_open = T.btn(orow, "打开目录", self.open_dir, "ghost")
        self.b_open.pack(side="left", padx=(8, 0))
        self.b_purge = T.btn(orow, "", self.toggle_purge, "ghost")
        self.b_purge.pack(side="left", padx=(10, 0))

        T.hair(self, pady=(10, 0))

        self.acts = tk.Frame(self, bg=T.PAPER)
        self.acts.pack(fill="x")
        self.b_preview = T.action_row(self.acts, 0, "01", "PREVIEW", "预览",
                                      [("预览", self.do_preview, "solid")], sep=False)
        self.b_merge = T.action_row(self.acts, 1, "02", "MERGE", "合并",
                                    [("合并", self.do_merge, "line")])

        tk.Label(self, textvariable=self.var_stats, bg=T.PAPER, fg=T.INK3, font=T.F_MONO_L,
                 anchor="w").pack(fill="x", pady=(8, 0))

    # ---------- 开关 ----------
    def _paint(self) -> None:
        self.b_group.configure(text="[X] 按父目录分组" if self.var_group.get() else "[ ] 合成一个")
        self.b_purge.configure(text="[X] 合并后删来源" if self.var_purge.get() else "[ ] 保留来源")
        self.b_rename.configure(text="[X] 重新编号" if self.var_rename.get() else "[ ] 重新编号")

    def toggle_group(self) -> None:
        self.var_group.set(not self.var_group.get())
        self._paint(); self._save(); self._update_preview()

    def toggle_purge(self) -> None:
        self.var_purge.set(not self.var_purge.get())
        self._paint(); self._save()

    def toggle_rename(self) -> None:
        self.var_rename.set(not self.var_rename.get())
        self._paint(); self._save(); self._update_preview()

    def _save(self) -> None:
        c = self.host.cfg
        c["merge_scope"] = [str(p) for p in self.scope]
        c["merge_out"] = self.var_out.get().strip()
        c["merge_rename"] = self.var_rename.get()
        c["merge_prefix"] = self.var_prefix.get()
        c["merge_start"] = self._int(self.var_start, 1)
        c["merge_digits"] = self._int(self.var_digits, 3)
        c["merge_group"] = self.var_group.get()
        c["merge_purge"] = self.var_purge.get()
        c["merge_recursive"] = self.var_recursive.get()
        self.host.save_cfg()

    @staticmethod
    def _int(var, default: int) -> int:
        try:
            return max(0, int(var.get()))
        except (ValueError, tk.TclError):
            return default

    def _update_preview(self) -> None:
        if not self.var_rename.get():
            self.var_preview.set("不重命名：保留原文件名，同名加 _2。")
            return
        pre = self.var_prefix.get().strip() or "文件"
        start = self._int(self.var_start, 1)
        digits = max(1, min(self._int(self.var_digits, 3), 8))
        n = len(self.groups[0]["items"]) if self.groups else 0
        if n:
            self.var_preview.set(f"示例：{pre}{start:0{digits}d}.* … {pre}{start + n - 1:0{digits}d}.*"
                                 f"（每组各自从 {start} 开始）")
        else:
            self.var_preview.set(f"示例：{pre}{start:0{digits}d}.* …（先点 01 预览取数量）")

    # ---------- 范围 ----------
    def pick_scope(self) -> None:
        picked = self.host.pick_folders("按顺序选择要合并的文件夹（可多选）")
        if picked is None:
            p = self.host.pick_dir("选择要合并的文件夹")
            if not p:
                return
            picked = [Path(p)]
        elif not picked:
            return
        seen: list[Path] = []
        for p in picked:
            p = Path(p)
            if p.is_dir() and p not in seen:
                seen.append(p)
        if not seen:
            return
        self.scope = seen
        self.groups = []
        self.counts = {}
        # 输出基准目录默认与来源文件夹同目录
        self.var_out.set(str(seen[0].parent))
        self._refresh_list()
        self._save()
        self.host.log("ok", f"来源已设定：{len(seen)} 个文件夹（按列表顺序）")
        self.host.log("mute", f"输出基准目录：{self.var_out.get()}")

    def append_scope(self, paths, note: bool = True) -> int:
        """把外部给的文件夹追加进来源（去重）。"""
        added = 0
        for p in paths:
            p = Path(p)
            if p.is_file():
                p = p.parent
            if p.is_dir() and p not in self.scope:
                self.scope.append(p)
                added += 1
        if added:
            self.groups = []
            self.counts = {}
            if not self.var_out.get().strip():
                self.var_out.set(str(self.scope[0].parent))
            self._refresh_list()
            self._save()
            if note:
                self.host.log("ok", f"已加入 {added} 个文件夹（共 {len(self.scope)} 个）")
        return added

    def grab_explorer(self) -> None:
        from engine import explorer
        paths, why = explorer.selected_folders()
        if not paths:
            self.host.confirm("没取到文件夹", [why or "先在资源管理器里选中文件夹。"], "知道了")
            return
        n = self.append_scope(paths)
        if n == 0:
            self.host.log("warn", "这些文件夹已经在来源列表里了")
        else:
            self.host.log("mute", "来源：" + "、".join(p.name for p in paths[:4]))

    def remove_selected(self) -> None:
        sel = self.lst.curselection()
        if not sel or not self.scope:
            self.host.log("warn", "先在上面的列表里点一项，再移除")
            return
        i = min(sel[0], len(self.scope) - 1)
        name = self.scope[i].name
        del self.scope[i]
        self.groups = []
        self.counts = {}
        self._refresh_list()
        self._save()
        self.host.log("mute", f"已从来源移除：{name}（剩 {len(self.scope)} 个）")

    def _refresh_list(self) -> None:
        self.lst.delete(0, "end")
        for i, p in enumerate(self.scope, 1):
            n = self.counts.get(p.name)
            tail = f"  · {n} 个文件" if n else ""
            self.lst.insert("end", f"{i:>2}. {p.name}{tail}")
        if self.scope:
            self.var_stats.set(f"{len(self.scope)} SRC · {len(self.groups)} GROUP")

    def move(self, delta: int) -> None:
        if not self.scope:
            return
        sel = self.lst.curselection()
        i = sel[0] if sel else 0
        j = i + delta
        if not (0 <= j < len(self.scope)):
            return
        self.scope[i], self.scope[j] = self.scope[j], self.scope[i]
        self.groups = []
        self._refresh_list()
        self.lst.selection_set(j)
        self._save()
        self._update_preview()

    def pick_out(self) -> None:
        p = self.host.pick_dir("选择输出基准目录")
        if p:
            self.var_out.set(p)
            self._save()

    def open_dir(self) -> None:
        p = self.var_out.get().strip()
        if not p:
            return
        try:
            import os
            Path(p).mkdir(parents=True, exist_ok=True)
            os.startfile(p)  # noqa: S606
        except OSError as exc:
            self.host.log("err", f"打不开：{exc}")

    # ---------- 动作 ----------
    def _prepare(self) -> bool:
        if not self.scope:
            self.host.confirm("缺少来源", ["还没有选择来源文件夹。",
                                          "请先点「选择文件夹」指定要汇总的文件夹。"], "知道了")
            return False
        if not self.var_out.get().strip():
            self.host.confirm("缺少目标", ["请先指定输出基准目录。"], "知道了")
            return False
        return True

    def _params(self) -> dict:
        return {
            "roots": [str(p) for p in self.scope],
            "base": self.var_out.get().strip(),
            "by_parent": self.var_group.get(),
            "recursive": self.var_recursive.get(),
            "rename": self.var_rename.get(),
            "prefix": self.var_prefix.get().strip() or "文件",
            "start": self._int(self.var_start, 1),
            "digits": max(1, min(self._int(self.var_digits, 3), 8)),
        }

    def do_preview(self) -> None:
        if not self._prepare():
            return
        prm = self._params()
        self._save()
        self.host.run("预览", lambda br: self._work_preview(br, prm), self._after_preview)

    def _work_preview(self, bridge, prm):
        groups = mgmod.plan_groups(prm["roots"], prm["base"], prm["by_parent"])
        payload = []
        counts: dict[str, int] = {}
        total = 0
        for g in groups:
            files = mgmod.collect_files([str(r) for r in g["roots"]], prm["recursive"])
            items = mgmod.plan(files, g["target"], prm["rename"], prm["prefix"],
                               prm["start"], prm["digits"])
            for f in files:
                counts[f["folder"]] = counts.get(f["folder"], 0) + 1
            payload.append({"group": g, "files": files, "items": items})
            total += len(files)
            bridge.log(f"[{g['name']}] {len(g['roots'])} 个来源 · {len(files)} 个文件", "info")
            bridge.log(f"    → {g['target']}", "mute")
            if items:
                bridge.log(f"    {items[0]['original']} → {items[0]['name']}", "mute")
        report.write_csv(WORK / "reports" / "merge_plan.csv",
                         [it for p in payload for it in p["items"]])
        bridge.log(f"合计 {len(groups)} 个新文件夹 · {total} 个文件", "ok")
        return (payload, counts)

    def _after_preview(self, payload) -> None:
        groups, counts = payload
        self.groups = groups
        self.counts = counts
        self._refresh_list()
        self.var_stats.set(f"SRC {len(self.scope)} · GROUP {len(self.groups)} · "
                           f"FILES {sum(len(g['files']) for g in self.groups)}")
        self._update_preview()

    def do_merge(self) -> None:
        if not self._prepare():
            return
        prm = self._params()
        purge = self.var_purge.get()
        self._save()

        groups = mgmod.plan_groups(prm["roots"], prm["base"], prm["by_parent"])
        lines = [f"将生成 {len(groups)} 个新文件夹：", ""]
        for g in groups[:5]:
            lines.append(str(g["target"]))
        if len(groups) > 5:
            lines.append("…")
        if prm["rename"]:
            lines += ["", f"重命名为 {prm['prefix']}{prm['start']:0{prm['digits']}d}.扩展名 起。"]
        if purge:
            lines += ["", "合并后会把搬空的来源文件夹删掉。"]
        if not self.host.confirm("确认合并", lines, "开始合并", danger=purge):
            return
        self.host.run("合并", lambda br: self._work_merge(br, prm, purge), self._after_merge)

    def _work_merge(self, bridge, prm, purge):
        groups = mgmod.plan_groups(prm["roots"], prm["base"], prm["by_parent"])
        stats = {"groups": 0, "done": 0, "fail": 0, "bytes": 0, "removed": 0, "kept": 0}
        for g in groups:
            files = mgmod.collect_files([str(r) for r in g["roots"]], prm["recursive"])
            if not files:
                bridge.log(f"[{g['name']}] 没有文件，跳过", "warn")
                continue
            items = mgmod.plan(files, g["target"], prm["rename"], prm["prefix"],
                               prm["start"], prm["digits"])
            st = mgmod.execute(items, bridge, move=purge)
            stats["groups"] += 1
            stats["done"] += st["done"]
            stats["fail"] += st["fail"]
            stats["bytes"] += st["bytes"]
            bridge.log(f"[{g['name']}] {st['done']}/{st['total']} → {g['target']}", "ok")
            if purge:
                pr = mgmod.prune_empty([str(r) for r in g["roots"]],
                                       keep=[str(g["target"])], bridge=bridge)
                stats["removed"] += pr["removed"]
                stats["kept"] += len(pr["kept"])
        return stats

    def _after_merge(self, stats) -> None:
        self.groups = []
        self.counts = {}
        self._refresh_list()
        extra = f" · 清空目录 {stats['removed']}" if stats.get("removed") else ""
        kept = f" · 保留 {stats['kept']} 个（有残留）" if stats.get("kept") else ""
        self.var_stats.set(f"GROUP {stats['groups']} · OK {stats['done']} · "
                           f"FAIL {stats['fail']}{extra}{kept}")
        self.host.log("ok", f"已汇总 {stats['done']} 个文件 · "
                            f"{stats['bytes'] / 1048576:.1f} MB")

    # ---------- 启用态 ----------
    def widgets(self) -> list:
        return [self.b_scope, self.b_grab, self.b_remove, self.b_up, self.b_down,
                self.b_group, self.b_rename,
                self.b_out, self.b_open, self.b_purge, *self.b_preview, *self.b_merge]

    def set_enabled(self, on: bool) -> None:
        T.set_enabled(self.widgets(), on)
        for w in (self.e_prefix, self.e_start, self.e_digits):
            try:
                w.configure(state="normal" if on else "disabled")
            except tk.TclError:
                pass
        try:
            self.lst.configure(state="normal" if on else "disabled")
        except tk.TclError:
            pass
