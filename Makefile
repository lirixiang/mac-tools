.PHONY: help install dev-backend dev-frontend frontend-build serve serve-bg tunnel tunnel-bg up down stop build docker-build docker-up docker-down docker-logs status clean

PY   ?= .venv/bin/python
PORT ?= 8765
IMAGE ?= qinghua:latest

help: ## 显示帮助
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-16s\033[0m %s\n", $$1, $$2}'

# ─── 依赖 ───────────────────────────────────────────────

install: ## 安装依赖（Python + 前端）
	$(PY) -m pip install -e .
	cd src/frontend && npm install

frontend-build: ## 构建前端
	cd src/frontend && npm run build

# ─── 开发 ───────────────────────────────────────────────

dev-backend: ## 启动后端热重载（$(PORT)）
	$(PY) -m uvicorn src.backend.main:app --reload --port $(PORT)

dev-frontend: ## 启动前端热更新（Vite，自动代理 /api）
	cd src/frontend && npm run dev

# ─── 本地运行 ───────────────────────────────────────────

serve: ## 前台启动网页界面
	$(PY) -m src.cli.main serve

serve-bg: ## 后台启动网页界面
	@mkdir -p .run
	@$(PY) -m src.cli.main serve --no-open --port $(PORT) > .run/serve.log 2>&1 & echo $$! > .run/serve.pid
	@sleep 1
	@curl -sf http://127.0.0.1:$(PORT)/ >/dev/null && echo "✓ serve http://127.0.0.1:$(PORT)/" || { echo "✗ 启动失败，见 .run/serve.log"; exit 1; }

tunnel: ## 前台启动 Cloudflare Tunnel
	cloudflared tunnel --config cloudflared/config.yml run

tunnel-bg: ## 后台启动 Cloudflare Tunnel
	@mkdir -p .run
	@cloudflared tunnel --config cloudflared/config.yml run > .run/tunnel.log 2>&1 & echo $$! > .run/tunnel.pid
	@sleep 2
	@grep -q "Registered tunnel connection" .run/tunnel.log && echo "✓ tunnel https://qinghua.synovixlabs.com/" || { echo "✗ 隧道未注册，见 .run/tunnel.log"; exit 1; }

up: serve-bg tunnel-bg ## 后台启动服务 + 隧道

down: ## 停止后台服务和隧道
	@for f in .run/*.pid; do if [ -f "$$f" ]; then kill `cat "$$f"` 2>/dev/null || true; rm -f "$$f"; fi; done
	@echo "✓ stopped"

stop: down

# ─── 打包 ───────────────────────────────────────────────

build: ## 打包二进制（PyInstaller，输出 dist/qinghua）
	./build.sh

# ─── Docker ─────────────────────────────────────────────

docker-build: ## 构建 Docker 镜像
	docker build -t $(IMAGE) .

docker-up: ## 启动容器（app + tunnel）
	docker compose up -d --build

docker-down: ## 停止容器
	docker compose down

docker-logs: ## 查看容器日志
	docker compose logs --tail 100 -f

# ─── 工具 ───────────────────────────────────────────────

status: ## 查看服务状态
	@echo "=== Port $(PORT) ==="
	@lsof -nP -iTCP:$(PORT) -sTCP:LISTEN 2>/dev/null || echo "  (none)"
	@echo "=== Tunnel ==="
	@pgrep -fl "cloudflared tunnel" || echo "  (none)"
	@echo "=== Docker ==="
	@docker ps --filter name=qinghua --format "  {{.Names}}: {{.Status}}" 2>/dev/null || echo "  (none)"

clean: ## 清理构建缓存
	rm -rf build dist .run
	find src -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
