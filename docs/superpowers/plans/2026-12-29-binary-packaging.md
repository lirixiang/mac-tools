# 打包为二进制 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把 `qinghua` CLI 打成单文件二进制（内嵌 `SweetNothings.db`），并在打 tag 时由 GitHub Actions 自动构建多平台 Release 产物。

**Architecture:** PyInstaller `--onefile` + `qinghua.spec`（跨平台 spec 用 `os.pathsep` 处理 datas 分隔符）。`talk_art.py` 在冻结态从 `sys._MEIPASS` 取 DB。`build.sh` 负责本地构建，`.github/workflows/release.yml` 负责跨平台构建与发布，`install.sh` 优先下载二进制、失败回退 venv 安装。

**Tech Stack:** Python 标准库、PyInstaller、GitHub Actions、Bash

**Spec:** `docs/superpowers/specs/2026-12-29-binary-packaging-design.md`

## Global Constraints

- 运行时依赖：仅 Python 标准库 + `SweetNothings.db`（3.1MB）
- 不改 CLI 参数、输出格式、数据库 schema
- 二进制产物名 `qinghua`（Windows 为 `qinghua.exe`）
- Release 资产命名：`qinghua-macos-arm64`、`qinghua-macos-x86_64`、`qinghua-linux-x86_64`、`qinghua-windows-x86_64.exe`
- 安装脚本中的仓库地址：`https://github.com/lirixiang/mac-tools`

## Review Focus

- 从任意工作目录运行 `dist/qinghua --type=menu` 都能找到内嵌 DB（不依赖 cwd 或源码目录）
- `--db-name` 显式传入时仍以用户指定为准，不被内嵌 DB 覆盖
- macOS 双架构：arm64 机器上装 x86_64 包时 `uname -m` 返回 x86_64（Rosetta），用 `sysctl -in sysctl.proc_translated` 无法判断，按 `uname -m` 即可
- 下载失败 / 404 / 网络不通时 `install.sh` 必须回退到 venv 安装而不是中止
- Windows 上 PyInstaller `--add-data` 的分隔符是 `;`，通过 spec 中的 `os.pathsep` 规避

---

### Task 1: DB 路径解析支持冻结态

**Files:**
- Modify: `talk_art.py`（`parse_args` 附近新增 `default_db_path()` 并调用）
- Test: `tests/test_talk_art.py`（新建）

**Interfaces:**
- Produces: `default_db_path() -> str` — 模块级函数，冻结态返回 `os.path.join(sys._MEIPASS, 'SweetNothings.db')`，否则返回 `talk_art.py` 同目录下的 `SweetNothings.db`

- [ ] **Step 1: 写失败测试**

```python
import sys, os
import talk_art

def test_default_db_path_source(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert talk_art.default_db_path() == os.path.join(
        os.path.dirname(os.path.abspath(talk_art.__file__)), "SweetNothings.db")

def test_default_db_path_frozen(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert talk_art.default_db_path() == os.path.join(str(tmp_path), "SweetNothings.db")
```

- [ ] **Step 2: 运行确认失败**

Run: `python3 -m pytest tests/test_talk_art.py -v`
Expected: FAIL — `AttributeError: module 'talk_art' has no attribute 'default_db_path'`（若无 pytest 先 `pip install pytest` 或 `uv run --with pytest pytest`）

- [ ] **Step 3: 实现**

`talk_art.py` 顶部 `import sys`。新增 `default_db_path()`；`parse_args()` 中 `--db-name` 的 default 改为 `default_db_path()`。

- [ ] **Step 4: 运行确认通过**

Run: `python3 -m pytest tests/test_talk_art.py -v`
Expected: 2 passed

- [ ] **Step 5: 提交**

```bash
git add talk_art.py tests/test_talk_art.py
git commit -m "feat: 冻结态从 _MEIPASS 加载内嵌数据库"
```

---

### Task 2: PyInstaller spec 与本地构建脚本

**Files:**
- Create: `qinghua.spec`
- Create: `build.sh`（chmod +x）

**Interfaces:**
- Produces: `dist/qinghua`；构建入口 `./build.sh` 和 `pyinstaller --clean --noconfirm qinghua.spec`（CI 复用）

- [ ] **Step 1: `qinghua.spec`**

单文件 spec：`Analysis(['talk_art.py'], datas=[('SweetNothings.db', '.')])`，`EXE(..., name='qinghua', console=True)`，`excludes=['tkinter', 'pytest']`。`datas` 直接用元组，PyInstaller 自动处理各平台路径分隔符，无需手写 `os.pathsep`。

