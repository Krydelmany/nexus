# Nexus - Setup para Windows
Write-Host "Nexus - Setup inicial" -ForegroundColor Cyan

# Node/npm
Write-Host "Instalando dependencias Node..." -ForegroundColor Yellow
npm install

# Encontra o executavel do Python
if (Get-Command "py" -ErrorAction SilentlyContinue) {
    $pyCmd = "py"
} elseif (Get-Command "python" -ErrorAction SilentlyContinue) {
    $pyCmd = "python"
} else {
    Write-Host "ERRO: Python nao encontrado!" -ForegroundColor Red
    exit 1
}

# Python venv
Write-Host "Preparando ambiente virtual Python..." -ForegroundColor Yellow
$coreDir = Join-Path $PSScriptRoot "services/nexus-core"
Set-Location $coreDir

if (-not (Test-Path ".venv")) {
    Write-Host "Criando .venv..." -ForegroundColor Gray
    & $pyCmd -m venv .venv
}

# Ativa venv e instala requirements
Write-Host "Instalando dependencias Python..." -ForegroundColor Yellow
$venvPython = Join-Path (Get-Location) ".venv\Scripts\python.exe"
& $venvPython -m pip install -r requirements.txt

# Copia .env se nao existir
if (-not (Test-Path ".env")) {
    if (Test-Path ".env.example") {
        Copy-Item ".env.example" ".env"
        Write-Host ".env criado em services/nexus-core/.env - coloque sua GEMINI_API_KEY la." -ForegroundColor Magenta
    }
}

Set-Location $PSScriptRoot
Write-Host "Setup completo! Rode .\start.ps1 ou 'npm run start' para iniciar." -ForegroundColor Green
