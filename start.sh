#!/bin/bash

echo "🚀 Nexus — Iniciando serviços..."

# Core Python
cd services/nexus-core
source .venv/bin/activate
uvicorn main:app --reload --port 8000 &
CORE_PID=$!
cd ../..

# Frontend (device + desktop via npm workspaces)
npm run dev &
FRONT_PID=$!

echo "✅ Core rodando em :8000 | Frontend rodando"
echo "   Pressione Ctrl+C para encerrar tudo"

trap "kill $CORE_PID $FRONT_PID" EXIT
wait
