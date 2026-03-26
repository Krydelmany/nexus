# Nexus - Setup para Windows
Write-Host "========================================"  -ForegroundColor Cyan
Write-Host "  Nexus - Setup Automatizado (Windows)"  -ForegroundColor Cyan
Write-Host "========================================"  -ForegroundColor Cyan
Write-Host ""

# Verifica pre-requisitos
Write-Host "[1/5] Verificando pre-requisitos..." -ForegroundColor Yellow

# Node
if (-not (Get-Command "node" -ErrorAction SilentlyContinue)) {
    Write-Host "ERRO: Node.js nao encontrado. Instale em https://nodejs.org" -ForegroundColor Red
    exit 1
}

# Python
if (Get-Command "py" -ErrorAction SilentlyContinue) {
    $pyCmd = "py"
} elseif (Get-Command "python" -ErrorAction SilentlyContinue) {
    $pyCmd = "python"
} else {
    Write-Host "ERRO: Python nao encontrado. Instale Python 3.10+" -ForegroundColor Red
    exit 1
}

$nodeVersion = node --version
$pythonVersion = & $pyCmd --version
Write-Host "   Node: $nodeVersion" -ForegroundColor Gray
Write-Host "   Python: $pythonVersion" -ForegroundColor Gray
Write-Host "   Sistema: Windows" -ForegroundColor Gray
Write-Host ""

# Instala dependencias Node
Write-Host "[2/5] Instalando dependencias Node..." -ForegroundColor Yellow
npm install
if ($LASTEXITCODE -ne 0) { exit 1 }
Write-Host ""

# Build shared-types
Write-Host "[3/5] Compilando shared-types..." -ForegroundColor Yellow
npm run build --workspace=shared-types
if ($LASTEXITCODE -ne 0) { exit 1 }
Write-Host ""

# Configura ambiente Python
Write-Host "[4/5] Configurando ambiente Python..." -ForegroundColor Yellow
$coreDir = Join-Path $PSScriptRoot "services\nexus-core"
Push-Location $coreDir

if (-not (Test-Path ".venv")) {
    Write-Host "   Criando ambiente virtual..." -ForegroundColor Gray
    & $pyCmd -m venv .venv
    if ($LASTEXITCODE -ne 0) { Pop-Location; exit 1 }
} else {
    Write-Host "   Ambiente virtual ja existe, reutilizando..." -ForegroundColor Gray
}

$venvPip = Join-Path (Get-Location) ".venv\Scripts\pip.exe"

Write-Host "   Instalando dependencias Python (core)..." -ForegroundColor Gray
& $venvPip install -r requirements.txt --quiet
if ($LASTEXITCODE -ne 0) { Pop-Location; exit 1 }

Write-Host "   Instalando dependencias Python (Windows media)..." -ForegroundColor Gray
& $venvPip install -r requirements-windows.txt --quiet
if ($LASTEXITCODE -ne 0) { 
    Write-Host "   AVISO: Falha ao instalar pacotes de media. Plugin de media pode nao funcionar." -ForegroundColor Yellow
}

# Configura .env
Write-Host ""
Write-Host "[5/5] Configurando variaveis de ambiente..." -ForegroundColor Yellow
if (-not (Test-Path ".env")) {
    if (Test-Path ".env.example") {
        Copy-Item ".env.example" ".env"
        Write-Host ""
        Write-Host "========================================"  -ForegroundColor Magenta
        Write-Host "  ACAO NECESSARIA!"  -ForegroundColor Magenta
        Write-Host "========================================"  -ForegroundColor Magenta
        Write-Host "  Edite o arquivo: services\nexus-core\.env"  -ForegroundColor White
        Write-Host "  Adicione sua GEMINI_API_KEY"  -ForegroundColor White
        Write-Host "========================================"  -ForegroundColor Magenta
    } else {
        Write-Host "ERRO: .env.example nao encontrado!" -ForegroundColor Red
        Pop-Location
        exit 1
    }
} else {
    Write-Host "   Arquivo .env ja existe" -ForegroundColor Gray
}

Pop-Location

Write-Host ""
Write-Host "========================================"  -ForegroundColor Green
Write-Host "  Setup completo!"  -ForegroundColor Green
Write-Host "========================================"  -ForegroundColor Green
Write-Host ""
Write-Host "  Para iniciar: .\start.ps1"  -ForegroundColor White
Write-Host "  Ou: npm run start"  -ForegroundColor White
Write-Host ""
