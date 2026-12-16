<p align="center">
  <img src="assets/icon-256.png" width="120" alt="Bdcmff">
</p>

<h1 align="center">Bdcmff · 批量整理台</h1>

<p align="center">
  一个常驻桌面的小面板，把「解压 · 清理 · 合并」三件重复活变成三次点击。<br>
  <sub>Windows 10/11 · Python 3.10+ · 本地运行，不联网、不上传</sub>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/license-MIT-0A0A0A" alt="license">
  <img src="https://img.shields.io/badge/python-3.10%2B-0A0A0A" alt="python">
  <img src="https://img.shields.io/badge/platform-Windows%2010%2F11-B8F23C" alt="platform">
</p>

---

## 它解决什么

手里有几十上百个文件夹，每个里面塞着分卷压缩包、网页快捷方式、残留的 `*.html`，或者需要按顺序拼成一份带编号的合集。
用资源管理器一个个点太慢，写脚本又怕删错——Bdcmff 把这三件事收进一个悬浮窗，**先预览、再确认、可回滚**。

| 模块 | 一句话 | 典型场景 |
|------|--------|---------|
| **解压 EXTRACT** | 递归找出所有压缩包并解到输出目录 | `003.7z.001…006` 分卷、带密码的 7z/rar/zip |
| **清理 CLEAN** | 按文件名 / 通配 / 区间批量删除多余文件 | 删掉 `*.html`、`*.url`、`298.jpg`、`001-010.jpg` |
| **合并 MERGE** | 多个文件夹汇总成一个，可选连续重编号 | 图片1-100 + 文字1-199 → `合集001…299` |

三个模块互相独立：各自的范围列表、各自的设置、各自的动作，互不影响。

## 界面

![解压](docs/screenshots/extract.png)
![清理](docs/screenshots/clean.png)
![合并](docs/screenshots/merge.png)

## 功能要点

**解压**
- 格式覆盖对齐 Bandizip：`zip 7z rar zipx tar gz tgz bz2 xz cab iso wim lzh alz egg arj` 等；
- 识别**分卷**（`xxx.7z.001`、`xxx.part1.rar`、`xxx.z01`）——只把第一卷当任务，其余视为部件；
- 支持**解压密码**，密码用 Windows DPAPI 加密后保存在本机，可在 `▾ 记忆` 里选用、删除、清空；
- 解出来的文件名与包内一致（不替换字符、不改大小写），目录结构原样保留；
- 同名覆盖前有确认，删掉结果后重跑会自动重新解压。

**清理**
- 规则一行一条，支持通配 `*.html`、精确 `298.jpg`、区间 `001-010.jpg`、省略星号 `.url`；
- 分隔符兼容中文逗号 `，`、顿号 `、`，不分大小写；
- 可切换「含子文件夹 / 只当前层」；
- 先按文件名归组统计（`298.jpg ×87`），确认后**送回收站**，删错可还原。

**合并**
- 来源列表带序号并支持多选，`↑ 上移 / ↓ 下移` 调整顺序——**顺序决定重编号**；
- 新文件夹默认取该组首个来源文件夹名，也可自定义，`↺ 默认` 一键还原；
- 可勾选「按父目录分组」，一次产出多个新文件夹；可勾选「合并后删来源」；
- 可选重命名：`前缀 + 零填充编号 + 原扩展名`（`自定义名称001.jpg …`）；
- 合并前先 `01 预览`，明细写入 `_work/reports/merge_plan.csv`。

**其他**
- 系统原生多选目录对话框（Ctrl / Shift 多选）；
- 「抓取资源管理器」：直接读取资源管理器当前选中的文件夹；
- 资源管理器右键菜单：「用 Bdcmff 合并 / 清理」；
- 始终置顶、可折叠成标题条。

## 下载使用

**普通用户（推荐）**：到 [Releases](../../releases) 下载 `Bdcmff.exe`，双击即可，无需安装 Python。

