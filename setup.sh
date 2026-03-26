#!/bin/bash
set -euo pipefail

echo "========================================"
echo "  Nexus - Setup Automatizado"
echo "========================================"
echo ""

# Verifica pré-requisitos
echo "[1/5] Verificando pré-requisitos..."

if ! command -v node &> /dev/null; then
    echo "ERRO: Node.js não encontrado. Instale em https://nodejs.org"
    exit 1
fi

if ! command -v python3 &> /dev/null && ! command -v python &> /dev/null; then
    echo "ERRO: Python não encontrado. Instale Python 3.10+"
    exit 1
fi

PYTHON_CMD=$(command -v python3 || command -v python)

PYTHON_VERSION=$($PYTHON_CMD -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
PYTHON_MAJOR=$(echo "$PYTHON_VERSION" | cut -d. -f1)
PYTHON_MINOR=$(echo "$PYTHON_VERSION" | cut -d. -f2)
if [ "$PYTHON_MAJOR" -lt 3 ] || { [ "$PYTHON_MAJOR" -eq 3 ] && [ "$PYTHON_MINOR" -lt 10 ]; }; then
    echo "ERRO: Python 3.10+ é necessário (encontrado: $PYTHON_VERSION)"
    exit 1
fi

echo "   Node: $(node --version)"
echo "   Python: $($PYTHON_CMD --version)"
echo "   Sistema: $(uname -s)"
echo ""

# Instala dependências Node (da raiz do monorepo)
echo "[2/5] Instalando dependencias Node..."
npm install
echo ""

# Build do shared-types (necessário para os apps)
echo "[3/5] Compilando shared-types..."
npm run build --workspace=shared-types
echo ""

# Configura ambiente Python
echo "[4/5] Configurando ambiente Python..."
(
    cd services/nexus-core

    if [ ! -d ".venv" ]; then
        echo "   Criando ambiente virtual..."
        $PYTHON_CMD -m venv .venv
    else
        echo "   Ambiente virtual ja existe, reutilizando..."
    fi

    echo "   Instalando dependencias Python (core)..."
    .venv/bin/pip install -r requirements.txt --quiet

    # Configura .env
    echo ""
    echo "[5/5] Configurando variaveis de ambiente..."
    if [ ! -f .env ]; then
        if [ ! -f .env.example ]; then
            echo "ERRO: Arquivo .env.example nao encontrado em services/nexus-core/"
            exit 1
        fi
        cp .env.example .env
        echo ""
        echo "========================================"
        echo "  ACAO NECESSARIA!"
        echo "========================================"
        echo "  Edite o arquivo: services/nexus-core/.env"
        echo "  Adicione sua GEMINI_API_KEY"
        echo "========================================"
    else
        echo "   Arquivo .env ja existe"
    fi
)
echo ""
echo "========================================"
echo "  Setup completo!"
echo "========================================"
echo ""
echo "  NOTA: Plugin de media control desabilitado no Linux"
echo "        (requer Windows para controle de midia)"
echo ""
echo "  Para iniciar: ./start.sh"
echo "  Ou: npm run start"
echo ""
