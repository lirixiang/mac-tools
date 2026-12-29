# 💕 土味情话 CLI

1000+ 条土味情话，随叫随到。支持分类查询、关键词搜索、随机抽取。

## 一键安装

```bash
curl -sL https://raw.githubusercontent.com/lirixiang/mac-tools/master/install.sh | bash
```

自动下载对应平台的预编译二进制（macOS arm64 / x86_64、Linux x86_64、Windows x86_64），**无需安装 Python**。
没有可用 Release 或平台不支持时，自动回退到源码安装（需要 `git` 和 `python3`，脚本会处理虚拟环境和 PATH 配置）。

## 下载二进制

在 [Releases](https://github.com/lirixiang/mac-tools/releases) 页面下载对应平台的 `qinghua-*.tar.gz`（Windows 为 `.zip`），解压后把 `qinghua` 可执行文件（或目录）放进 PATH 即可。

## 本地打包

```bash
./build.sh          # 输出 dist/qinghua/（PyInstaller onedir，内嵌数据库；启动 ~0.03s）
```

跨平台打包由 GitHub Actions 完成：推送 `v*` tag 会自动构建并发布 Release。

## 使用方法

```bash
# 随机 20 条情话
qinghua rand

# 查看 80 个分类
qinghua menu

# 按关键词搜话术
qinghua talk 撩妹

# 搜土味情话
qinghua nothings 月亮

# 同时搜情话和话术
qinghua search 月亮

# 快捷方式
情话
```

## 手动安装

```bash
git clone https://github.com/lirixiang/mac-tools.git ~/.mac-tools
cd ~/.mac-tools
python3 -m venv .venv
.venv/bin/pip install -e .

# 添加到 PATH
export PATH="$HOME/.mac-tools/.venv/bin:$PATH"
```

## 数据

- `SweetNothings.db` — SQLite 数据库，包含 `nothings`（情话）和 `talk_art`（话术）两张表
- `resources/` — 原始数据备份（SQL、JSON）
