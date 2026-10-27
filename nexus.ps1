# Nexus - um comando para subir, reiniciar e atualizar cada ambiente.
# Uso:
#   npm run nexus                  -> menu (setas + Enter, ou a tecla de cada item; Esc volta)
#   npm run nexus -- local         -> tudo neste PC
#   npm run nexus -- local-pair    -> tudo neste PC + celular na rede
#   npm run nexus -- pi            -> Core no Raspberry Pi + agente neste PC
#   npm run nexus -- reiniciar     -> reinicia o que estiver ligado (este PC e/ou o Pi)
#   npm run nexus -- atualizar     -> git pull aqui e no Pi, instala o que mudou e reinicia
#   npm run nexus -- enviar        -> manda para o Pi o que mudou aqui e ainda não tem commit
#   npm run nexus -- desligar      -> desliga este PC, o Pi e o agente
#   npm run nexus -- parar         -> desliga só este PC
#   npm run nexus -- pi-parar      -> desliga só o Pi (e o agente deste PC)
#   npm run nexus -- abrir         -> abre o Desktop que estiver ligado
#   npm run nexus -- pi-log        -> log do Pi ao vivo
#   npm run nexus -- status        -> o que está ligado agora
#   npm run nexus -- pi-chave      -> (uma vez) entrar no Pi sem digitar a senha
# O IP do Pi vem de NEXUS_AGENT_CORE_URL em ~/.nexus/agent.env, ou de -PiHost.
# -Guardar: no 'atualizar', guarda no stash do Pi o que foi mudado à mão lá, sem perguntar.
# Arquivo em UTF-8 com BOM: sem ele o PowerShell 5.1 estraga os acentos.
param(
    [string]$Mode,
    [string]$PiHost,
    [switch]$Guardar
)

# Sem 'Stop': no PowerShell 5.1 qualquer linha de stderr do ssh/git viraria erro fatal.
$PiUser = 'nexus'
$PiLauncher = '~/.local/bin/nexus-tcc'
$PiLog = '~/nexus-tcc.log'
$Repo = (Resolve-Path $PSScriptRoot).Path
# Com a barra no fim: "...\nexus-docs" começa igual a "...\nexus" e não é deste projeto.
$RepoMatch = "*$Repo\*"
$AgentEnv = Join-Path $HOME '.nexus\agent.env'
$UsageFile = Join-Path $HOME '.nexus\cli.json'
$SshArgs = @('-o', 'BatchMode=yes', '-o', 'ConnectTimeout=4', '-o', 'ServerAliveInterval=15')
$Interactive = -not [Console]::IsInputRedirected -and -not [Console]::IsOutputRedirected

# Acentos de ida (scripts mandados ao Pi) e de volta (o que o Pi e o git respondem).
$OutputEncoding = New-Object System.Text.UTF8Encoding $false
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false } catch { }

# Modos de subir: os mais usados sobem na lista (teclas 1, 2, 3). Ferramentas têm letra fixa.
$StartModes = @(
    @{ Key = 'pi';         Label = 'Raspberry Pi';      Hint = 'Core no Pi, agente neste PC' },
    @{ Key = 'local';      Label = 'Este PC';           Hint = 'tudo aqui, só localhost' },
    @{ Key = 'local-pair'; Label = 'Este PC + celular'; Hint = 'tudo aqui, aberto na rede (pair)' }
)
$ToolModes = @(
    @{ Key = 'reiniciar'; Hot = 'r'; Label = 'Reiniciar';              Hint = 'o que estiver ligado (este PC e/ou o Pi)' },
    @{ Key = 'atualizar'; Hot = 'p'; Label = 'Puxar alterações';       Hint = 'git pull aqui e no Pi, instala o que mudou' },
    @{ Key = 'enviar';    Hot = 'e'; Label = 'Enviar para o Pi';       Hint = 'o que mudou aqui e ainda não tem commit' },
    @{ Key = 'abrir';     Hot = 'a'; Label = 'Abrir no navegador';     Hint = 'o Desktop que estiver ligado' },
    @{ Key = 'status';    Hot = 's'; Label = 'O que está ligado';      Hint = 'atualiza sozinho' },
    @{ Key = 'pi-log';    Hot = 'l'; Label = 'Log do Pi';              Hint = 'ao vivo' },
    @{ Key = 'desligar';  Hot = 'd'; Label = 'Desligar';               Hint = 'este PC, o Pi e o agente' },
    @{ Key = 'pi-chave';  Hot = 'c'; Label = 'Entrar no Pi sem senha'; Hint = 'só na primeira vez' },
    @{ Key = 'sair';      Hot = '0'; Label = 'Sair';                   Hint = '' }
)

# --- Saída ----------------------------------------------------------------

function Say([string]$text, [string]$color = 'White') { Write-Host "  $text" -ForegroundColor $color }

function Get-Width {
    try { return [Console]::WindowWidth } catch { return 100 }
}

# Escreve uma linha inteira (apaga o que sobrou do desenho anterior).
function Write-Row([object[]]$parts) {
    $used = 0
    foreach ($part in $parts) {
        $text = [string]$part[0]
        Write-Host $text -ForegroundColor $part[1] -NoNewline
        $used += $text.Length
    }
    Write-Host (' ' * [Math]::Max(0, (Get-Width) - $used - 1))
}

function Show-Banner {
    Write-Host ""
    Write-Host "   _   _  _____ __  __ _   _  ____  " -ForegroundColor Cyan
    Write-Host "  | \ | || ____|\ \/ /| | | |/ ___| " -ForegroundColor Cyan
    Write-Host "  |  \| ||  _|   \  / | | | |\___ \ " -ForegroundColor Cyan
    Write-Host "  | |\  || |___  /  \ | |_| | ___) |" -ForegroundColor Blue
    Write-Host "  |_| \_||_____|/_/\_\ \___/ |____/ " -ForegroundColor Blue
    Write-Host ""
}

