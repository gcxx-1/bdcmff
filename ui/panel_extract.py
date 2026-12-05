"""解压模块面板：范围 / 输出 / 密码 / 扫描 / 解压。"""

from __future__ import annotations

import tkinter as tk
from pathlib import Path

from engine import extract as extmod
from engine import report, scan as scanmod
from ui import theme as T

WORK = Path(__file__).resolve().parent.parent / "_work"


class ExtractPanel(tk.Frame):
    TITLE = "解压"
    SUB = "EXTRACT"

    def __init__(self, parent, host):
        super().__init__(parent, bg=T.PAPER)
        self.host = host
        self.scope: list[Path] = []
        self.units: list[dict] = []
        self._last_pwd = ""

        self.var_scope = tk.StringVar(value="")
        self.var_out = tk.StringVar(value=host.cfg.get("out", ""))
        self.var_depth = tk.StringVar(value=str(host.cfg.get("depth", 3)))
        self.var_pwd = tk.StringVar(value="")
        self.var_stats = tk.StringVar(value="")

        self._build()
        self.scope = [Path(p) for p in host.cfg.get("scope", []) if Path(p).is_dir()]
        self.refresh_scope()
        self.var_depth.trace_add("write", self._on_depth_change)
        self._fill_pwd()

    # ---------- 界面 ----------
    def _build(self) -> None:
        T.micro(self, "SCOPE", "扫描范围")
        tk.Label(self, textvariable=self.var_scope, bg=T.PAPER, fg=T.INK2, font=T.F_BODY,
                 anchor="w", justify="left", wraplength=404).pack(fill="x", pady=(2, 0))

        row = tk.Frame(self, bg=T.PAPER)
        row.pack(fill="x", pady=(6, 0))
        self.b_scope = T.btn(row, "选择范围", self.pick_scope, "line")
        self.b_scope.pack(side="left")
        tk.Label(row, text="深度", bg=T.PAPER, fg=T.INK3, font=T.F_S).pack(side="left", padx=(12, 4))
        dbox = tk.Frame(row, bg=T.CARD, highlightthickness=1, highlightbackground=T.HAIR)
        dbox.pack(side="left")
        self.e_depth = tk.Entry(dbox, textvariable=self.var_depth, width=3, justify="center",
                                relief="flat", bg=T.CARD, fg=T.INK, insertbackground=T.INK,
                                font=T.F_MONO_S, bd=0)
        self.e_depth.pack(padx=5, pady=3)
        tk.Label(row, text="层", bg=T.PAPER, fg=T.INK3, font=T.F_S).pack(side="left", padx=(4, 0))
        self.e_depth.bind("<FocusOut>", self.commit_depth)
        self.e_depth.bind("<Return>", self.commit_depth)

        T.micro(self, "OUTPUT", "输出目录", pady=(10, 3))
        obox = T.box(self)
        T.entry(obox, self.var_out)
        row2 = tk.Frame(self, bg=T.PAPER)
        row2.pack(fill="x", pady=(6, 0))
        self.b_out = T.btn(row2, "更改目录", self.pick_out, "line")
        self.b_out.pack(side="left")
        self.b_open = T.btn(row2, "打开输出", self.open_dir, "ghost")
        self.b_open.pack(side="left", padx=(8, 0))

        T.micro(self, "PASSWORD", "解压密码（留空 = 无密码）", pady=(10, 3))
        pbox = T.box(self)
        self.e_pwd = tk.Entry(pbox, textvariable=self.var_pwd, show="•", relief="flat",
                              bg=T.CARD, fg=T.INK, insertbackground=T.INK,
                              font=T.F_MONO_S, bd=0)
        self.e_pwd.pack(side="left", fill="x", expand=True, padx=8, pady=5)
        self.b_pwd_mem = T.btn(pbox, "记忆 ▾", self.open_pwd_menu, "ghost")
        self.b_pwd_mem.pack(side="right", padx=(0, 4), pady=2)
        self.b_pwd_eye = T.btn(pbox, "显示", self.toggle_pwd, "ghost")
        self.b_pwd_eye.pack(side="right", padx=(0, 6), pady=2)

        T.hair(self, pady=(12, 0))

        self.acts = tk.Frame(self, bg=T.PAPER)
        self.acts.pack(fill="x")
        self.b_scan = T.action_row(self.acts, 0, "01", "SCAN", "扫描",
                                   [("扫描", self.do_scan, "solid")], sep=False)
        self.b_ext = T.action_row(self.acts, 1, "02", "EXTRACT", "解压",
                                  [("试运行", lambda: self.do_extract(True), "ghost"),
                                   ("执行", lambda: self.do_extract(False), "line"),
                                   ("重解", lambda: self.do_extract(False, True), "ghost")])

        tk.Label(self, textvariable=self.var_stats, bg=T.PAPER, fg=T.INK3, font=T.F_MONO_L,
                 anchor="w").pack(fill="x", pady=(8, 0))

    # ---------- 范围 ----------
    def refresh_scope(self) -> None:
        if not self.scope:
            self.var_scope.set("未选择 · 点「选择范围」调出系统选择框，可 Ctrl / Shift 多选")
            return
        names = [p.name for p in self.scope]
        head = "、".join(names[:4]) + ("…" if len(names) > 4 else "")
        self.var_scope.set(f"{len(self.scope)} 个文件夹 · {head}")

    def pick_scope(self) -> None:
        base = self.host.cfg.get("base") or (str(self.scope[0].parent) if self.scope else "")
        picked = self.host.pick_folders("选择要解压的文件夹（可多选）")
        if picked is None:
            self.host.log("warn", "原生选择器不可用，改用基准目录 + 自动收录")
            p = self.host.pick_dir("选择基准目录（自动收录其中含压缩包的文件夹）")
            if not p:
                return
            found = scanmod.discover(p, self._depth())
            if not found:
                self.host.log("err", f"{p} 下没找到压缩包")
                return
            picked = [Path(it["path"]) for it in found]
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
        self.units = []
        self.host.cfg["scope"] = [str(p) for p in seen]
        self.host.cfg["base"] = str(seen[0].parent)
        if not self.var_out.get().strip():
            self.var_out.set(str(seen[0].parent / "输出"))
            self.host.cfg["out"] = self.var_out.get()
        self.refresh_scope()
        self.var_stats.set("")
        self.host.save_cfg()
        self.host.log("ok", f"解压范围已设定：{len(seen)} 个文件夹")

    # ---------- 参数 ----------
    def _on_depth_change(self, *_a) -> None:
        v = self.var_depth.get()
        if v and not v.isdigit():
            self.var_depth.set("".join(ch for ch in v if ch.isdigit())[:2])

    def _depth(self) -> int:
        try:
            n = int(self.var_depth.get())
        except (ValueError, AttributeError, tk.TclError):
            n = int(self.host.cfg.get("depth", 3))
        return max(1, min(n, 30))

    def commit_depth(self, _e=None) -> None:
        self.host.cfg["depth"] = self._depth()
        self.var_depth.set(str(self.host.cfg["depth"]))
        self.host.save_cfg()

    def pick_out(self) -> None:
        p = self.host.pick_dir("选择输出目录")
        if p:
            self.var_out.set(p)
            self.host.cfg["out"] = p
            self.host.save_cfg()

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

    def _prepare(self) -> bool:
        if not self.scope:
            self.host.confirm("缺少范围",
                    ["还没有选择扫描范围。", "请先点「选择范围」指定含压缩包的文件夹。"],
                    "知道了")
            return False
        out = self.var_out.get().strip()
        if not out:
            out = str(self.scope[0].parent / "输出")
            self.var_out.set(out)
        for r in self.scope:
            try:
                if Path(out).resolve() == r.resolve():
                    self.host.confirm("目录冲突",
                            ["输出目录不能等于扫描范围内的文件夹本身。"], "知道了")
                    return False
            except (OSError, ValueError):
                pass
        return True

    # ---------- 密码 ----------
    def _fill_pwd(self) -> None:
        items = self.host.pwdbook.items()
        if items:
            self.var_pwd.set(items[0]["pwd"])

    def toggle_pwd(self) -> None:
        hidden = self.e_pwd.cget("show") != ""
        self.e_pwd.configure(show="" if hidden else "•")
        self.b_pwd_eye.configure(text="隐藏" if hidden else "显示")

    def open_pwd_menu(self) -> None:
        from engine import secrets as pwdb
        items = self.host.pwdbook.items()
        menu = tk.Menu(self.host.root, tearoff=0, font=T.F_S)
        if items:
            for it in items:
                menu.add_command(label=pwdb.mask(it["pwd"]),
                                 command=lambda p=it["pwd"]: self._use_pwd(p))
            menu.add_separator()
            sub = tk.Menu(menu, tearoff=0, font=T.F_S)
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
            menu.tk_popup(self.b_pwd_mem.winfo_rootx(),
                          self.b_pwd_mem.winfo_rooty() + 24)
        finally:
            menu.grab_release()

    def _use_pwd(self, pwd: str) -> None:
        from engine import secrets as pwdb
        self.var_pwd.set(pwd)
        self.host.log("mute", f"已填入记忆密码 {pwdb.mask(pwd)}")

    def _remember_current(self) -> None:
        pwd = self.var_pwd.get().strip()
        if not pwd:
            self.host.log("warn", "密码框是空的")
            return
        ok = self.host.pwdbook.remember(pwd)
        self.host.log("ok" if ok else "err", "已记住当前密码" if ok else "记住失败")

    def _forget_pwd(self, cipher: str) -> None:
        self.host.pwdbook.forget(cipher)
        self.host.log("mute", "已删除一条记忆")

    def _clear_pwd(self) -> None:
        self.host.pwdbook.clear()
        self.host.log("warn", "已清空全部密码记忆")

    # ---------- 动作 ----------
    def do_scan(self) -> None:
        if not self._prepare():
            return
        roots = [str(p) for p in self.scope]
        depth = self._depth()
        pwd = self.var_pwd.get()
        layout = self.host.cfg.get("layout", "flat")
        self.host.run("扫描", lambda br: self._work_scan(br, roots, depth, pwd, layout),
                      self._after_scan)

    def _work_scan(self, bridge, roots, depth, pwd, layout):
        if pwd:
            bridge.log("扫描时带上密码，可以顺便校验它对不对", "mute")
        units, _ = scanmod.scan_roots(roots, depth, bridge, pwd or None, layout)
        report.write_csv(WORK / "reports" / "scan.csv", units)
        s = scanmod.summarize(units)
        bridge.log(f"合计 {s['total']} 个压缩包 · 可解压 {s['ok']}"
                   f"{' · 待验证 ' + str(s['unverified']) if s.get('unverified') else ''}"
                   f"{' · 密码错误 ' + str(s['bad_password']) if s.get('bad_password') else ''}"
                   f" · 损坏 {s['review']}"
                   f"{' · 分卷 ' + str(s['volumes']) if s.get('volumes') else ''}"
                   f" · 最深 {s['max_depth']} 层", "info")
        return units

    def _after_scan(self, units) -> None:
        self.units = units
        s = scanmod.summarize(units)
        self.var_stats.set(f"{s['total']} PKG · {s['ok']} OK · 深度≤{self._depth()}")

    def do_extract(self, dry: bool, force: bool = False) -> None:
        if not self._prepare():
            return
        if not dry:
            n = sum(1 for u in self.units if u["status"] in ("ok", "unverified")) if self.units else 0
            lines = [f"将解压 {n or '?'} 个压缩包到：",
                     self.var_out.get().strip() or str(self.scope[0].parent / "输出"), ""]
            if force:
                lines += ["重解模式：忽略已解压记录，", "已存在的内容会被同名文件覆盖。"]
            elif self.host.cfg.get("layout", "flat") == "flat":
                lines.append("结果直接放进输出目录，同名文件会被覆盖。")
            else:
                lines.append("源文件夹只读，已存在的同名目录跳过。")
            if not self.host.confirm("重新解压" if force else "开始解压", lines,
                           "开始重解" if force else "开始解压"):
                return

        out = str(self.var_out.get().strip())
        depth = self._depth()
        pwd = self.var_pwd.get()
        units = self.units
        layout = self.host.cfg.get("layout", "flat")
        flatten = bool(self.host.cfg.get("flatten", False))
        self._last_pwd = pwd.strip()
        self.host.run("解压试运行" if dry else "解压",
                      lambda br: self._work_extract(br, units, out, dry, depth, pwd,
                                                    force, layout, flatten),
                      self._after_extract)

    def _work_extract(self, bridge, units, out, dry, depth, pwd, force, layout, flatten):
        scope = [str(p) for p in self.scope]
        if not units:
            bridge.log("尚未扫描，自动扫描一次", "mute")
            units, _ = scanmod.scan_roots(scope, depth, bridge, pwd or None, layout)
        if not dry:
            n = extmod.cleanup_tmp(out)
            if n:
                bridge.log(f"清理上次残留临时目录 {n} 个", "mute")
        if pwd:
            bridge.log("已设置解压密码", "mute")
        items = extmod.plan(units, out, force, layout)
        report.write_csv(WORK / "reports" / "extract_plan.csv", items)
        return extmod.extract_all(units, out, bridge, self.host.manifest, dry=dry,
                                  password=pwd or None, flatten=flatten,
                                  force=force, layout=layout)

    def _after_extract(self, stats) -> None:
        stale = f" · 重解 {stats['stale']}" if stats.get("stale") else ""
        skip = f" · 跳过 {stats['skip_exists']}" if stats["skip_exists"] else ""
        self.var_stats.set(f"OK {stats['done']} · FAIL {stats['fail']}{skip}{stale}")
        if stats.get("done") and self._last_pwd:
            if self.host.pwdbook.remember(self._last_pwd):
                from engine import secrets as pwdb
                self.host.log("mute", f"密码 {pwdb.mask(self._last_pwd)} 已加入记忆")

    # ---------- 状态 ----------
    def widgets(self) -> list:
        return [self.b_scope, self.b_out, self.b_open, self.b_pwd_mem, self.b_pwd_eye,
                *self.b_scan, *self.b_ext]

    def set_enabled(self, on: bool) -> None:
        T.set_enabled(self.widgets(), on)
        for wid in (self.e_depth, self.e_pwd):
            try:
                wid.configure(state="normal" if on else "disabled")
            except tk.TclError:
                pass
