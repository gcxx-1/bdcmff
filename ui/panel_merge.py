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
from ui.source_box import SourceBox

WORK = Path(__file__).resolve().parent.parent / "_work"


class MergePanel(tk.Frame):
    TITLE = "合并"
    SUB = "MERGE"

    def __init__(self, parent, host):
        super().__init__(parent, bg=T.PAPER)
        self.host = host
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
        self.var_name = tk.StringVar(value=host.cfg.get("merge_name", ""))
        self._name_auto = not bool(host.cfg.get("merge_name", ""))
        self._suppress = 0

        self._build()
        self.src.set_scope([Path(p) for p in host.cfg.get("merge_scope", []) if Path(p).is_dir()])
        self._paint()
        for v in (self.var_prefix, self.var_start, self.var_digits):
            v.trace_add("write", lambda *_: self._update_preview())
        self.var_name.trace_add("write", self._on_name_edit)
        self._name_hint()
        self._update_preview()

    # ---------- 界面 ----------
    def _build(self) -> None:
        self.src = SourceBox(self, self.host, "来源文件夹", height=3, order=True,
                             on_change=self._scope_changed)
        self.src.pack(fill="x")

        self.b_group = T.btn(self.src.row2, "", self.toggle_group, "ghost")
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

        nrow = tk.Frame(self, bg=T.PAPER)
        nrow.pack(fill="x", pady=(6, 0))
        tk.Label(nrow, text="新文件夹名", bg=T.PAPER, fg=T.INK3,
                 font=T.F_S).pack(side="left", padx=(0, 6))
        nbox = tk.Frame(nrow, bg=T.CARD, highlightthickness=1, highlightbackground=T.HAIR)
        nbox.pack(side="left")
        self.e_name = tk.Entry(nbox, textvariable=self.var_name, width=12, relief="flat",
                               bg=T.CARD, fg=T.INK, insertbackground=T.INK,
                               font=T.F_MONO_S, bd=0)
        self.e_name.pack(padx=6, pady=3)
        self.b_name_def = T.btn(nrow, "↺ 默认", self.reset_name, "ghost")
        self.b_name_def.pack(side="left", padx=(8, 0))
        self.lab_name_hint = tk.Label(nrow, text="", bg=T.PAPER, fg=T.INK3, font=T.F_S)
        self.lab_name_hint.pack(side="left", padx=(6, 0))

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
        self._paint(); self._save(); self._update_preview(); self._name_hint()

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
        c["merge_name"] = "" if self._name_auto else self.var_name.get()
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
    @property
    def scope(self) -> list[Path]:
        return self.src.scope

    def _scope_changed(self) -> None:
        """来源一变，分组失效；输出基准目录始终跟随首个来源所在目录。"""
        self.groups = []
        self.counts = {}
        if self.scope:
            self.var_out.set(str(self.scope[0].parent))
            if self._name_auto:
                self._set_name(self.scope[0].name, auto=True)
        else:
            if self._name_auto:
                self._set_name("", auto=True)
        self.host.cfg["merge_scope"] = [str(p) for p in self.scope]
        self._save()
        self._sync_stats()
        self._update_preview()
        self._name_hint()

    def _name_hint(self) -> None:
        n = 1
        if self.var_group.get() and self.scope:
            n = len({str(p.parent).lower() for p in self.scope})
        if n > 1:
            self.lab_name_hint.configure(text=f"（分 {n} 组，按首夹命名）")
            try:
                self.e_name.configure(state="disabled")
            except tk.TclError:
                pass
        else:
            self.lab_name_hint.configure(text="（默认取首夹名）")
            try:
                self.e_name.configure(state="normal")
            except tk.TclError:
                pass

    def _sync_stats(self) -> None:
        if self.scope:
            self.var_stats.set(f"{len(self.scope)} SRC · {len(self.groups)} GROUP")
        else:
            self.var_stats.set("")

    def _set_name(self, text: str, auto: bool) -> None:
        self._suppress = getattr(self, "_suppress", 0) + 1
        try:
            self.var_name.set(text)
        finally:
            self._suppress -= 1
        self._name_auto = auto

    def reset_name(self) -> None:
        """还原成「首个来源文件夹名」。"""
        if self.scope:
            self._set_name(self.scope[0].name, auto=True)
        else:
            self._set_name("", auto=True)
        self.host.log("mute", f"新文件夹名已还原：{self.var_name.get() or '（默认）'}")

    def _on_name_edit(self, *_a) -> None:
        if getattr(self, "_suppress", 0):
            return
        self._name_auto = False          # 用户手动改过，不再自动跟随首夹
        self.host.cfg["merge_name"] = self.var_name.get()
        self.host.save_cfg()

    def output_name(self) -> str:
        return mgmod.safe_name(self.var_name.get(),
                               self.scope[0].name if self.scope else "合并")

    def append_scope(self, paths, note: bool = True) -> int:
        return self.src.append(paths, note)

    def apply_scope(self, picked) -> None:
        self.src.set_scope(picked)

    def move(self, delta: int) -> None:
        self.src.move(delta)

    def set_counts(self, counts: dict[str, int]) -> None:
        self.src.set_counts(counts)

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
            "name": self.output_name(),
        }

    def do_preview(self) -> None:
        if not self._prepare():
            return
        prm = self._params()
        self._save()
        self.host.run("预览", lambda br: self._work_preview(br, prm), self._after_preview)

    def _work_preview(self, bridge, prm):
        groups = mgmod.plan_groups(prm["roots"], prm["base"], prm["by_parent"],
                                   prm.get("name"))
        payload: list[dict] = []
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
        self.src.set_counts(counts)      # 只刷新显示，不触发 on_change
        self.var_stats.set(f"SRC {len(self.scope)} · GROUP {len(self.groups)} · "
                           f"FILES {sum(len(g['files']) for g in self.groups)}")
        self._update_preview()

    def do_merge(self) -> None:
        if not self._prepare():
            return
        prm = self._params()
        purge = self.var_purge.get()
        self._save()

        groups = mgmod.plan_groups(prm["roots"], prm["base"], prm["by_parent"],
                                   prm.get("name"))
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
        groups = mgmod.plan_groups(prm["roots"], prm["base"], prm["by_parent"],
                                   prm.get("name"))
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
        self.src.refresh()
        extra = f" · 清空目录 {stats['removed']}" if stats.get("removed") else ""
        kept = f" · 保留 {stats['kept']} 个（有残留）" if stats.get("kept") else ""
        self.var_stats.set(f"GROUP {stats['groups']} · OK {stats['done']} · "
                           f"FAIL {stats['fail']}{extra}{kept}")
        self.host.log("ok", f"已汇总 {stats['done']} 个文件 · "
                            f"{stats['bytes'] / 1048576:.1f} MB")

    # ---------- 启用态 ----------
    def widgets(self) -> list:
        return [self.b_group, self.b_name_def, self.b_rename,
                self.b_out, self.b_open, self.b_purge, *self.b_preview, *self.b_merge]

    def set_enabled(self, on: bool) -> None:
        T.set_enabled(self.widgets(), on)
        self.src.set_enabled(on)
        for w in (self.e_prefix, self.e_start, self.e_digits, self.e_name):
            try:
                w.configure(state="normal" if on else "disabled")
            except tk.TclError:
                pass

