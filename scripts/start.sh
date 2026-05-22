#!/usr/bin/env bash
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "Starting OrigCheck API on http://127.0.0.1:8000"
python -m uvicorn api.main:app --reload --host 127.0.0.1 --port 8000 &
API_PID=$!

cd web
if [ ! -d node_modules ]; then
  echo "Installing frontend dependencies..."
  npm install
fi

echo "Starting OrigCheck UI on http://127.0.0.1:5173"
npm run dev &
UI_PID=$!

echo ""
echo "OrigCheck running:"
echo "  UI:  http://127.0.0.1:5173"
echo "  API: http://127.0.0.1:8000/docs"
trap "kill $API_PID $UI_PID 2>/dev/null" EXIT
wait
