#!/bin/bash
# 本地开发联调：同时启动 API（默认 8765）与 Vue 开发服务器（默认 5173，自动代理 /api 到 API）。
# 若 8765 已被占用可换端口：API_PORT=8780 WEB_PORT=5174 ./scripts/dev.sh
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
API_PORT="${API_PORT:-8765}"
WEB_PORT="${WEB_PORT:-5173}"
PY="$ROOT/.venv/bin/python"

if [ ! -x "$PY" ]; then
  echo "缺少 Python 虚拟环境：请先运行 python3 -m venv .venv && .venv/bin/python -m pip install -r requirements-dev.txt" >&2
  exit 1
fi
if [ ! -d "$ROOT/clients/web/node_modules" ]; then
  echo "缺少前端依赖：请先运行 cd clients/web && npm install" >&2
  exit 1
fi
if lsof -nP -iTCP:"$API_PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "端口 $API_PORT 已被占用；请先停止占用进程，或换端口运行：API_PORT=8780 WEB_PORT=5174 ./scripts/dev.sh" >&2
  exit 1
fi
if lsof -nP -iTCP:"$WEB_PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "端口 $WEB_PORT 已被占用；请换端口运行：WEB_PORT=5174 ./scripts/dev.sh" >&2
  exit 1
fi

echo "[dev] API  -> http://127.0.0.1:${API_PORT}（接口文档 /docs）"
echo "[dev] Web  -> http://127.0.0.1:${WEB_PORT}"
YISHAN_AWC_PORT="$API_PORT" "$PY" -u "$ROOT/start.py" &
API_PID=$!
cleanup() { kill "$API_PID" 2>/dev/null || true; }
trap cleanup EXIT INT TERM HUP

cd "$ROOT/clients/web"
YISHAN_AWC_API_PROXY="http://127.0.0.1:${API_PORT}" npm run dev -- --port "$WEB_PORT"
