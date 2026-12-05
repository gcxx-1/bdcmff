"""清理模块面板：指定文件夹 + 指定文件名/类型，批量删除（送回收站）。

与解压完全独立：自己的范围、自己的规则、自己的结果统计，不共享任何状态。
"""

from __future__ import annotations

import tkinter as tk
from pathlib import Path

from engine import delete as delmod
from engine import report, scan as scanmod
from ui import theme as T

WORK = Path(__file__).resolve().parent.parent / "_work"
DEFAULT_RULES = "*.html\n*.url\n298.jpg"


class CleanPanel(tk.Frame):
    TITLE = "清理"
    SUB = "CLEAN"

    def __init__(self, parent, host):
        super().__init__(parent, bg=T.PAPER)
        self.host = host
        self.scope: list[Path] = []
        self.cands: list[dict] = []

        self.var_scope = tk.StringVar(value="")
        self.var_stats = tk.StringVar(value="")
        self.var_recursive = tk.BooleanVar(value=bool(host.cfg.get("clean_recursive", True)))

        self._build()
        self.scope = [Path(p) for p in host.cfg.get("clean_scope", []) if Path(p).is_dir()]
        self.refresh_scope()

    # ---------- 界面 ----------
    def _build(self) -> None:
        T.micro(self, "SCOPE", "清理范围")
        tk.Label(self, textvariable=self.var_scope, bg=T.PAPER, fg=T.INK2, font=T.F_BODY,
                 anchor="w", justify="left", wraplength=404).pack(fill="x", pady=(2, 0))
        row = tk.Frame(self, bg=T.PAPER)
        row.pack(fill="x", pady=(6, 0))
        self.b_scope = T.btn(row, "选择范围", self.pick_scope, "line")
        self.b_scope.pack(side="left")
        self.b_toggle = T.btn(row, "", self.toggle_recursive, "ghost")
        self.b_toggle.pack(side="left", padx=(10, 0))
        self._paint_toggle()

        T.micro(self, "PATTERN", "要删的文件（每行一个，可用 * 通配）", pady=(10, 3))
        pbox = T.box(self)
        self.txt = tk.Text(pbox, height=4, bg=T.CARD, fg=T.INK, relief="flat", bd=0,
                           font=T.F_MONO_S, insertbackground=T.INK, highlightthickness=0,
                           padx=8, pady=6, spacing3=1)
        self.txt.pack(fill="x")
        self.txt.insert("1.0", self.host.cfg.get("clean_rules") or DEFAULT_RULES)
        self.txt.bind("<FocusOut>", self._save_rules)

        tk.Label(self, text="例：*.html  *.url  *.lnk  298.jpg  001-010.jpg\n"
                            "支持区间（001-010），中文逗号分隔，不分大小写",
                 bg=T.PAPER, fg=T.INK3, font=T.F_S, anchor="w", justify="left",
                 wraplength=404).pack(fill="x", pady=(4, 0))

        T.hair(self, pady=(10, 0))

        self.acts = tk.Frame(self, bg=T.PAPER)
        self.acts.pack(fill="x")
        self.b_preview = T.action_row(self.acts, 0, "01", "PREVIEW", "统计",
                                      [("统计", self.do_preview, "solid")], sep=False)
        self.b_del = T.action_row(self.acts, 1, "02", "DELETE", "清理",
                                  [("清理", self.do_delete, "danger")])

        tk.Label(self, textvariable=self.var_stats, bg=T.PAPER, fg=T.INK3, font=T.F_MONO_L,
                 anchor="w").pack(fill="x", pady=(8, 0))

    def _paint_toggle(self) -> None:
        on = self.var_recursive.get()
        self.b_toggle.configure(text=("[X] 含子文件夹" if on else "[ ] 只当前层"))

    def toggle_recursive(self) -> None:
        self.var_recursive.set(not self.var_recursive.get())
        self._paint_toggle()
        self.host.cfg["clean_recursive"] = self.var_recursive.get()
        self.host.save_cfg()

    def _save_rules(self, _e=None) -> None:
        self.host.cfg["clean_rules"] = self.txt.get("1.0", "end").strip()
        self.host.save_cfg()

    def rules(self) -> list[str]:
        return delmod.parse_rules(self.txt.get("1.0", "end"))

    # ---------- 范围 ----------
    def refresh_scope(self) -> None:
        if not self.scope:
            self.var_scope.set("未选择 · 点「选择范围」指定要清理的文件夹（可多选）")
            return
        names = [p.name for p in self.scope]
        head = "、".join(names[:4]) + ("…" if len(names) > 4 else "")
        self.var_scope.set(f"{len(self.scope)} 个文件夹 · {head}")

    def pick_scope(self) -> None:
        picked = self.host.pick_folders("选择要清理的文件夹（可多选）")
        if picked is None:
            self.host.log("warn", "原生选择器不可用，改用单目录选择")
            p = self.host.pick_dir("选择要清理的基准目录")
            if not p:
                return
            picked = [Path(p)]
        elif not picked:
            return
        self.apply_scope(picked)

    def apply_scope(self, picked) -> None:
        seen: list[Path] = []
        for p in picked:
            p = Path(p)
            if p.is_dir() and p not in seen:
                seen.append(p)
        if not seen:
            return
        self.scope = seen
        self.cands = []
        self.host.cfg["clean_scope"] = [str(p) for p in seen]
        self.refresh_scope()
        self.var_stats.set("")
        self.host.save_cfg()
        self.host.log("ok", f"清理范围已设定：{len(seen)} 个文件夹")

    # ---------- 动作 ----------
    def _prepare(self) -> bool:
        if not self.scope:
            self.host.confirm("缺少范围",
                    ["还没有选择清理范围。", "请先点「选择范围」指定要清理的文件夹。"],
                    "知道了")
            return False
        if not self.rules():
            self.host.confirm("规则为空",
                    ["请先填写要删除的文件名或通配符。", "例如 *.html、298.jpg"],
                    "知道了")
            return False
        return True

    def do_preview(self) -> None:
        if not self._prepare():
            return
        roots = [str(p) for p in self.scope]
        patterns = self.rules()
        recursive = self.var_recursive.get()
        self._save_rules()
        self.host.run("统计", lambda br: self._work_preview(br, roots, patterns, recursive),
                      self._after_preview)

    def _work_preview(self, bridge, roots, patterns, recursive):
        bridge.log(f"规则：{'、'.join(patterns)}", "mute")
        bridge.log(f"范围：{len(roots)} 个文件夹 · {'含子文件夹' if recursive else '只当前层'}", "mute")
        cands = delmod.collect(roots, patterns, recursive=recursive, bridge=bridge)
        report.write_csv(WORK / "reports" / "clean_preview.csv", cands)
        bridge.log(f"命中 {len(cands)} 个文件 · {delmod.human(delmod.total_size(cands))}",
                   "ok" if cands else "mute")
        for g in delmod.group(cands)[:12]:
            bridge.log(f"  {g['name']}  ×{g['count']}  {delmod.human(g['bytes'])}", "info")
        return cands

    def _after_preview(self, cands) -> None:
        self.cands = cands
        if cands:
            self.var_stats.set(f"CAND {len(cands)} · {delmod.human(delmod.total_size(cands))}")
            self.host.log("warn", "核对清单后按「02 清理」，删除走回收站")
        else:
            self.var_stats.set("CAND 0")

    def do_delete(self) -> None:
        if not self.cands:
            self.host.confirm("先统计",
                    ["删除前先跑一次「01 统计」，", "确认清单无误后再清理。"], "知道了")
            return
        n = len(self.cands)
        size = delmod.human(delmod.total_size(self.cands))
        groups = delmod.group(self.cands)[:6]
        lines = [f"即将把 {n} 个文件（{size}）送入回收站：", ""]
        lines += [f"{g['name']}  ×{g['count']}" for g in groups]
        if len(groups) < len(delmod.group(self.cands)):
            lines.append("…")
        lines += ["", "删错可从回收站还原。"]
        if not self.host.confirm("确认清理", lines, "送入回收站", danger=True):
            return
        self.host.run("清理", lambda br: self._work_delete(br, self.cands), self._after_delete)

    def _work_delete(self, bridge, cands):
        return delmod.execute(cands, bridge, quarantine=WORK / "quarantine")

    def _after_delete(self, stats) -> None:
        self.cands = []
        self.var_stats.set(f"DEL {stats['ok']} · FAIL {stats['fail']}")
        self.host.log("ok", f"已回收 {delmod.human(stats['bytes'])}")

    # ---------- 状态 ----------
    def widgets(self) -> list:
        return [self.b_scope, self.b_toggle, *self.b_preview, *self.b_del]

    def set_enabled(self, on: bool) -> None:
        T.set_enabled(self.widgets(), on)
        try:
            self.txt.configure(state="normal" if on else "disabled")
        except tk.TclError:
            pass
