"""合并模块：多个文件夹汇总到一个新目录，可选统一重编号。

重编号按"文件夹顺序 + 夹内自然序"连续递增，所以文件夹顺序必须可控 ——
面板里给了带序号的列表和上移/下移。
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
        self.files: list[dict] = []
        self.items: list[dict] = []

        self.var_stats = tk.StringVar(value="")
        self.var_out = tk.StringVar(value=host.cfg.get("merge_out", ""))
        self.var_rename = tk.BooleanVar(value=bool(host.cfg.get("merge_rename", False)))
        self.var_prefix = tk.StringVar(value=host.cfg.get("merge_prefix", "合并"))
        self.var_start = tk.StringVar(value=str(host.cfg.get("merge_start", 1)))
        self.var_digits = tk.StringVar(value=str(host.cfg.get("merge_digits", 3)))
        self.var_preview = tk.StringVar(value="")
        self.var_recursive = tk.BooleanVar(value=bool(host.cfg.get("merge_recursive", True)))

        self._build()
        self.scope = [Path(p) for p in host.cfg.get("merge_scope", []) if Path(p).is_dir()]
        self._refresh_list()
        self._paint_toggles()
        for v in (self.var_prefix, self.var_start, self.var_digits):
            v.trace_add("write", lambda *_: self._update_preview())
        self._update_preview()

    # ---------- 界面 ----------
    def _build(self) -> None:
        T.micro(self, "SCOPE", "来源文件夹（序号即合并顺序）")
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
        self.b_up = T.btn(row, "↑ 上移", lambda: self.move(-1), "ghost")
        self.b_up.pack(side="left", padx=(8, 0))
        self.b_down = T.btn(row, "↓ 下移", lambda: self.move(1), "ghost")
        self.b_down.pack(side="left", padx=(6, 0))
        self.b_rec = T.btn(row, "", self.toggle_recursive, "ghost")
        self.b_rec.pack(side="left", padx=(10, 0))

        T.micro(self, "RENAME", "重命名（可选，按下列顺序连续编号）", pady=(10, 3))
        r1 = tk.Frame(self, bg=T.PAPER)
        r1.pack(fill="x")
        self.b_rename = T.btn(r1, "", self.toggle_rename, "ghost")
        self.b_rename.pack(side="left")
        tk.Label(r1, text="前缀", bg=T.PAPER, fg=T.INK3, font=T.F_S).pack(side="left", padx=(10, 4))
        pbox = tk.Frame(r1, bg=T.CARD, highlightthickness=1, highlightbackground=T.HAIR)
        pbox.pack(side="left")
        self.e_prefix = tk.Entry(pbox, textvariable=self.var_prefix, width=12, relief="flat",
                                 bg=T.CARD, fg=T.INK, insertbackground=T.INK,
                                 font=T.F_MONO_S, bd=0)
        self.e_prefix.pack(padx=5, pady=3)

        r2 = tk.Frame(self, bg=T.PAPER)
        r2.pack(fill="x", pady=(6, 0))
        tk.Label(r2, text="起始编号", bg=T.PAPER, fg=T.INK3, font=T.F_S).pack(side="left", padx=(0, 4))
        sbox = tk.Frame(r2, bg=T.CARD, highlightthickness=1, highlightbackground=T.HAIR)
        sbox.pack(side="left")
        self.e_start = tk.Entry(sbox, textvariable=self.var_start, width=5, justify="center",
                                relief="flat", bg=T.CARD, fg=T.INK, insertbackground=T.INK,
                                font=T.F_MONO_S, bd=0)
        self.e_start.pack(padx=4, pady=3)
        tk.Label(r2, text="位数", bg=T.PAPER, fg=T.INK3, font=T.F_S).pack(side="left", padx=(10, 4))
        wbox = tk.Frame(r2, bg=T.CARD, highlightthickness=1, highlightbackground=T.HAIR)
        wbox.pack(side="left")
        self.e_digits = tk.Entry(wbox, textvariable=self.var_digits, width=2, justify="center",
                                 relief="flat", bg=T.CARD, fg=T.INK, insertbackground=T.INK,
                                 font=T.F_MONO_S, bd=0)
        self.e_digits.pack(padx=4, pady=3)
        tk.Label(r2, text="（如 1 起、3 位 → 001）", bg=T.PAPER, fg=T.INK3,
                 font=T.F_S).pack(side="left", padx=(6, 0))

        tk.Label(self, textvariable=self.var_preview, bg=T.PAPER, fg=T.INK3, font=T.F_S,
                 anchor="w", justify="left", wraplength=404).pack(fill="x", pady=(5, 0))

        T.micro(self, "OUTPUT", "目标文件夹", pady=(10, 3))
        obox = T.box(self)
        T.entry(obox, self.var_out)
        orow = tk.Frame(self, bg=T.PAPER)
        orow.pack(fill="x", pady=(6, 0))
        self.b_out = T.btn(orow, "选择目录", self.pick_out, "line")
        self.b_out.pack(side="left")
        self.b_open = T.btn(orow, "打开目录", self.open_dir, "ghost")
        self.b_open.pack(side="left", padx=(8, 0))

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
    def _paint_toggles(self) -> None:
        self.b_rename.configure(text="[X] 重新编号" if self.var_rename.get() else "[ ] 重新编号")
        self.b_rec.configure(text="[X] 含子文件夹" if self.var_recursive.get() else "[ ] 只当前层")

    def toggle_rename(self) -> None:
        self.var_rename.set(not self.var_rename.get())
        self._paint_toggles()
        self._save()
        self._update_preview()

    def toggle_recursive(self) -> None:
        self.var_recursive.set(not self.var_recursive.get())
        self._paint_toggles()
        self._save()

    def _save(self) -> None:
        c = self.host.cfg
        c["merge_scope"] = [str(p) for p in self.scope]
        c["merge_out"] = self.var_out.get().strip()
        c["merge_rename"] = self.var_rename.get()
        c["merge_prefix"] = self.var_prefix.get()
        c["merge_start"] = self._int(self.var_start, 1)
        c["merge_digits"] = self._int(self.var_digits, 3)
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
            self.var_preview.set("不重命名：保留原文件名；同名会自动加 _2 后缀。")
            return
        pre = self.var_prefix.get().strip() or "文件"
        start = self._int(self.var_start, 1)
        digits = max(1, min(self._int(self.var_digits, 3), 8))
        n = len(self.files)
        if n:
            last = start + n - 1
            self.var_preview.set(f"示例：{pre}{start:0{digits}d}.* … {pre}{last:0{digits}d}.*"
                                 f"（共 {n} 个，编号连续）")
        else:
            self.var_preview.set(f"示例：{pre}{start:0{digits}d}.* …（先点 01 预览取文件数）")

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
        self.files = []
        self._refresh_list()
        if not self.var_out.get().strip():
            self.var_out.set(str(seen[0].parent / "合并输出"))
        self._save()
        self.host.log("ok", f"合并来源已设定：{len(seen)} 个文件夹（按列表顺序）")

    def _refresh_list(self) -> None:
        self.lst.delete(0, "end")
        for i, p in enumerate(self.scope, 1):
            self.lst.insert("end", f"{i:>2}. {p.name}")
        self.var_stats.set(f"{len(self.scope)} SRC" if self.scope else "")

    def move(self, delta: int) -> None:
        if not self.scope:
            return
        sel = self.lst.curselection()
        i = sel[0] if sel else 0
        j = i + delta
        if not (0 <= j < len(self.scope)):
            return
        self.scope[i], self.scope[j] = self.scope[j], self.scope[i]
        self.files = []
        self._refresh_list()
        self.lst.selection_set(j)
        self._save()
        self._update_preview()

    def pick_out(self) -> None:
        p = self.host.pick_dir("选择合并后的目标文件夹")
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
        out = self.var_out.get().strip()
        if not out:
            self.host.confirm("缺少目标", ["请先指定目标文件夹。"], "知道了")
            return False
        bad = mgmod.check_target(out, self.scope)
        if bad:
            self.host.confirm("目录冲突", [bad, "", "换一个目标目录再试。"], "知道了")
            return False
        return True

    def do_preview(self) -> None:
        if not self._prepare():
            return
        # 所有 Tk 变量都在主线程取好，工作线程只碰普通值
        roots = [str(p) for p in self.scope]
        rec = self.var_recursive.get()
        out = self.var_out.get().strip()
        rename = self.var_rename.get()
        prefix = self.var_prefix.get().strip() or "文件"
        start = self._int(self.var_start, 1)
        digits = max(1, min(self._int(self.var_digits, 3), 8))
        self._save()
        self.host.run("预览",
                      lambda br: self._work_preview(br, roots, rec, out, rename,
                                                    prefix, start, digits),
                      self._after_preview)

    def _work_preview(self, bridge, roots, recursive, out, rename, prefix, start, digits):
        files = mgmod.collect_files(roots, recursive)
        counts: dict[str, int] = {}
        for f in files:
            counts[f["folder"]] = counts.get(f["folder"], 0) + 1
        for p in roots:
            bridge.log(f"  {Path(p).name}：{counts.get(Path(p).name, 0)} 个文件", "info")
        bridge.log(f"合计 {len(files)} 个文件 · "
                   f"{sum(f['size'] for f in files) / 1048576:.1f} MB", "ok")
        items = mgmod.plan(files, out, rename, prefix, start, digits)
        report.write_csv(WORK / "reports" / "merge_plan.csv", items)
        for it in items[:3]:
            bridge.log(f"  {it['original']} → {it['name']}", "mute")
        if len(items) > 3:
            bridge.log(f"  … 共 {len(items)} 条，明细见 merge_plan.csv", "mute")
        return (files, items)

    def _after_preview(self, payload) -> None:
        self.files, self.items = payload
        self.var_stats.set(f"SRC {len(self.scope)} · FILES {len(self.files)}")
        self._update_preview()

    def do_merge(self) -> None:
        if not self._prepare():
            return
        roots = [str(p) for p in self.scope]
        rec = self.var_recursive.get()
        out = self.var_out.get().strip()
        rename = self.var_rename.get()
        prefix = self.var_prefix.get().strip() or "文件"
        start = self._int(self.var_start, 1)
        digits = max(1, min(self._int(self.var_digits, 3), 8))
        self._save()

        files = self.files or mgmod.collect_files(roots, rec)
        items = mgmod.plan(files, out, rename, prefix, start, digits)
        lines = [f"将把 {len(items)} 个文件汇总到：", out, ""]
        if rename:
            lines.append(f"重命名为 {prefix}{start:0{digits}d}.扩展名 起，连续编号。")
            lines.append(f"顺序：{' → '.join(p.name for p in self.scope[:4])}"
                         + ("…" if len(self.scope) > 4 else ""))
        else:
            lines.append("保留原文件名，同名自动加 _2 后缀。")
        if Path(out).exists() and any(Path(out).iterdir()):
            lines.append("目标文件夹非空，同名文件会被覆盖。")
        if not self.host.confirm("确认合并", lines, "开始合并"):
            return
        self.host.run("合并", lambda br: self._work_merge(br, items), self._after_merge)

    def _work_merge(self, bridge, items):
        return mgmod.execute(items, bridge, move=False)

    def _after_merge(self, stats) -> None:
        self.var_stats.set(f"OK {stats['done']} · FAIL {stats['fail']}")
        self.host.log("ok", f"已汇总 {stats['done']} 个文件 · "
                            f"{stats['bytes'] / 1048576:.1f} MB")

    # ---------- 启用态 ----------
    def widgets(self) -> list:
        return [self.b_scope, self.b_up, self.b_down, self.b_rec, self.b_rename,
                self.b_out, self.b_open, *self.b_preview, *self.b_merge]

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