# Tela nova: limpa e mostra "NEXUS  >  título" e a dica de voltar.
function New-Screen([string]$title, [string]$hint = 'Esc volta ao menu') {
    if ($Interactive) { [Console]::Clear() }
    Write-Host ""
    Write-Host "  NEXUS" -ForegroundColor Cyan -NoNewline
    Write-Host "  >  " -ForegroundColor DarkGray -NoNewline
    Write-Host $title -ForegroundColor White
    if ($Interactive -and $hint) { Say $hint DarkGray }
    Write-Host ""
}

# Espera Esc (ou Enter) para voltar ao menu.
function Wait-Back {
    if (-not $Interactive) { return }
    Write-Host ""
    Say "Esc ou Enter para voltar ao menu" DarkGray
    while ($true) {
        $key = [Console]::ReadKey($true)
        if ($key.Key -in 'Escape', 'Enter', 'Backspace') { return }
    }
}

# Espera até $ms milissegundos; devolve $true se a pessoa apertou Esc.
function Wait-Escape([int]$ms) {
    $until = [DateTime]::Now.AddMilliseconds($ms)
    while ([DateTime]::Now -lt $until) {
        while ([Console]::KeyAvailable) {
            $key = [Console]::ReadKey($true)
            if ($key.Key -in 'Escape', 'Backspace') { return $true }
        }
        Start-Sleep -Milliseconds 60
    }
    return $false
}

# Sim/não; sem teclado, vale o padrão.
function Confirm-Choice([string]$question, [bool]$default = $false) {
    if (-not $Interactive) { return $default }
    Write-Host ""
    Write-Host "  $question " -ForegroundColor Yellow -NoNewline
    Write-Host $(if ($default) { '(S/n) ' } else { '(s/N) ' }) -ForegroundColor DarkGray -NoNewline
    while ($true) {
        $key = [Console]::ReadKey($true)
        if ($key.KeyChar -in 's', 'S', 'y', 'Y') { Write-Host 'sim'; return $true }
        if ($key.KeyChar -in 'n', 'N' -or $key.Key -eq 'Escape') { Write-Host 'não'; return $false }
        if ($key.Key -eq 'Enter') { Write-Host $(if ($default) { 'sim' } else { 'não' }); return $default }
    }
}

# --- O que está ligado ---------------------------------------------------
# Rápido de propósito: as portas deste PC vêm da tabela do sistema (sem tentar
# conectar: no Windows, conectar numa porta fechada leva ~2 s), e o Pi tem 700 ms
# para responder. Roda solto num runspace para o menu aparecer na hora.

$ProbeScript = {
    param([string]$piHost)
    $ports = @([System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners() | ForEach-Object { $_.Port })
    $pi = $false
    if ($piHost) {
        $client = New-Object System.Net.Sockets.TcpClient
        try { $pi = $client.ConnectAsync($piHost, 8000).Wait(700) -and $client.Connected } catch { $pi = $false } finally { $client.Close() }
    }
    $agent = [bool](Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like '*-m nexus_agent*' })
    return @{ Core = (8000 -in $ports); Device = (5173 -in $ports); Desktop = (5174 -in $ports); Pi = $pi; Agent = $agent; PiHost = $piHost }
}

function Get-Status { return (& $ProbeScript (Find-PiHost)) }

function Start-StatusProbe {
    $shell = [powershell]::Create()
    [void]$shell.AddScript($ProbeScript.ToString()).AddArgument((Find-PiHost))
    return @{ Shell = $shell; Handle = $shell.BeginInvoke() }
}

function Complete-StatusProbe($probe) {
    try { return $probe.Shell.EndInvoke($probe.Handle)[0].PSObject.BaseObject } catch { return $null } finally { $probe.Shell.Dispose() }
}

function Get-StatusRows($s) {
    $screens = if ($s.Device -and $s.Desktop) { 'Device e Desktop' } elseif ($s.Desktop) { 'só o Desktop' } elseif ($s.Device) { 'só o Device' } else { '' }
    return @(
        @('Core neste PC', $s.Core, ''),
        @('Telas neste PC', [bool]$screens, $screens),
        @("Core no Pi ($(if ($s.PiHost) { $s.PiHost } else { 'sem IP' }))", $s.Pi, ''),
        @('Agente deste PC', $s.Agent, '')
    )
}

function Get-StatusSummary($s) {
    $on = @(Get-StatusRows $s | Where-Object { $_[1] } | ForEach-Object { $_[0] })
    $text = if ($on) { 'Ligado agora: ' + ($on -join ', ') } else { 'Nada ligado agora.' }
    if ($s.Core -and $s.Pi) { $text += '  (dois Cores ligados: use um por vez)' }
    return $text
}

function Write-StatusRows($s) {
    foreach ($row in (Get-StatusRows $s)) {
        $on = [bool]$row[1]
        Write-Row @(
            @(("  {0,-28}" -f $row[0]), 'Gray'),
            @($(if ($on) { '* ligado' } else { '- desligado' }), $(if ($on) { 'Green' } else { 'DarkGray' })),
            @($(if ($row[2]) { "   ($($row[2]))" } else { '' }), 'DarkGray')
        )
    }
    if ($s.Core -and $s.Pi) {
        Write-Row @(, @('  Atenção: os dois Cores estão ligados. Use só um por vez.', 'Yellow'))
    } else {
        Write-Row @(, @('', 'Gray'))
    }
}

# --- Pi -------------------------------------------------------------------