- [ ] **Step 2: `build.sh`**

```bash
#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
# 优先 uv 建临时构建 venv（指定 Python 3.12，PyInstaller 对新版支持滞后）
# 否则用 python3；安装 pyinstaller 后执行: pyinstaller --clean --noconfirm qinghua.spec
# 输出 dist/qinghua 并打印大小
```

- [ ] **Step 3: 构建并验证（从无关目录运行）**

Run: `./build.sh && cd /tmp && "$OLDPWD/dist/qinghua" --type=rand_nothings | head -3 && "$OLDPWD/dist/qinghua" --type=menu | head -3`
Expected: 输出情话和菜单，无 `unable to open database file`

- [ ] **Step 4: 验证 `--db-name` 显式覆盖**

Run: `"$PWD/dist/qinghua" --db-name /nonexistent.db --type=menu`
Expected: 报错（说明显式值生效）

- [ ] **Step 5: 提交**

```bash
git add qinghua.spec build.sh
git commit -m "feat: PyInstaller spec 与本地构建脚本"
```

---

### Task 3: GitHub Actions 发布工作流

**Files:**
- Create: `.github/workflows/release.yml`

**Interfaces:**
- 触发：`on: push: tags: ['v*']` + `workflow_dispatch`
- 产物上传到 `gh release create` 对应 tag 的 Release，资产名见 Global Constraints

- [ ] **Step 1: 写 workflow**

矩阵 4 项（`macos-14` → `macos-arm64`、`macos-13` → `macos-x86_64`、`ubuntu-22.04` → `linux-x86_64`、`windows-latest` → `windows-x86_64`）。步骤：`actions/checkout` → `actions/setup-python@v5` (3.12) → `pip install pyinstaller` → `pyinstaller --clean --noconfirm qinghua.spec` → 按平台重命名产物为 `qinghua-<platform>(.exe)` → `actions/upload-artifact`。末尾 job `release` 下载全部 artifact，用 `gh release create "$GITHUB_REF_NAME" --generate-notes files...`（`GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}`，`permissions: contents: write`）。

- [ ] **Step 2: 校验 YAML 语法**

Run: `python3 -c "import yaml,sys; yaml.safe_load(open('.github/workflows/release.yml'))"`（若缺 PyYAML 用 `uv run --with pyyaml python -c ...`）
Expected: 无输出，退出码 0

- [ ] **Step 3: 提交**

```bash
git add .github/workflows/release.yml
git commit -m "ci: 打 tag 时构建多平台二进制并发布 Release"
```

---

### Task 4: install.sh 优先使用二进制 + README

**Files:**
- Modify: `install.sh`
- Modify: `README.md`

**Interfaces:**
- `install.sh` 新增函数 `try_install_binary() -> 0/1`：按 `uname -s`/`uname -m` 映射资产名，`curl -fsSL --connect-timeout 10` 下载到 `~/.local/bin/qinghua` 临时文件，成功后 `mv` 并 `chmod +x`，任何失败返回 1

- [ ] **Step 1: 在 `install.sh` 检查依赖之后插入二进制安装分支**

macOS `arm64`→`macos-arm64`，`x86_64`→`macos-x86_64`；Linux `x86_64`→`linux-x86_64`；其他返回 1。成功则跳过 git/venv 流程，但仍执行后面的 PATH 与 alias 配置（镜像/脚本里 `$BIN_LINK` 始终指向 `~/.local/bin/qinghua`）。失败则 `warn` 并继续原有 Python 安装。`git`/`python3` 依赖检查移到二进制分支失败之后（或用 `command -v` 软检查）。

- [ ] **Step 2: 验证**

Run: `bash -n install.sh && echo OK`
Expected: `OK`
Run: `curl -sI -o /dev/null -w '%{http_code}\n' https://github.com/lirixiang/mac-tools/releases/latest/download/qinghua-macos-arm64`
Expected: 先记录当前状态（仓库尚无 Release 时 404，说明会走回退分支；这本身符合预期）

- [ ] **Step 3: README 更新**

「一键安装」一节补充：自动下载对应平台二进制，无 Release 时回退源码安装；说明支持的平台。

- [ ] **Step 4: 提交**

```bash
git add install.sh README.md
git commit -m "feat: 安装脚本优先下载二进制，失败回退源码安装"
```
