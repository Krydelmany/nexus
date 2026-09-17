# Nexus - Start para Windows
# Uso:
#   npm run start        -> localhost (dev normal)
#   npm run start:pair   -> expõe backend/device/desktop na LAN e configura o pareamento com o celular
param(
    [switch]$Pair,
    [Parameter(ValueFromRemainingArguments = $true)]$Rest
)
# Aceita tambem `--pair` / `pair` como argumento solto
if ($Rest -contains '--pair' -or $Rest -contains 'pair') { $Pair = $true }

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

# Encerra dev servers antigos deste repositorio que ainda seguram as portas.
# Usa taskkill /T porque `uvicorn --reload` roda supervisor + worker: matar so o
# listener deixa o worker (multiprocessing-fork) segurando o socket.
function Stop-StaleDevServers {
    $repoPath = (Resolve-Path $PSScriptRoot).Path

    foreach ($port in @(8000, 5173, 5174)) {
        $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
        foreach ($conn in $conns) {
            $proc = Get-CimInstance Win32_Process -Filter "ProcessId=$($conn.OwningProcess)" -ErrorAction SilentlyContinue
            if ($proc) {
                $cmd = [string]$proc.CommandLine
                if ($cmd -and $cmd -like "*$repoPath*") {
                    Write-Host "[Preflight] Porta $port ocupada pelo PID $($conn.OwningProcess) ($($proc.Name)); encerrando arvore..." -ForegroundColor Yellow
                    & taskkill /PID $conn.OwningProcess /T /F 2>$null | Out-Null
                } else {
                    Write-Host "[Preflight] ERRO: porta $port em uso pelo PID $($conn.OwningProcess) ($($proc.Name)), que nao parece ser deste projeto." -ForegroundColor Red
                    Write-Host "           Encerre esse processo e tente novamente." -ForegroundColor Red
                    exit 1
                }
            } else {
                Write-Host "[Preflight] Porta $port com listener orfao (PID $($conn.OwningProcess)); limpando workers..." -ForegroundColor Yellow
            }
        }
    }

    # Workers orfaos do uvicorn (pai morto ou pai deste repo) que seguram o socket
    Get-CimInstance Win32_Process |
        Where-Object { $_.Name -eq 'python.exe' -and $_.CommandLine -like '*multiprocessing-fork*' } |
        ForEach-Object {
            $parent = Get-CimInstance Win32_Process -Filter "ProcessId=$($_.ParentProcessId)" -ErrorAction SilentlyContinue
            $orphan = (-not $parent) -or ([string]$parent.CommandLine -like "*$repoPath*")
            if ($orphan) {
                Write-Host "[Preflight] Encerrando worker orfao PID $($_.ProcessId)..." -ForegroundColor Yellow
                & taskkill /PID $_.ProcessId /T /F 2>$null | Out-Null
            }
        }

    Start-Sleep -Milliseconds 900
}

Stop-StaleDevServers

# IP da interface com rota default (evita adaptadores virtuais do Hyper-V/WSL)
function Get-LanIp {
    try {
        $route = Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction Stop |
            Sort-Object -Property RouteMetric | Select-Object -First 1
        $addr = Get-NetIPAddress -AddressFamily IPv4 -InterfaceIndex $route.InterfaceIndex -ErrorAction Stop |
            Where-Object { $_.IPAddress -notlike '169.254.*' } | Select-Object -First 1
        return $addr.IPAddress
    } catch {
        return $null
    }
}

# Modo pair: expoe os servidores na LAN e pre-configura as URLs dos QRs
$lanIp = $null
$hostArgs = ''
$viteArgs = @()
$devicePrefix = ''
$backendPrefix = ''
if ($Pair) {
    $lanIp = Get-LanIp
    Write-Host "[Pair] Modo de pareamento com o celular (mesma rede Wi-Fi)" -ForegroundColor Magenta
    if ($lanIp) {
        $origins = @(
            'http://localhost:5173', 'http://localhost:5174',
            'http://127.0.0.1:5173', 'http://127.0.0.1:5174',
            "http://${lanIp}:5173", "http://${lanIp}:5174"
        ) -join ','
        Write-Host "[Pair] IP da LAN detectado: $lanIp" -ForegroundColor Magenta
        $hostArgs = '--host 0.0.0.0'
        $viteArgs = @('--', '--host')
        # Prefixos aplicados so na janela do processo correspondente
        $backendPrefix = "`$env:NEXUS_ALLOWED_ORIGINS='$origins'; "
        $devicePrefix = "`$env:VITE_BACKEND_URL='http://${lanIp}:8000'; `$env:VITE_DESKTOP_URL='http://${lanIp}:5174'; "
    } else {
        Write-Host "[Pair] AVISO: nao foi possivel detectar o IP da LAN; seguindo em localhost." -ForegroundColor Yellow
    }
}

# Inicia o Backend em nova janela
Write-Host "[Backend] Iniciando em http://localhost:8000" -ForegroundColor Yellow
$backendCmd = "cd '$coreDir'; ${backendPrefix}.\.venv\Scripts\activate; uvicorn main:socket_app --reload --reload-dir '$coreDir' $hostArgs --port 8000"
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
$deviceCmd = "cd '$PSScriptRoot'; ${devicePrefix}npm run dev --workspace=device $($viteArgs -join ' ')"
Start-Process powershell -ArgumentList "-NoExit", "-Command", $deviceCmd

# Desktop roda nesta janela
Write-Host "[Frontend] Iniciando Desktop (5174)..." -ForegroundColor Yellow
if ($Pair -and $lanIp) {
    $env:VITE_DEVICE_URL = "http://${lanIp}:5173"
}

Write-Host ""
Write-Host "========================================"  -ForegroundColor Green
Write-Host "  Servicos rodando!"  -ForegroundColor Green
Write-Host "========================================"  -ForegroundColor Green
Write-Host ""
if ($Pair -and $lanIp) {
    Write-Host "  Pareamento com o celular (mesma rede Wi-Fi):"  -ForegroundColor Magenta
    Write-Host "    Device:   http://${lanIp}:5173"  -ForegroundColor White
    Write-Host "    Desktop:  http://${lanIp}:5174"  -ForegroundColor White
    Write-Host ""
    Write-Host "  No celular: escaneie o QR em Estudio -> Layout -> \"Abrir no celular\""  -ForegroundColor Gray
    Write-Host "  (se o Windows Firewall perguntar, permita na rede privada)"  -ForegroundColor Gray
    Write-Host ""
}
Write-Host "  Backend:  http://localhost:8000  (janela separada)"  -ForegroundColor White
Write-Host "  Device:   http://localhost:5173  (janela separada)"  -ForegroundColor White
Write-Host "  Desktop:  http://localhost:5174  (esta janela)"  -ForegroundColor White
Write-Host ""
Write-Host "  Pressione Ctrl+C para encerrar Desktop"  -ForegroundColor Gray
Write-Host "  Feche as outras janelas para encerrar Backend e Device"  -ForegroundColor Gray
Write-Host ""

npm run dev --workspace=desktop @viteArgs