function Find-PiHost {
    if ($PiHost) { return $PiHost }
    if (Test-Path $AgentEnv) {
        $line = Get-Content $AgentEnv | Where-Object { $_ -match '^\s*NEXUS_AGENT_CORE_URL\s*=' } | Select-Object -First 1
        if ($line -and $line -match '://([^:/]+)') { return $Matches[1] }
    }
    return $null
}

function Resolve-PiHost {
    $found = Find-PiHost
    if ($found) { return $found }
    Say "Não sei o IP do Pi. Use: npm run nexus -- pi -PiHost 192.168.1.31" Red
    Say "(ou coloque NEXUS_AGENT_CORE_URL=http://<ip-do-pi>:8000 em $AgentEnv)" Gray
    return $null
}

function Show-PiUnreachable([string]$piHost) {
    Say "Não consegui entrar no Pi ($piHost) sem senha." Red
    Say "Confira se o Pi está ligado e no cabo. Se for a primeira vez, use" Gray
    Say "a opção 'Entrar no Pi sem senha' (ou: npm run nexus -- pi-chave)." Gray
}

# Uma conexão só por ação. Com $script, o texto vai pela entrada do ssh e roda
# no bash do Pi ($PiStdin tira o que o PowerShell 5.1 acrescenta: BOM no começo
# e CR no fim das linhas).
# Devolve o código de saída; 255 é "não conectou", e aí a explicação já foi dada.
$PiStdin = "tr -d '\r' | sed '1s/^\xef\xbb\xbf//' | bash -s"
function Invoke-Pi([string]$piHost, [string]$command, [string]$script, [string]$scriptArgs = '') {
    if ($script) {
        $script | & ssh.exe @SshArgs "$PiUser@$piHost" "$PiStdin -- $scriptArgs" | Out-Host
    } else {
        & ssh.exe @SshArgs "$PiUser@$piHost" $command | Out-Host
    }
    $code = $LASTEXITCODE
    if ($code -eq 255) { Show-PiUnreachable $piHost }
    return $code
}

# --- Este PC --------------------------------------------------------------

function Get-AgentProcesses {
    return @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like '*-m nexus_agent*' })
}

# Desliga Core, Device e Desktop deste repositório e fecha as janelas que o
# start.ps1 abriu para eles. Nunca mexe neste terminal nem em processo de fora.
function Stop-Local {
    $all = @{}
    Get-CimInstance Win32_Process | ForEach-Object { $all[[int]$_.ProcessId] = $_ }
    $mine = @{}
    $walk = $PID
    while ($walk -and $all.ContainsKey($walk) -and -not $mine.ContainsKey($walk)) { $mine[$walk] = $true; $walk = [int]$all[$walk].ParentProcessId }

    $roots = @{}
    foreach ($port in 8000, 5173, 5174) {
        foreach ($conn in @(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)) {
            $id = [int]$conn.OwningProcess
            if (-not $all.ContainsKey($id) -or $mine.ContainsKey($id)) { continue }
            if ([string]$all[$id].CommandLine -notlike $RepoMatch) {
                Say "Porta ${port}: é de outro programa ($($all[$id].Name)); deixei como está." Yellow
                continue
            }
            # Sobe até a janela que abriu o serviço, para fechar a janela junto.
            $top = $id
            while ($true) {
                $parent = [int]$all[$top].ParentProcessId
                if (-not $all.ContainsKey($parent) -or $mine.ContainsKey($parent)) { break }
                $cmd = [string]$all[$parent].CommandLine
                if ($cmd -like $RepoMatch -or $cmd -match 'npm(-cli\.js"?)? run dev|uvicorn') { $top = $parent } else { break }
            }
            $roots[$top] = $true
        }
    }
    foreach ($id in $roots.Keys) { & taskkill.exe /PID $id /T /F 2>$null | Out-Null }

    # Workers do uvicorn --reload que ficaram sem pai seguram a porta 8000.
    foreach ($proc in $all.Values) {
        if ($proc.Name -eq 'python.exe' -and [string]$proc.CommandLine -like '*multiprocessing-fork*' -and -not $all.ContainsKey([int]$proc.ParentProcessId)) {
            & taskkill.exe /PID $proc.ProcessId /T /F 2>$null | Out-Null
        }
    }
    # Espera as portas soltarem (até 4 s).
    for ($i = 0; $i -lt 20; $i++) {
        $s = Get-Status
        if (-not ($s.Core -or $s.Device -or $s.Desktop)) { break }
        Start-Sleep -Milliseconds 200
    }
    return $roots.Count
}

# O Core deste PC foi ligado no modo celular (aberto na rede)?
function Test-LocalPair {
    return [bool](Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like '*uvicorn*' -and $_.CommandLine -like '*0.0.0.0*' -and $_.CommandLine -like $RepoMatch })
}

