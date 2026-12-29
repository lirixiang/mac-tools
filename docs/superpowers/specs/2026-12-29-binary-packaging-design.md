# 打包为二进制 — 设计

## 意图

`qinghua` 目前依赖 git clone + venv + Python 安装。发布为独立可执行文件后，用户无需安装 Python 即可下载运行。

## 目标

- 本机构建：macOS 单文件可执行 `qinghua`，可脱离源码目录运行
- 跨平台发布：GitHub Actions 在打 tag 时构建 macOS (arm64/x86_64)、Linux x86_64、Windows x86_64 产物并附到 Release
- `install.sh` 优先下载预编译二进制，失败时回退到现有 Python 安装方式

## 非目标

- 不做自动更新
- 不改变 CLI 参数、输出和数据库 schema

## 约束

- 单文件、只用标准库（`sqlite3`、`argparse` 等），依赖只有 `SweetNothings.db`
- 本机 Python 为 3.15，PyInstaller 可能不支持；`build.sh` 会自动寻找 3.12/3.13 或通过 `uv` 创建临时 venv 构建
- PyInstaller 无法交叉编译 → 跨平台只能靠 CI

## 方案

- **PyInstaller `--onedir`**（选中）：成熟、最简单，依赖全打进去；不每次解压到临时目录，macOS 上启动 ~0.03s（onefile 每次 ~2.5s，因重复解压+临时目录内 dylib 校验）
- Nuitka：真原生编译、启动快，但构建耗时长、需要 C 编译器，对本小工具过重
- zipapp / shiv：仍依赖系统 Python，不符合无 Python 运行的目标

## 实现要点

1. `talk_art.py`：默认 `--db-name` 在冻结态（`getattr(sys, 'frozen', False)`）取 `sys._MEIPASS` 下的 `SweetNothings.db`，源码运行保持 `__file__` 同目录
2. 新增 `qinghua.spec` 或直接 `build.sh` 用 `--add-data` 内嵌 DB；产物输出到 `dist/`
3. 新增 `.github/workflows/release.yml`：`push` tag `v*` 触发，矩阵构建四个平台，上传 artifact 并创建 GitHub Release
4. `install.sh`：按 `uname -s` / `uname -m` 拼出 release 资产名，从 `https://github.com/lirixiang/mac-tools/releases/latest/download/<asset>` 下载到 `~/.local/bin/qinghua`，chmod +x；任何失败则回退原有 venv 安装
5. README 增加二进制安装说明
