#!/bin/bash
set -euo pipefail

# Uso:
#   npm run start        -> localhost (dev normal)
#   npm run start:pair   -> expoe backend/device/desktop na LAN e configura o pareamento com o celular
PAIR=0
for arg in "$@"; do
    case "$arg" in
        --pair|pair) PAIR=1 ;;
    esac
done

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

# Encerra dev servers antigos deste repositorio que ainda seguram as portas
stop_stale_dev_servers() {
    if ! command -v lsof >/dev/null 2>&1; then
        return 0
    fi
    for port in 8000 5173 5174; do
        pids="$(lsof -ti tcp:"$port" 2>/dev/null || true)"
        [ -z "$pids" ] && continue
        for pid in $pids; do
            args="$(ps -p "$pid" -o args= 2>/dev/null || true)"
            case "$args" in
                *"$PWD"*|*uvicorn*|*vite*)
                    echo "[Preflight] Porta $port ocupada pelo PID $pid; encerrando instancia antiga..."
                    kill -9 "$pid" 2>/dev/null || true
                    ;;
                *)
                    echo "[Preflight] ERRO: porta $port em uso pelo PID $pid ($args)." >&2
                    echo "           Encerre esse processo e tente novamente." >&2
                    exit 1
                    ;;
            esac
        done
    done
    sleep 1
}

stop_stale_dev_servers

# IP da interface usada para sair para a internet
detect_lan_ip() {
    if command -v ip >/dev/null 2>&1; then
        ip route get 1.1.1.1 2>/dev/null | awk '{for (i=1;i<=NF;i++) if ($i=="src") {print $(i+1); exit}}'
    elif command -v hostname >/dev/null 2>&1; then
        hostname -I 2>/dev/null | awk '{print $1}'
    fi
}

# Modo pair: expoe os servidores na LAN e pre-configura as URLs dos QRs
LAN_IP=""
HOST_ARGS=""
VITE_HOST_ARGS=""
BACKEND_ENV=""
DEVICE_ENV=""
if [ "$PAIR" = "1" ]; then
    LAN_IP="$(detect_lan_ip || true)"
    echo "[Pair] Modo de pareamento com o celular (mesma rede Wi-Fi)"
    if [ -n "$LAN_IP" ]; then
        BACKEND_ENV="NEXUS_ALLOWED_ORIGINS=http://localhost:5173,http://localhost:5174,http://127.0.0.1:5173,http://127.0.0.1:5174,http://$LAN_IP:5173,http://$LAN_IP:5174"
        DEVICE_ENV="VITE_BACKEND_URL=http://$LAN_IP:8000 VITE_DESKTOP_URL=http://$LAN_IP:5174"
        HOST_ARGS="--host 0.0.0.0"
        VITE_HOST_ARGS="-- --host"
        echo "[Pair] IP da LAN detectado: $LAN_IP"
    else
        echo "[Pair] AVISO: nao foi possivel detectar o IP da LAN; seguindo em localhost."
    fi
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
if [ -n "$BACKEND_ENV" ]; then
    env $BACKEND_ENV services/nexus-core/.venv/bin/uvicorn main:socket_app --reload --port 8000 $HOST_ARGS --app-dir services/nexus-core &
else
    services/nexus-core/.venv/bin/uvicorn main:socket_app --reload --port 8000 --app-dir services/nexus-core &
fi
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
if [ -n "$DEVICE_ENV" ]; then
    env $DEVICE_ENV npm run dev --workspace=device $VITE_HOST_ARGS &
else
    npm run dev --workspace=device &
fi
DEVICE_PID=$!

if [ -n "$LAN_IP" ]; then
    export VITE_DEVICE_URL="http://$LAN_IP:5173"
fi
npm run dev --workspace=desktop $VITE_HOST_ARGS &
DESKTOP_PID=$!

echo ""
echo "========================================"
echo "  Servicos rodando!"
echo "========================================"
echo ""
if [ -n "$LAN_IP" ]; then
    echo "  Pareamento com o celular (mesma rede Wi-Fi):"
    echo "    Device:   http://$LAN_IP:5173"
    echo "    Desktop:  http://$LAN_IP:5174"
    echo ""
    echo "  No celular: escaneie o QR em Estudio -> Layout -> \"Abrir no celular\""
    echo ""
fi
echo "  Backend:  http://localhost:8000"
echo "  Device:   http://localhost:5173"
echo "  Desktop:  http://localhost:5174"
echo ""
echo "  Pressione Ctrl+C para encerrar"
echo ""

wait
