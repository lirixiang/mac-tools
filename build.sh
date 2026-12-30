#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

# ─── 本地打包 qinghua 单文件二进制 ───
# 用法: ./build.sh  → 输出 dist/qinghua/（onedir 目录）
# 依赖安装到 .build-venv（临时构建环境，不污染项目 venv）

BUILD_VENV=".build-venv"
PY="$BUILD_VENV/bin/python"

if command -v uv >/dev/null 2>&1; then
    if [ ! -x "$PY" ]; then
        echo "[*] 使用 uv 创建构建环境 (Python 3.12)..."
        uv venv --python 3.12 "$BUILD_VENV" >/dev/null 2>&1 || uv venv "$BUILD_VENV" >/dev/null 2>&1
    fi
    uv pip install --python "$PY" -q pyinstaller >/dev/null
    uv pip install --python "$PY" -q -e . >/dev/null 2>&1 || uv pip install --python "$PY" -q fastapi uvicorn >/dev/null
else
    if [ ! -x "$PY" ]; then
        echo "[*] 创建构建环境..."
        python3 -m venv "$BUILD_VENV"
    fi
    "$BUILD_VENV/bin/pip" install -q --upgrade pyinstaller
    "$BUILD_VENV/bin/pip" install -q -e . >/dev/null 2>&1 || "$BUILD_VENV/bin/pip" install -q fastapi uvicorn
fi

echo "[*] 构建前端 (src/frontend)..."
if command -v npm >/dev/null 2>&1; then
    (cd src/frontend && npm ci --no-audit --no-fund >/dev/null && npm run build)
else
    echo "[!] 未找到 npm，跳过前端构建"
    [ -f src/frontend/dist/index.html ] || { echo "[✗] 缺少 src/frontend/dist，请安装 Node.js 后重试"; exit 1; }
fi

echo "[*] PyInstaller 版本: $("$PY" -m PyInstaller --version)"
"$PY" -m PyInstaller --clean --noconfirm qinghua.spec

echo ""
ls -lh dist/qinghua/qinghua; du -sh dist/qinghua
echo "[✓] 构建完成: dist/qinghua/qinghua"
