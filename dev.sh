#!/usr/bin/env bash
# Start (or restart) backend on :8000 and frontend on :3100 for local testing.
# Run inside WSL:  bash dev.sh
set -euo pipefail
cd "$(dirname "$0")"

# Free the ports in case something is already bound.
fuser -k 8000/tcp 2>/dev/null || true
fuser -k 3100/tcp 2>/dev/null || true
sleep 1

# Backend (reads .env at startup — restart this after editing the API key).
.venv/bin/uvicorn api.main:app --host 0.0.0.0 --port 8000 &
BACK=$!

# Frontend (Next needs Node >= 18; use nvm's Node 20).
export NVM_DIR="$HOME/.nvm"; . "$NVM_DIR/nvm.sh"; nvm use 20 >/dev/null
( cd web && npm run dev ) &
FRONT=$!

echo ""
echo "  backend : http://localhost:8000   (pid $BACK)"
echo "  frontend: http://localhost:3100   (pid $FRONT)"
echo "  Ctrl+C para frenar ambos."
trap 'kill $BACK $FRONT 2>/dev/null || true' INT TERM
wait