# Liga o Nexus deste PC numa janela nova (o menu continua aqui).
function Start-LocalWindow([switch]$Pair) {
    $arguments = @('-NoProfile', '-NoExit', '-ExecutionPolicy', 'Bypass', '-File', "`"$(Join-Path $Repo 'start.ps1')`"")
    if ($Pair) { $arguments += '-Pair' }
    Start-Process powershell -ArgumentList $arguments
}

function Restart-Local {
    $pair = Test-LocalPair
    Say "Desligando o Nexus deste PC..." Cyan
    [void](Stop-Local)
    Say "Ligando de novo numa janela nova$(if ($pair) { ' (com celular)' })..." Cyan
    Start-LocalWindow -Pair:$pair
}

# --- Ações ----------------------------------------------------------------

function Start-Local([switch]$Pair) {
    if ($Interactive) { [Console]::Clear() }
    $start = Join-Path $Repo 'start.ps1'
    if ($Pair) { & $start -Pair } else { & $start }
}

function Start-Pi {
    New-Screen 'Ligando o Raspberry Pi' ''
    $piHost = Resolve-PiHost
    if (-not $piHost) { return }
    Say "Ligando o Nexus no Pi ($piHost)..." Cyan
    $code = Invoke-Pi $piHost "$PiLauncher ligar"
    if ($code -eq 255) { return }
    if ($code -ne 0) { Say "O Pi não conseguiu ligar. Veja o 'Log do Pi'." Red; return }
    if (Get-AgentProcesses) {
        Say "O agente deste PC já está ligado." Green
    } else {
        Say "Ligando o agente deste PC (música, programas, CPU/RAM) numa janela separada..." Cyan
        Start-Process powershell -ArgumentList '-NoProfile', '-NoExit', '-ExecutionPolicy', 'Bypass', '-File', "`"$(Join-Path $Repo 'agent.ps1')`""
    }
    Start-Process "http://${piHost}:5174"
    Write-Host ""
    Say "Pronto." Green
    Say "Desktop (este PC): http://${piHost}:5174"
    Say "Device (celular):  http://${piHost}:5173"
}

function Stop-Agent {
    $agents = Get-AgentProcesses
    foreach ($agent in $agents) { Stop-Process -Id $agent.ProcessId -Force -ErrorAction SilentlyContinue }
    if ($agents) { Say "Agente deste PC desligado." Green }
}

function Stop-Pi([switch]$Quiet) {
    if (-not $Quiet) { New-Screen 'Desligar o Pi' '' }
    $piHost = Resolve-PiHost
    if (-not $piHost) { return }
    Say "Desligando o Nexus no Pi ($piHost)..." Cyan
    [void](Invoke-Pi $piHost "$PiLauncher parar")
    Stop-Agent
}

function Stop-Here([switch]$Quiet) {
    if (-not $Quiet) { New-Screen 'Desligar este PC' '' }
    $s = Get-Status
    if (-not ($s.Core -or $s.Device -or $s.Desktop)) { Say "Nada ligado neste PC." DarkGray; return }
    Say "Desligando o Nexus deste PC..." Cyan
    $count = Stop-Local
    $after = Get-Status
    if ($after.Core -or $after.Device -or $after.Desktop) { Say "Alguma porta continua ocupada; veja 'O que está ligado'." Yellow }
    elseif ($count) { Say "Desligado." Green }
}

function Stop-Everything {
    New-Screen 'Desligar' ''
    $s = Get-Status
    if ($s.Core -or $s.Device -or $s.Desktop) { Stop-Here -Quiet }
    if ($s.Pi) { Stop-Pi -Quiet } else { Stop-Agent }
    if (-not ($s.Core -or $s.Device -or $s.Desktop -or $s.Pi -or $s.Agent)) { Say "Nada estava ligado." DarkGray }
}

function Restart-Running {
    New-Screen 'Reiniciar' ''
    $s = Get-Status
    $did = $false
    if ($s.Core -or $s.Device -or $s.Desktop) { Restart-Local; $did = $true }
    if ($s.Pi) {
        Say "Reiniciando o Nexus no Pi ($($s.PiHost))..." Cyan
        [void](Invoke-Pi $s.PiHost "$PiLauncher parar >/dev/null; $PiLauncher ligar")
        $did = $true
    }
    if (-not $did) { Say "Nada ligado para reiniciar. Ligue pelos modos de cima (1, 2 ou 3)." DarkGray; return }
    Write-Host ""
    Say "Pronto." Green
}

function Open-Desktop {
    $s = Get-Status
    if ($s.Desktop) { Start-Process 'http://localhost:5174'; Say "Abrindo o Desktop deste PC." Green; return }
    if ($s.Pi) { Start-Process "http://$($s.PiHost):5174"; Say "Abrindo o Desktop do Pi." Green; return }
    New-Screen 'Abrir no navegador' ''
    Say "Nenhum Desktop ligado. Ligue pelos modos de cima (1, 2 ou 3)." DarkGray
}

# --- Puxar alterações ----------------------------------------------------

$NodeDeps = '(^|/)package(-lock)?\.json$'
$PythonDeps = '^services/nexus-core/requirements.*\.txt$'

# git pull só para a frente (sem mesclar), e instala as dependências que mudaram.
function Update-Here {
    Say "Este PC" Cyan
    Push-Location $Repo
    try {
        $upstream = (& git rev-parse --abbrev-ref '@{u}' 2>$null)
        if (-not $upstream) { Say "A branch daqui não segue nenhuma do GitHub; nada para puxar." Yellow; return $false }
        & git fetch -q 2>&1 | Out-Host
        $old = (& git rev-parse HEAD).Trim()
        $target = (& git rev-parse '@{u}').Trim()
        if ($old -eq $target) { Say "Já está atualizado: $(& git log -1 --format='%h %s')" Green; return $false }
        $changed = @(& git diff --name-only $old $target)
        & git merge --ff-only -q '@{u}' 2>&1 | Out-Host
        if ($LASTEXITCODE -ne 0) {
            Say "Não deu para avançar sem mesclar: há mudanças sem commit nos mesmos arquivos" Red
            Say "ou commits que só existem aqui. Resolva no git e tente de novo." Red
            return $false
        }
        & git log --oneline "$old..HEAD" | Select-Object -First 15 | ForEach-Object { Say "  $_" Gray }
        $deps = $false
        if ($changed -match $NodeDeps) {
            Say "Dependências do Node mudaram: npm install..." Cyan
            & npm install --no-audit --no-fund --loglevel=error | Out-Host
            $deps = $true
        }
        if ($changed -match $PythonDeps) {
            Say "Dependências do Python mudaram: pip install..." Cyan
            & (Join-Path $Repo 'services\nexus-core\.venv\Scripts\python.exe') -m pip install -q -r (Join-Path $Repo 'services\nexus-core\requirements.txt') | Out-Host
            $deps = $true
        }
        return $deps
    } finally { Pop-Location }
}

