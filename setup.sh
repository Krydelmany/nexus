#!/bin/bash
set -e

echo "🔧 Nexus — Setup inicial"

# Node/npm
echo "📦 Instalando dependências Node..."
npm install

# Python venv
echo "🐍 Criando ambiente virtual Python..."
cd services/nexus-core
python -m venv .venv

# Ativa venv
source .venv/bin/activate

echo "📦 Instalando dependências Python..."
pip install -r requirements.txt

# Copia .env se não existir
if [ ! -f .env ]; then
    cp .env.example .env
    echo "⚠️  .env criado — coloque sua GEMINI_API_KEY em services/nexus-core/.env"
fi

cd ../..
echo "✅ Setup completo! Rode ./start.sh para iniciar."
