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

# Faixa CGNAT (100.64.0.0/10), usada pelo Tailscale — inalcancavel pelo celular.
function Test-CgnatIp([string]$ip) {
    try {
        $b = [System.Net.IPAddress]::Parse($ip).GetAddressBytes()
        return ($b[0] -eq 100 -and $b[1] -ge 64 -and $b[1] -le 127)
    } catch {
        return $false
    }
}

# IPs da LAN. Ignora loopback, Tailscale/CGNAT e adaptadores virtuais: a rota
# default pode sair por uma VPN, que o celular nao alcanca.
function Get-LanIps {
    try {
        Get-NetIPAddress -AddressFamily IPv4 -ErrorAction Stop |
            Where-Object {
                $_.IPAddress -notlike '127.*' -and
                $_.IPAddress -notlike '169.254.*' -and
                $_.InterfaceAlias -notmatch 'Tailscale|WireGuard|OpenVPN|ZeroTier|Loopback|vEthernet|Hyper-V|WSL|Docker|VirtualBox|VMware|Bluetooth' -and
                -not (Test-CgnatIp $_.IPAddress)
            } |
            Sort-Object InterfaceMetric |
            ForEach-Object { $_.IPAddress }
    } catch {
        return @()
    }
}

# IPv4 do Tailscale, se instalado: o celular no mesmo tailnet acessa o dev sem
# hotspot nem mexer no firewall.
function Get-TailscaleIp {
    try {
        $cmd = Get-Command tailscale -ErrorAction Stop
        $ip = & $cmd.Source ip -4 2>$null | Select-Object -First 1
        if ($ip) { return ([string]$ip).Trim() }
    } catch { }
    return $null
}

# Modo pair: expoe os servidores na LAN e pre-configura as URLs dos QRs
$lanIps = @()
$deviceUrls = ''
$desktopUrls = ''
$hostArgs = ''
$viteArgs = @()
$devicePrefix = ''
$backendPrefix = ''
if ($Pair) {
    $lanIps = @(Get-LanIps)
    $tsIp = Get-TailscaleIp
    if ($tsIp -and ($lanIps -notcontains $tsIp)) { $lanIps += $tsIp }
    Write-Host "[Pair] Modo de pareamento com o celular (rede local + Tailscale)" -ForegroundColor Magenta
    if ($tsIp) { Write-Host "[Pair] Tailscale detectado: $tsIp" -ForegroundColor Magenta }
    if ($lanIps.Count -gt 0) {
        $deviceUrls = ($lanIps | ForEach-Object { "http://${_}:5173" }) -join ','
        $desktopUrls = ($lanIps | ForEach-Object { "http://${_}:5174" }) -join ','
        $originList = @(
            'http://localhost:5173', 'http://localhost:5174',
            'http://127.0.0.1:5173', 'http://127.0.0.1:5174'
        )
        foreach ($ip in $lanIps) {
            $originList += "http://${ip}:5173", "http://${ip}:5174"
        }
        $origins = $originList -join ','
        Write-Host "[Pair] IPs de pareamento: $($lanIps -join ', ')" -ForegroundColor Magenta
        $hostArgs = '--host 0.0.0.0'
        $viteArgs = @('--', '--host')
        # Prefixos aplicados so na janela do processo correspondente.
        # VITE_BACKEND_URL vazio: o device deriva o backend do host que o serve,
        # funcionando para qualquer IP do QR (o .env fixo em localhost e ignorado).
        $backendPrefix = "`$env:NEXUS_ALLOWED_ORIGINS='$origins'; "
        $devicePrefix = "`$env:VITE_BACKEND_URL=''; `$env:VITE_DESKTOP_URL='http://$($lanIps[0]):5174'; `$env:VITE_DESKTOP_URLS='$desktopUrls'; "
    } else {
        Write-Host "[Pair] AVISO: nao foi possivel detectar IPs de pareamento; seguindo em localhost." -ForegroundColor Yellow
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
if ($lanIps.Count -gt 0) {
    $env:VITE_DEVICE_URLS = $deviceUrls
    Remove-Item Env:VITE_DEVICE_URL -ErrorAction SilentlyContinue
    # Desktop aberto por outra máquina deriva o backend do host que o serve.
    $env:VITE_BACKEND_URL = ' '
}

Write-Host ""
Write-Host "========================================"  -ForegroundColor Green
Write-Host "  Servicos rodando!"  -ForegroundColor Green
Write-Host "========================================"  -ForegroundColor Green
Write-Host ""
if ($lanIps.Count -gt 0) {
    Write-Host "  Pareamento com o celular (rede local ou Tailscale):"  -ForegroundColor Magenta
    foreach ($ip in $lanIps) {
        Write-Host "    Device:   http://${ip}:5173"  -ForegroundColor White
        Write-Host "    Desktop:  http://${ip}:5174"  -ForegroundColor White
    }
    Write-Host ""
    Write-Host "  No celular: escaneie o QR em Estudio -> Layout -> \"Abrir no celular\""  -ForegroundColor Gray
    Write-Host "  (o QR 100.x e do Tailscale: exige o app ligado no celular)"  -ForegroundColor Gray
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