# No Pi, o .env de cada app e o package-lock.json mudam por conta própria; o
# resto mudado à mão (pelo "Enviar para o Pi") vai para o stash antes de puxar.
$PiUpdateScript = @'
set -u
cd ~/nexus || { echo "  Não achei ~/nexus no Pi."; exit 1; }
LAUNCHER=~/.local/bin/nexus-tcc
KEEP='^(apps/desktop/\.env|apps/device/\.env|package-lock\.json)$'
dirty=$(git status --porcelain --untracked-files=all | cut -c4- | sed 's/.* -> //' | grep -Ev "$KEEP")
if [ -n "$dirty" ]; then
  if [ "${1:-}" != "--guardar" ]; then
    echo "  O Pi tem $(echo "$dirty" | wc -l) arquivo(s) mudado(s) fora do git (por exemplo, pelo 'Enviar para o Pi'):"
    echo "$dirty" | head -12 | sed 's/^/      /'
    exit 3
  fi
  git stash push -u -q -m "nexus-cli $(date +%F-%H%M)" -- $dirty || exit 1
  echo "  Guardei essas mudanças no stash do Pi (git stash list)."
fi
git fetch -q || { echo "  O Pi não conseguiu falar com o GitHub."; exit 1; }
old=$(git rev-parse HEAD); target=$(git rev-parse '@{u}')
if [ "$old" = "$target" ]; then echo "  Já está atualizado: $(git log -1 --format='%h %s')"; exit 0; fi
changed=$(git diff --name-only "$old" "$target")
# O package-lock do Pi é gerado aqui; se o do GitHub mudou, fica o do GitHub.
if echo "$changed" | grep -qx 'package-lock.json'; then git checkout -q -- package-lock.json; fi
git merge --ff-only -q '@{u}' || { echo "  Não deu para avançar sem mesclar (o Pi tem commits próprios?)."; exit 4; }
git log --oneline "$old..HEAD" | head -15 | sed 's/^/    /'
was=no; [ -f ~/.nexus-tcc.pid ] && kill -0 "$(cat ~/.nexus-tcc.pid)" 2>/dev/null && was=yes
if echo "$changed" | grep -Eq '(^|/)package(-lock)?\.json$'; then
  echo "  Dependências do Node mudaram: npm install..."
  export NVM_DIR=~/.nvm; . ~/.nvm/nvm.sh; npm install --no-audit --no-fund --loglevel=error || exit 5
fi
if echo "$changed" | grep -Eq '^services/nexus-core/requirements.*\.txt$'; then
  echo "  Dependências do Python mudaram: pip install..."
  services/nexus-core/.venv/bin/pip install -q -r services/nexus-core/requirements.txt || exit 5
fi
if [ "$was" = yes ]; then echo "  Reiniciando o Nexus no Pi..."; $LAUNCHER parar >/dev/null; $LAUNCHER ligar | tail -n 4; fi
echo "  Pi atualizado."
'@

function Update-Pi {
    $piHost = Find-PiHost
    if (-not $piHost) { Say "Sem IP do Pi; puxei só aqui." DarkGray; return }
    Write-Host ""
    Say "Raspberry Pi ($piHost)" Cyan
    $code = Invoke-Pi $piHost '' $PiUpdateScript $(if ($Guardar) { '--guardar' } else { '' })
    if ($code -eq 3) {
        if (Confirm-Choice 'Guardar essas mudanças no stash do Pi e puxar?') {
            $code = Invoke-Pi $piHost '' $PiUpdateScript '--guardar'
        } else {
            Say "Não puxei no Pi. (Sem perguntar: npm run nexus -- atualizar -Guardar)" DarkGray
        }
    }
}

function Update-All {
    New-Screen 'Puxar alterações' ''
    $before = Get-Status
    $deps = Update-Here
    if ($deps -and ($before.Core -or $before.Device -or $before.Desktop)) {
        Say "Reiniciando este PC para carregar as dependências novas..." Cyan
        Restart-Local
    } elseif ($before.Core -or $before.Desktop) {
        Say "O que está ligado aqui recarrega sozinho." DarkGray
    }
    Update-Pi
}

# --- Enviar para o Pi -----------------------------------------------------

# O que mudou desde o último commit: arquivos para mandar e arquivos apagados.
# O .env de cada lugar e o package-lock.json ficam de fora: cada máquina tem o seu.
function Get-WorkingChanges {
    $raw = (& git -c core.quotepath=off status --porcelain=v1 -z --untracked-files=all) -join "`n"
    $parts = $raw.Split([char]0)
    $send = New-Object System.Collections.Generic.List[string]
    $delete = New-Object System.Collections.Generic.List[string]
    for ($i = 0; $i -lt $parts.Count; $i++) {
        $entry = $parts[$i]
        if ($entry.Length -lt 4) { continue }
        $code = $entry.Substring(0, 2)
        $path = $entry.Substring(3)
        if ($code[0] -in 'R', 'C') { $old = $parts[$i + 1]; $i++; if ($code[0] -eq 'R') { $delete.Add($old) } }
        if ($path -match '(^|/)\.env(\.[^/]*)?$' -or $path -eq 'package-lock.json') { continue }
        if ($code -match 'D') { $delete.Add($path) } else { $send.Add($path) }
    }
    return @{ Send = @($send); Delete = @($delete) }
}

