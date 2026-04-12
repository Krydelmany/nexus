# Nexus - Start para Windows
Write-Host "========================================"  -ForegroundColor Cyan
Write-Host "  Nexus - Iniciando Servicos"  -ForegroundColor Cyan
Write-Host "========================================"  -ForegroundColor Cyan
Write-Host ""

# Verifica se setup foi executado
$coreDir = Join-Path $PSScriptRoot "services\nexus-core"
if (-not (Test-Path (Join-Path $coreDir ".venv"))) {
    Write-Host "ERRO: Ambiente nao configurado. Execute primeiro:" -ForegroundColor Red
    Write-Host "  .\setup.ps1" -ForegroundColor Yellow
    exit 1
}

if (-not (Test-Path (Join-Path $coreDir ".env"))) {
    Write-Host "ERRO: Arquivo .env nao encontrado. Execute primeiro:" -ForegroundColor Red
    Write-Host "  .\setup.ps1" -ForegroundColor Yellow
    exit 1
}

# Inicia o Backend em nova janela
Write-Host "[Backend] Iniciando em http://localhost:8000" -ForegroundColor Yellow
$backendCmd = "cd '$coreDir'; .\.venv\Scripts\activate; uvicorn main:socket_app --reload --reload-dir '$coreDir' --port 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", $backendCmd

# Aguarda backend iniciar (verifica porta TCP)
Write-Host "[Backend] Aguardando backend ficar disponivel..." -ForegroundColor Gray -NoNewline
$maxAttempts = 30
$attempt = 0
$backendReady = $false
do {
    Start-Sleep -Seconds 1
    $attempt++
    Write-Host "." -ForegroundColor Gray -NoNewline
    try {
        $tcp = New-Object System.Net.Sockets.TcpClient
        $tcp.Connect("127.0.0.1", 8000)
        $tcp.Close()
        $backendReady = $true
        break
    } catch { }
} while ($attempt -lt $maxAttempts)
Write-Host ""

if ($backendReady) {
    Write-Host "[Backend] Pronto! (${attempt}s)" -ForegroundColor Green
} else {
    Write-Host "AVISO: Backend pode nao ter iniciado corretamente" -ForegroundColor Yellow
}

# Inicia Device em nova janela
Write-Host "[Frontend] Iniciando Device (5173)..." -ForegroundColor Yellow
$deviceCmd = "cd '$PSScriptRoot'; npm run dev --workspace=device"
Start-Process powershell -ArgumentList "-NoExit", "-Command", $deviceCmd

# Inicia Desktop nesta janela
Write-Host "[Frontend] Iniciando Desktop (5174)..." -ForegroundColor Yellow
Write-Host ""
Write-Host "========================================"  -ForegroundColor Green
Write-Host "  Servicos rodando!"  -ForegroundColor Green
Write-Host "========================================"  -ForegroundColor Green
Write-Host ""
Write-Host "  Backend:  http://localhost:8000  (janela separada)"  -ForegroundColor White
Write-Host "  Device:   http://localhost:5173  (janela separada)"  -ForegroundColor White
Write-Host "  Desktop:  http://localhost:5174  (esta janela)"  -ForegroundColor White
Write-Host ""
Write-Host "  Pressione Ctrl+C para encerrar Desktop"  -ForegroundColor Gray
Write-Host "  Feche as outras janelas para encerrar Backend e Device"  -ForegroundColor Gray
Write-Host ""

npm run dev --workspace=desktop
