#!/bin/bash
set -euo pipefail

echo "========================================"
echo "  Nexus - Atualizando Projeto"
echo "========================================"
echo ""

# Git pull
echo "[1/3] Baixando atualizacoes do repositorio..."
CURRENT_BRANCH=$(git rev-parse --abbrev-ref HEAD)
git pull origin "$CURRENT_BRANCH"
echo ""

# Node
echo "[2/3] Atualizando dependencias Node..."
npm install
npm run build --workspace=shared-types
echo ""

# Python
echo "[3/3] Atualizando dependencias Python..."
if [ ! -d "services/nexus-core/.venv" ]; then
    echo "ERRO: Ambiente virtual nao encontrado. Execute ./setup.sh primeiro."
    exit 1
fi
services/nexus-core/.venv/bin/pip install -r services/nexus-core/requirements.txt --quiet
echo ""

echo "========================================"
echo "  Atualizacao completa!"
echo "========================================"