# SHA-256 do arquivo como ele fica no Pi: texto com LF no lugar de CRLF.
function Get-PiHash([string]$path) {
    $bytes = [IO.File]::ReadAllBytes((Join-Path $Repo $path))
    if ([Array]::IndexOf($bytes, [byte]0) -lt 0) {
        $out = New-Object System.Collections.Generic.List[byte] $bytes.Length
        for ($i = 0; $i -lt $bytes.Length; $i++) {
            if ($bytes[$i] -eq 13 -and ($i + 1 -eq $bytes.Length -or $bytes[$i + 1] -eq 10)) { continue }
            $out.Add($bytes[$i])
        }
        $bytes = $out.ToArray()
    }
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try { return (($sha.ComputeHash($bytes) | ForEach-Object { $_.ToString('x2') }) -join '') } finally { $sha.Dispose() }
}

# Só conta como dependência nova o que muda as listas de pacotes: um package.json
# que mudou só nos "scripts" não pede npm install.
function Test-DependencyChange([string[]]$paths) {
    if ($paths -match $PythonDeps -or $paths -contains 'package-lock.json') { return $true }
    foreach ($path in ($paths -match '(^|/)package\.json$')) {
        try {
            $before = (& git show "HEAD:$path" 2>$null) -join "`n" | ConvertFrom-Json
            $after = Get-Content (Join-Path $Repo $path) -Raw | ConvertFrom-Json
        } catch { return $true }
        if (-not $before) { return $true }
        foreach ($section in 'dependencies', 'devDependencies', 'optionalDependencies', 'peerDependencies') {
            if (($before.$section | ConvertTo-Json -Compress) -ne ($after.$section | ConvertTo-Json -Compress)) { return $true }
        }
    }
    return $false
}

function ConvertTo-BashWord([string]$text) { return "'" + $text.Replace("'", "'\''") + "'" }

