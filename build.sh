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
else
    if [ ! -x "$PY" ]; then
        echo "[*] 创建构建环境..."
        python3 -m venv "$BUILD_VENV"
    fi
    "$BUILD_VENV/bin/pip" install -q --upgrade pyinstaller
fi

echo "[*] PyInstaller 版本: $("$PY" -m PyInstaller --version)"
"$PY" -m PyInstaller --clean --noconfirm qinghua.spec

echo ""
ls -lh dist/qinghua/qinghua; du -sh dist/qinghua
echo "[✓] 构建完成: dist/qinghua/qinghua"
