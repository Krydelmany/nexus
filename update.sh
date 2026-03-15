#!/bin/bash
set -e

echo "🔄 Nexus — Atualizando projeto..."

# Git pull
git pull origin main

# Node
echo "📦 Atualizando dependências Node..."
npm install

# Python
echo "🐍 Atualizando dependências Python..."
cd services/nexus-core
source .venv/bin/activate
pip install -r requirements.txt

cd ../..
echo "✅ Tudo atualizado!"