function Send-ToPi {
    New-Screen 'Enviar para o Pi' ''
    $piHost = Resolve-PiHost
    if (-not $piHost) { return }
    Push-Location $Repo
    try {
        $head = (& git rev-parse HEAD).Trim()
        $piHead = & ssh.exe @SshArgs "$PiUser@$piHost" 'cd ~/nexus && git rev-parse HEAD' 2>$null
        if ($LASTEXITCODE -eq 255) { Show-PiUnreachable $piHost; return }
        $piHead = ([string]$piHead).Trim()
        if ($piHead -ne $head) {
            Say "O Pi está no commit $($piHead.Substring(0, [Math]::Min(7, $piHead.Length))) e este PC no $($head.Substring(0, 7))." Yellow
            Say "Mande só a partir do mesmo ponto: faça o push daqui e use 'Puxar alterações'." Gray
            return
        }
        $changes = Get-WorkingChanges
        $send = $changes.Send
        $delete = $changes.Delete
        if (-not $send.Count -and -not $delete.Count) { Say "Nada para enviar: não há mudanças sem commit aqui." Green; return }
        Say "Mandando $($send.Count) arquivo(s)$(if ($delete.Count) { " e apagando $($delete.Count)" }) no Pi ($piHost)..." Cyan
        $send + $delete | Select-Object -First 12 | ForEach-Object { Say "  $_" Gray }
        if (($send.Count + $delete.Count) -gt 12) { Say "  ... e mais $($send.Count + $delete.Count - 12)" Gray }

        if ($send.Count) {
            # O tar vai por um .cmd: no PowerShell 5.1, o pipe entre programas estraga bytes.
            $list = Join-Path $env:TEMP 'nexus-enviar.txt'
            $batch = Join-Path $env:TEMP 'nexus-enviar.cmd'
            [IO.File]::WriteAllText($list, (($send -join "`n") + "`n"), (New-Object System.Text.UTF8Encoding $false))
            $line = "tar.exe -cf - -T `"$list`" | ssh.exe $($SshArgs -join ' ') $PiUser@$piHost `"cd ~/nexus && tar -xf -`""
            [IO.File]::WriteAllText($batch, "@echo off`r`ncd /d `"$Repo`"`r`n$line`r`nexit /b %errorlevel%`r`n", (New-Object System.Text.ASCIIEncoding))
            & cmd.exe /c "`"$batch`""
            if ($LASTEXITCODE -ne 0) { Say "A cópia falhou (código $LASTEXITCODE)." Red; return }
        }

        # No Pi: texto com LF (como no git), apaga o que foi apagado aqui e devolve os hashes.
        $words = ($send | ForEach-Object { ConvertTo-BashWord $_ }) -join ' '
        $gone = ($delete | ForEach-Object { ConvertTo-BashWord $_ }) -join ' '
        $script = "cd ~/nexus || exit 1`n"
        if ($send.Count) { $script += "for f in $words; do [ -f `"`$f`" ] && grep -Iq . `"`$f`" && sed -i 's/\r`$//' `"`$f`"; done`nsha256sum $words`n" }
        if ($delete.Count) { $script += "rm -f -- $gone`n" }
        $remote = @($script | & ssh.exe @SshArgs "$PiUser@$piHost" $PiStdin)
        $hashes = @{}
        foreach ($row in $remote) { if ($row -match '^([0-9a-f]{64})\s+\*?(.+)$') { $hashes[$Matches[2]] = $Matches[1] } }
        $wrong = @($send | Where-Object { $hashes[$_] -ne (Get-PiHash $_) })
        if ($wrong.Count) {
            Say "Estes ficaram diferentes no Pi:" Red
            $wrong | ForEach-Object { Say "  $_" Red }
            return
        }
        Write-Host ""
        Say "Pronto: o Pi tem o mesmo conteúdo deste PC (conferido arquivo por arquivo)." Green
        Say "O Core e as telas do Pi recarregam sozinhos." DarkGray
        if (Test-DependencyChange $send) {
            Say "Atenção: dependências mudaram; rode o npm install / pip install no Pi e reinicie." Yellow
        }
    } finally { Pop-Location }
}

# --- Log e chave ----------------------------------------------------------

function Show-Status {
    New-Screen 'O que está ligado'
    if (-not $Interactive) { Write-StatusRows (Get-Status); return }
    $top = [Console]::CursorTop
    [Console]::CursorVisible = $false
    try {
        do {
            $status = Get-Status
            [Console]::SetCursorPosition(0, $top)
            Write-StatusRows $status
            Write-Host ""
            Say ("Atualizado às {0:HH:mm:ss}" -f (Get-Date)) DarkGray
        } until (Wait-Escape 2000)
    } finally { [Console]::CursorVisible = $true }
}

function Show-PiLog {
    New-Screen 'Log do Pi (ao vivo)'
    $piHost = Resolve-PiHost
    if (-not $piHost) { Wait-Back; return }
    if (-not $Interactive) { [void](Invoke-Pi $piHost "tail -n 40 $PiLog"); return }
    # -n: o ssh não lê o teclado, então o Esc chega aqui e não no Pi.
    $tail = Start-Process ssh.exe -NoNewWindow -PassThru -ArgumentList (@('-n', '-T') + $SshArgs + @("$PiUser@$piHost", "tail -n 40 -F $PiLog"))
    try {
        while (-not $tail.HasExited) {
            if (Wait-Escape 200) { break }
        }
        if ($tail.ExitCode -eq 255) { Show-PiUnreachable $piHost; Wait-Back }
    } finally {
        if (-not $tail.HasExited) { $tail.Kill() }
    }
}

function Set-PiKey {
    New-Screen 'Entrar no Pi sem senha' ''
    $piHost = Resolve-PiHost
    if (-not $piHost) { return }
    $key = Join-Path $HOME '.ssh\id_ed25519'
    if (-not (Test-Path "$key.pub")) {
        Say "Criando a chave deste PC..." Cyan
        New-Item -ItemType Directory -Force (Split-Path $key) | Out-Null
        # Senha vazia: o PowerShell 7.3+ passa '' como argumento; o 5.1 precisa de '""'.
        $empty = if ($PSVersionTable.PSVersion -ge [version]'7.3') { '' } else { '""' }
        & ssh-keygen.exe -t ed25519 -N $empty -f $key -q
    }
    Say "Digite a senha do Pi UMA vez. Depois disso não pede mais." Yellow
    # Acrescenta a chave só se ela ainda não estiver lá. Sem aspas duplas no comando:
    # o PowerShell 5.1 não as escapa ao chamar o ssh.exe.
    Get-Content "$key.pub" | & ssh.exe -o ConnectTimeout=5 "$PiUser@$piHost" 'umask 077; mkdir -p ~/.ssh; tr -d ''\r'' > ~/.ssh/nexus_pc.pub; grep -qxFf ~/.ssh/nexus_pc.pub ~/.ssh/authorized_keys 2>/dev/null || cat ~/.ssh/nexus_pc.pub >> ~/.ssh/authorized_keys; rm -f ~/.ssh/nexus_pc.pub'
    if ($LASTEXITCODE -eq 0) { Say "Pronto: o Pi aceita este PC sem senha." Green } else { Say "Não deu certo. Confira a senha e o IP ($piHost)." Red }
}

# --- Menu -----------------------------------------------------------------

function Read-Usage {
    $usage = @{ last = ''; counts = @{} }
    try {
        $saved = Get-Content $UsageFile -Raw -ErrorAction Stop | ConvertFrom-Json
        if ($saved.last) { $usage.last = [string]$saved.last }
        if ($saved.counts) { $saved.counts.PSObject.Properties | ForEach-Object { $usage.counts[$_.Name] = [int]$_.Value } }
    } catch { }
    return $usage
}

function Save-Usage([string]$key) {
    if (-not ($StartModes | Where-Object { $_.Key -eq $key })) { return }
    $usage = Read-Usage
    $usage.last = $key
    $usage.counts[$key] = 1 + [int]$usage.counts[$key]
    try {
        New-Item -ItemType Directory -Force (Split-Path $UsageFile) | Out-Null
        $usage | ConvertTo-Json | Set-Content $UsageFile -Encoding UTF8
    } catch { }
}

function Get-MenuItems {
    $usage = Read-Usage
    # Mais usado primeiro; empate fica na ordem padrão. As teclas 1, 2, 3 seguem essa ordem.
    $index = 0
    $sorted = @($StartModes | ForEach-Object { [pscustomobject]@{ Mode = $_; Count = [int]$usage.counts[$_.Key]; Order = $index++ } } |
        Sort-Object @{ Expression = 'Count'; Descending = $true }, Order | ForEach-Object { $_.Mode })
    $numbered = @()
    for ($i = 0; $i -lt $sorted.Count; $i++) { $numbered += @{ Key = $sorted[$i].Key; Hot = [string]($i + 1); Label = $sorted[$i].Label; Hint = $sorted[$i].Hint } }
    return @{ Items = $numbered + $ToolModes; Last = $usage.last }
}

function Find-Hotkey($items, [string]$char) {
    $char = $char.ToLowerInvariant()
    if ($char -eq 'q') { $char = '0' }
    foreach ($item in $items) { if ($item.Hot -eq $char) { return $item.Key } }
    return $null
}

function Write-Menu($items, [int]$selected, [string]$last) {
    $labelWidth = ($items | ForEach-Object { $_.Label.Length } | Measure-Object -Maximum).Maximum
    for ($i = 0; $i -lt $items.Count; $i++) {
        # Linha em branco entre "subir" e as ferramentas.
        if ($i -eq $StartModes.Count) { Write-Row @(, @('', 'Gray')) }
        $item = $items[$i]
        $isSelected = $i -eq $selected
        $label = ("{0}  {1}" -f $item.Hot, $item.Label.PadRight($labelWidth))
        $hint = if ($item.Hint) { "   $($item.Hint)" } else { '' }
        $tag = if ($item.Key -eq $last) { '   (último usado)' } else { '' }
        Write-Row @(
            @($(if ($isSelected) { '  > ' } else { '    ' }), 'Cyan'),
            @($label, $(if ($isSelected) { 'Cyan' } else { 'Gray' })),
            @($hint, 'DarkGray'),
            @($tag, 'DarkGreen')
        )
    }
}

function Show-Menu {
    $menu = Get-MenuItems
    $items = $menu.Items
    $selected = 0
    for ($i = 0; $i -lt $items.Count; $i++) { if ($items[$i].Key -eq $menu.Last) { $selected = $i } }

    # O menu aparece já; o que está ligado chega em seguida, sem travar a tela.
    $probe = Start-StatusProbe
    if ($Interactive) { [Console]::Clear() }
    Show-Banner
    $statusTop = if ($Interactive) { [Console]::CursorTop } else { 0 }
    Write-Row @(, @('  Conferindo o que está ligado...', 'DarkGray'))
    Write-Host ""

    # Sem teclado de verdade (entrada redirecionada), cai no "digite a tecla".
    if (-not $Interactive) {
        $status = Complete-StatusProbe $probe
        if ($status) { Say (Get-StatusSummary $status) DarkGray }
        Write-Menu $items $selected $menu.Last
        $answer = Read-Host '  Tecla (Enter = selecionado)'
        if (-not $answer) { return $items[$selected].Key }
        $key = Find-Hotkey $items $answer.Trim()
        if ($key) { return $key }
        return 'sair'
    }

    [Console]::CursorVisible = $false
    try {
        $top = $null
        while ($true) {
            if ($null -ne $top) { [Console]::SetCursorPosition(0, $top) }
            Write-Menu $items $selected $menu.Last
            Write-Host ""
            Say "setas escolhem  -  Enter confirma  -  a tecla vai direto  -  Esc sai" DarkGray
            # Mede o topo DEPOIS de desenhar: se a janela for baixa e a tela rolar,
            # o redesenho continua no lugar certo (itens + linha em branco + rodapé).
            if ($null -eq $top) {
                $shift = [Math]::Max(0, ($statusTop + 2 + $items.Count + 3) - [Console]::CursorTop)
                $top = [Math]::Max(0, [Console]::CursorTop - ($items.Count + 3))
                $statusTop = [Math]::Max(0, $statusTop - $shift)
            }
            while (-not [Console]::KeyAvailable) {
                if ($probe -and $probe.Handle.IsCompleted) {
                    $status = Complete-StatusProbe $probe
                    $probe = $null
                    if ($status) {
                        $x = [Console]::CursorLeft; $y = [Console]::CursorTop
                        [Console]::SetCursorPosition(0, $statusTop)
                        Write-Row @(, @("  $(Get-StatusSummary $status)", $(if ($status.Core -and $status.Pi) { 'Yellow' } else { 'DarkGray' })))
                        [Console]::SetCursorPosition($x, $y)
                    }
                }
                Start-Sleep -Milliseconds 30
            }
            $key = [Console]::ReadKey($true)
            switch ($key.Key) {
                'UpArrow'   { $selected = ($selected - 1 + $items.Count) % $items.Count }
                'DownArrow' { $selected = ($selected + 1) % $items.Count }
                'Enter'     { return $items[$selected].Key }
                'Escape'    { return 'sair' }
                default {
                    $hot = Find-Hotkey $items ([string]$key.KeyChar)
                    if ($hot) { return $hot }
                }
            }
        }
    } finally {
        [Console]::CursorVisible = $true
        if ($probe) { $probe.Shell.Dispose() }
    }
}

# Roda um modo. Devolve $true quando o menu deve fechar (o modo tomou o terminal).
function Invoke-Mode([string]$key) {
    Save-Usage $key
    switch ($key) {
        'local'      { Start-Local; return $true }
        'local-pair' { Start-Local -Pair; return $true }
        'pi'         { Start-Pi; Wait-Back }
        'reiniciar'  { Restart-Running; Wait-Back }
        'atualizar'  { Update-All; Wait-Back }
        'enviar'     { Send-ToPi; Wait-Back }
        'abrir'      { Open-Desktop; if ($Interactive) { Start-Sleep -Milliseconds 600 } }
        'desligar'   { Stop-Everything; Wait-Back }
        'parar'      { Stop-Here; Wait-Back }
        'pi-parar'   { Stop-Pi; Wait-Back }
        'pi-log'     { Show-PiLog }
        'status'     { Show-Status }
        'pi-chave'   { Set-PiKey; Wait-Back }
        'sair'       { return $true }
        default {
            Say "Modo desconhecido: $key" Red
            Say "Use: local, local-pair, pi, reiniciar, atualizar, enviar, abrir, desligar, parar, pi-parar, pi-log, status, pi-chave" Gray
            exit 1
        }
    }
    return $false
}

if ($Mode) {
    [void](Invoke-Mode $Mode)
    exit 0
}

while ($true) {
    if (Invoke-Mode (Show-Menu)) { break }
    if (-not $Interactive) { break }
}
if ($Interactive) { [Console]::Clear() }
