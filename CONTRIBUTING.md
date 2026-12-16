# 参与贡献

欢迎提 Issue 和 PR。这个项目定位很窄——**本地、离线、只做文件夹批处理**，功能建议请先对照这一点。

## 开发环境

- Windows 10/11，Python 3.10+
- 可选：[Bandizip](https://www.bandisoft.com/bandizip/)（测 7z / 分卷相关用例时需要）
- `pip install -r requirements-dev.txt`

## 约定

- `engine/` 不允许 `import tkinter`，保持纯逻辑，方便单测；
- 所有 Tk 调用只能在主线程。后台任务通过 `host.run(label, work, on_done)` 提交，
  `work(bridge)` 里不要读 `StringVar` / `BooleanVar`——先在主线程取值再传参；
- 面板不直接 `Confirm(...)` 或 `askdirectory`，一律走 `host.confirm / host.pick_folders / host.pick_dir`，
  这样测试可以整体替换这些方法；
- 破坏性操作（删除、覆盖、移动）必须先预览再确认，默认走回收站或保留来源。

## 提交前

```powershell
py tests/run_all.py
```

引擎测试不弹窗，几秒跑完；GUI 测试会真实开窗口。改了界面请顺手更新 `docs/screenshots/`。

## 改图标

```powershell
py tools/make_icon.py     # 重新生成 assets/icon.ico 与 png
```