- 系统要求：Windows 10 / 11 64 位；
- 首次运行会在 exe 同目录生成 `config.json` 与 `_work/`（配置、日志、密码本）；
- exe 未做代码签名，SmartScreen 可能提示「未知发布者」，点「更多信息 → 仍要运行」；
- 解压 `.7z` / `.rar` / 分卷包仍需要本机安装 [Bandizip](https://www.bandisoft.com/bandizip/)（提供命令行 `bz.exe`）；
  纯 zip 与清理、合并功能不依赖它。

**从源码运行**：

```powershell
git clone https://github.com/gcxx-1/bdcmff.git
cd bdcmff
pip install -r requirements.txt
py app.py
```

或者双击 `start.bat`。需要 **Python 3.10+**（含 tkinter）。

**自己打包 exe**：

```powershell
pip install -r requirements-dev.txt
py tools/build_exe.py      # 产物 dist/Bdcmff.exe
```

## 使用

1. **解压**：`选择文件夹`（可多选）→ 设深度 → 填密码（如需要）→ `01 扫描` → `02 执行`。
   `重解` 会忽略「已解压」记录，把包内文件合并覆盖进已有目录。
2. **清理**：`选择文件夹` → 在规则框逐行填要删的文件 → `01 统计` → 核对分组 → `02 清理`。
3. **合并**：按想要的文件顺序选文件夹 → （可选）填新文件夹名 / 勾选重命名 → `01 预览` → `02 合并`。

> 所有「执行」类操作都会先弹出确认框列明范围与数量；删除走回收站，合并默认复制可关闭。

## 配置

配置保存在程序目录的 `config.json`（首次运行自动生成，已加入 `.gitignore`）。

| 键 | 说明 |
|----|------|
| `scope` / `out` / `depth` | 解压范围、输出目录、递归深度（1 = 只看当前文件夹） |
| `layout` | `flat`（不保留来源文件夹层）或 `folder`（按文件夹分层） |
| `flatten` | 是否剥掉包内唯一的顶层目录，默认 `false` |
| `clean_scope` / `clean_rules` / `clean_recursive` | 清理范围、规则、是否含子文件夹 |
| `merge_scope` / `merge_out` / `merge_name` | 合并来源（退出时清空）、输出基准目录、自定义文件夹名 |
| `merge_rename` / `merge_prefix` / `merge_start` / `merge_digits` | 重命名前缀、起始编号、位数 |
| `merge_group` / `merge_purge` | 按父目录分组、合并后删除来源 |
| `shell_menu` | 是否注册资源管理器右键菜单 |

移除右键菜单：`py app.py --unregister-shell`

## 目录结构

```
app.py                窗口外壳：标题栏、页签、日志、进度、宿主接口
engine/               业务层（纯 Python，不依赖 tkinter）
  scan.py             扫描压缩包、识别分卷、探测条目/编码
  extract.py          解压调度、逐条原名写盘、重解与台账
  bandizip.py         7z/rar/分卷后端（调用 bz.exe）
  formats.py          格式识别（魔数优先，后缀兜底）
  volumes.py          分卷命名解析
  delete.py           清理规则编译、候选收集、回收站
  merge.py            合并分组、重命名、执行与清理来源
  secrets.py          密码本（DPAPI 加密）
  picker.py           原生多选文件夹对话框（COM）
  shellmenu.py        资源管理器右键菜单
  explorer.py         读取资源管理器选中项
ui/                   界面层
  theme.py            设计令牌与控件工厂
  panel_extract.py    解压面板
  panel_clean.py      清理面板
  panel_merge.py      合并面板
  source_box.py       三模块共用的来源文件夹列表
  dialog.py           确认框与目录选择
docs/
  ARCHITECTURE.md     设计与踩坑记录（完整）
  screenshots/
assets/               图标
tests/                自动化测试（13 个脚本）
tools/make_icon.py    图标生成脚本
```

## 测试

```powershell
py tests/run_all.py             # 全部（13 个脚本）
py tests/run_all.py --engine-only   # 仅纯引擎用例，不弹窗、不依赖 Bandizip
py tests/run_all.py ruletest    # 单个
```

覆盖：规则匹配、分卷与密码、合并分组/命名/重命名、真实弹窗流程、来源框多选、退出清空等。
需要 Bandizip 的用例在未安装时会自动跳过。

## 说明与限制

- 仅支持 Windows：依赖 `bz.exe`、回收站、DPAPI、`Shell.Application`、注册表右键菜单；
- `pywin32` 只在「抓取资源管理器」用到，缺失时该按钮会提示，其余功能可用；
- 密码本用 DPAPI 加密，**只能在同一台机器的同一 Windows 账户下解密**；
- 删除一律进回收站，不直接抹除；合并默认复制，勾选「合并后删来源」才会移动并清理空目录。

## 许可

[MIT](LICENSE)
