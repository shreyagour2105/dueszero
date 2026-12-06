#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR/backend"

if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
fi
if ! .venv/bin/python -c 'import fastapi, fitz, httpx, langgraph.graph, multipart, pydantic_settings, pytest, pytest_asyncio, uvicorn'; then
    .venv/bin/python -m pip install -r requirements.txt
fi

cd "$PROJECT_DIR/frontend"
if [ ! -x node_modules/.bin/next ]; then
    npm ci
fi

printf '%s\n' \
    'Start FastAPI from backend: .venv/bin/python -m uvicorn app.main:app --port 8000' \
    'Start Next.js from frontend: npm run dev' \
    'Optional provider configuration is read from backend/.env.'
