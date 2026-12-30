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

### 本地网页界面

```bash
qinghua serve                 # 启动并自动打开浏览器 http://127.0.0.1:8765/
qinghua serve --port 9000     # 换端口
qinghua serve --listen 0.0.0.0  # 允许同一局域网的手机等设备访问
qinghua serve --no-open       # 不自动打开浏览器
```

网页里可以搜索情话和话术、随机抽 20 条、按分类浏览，点击结果即可复制。

## 手动安装

```bash
git clone https://github.com/lirixiang/mac-tools.git ~/.mac-tools
cd ~/.mac-tools
python3 -m venv .venv
.venv/bin/pip install -e .

# 添加到 PATH
export PATH="$HOME/.mac-tools/.venv/bin:$PATH"
```

## 项目结构

```
src/
  frontend/    # React + TypeScript + Vite 网页界面（构建产物在 src/frontend/dist）
  backend/     # FastAPI 接口与 SQLite 数据层
  cli/         # 命令行入口（argparse）及维护脚本
cloudflared/   # Cloudflare Tunnel 配置（credentials.json 不入库）
```

## 常用命令

```bash
make help          # 查看所有目标
make install       # 安装 Python / 前端依赖
make dev-backend   # 后端热重载（8765）
make dev-frontend  # 前端热更新（Vite）
make up            # 后台启动本地服务 + Cloudflare Tunnel
make down          # 停止
make build         # PyInstaller 打包
make docker-up     # Docker 方式运行 app + tunnel
```

## 通过 Cloudflare 暴露

本机直接运行（配置：`cloudflared/config.yml`）：

```bash
make up            # 等价于 serve + tunnel 后台启动
```

Docker 方式（配置：`cloudflared/config.docker.yml`，tunnel → app:8765）：

```bash
make docker-up
```

公网地址：<https://qinghua.synovixlabs.com/>

## 开发

```bash
# 后端（http://127.0.0.1:8765）
uv run uvicorn src.backend.main:app --reload --port 8765

# 前端热更新（/api 代理到 8765）
cd src/frontend && npm install && npm run dev

# 前端生产构建
cd src/frontend && npm run build
```

## 数据

- `SweetNothings.db` — SQLite 数据库，包含 `nothings`（情话）和 `talk_art`（话术）两张表
- `resources/` — 原始数据备份（SQL、JSON）
