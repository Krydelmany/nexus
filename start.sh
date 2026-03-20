#!/bin/bash

echo "========================================"
echo "  Nexus - Iniciando Servicos"
echo "========================================"
echo ""

# Verifica se setup foi executado
if [ ! -d "services/nexus-core/.venv" ]; then
    echo "ERRO: Ambiente nao configurado. Execute primeiro:"
    echo "  ./setup.sh"
    exit 1
fi

if [ ! -f "services/nexus-core/.env" ]; then
    echo "ERRO: Arquivo .env nao encontrado. Execute primeiro:"
    echo "  ./setup.sh"
    exit 1
fi

# Inicia backend Python
echo "[Backend] Iniciando em http://localhost:8000"
services/nexus-core/.venv/bin/uvicorn main:socket_app --reload --port 8000 --app-dir services/nexus-core &
CORE_PID=$!

# Aguarda backend subir
sleep 2

# Inicia frontends (device + desktop)
echo "[Frontend] Iniciando apps..."
npm run dev &
FRONT_PID=$!

echo ""
echo "========================================"
echo "  Servicos rodando!"
echo "========================================"
echo ""
echo "  Backend:  http://localhost:8000"
echo "  Device:   http://localhost:5173"
echo "  Desktop:  http://localhost:5174"
echo ""
echo "  Pressione Ctrl+C para encerrar"
echo ""

# Encerra processos ao sair
trap "kill $CORE_PID $FRONT_PID 2>/dev/null" EXIT
wait
