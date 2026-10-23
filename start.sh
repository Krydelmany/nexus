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
        # Só LISTEN: conexões de clientes (ex.: navegador aberto no app) não bloqueiam o start.
        pids="$(lsof -ti tcp:"$port" -sTCP:LISTEN 2>/dev/null || true)"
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

# IPv4 da LAN para expor os servidores ao celular. Ignora loopback, VPN/Tailscale
# (a rota default pode sair por uma interface VPN) e adaptadores virtuais. O
# Tailscale entra à parte, via `tailscale ip`, quando o app está ativo.
detect_lan_ips() {
    if command -v ip >/dev/null 2>&1; then
        ip -4 -o addr show scope global 2>/dev/null | awk '
            $2 !~ /^(lo|tailscale|docker|podman|br-|virbr|veth|tun|wg|zt|nordlynx)/ {
                split($4, cidr, "/"); print $2, cidr[1]
            }'
    elif command -v hostname >/dev/null 2>&1; then
        for addr in $(hostname -I 2>/dev/null); do
            case "$addr" in
                100.*|127.*|*:*) ;;
                *) echo "? $addr" ;;
            esac
        done
    fi
}

# Hotspot/AP primeiro: quando o PC compartilha a conexao, e por ele que o
# celular entra na rede.
order_lan_ips() {
    local ap="" other="" iface addr
    while read -r iface addr; do
        [ -z "$addr" ] && continue
        if [ "$iface" != "?" ] && command -v iw >/dev/null 2>&1 \
            && iw dev "$iface" info 2>/dev/null | grep -q 'type AP'; then
            ap="$ap $addr"
        else
            other="$other $addr"
        fi
    done
    printf '%s\n' $ap $other | awk 'NF && !seen[$0]++'
}

# IPv4 do Tailscale: o celular no mesmo tailnet acessa o dev sem hotspot nem
# mexer no firewall (o tailscale0 nao e gerenciado pelo firewalld).
detect_tailscale_ip() {
    if command -v tailscale >/dev/null 2>&1; then
        tailscale ip -4 2>/dev/null | awk 'NF {print; exit}'
    fi
}

# Modo pair: expoe os servidores na LAN e pre-configura as URLs dos QRs
LAN_IPS=""
LAN_IP=""
DEVICE_URLS=""
DESKTOP_URLS=""
HOST_ARGS=""
VITE_HOST_ARGS=""
BACKEND_ENV=""
DEVICE_ENV=""
if [ "$PAIR" = "1" ]; then
    echo "[Pair] Modo de pareamento com o celular (rede local + Tailscale)"
    LAN_IPS="$(detect_lan_ips | order_lan_ips || true)"
    TAILSCALE_IP="$(detect_tailscale_ip || true)"
    if [ -n "$TAILSCALE_IP" ]; then
        # Depois dos IPs locais: o QR do Tailscale só abre com o app ligado no celular.
        LAN_IPS="$(printf '%s\n%s' "$LAN_IPS" "$TAILSCALE_IP" | awk 'NF && !seen[$0]++')"
        echo "[Pair] Tailscale detectado: $TAILSCALE_IP"
    fi
    if [ -n "$LAN_IPS" ]; then
        LAN_IP="$(printf '%s\n' "$LAN_IPS" | awk 'NF {print; exit}')"
        ORIGINS="http://localhost:5173,http://localhost:5174,http://127.0.0.1:5173,http://127.0.0.1:5174"
        while read -r ip; do
            [ -z "$ip" ] && continue
            ORIGINS="$ORIGINS,http://$ip:5173,http://$ip:5174"
            DEVICE_URLS="${DEVICE_URLS:+$DEVICE_URLS,}http://$ip:5173"
            DESKTOP_URLS="${DESKTOP_URLS:+$DESKTOP_URLS,}http://$ip:5174"
        done <<< "$LAN_IPS"
        BACKEND_ENV="NEXUS_ALLOWED_ORIGINS=$ORIGINS"
        # VITE_BACKEND_URL vazio: o device deriva o backend do host que o serve,
        # funcionando para qualquer IP do QR (o .env fixo em localhost e ignorado).
        DEVICE_ENV="VITE_BACKEND_URL= VITE_DESKTOP_URL=http://$LAN_IP:5174 VITE_DESKTOP_URLS=$DESKTOP_URLS"
        HOST_ARGS="--host 0.0.0.0"
        VITE_HOST_ARGS="-- --host"
        echo "[Pair] IPs de pareamento:$(printf ' %s' $LAN_IPS)"
    else
        echo "[Pair] AVISO: nao foi possivel detectar IPs de pareamento; seguindo em localhost."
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

if [ -n "$DEVICE_URLS" ]; then
    export VITE_DEVICE_URLS="$DEVICE_URLS"
    # Desktop aberto por outra máquina deriva o backend do host que o serve.
    export VITE_BACKEND_URL=
fi
npm run dev --workspace=desktop $VITE_HOST_ARGS &
DESKTOP_PID=$!

echo ""
echo "========================================"
echo "  Servicos rodando!"
echo "========================================"
echo ""
if [ -n "$LAN_IPS" ]; then
    echo "  Pareamento com o celular (rede local ou Tailscale):"
    while read -r ip; do
        [ -z "$ip" ] && continue
        echo "    Device:   http://$ip:5173"
        echo "    Desktop:  http://$ip:5174"
    done <<< "$LAN_IPS"
    echo ""
    echo "  No celular: escaneie o QR em Estudio -> Layout -> \"Abrir no celular\""
    echo "  (o QR 100.x e do Tailscale: exige o app ligado no celular)"
    echo ""
fi
echo "  Backend:  http://localhost:8000"
echo "  Device:   http://localhost:5173"
echo "  Desktop:  http://localhost:5174"
echo ""
echo "  Pressione Ctrl+C para encerrar"
echo ""

wait
