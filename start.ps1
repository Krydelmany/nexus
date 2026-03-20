# Nexus - Start para Windows
Write-Host "Nexus - Iniciando servicos..." -ForegroundColor Cyan

# Inicia o Core em uma nova janela
Write-Host "Iniciando Core (Python) em nova janela..." -ForegroundColor Yellow
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd services/nexus-core; .\.venv\Scripts\activate; uvicorn main:app --reload --port 8000"

# Inicia o Frontend nesta janela
Write-Host "Iniciando Frontend (Vite) nesta janela..." -ForegroundColor Yellow
npm run dev
