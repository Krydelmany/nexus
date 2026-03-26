#!/bin/bash
set -euo pipefail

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

# Registra cleanup cedo para garantir encerramento mesmo durante o health check
CORE_PID=""
DEVICE_PID=""
DESKTOP_PID=""
cleanup() {
    echo ""
    echo "Encerrando servicos..."
    kill "${CORE_PID:-}" "${DEVICE_PID:-}" "${DESKTOP_PID:-}" 2>/dev/null || true
}
trap cleanup INT TERM EXIT

# Inicia backend Python
echo "[Backend] Iniciando em http://localhost:8000"
services/nexus-core/.venv/bin/uvicorn main:socket_app --reload --port 8000 --app-dir services/nexus-core &
CORE_PID=$!

# Aguarda backend responder (health check)
echo "[Backend] Aguardando backend ficar disponivel..."
MAX_ATTEMPTS=15
ATTEMPT=0
if ! command -v curl >/dev/null 2>&1; then
    echo "[Backend] AVISO: 'curl' nao encontrado. Aguardando 5 segundos..."
    sleep 5
else
    until curl -sf http://localhost:8000/openapi.json &>/dev/null; do
        ATTEMPT=$((ATTEMPT + 1))
        if [ "$ATTEMPT" -ge "$MAX_ATTEMPTS" ]; then
            echo "ERRO: Backend nao respondeu apos $MAX_ATTEMPTS tentativas"
            exit 1
        fi
        sleep 1
    done
fi

# Inicia frontends separadamente para garantir ambos
echo "[Frontend] Iniciando Device (5173) e Desktop (5174)..."
npm run dev --workspace=device &
DEVICE_PID=$!
npm run dev --workspace=desktop &
DESKTOP_PID=$!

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

wait
