#!/bin/bash
set -e

echo "========================================"
echo "  Nexus - Atualizando Projeto"
echo "========================================"
echo ""

# Git pull
echo "[1/3] Baixando atualizacoes do repositorio..."
git pull origin main
echo ""

# Node
echo "[2/3] Atualizando dependencias Node..."
npm install
npm run build --workspace=shared-types
echo ""

# Python
echo "[3/3] Atualizando dependencias Python..."
services/nexus-core/.venv/bin/pip install -r services/nexus-core/requirements.txt --quiet
echo ""

echo "========================================"
echo "  Atualizacao completa!"
echo "========================================"
