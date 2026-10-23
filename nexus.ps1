# Nexus - um comando para subir cada ambiente.
# Uso:
#   npm run nexus                  -> menu (setas + Enter; Esc volta)
#   npm run nexus -- local         -> tudo neste PC
#   npm run nexus -- local-pair    -> tudo neste PC + celular na rede
#   npm run nexus -- pi            -> Core no Raspberry Pi + agente neste PC
#   npm run nexus -- pi-parar      -> desliga o Nexus no Pi
#   npm run nexus -- pi-log        -> log do Pi ao vivo
#   npm run nexus -- status        -> o que está ligado agora
#   npm run nexus -- pi-chave      -> (uma vez) entrar no Pi sem digitar a senha
# O IP do Pi vem de NEXUS_AGENT_CORE_URL em ~/.nexus/agent.env, ou de -PiHost.
# Arquivo em UTF-8 com BOM: sem ele o PowerShell 5.1 estraga os acentos.
param(
    [string]$Mode,
    [string]$PiHost
)

# Sem 'Stop': no PowerShell 5.1 qualquer linha de stderr do ssh viraria erro fatal.
$PiUser = 'nexus'
$PiLauncher = '~/.local/bin/nexus-tcc'
$PiLog = '~/nexus-tcc.log'
$AgentEnv = Join-Path $HOME '.nexus\agent.env'
$UsageFile = Join-Path $HOME '.nexus\cli.json'
$Interactive = -not [Console]::IsInputRedirected -and -not [Console]::IsOutputRedirected

# Modos de subir: os mais usados sobem na lista. Ferramentas ficam sempre embaixo.
$StartModes = @(
    @{ Key = 'pi';         Label = 'Raspberry Pi';      Hint = 'Core no Pi, agente neste PC' },
    @{ Key = 'local';      Label = 'Este PC';           Hint = 'tudo aqui, só localhost' },
    @{ Key = 'local-pair'; Label = 'Este PC + celular'; Hint = 'tudo aqui, aberto na rede (pair)' }
)
$ToolModes = @(
    @{ Key = 'status';   Label = 'O que está ligado';      Hint = 'atualiza sozinho' },
    @{ Key = 'pi-log';   Label = 'Log do Pi';              Hint = 'ao vivo' },
    @{ Key = 'pi-parar'; Label = 'Desligar o Pi';          Hint = 'e o agente deste PC' },
    @{ Key = 'pi-chave'; Label = 'Entrar no Pi sem senha'; Hint = 'só na primeira vez' },
    @{ Key = 'sair';     Label = 'Sair';                   Hint = '' }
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
        if ($part.Count -gt 2 -and $part[2]) {
            Write-Host $text -ForegroundColor $part[1] -BackgroundColor $part[2] -NoNewline
        } else {
            Write-Host $text -ForegroundColor $part[1] -NoNewline
        }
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
        Start-Sleep -Milliseconds 80
    }
    return $false
}

# --- Pi, Core e agente ----------------------------------------------------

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

# Qualquer resposta HTTP (até 401 sem token) quer dizer que o Core está de pé.
function Test-Core([string]$hostName) {
    $code = & curl.exe -s -o NUL -m 2 -w '%{http_code}' "http://${hostName}:8000/health" 2>$null
    return ($code -and $code -ne '000')
}

function Get-AgentProcesses {
    return @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like '*-m nexus_agent*' })
}

function Invoke-Pi([string]$piHost, [string]$command) {
    # Out-Host: a saída do Pi vai para a tela, e a função devolve só o código.
    & ssh.exe -o BatchMode=yes -o ConnectTimeout=5 "$PiUser@$piHost" $command | Out-Host
    return $LASTEXITCODE
}

# Devolve o IP do Pi se dá para entrar sem senha; senão explica e devolve $null.
function Connect-Pi {
    $piHost = Resolve-PiHost
    if (-not $piHost) { return $null }
    & ssh.exe -o BatchMode=yes -o ConnectTimeout=5 "$PiUser@$piHost" 'true' 2>$null
    if ($LASTEXITCODE -eq 0) { return $piHost }
    Say "Não consegui entrar no Pi ($piHost) sem senha." Red
    Say "Confira se o Pi está ligado e no cabo. Se for a primeira vez, use" Gray
    Say "a opção 'Entrar no Pi sem senha' (ou: npm run nexus -- pi-chave)." Gray
    return $null
}

# --- Ações ----------------------------------------------------------------

function Start-Local([switch]$Pair) {
    if ($Interactive) { [Console]::Clear() }
    $start = Join-Path $PSScriptRoot 'start.ps1'
    if ($Pair) { & $start -Pair } else { & $start }
}

function Start-Pi {
    New-Screen 'Ligando o Raspberry Pi' ''
    $piHost = Connect-Pi
    if (-not $piHost) { return }
    Say "Ligando o Nexus no Pi ($piHost)..." Cyan
    if ((Invoke-Pi $piHost "$PiLauncher ligar") -ne 0) {
        Say "O Pi não conseguiu ligar. Veja o 'Log do Pi'." Red
        return
    }
    if (Get-AgentProcesses) {
        Say "O agente deste PC já está ligado." Green
    } else {
        Say "Ligando o agente deste PC (música, programas, CPU/RAM) numa janela separada..." Cyan
        Start-Process powershell -ArgumentList '-NoExit', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $PSScriptRoot 'agent.ps1')
    }
    Start-Process "http://${piHost}:5174"
    Write-Host ""
    Say "Pronto." Green
    Say "Desktop (este PC): http://${piHost}:5174"
    Say "Device (celular):  http://${piHost}:5173"
}

function Stop-Pi {
    New-Screen 'Desligar o Pi' ''
    $piHost = Connect-Pi
    if (-not $piHost) { return }
    [void](Invoke-Pi $piHost "$PiLauncher parar")
    $agents = Get-AgentProcesses
    foreach ($agent in $agents) { Stop-Process -Id $agent.ProcessId -Force -ErrorAction SilentlyContinue }
    if ($agents) { Say "Agente deste PC desligado." Green }
}

function Get-StatusRows {
    $piHost = Find-PiHost
    $local = Test-Core 'localhost'
    $pi = $piHost -and (Test-Core $piHost)
    $agent = [bool](Get-AgentProcesses)
    $rows = @(
        @('Core neste PC', $local),
        @("Core no Pi ($(if ($piHost) { $piHost } else { 'sem IP' }))", $pi),
        @('Agente deste PC', $agent)
    )
    return @{ Rows = $rows; BothCores = ($local -and $pi) }
}

function Write-StatusRows($status) {
    foreach ($row in $status.Rows) {
        $on = [bool]$row[1]
        Write-Row @(
            @(("  {0,-28}" -f $row[0]), 'Gray'),
            @($(if ($on) { '* ligado' } else { '- desligado' }), $(if ($on) { 'Green' } else { 'DarkGray' }))
        )
    }
    if ($status.BothCores) {
        Write-Row @(, @('  Atenção: os dois Cores estão ligados. Use só um por vez.', 'Yellow'))
    } else {
        Write-Row @(, @('', 'Gray'))
    }
}

function Show-Status {
    New-Screen 'O que está ligado'
    if (-not $Interactive) { Write-StatusRows (Get-StatusRows); return }
    $top = [Console]::CursorTop
    [Console]::CursorVisible = $false
    try {
        do {
            $status = Get-StatusRows
            [Console]::SetCursorPosition(0, $top)
            Write-StatusRows $status
            Write-Host ""
            Say ("Atualizado às {0:HH:mm:ss}" -f (Get-Date)) DarkGray
        } until (Wait-Escape 3000)
    } finally { [Console]::CursorVisible = $true }
}

function Show-PiLog {
    New-Screen 'Log do Pi (ao vivo)'
    $piHost = Connect-Pi
    if (-not $piHost) { Wait-Back; return }
    if (-not $Interactive) { [void](Invoke-Pi $piHost "tail -n 40 $PiLog"); return }
    # -n: o ssh não lê o teclado, então o Esc chega aqui e não no Pi.
    $tail = Start-Process ssh.exe -NoNewWindow -PassThru -ArgumentList @(
        '-n', '-T', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=5', "$PiUser@$piHost", "tail -n 40 -F $PiLog")
    try {
        while (-not $tail.HasExited) {
            if (Wait-Escape 200) { break }
        }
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
    # Mais usado primeiro; empate fica na ordem padrão.
    $index = 0
    $sorted = $StartModes | ForEach-Object { [pscustomobject]@{ Mode = $_; Count = [int]$usage.counts[$_.Key]; Order = $index++ } } |
        Sort-Object @{ Expression = 'Count'; Descending = $true }, Order | ForEach-Object { $_.Mode }
    return @{ Items = @($sorted) + $ToolModes; Last = $usage.last }
}

function Get-ItemNumber($items, [int]$i) {
    if ($items[$i].Key -eq 'sair') { return '0' }
    return [string]($i + 1)
}

function Write-Menu($items, [int]$selected, [string]$last) {
    $labelWidth = ($items | ForEach-Object { $_.Label.Length } | Measure-Object -Maximum).Maximum
    for ($i = 0; $i -lt $items.Count; $i++) {
        # Linha em branco entre "subir" e as ferramentas.
        if ($i -eq $StartModes.Count) { Write-Row @(, @('', 'Gray')) }
        $item = $items[$i]
        $isSelected = $i -eq $selected
        $label = ("{0} - {1}" -f (Get-ItemNumber $items $i), $item.Label.PadRight($labelWidth))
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

    if ($Interactive) { [Console]::Clear() }
    Show-Banner
    $status = Get-StatusRows
    $on = @($status.Rows | Where-Object { $_[1] } | ForEach-Object { $_[0] })
    Say $(if ($on) { 'Ligado agora: ' + ($on -join ', ') } else { 'Nada ligado agora.' }) DarkGray
    Write-Host ""

    # Sem teclado de verdade (entrada redirecionada), cai no "digite o número".
    if (-not $Interactive) {
        Write-Menu $items $selected $menu.Last
        $answer = Read-Host '  Número (Enter = selecionado)'
        if (-not $answer) { return $items[$selected].Key }
        for ($i = 0; $i -lt $items.Count; $i++) { if ((Get-ItemNumber $items $i) -eq $answer.Trim()) { return $items[$i].Key } }
        return 'sair'
    }

    [Console]::CursorVisible = $false
    try {
        $top = $null
        while ($true) {
            if ($null -ne $top) { [Console]::SetCursorPosition(0, $top) }
            Write-Menu $items $selected $menu.Last
            Write-Host ""
            Say "setas escolhem  -  Enter confirma  -  número vai direto  -  Esc sai" DarkGray
            # Mede o topo DEPOIS de desenhar: se a janela for baixa e a tela rolar,
            # o redesenho continua no lugar certo (itens + linha em branco + rodapé).
            if ($null -eq $top) { $top = [Math]::Max(0, [Console]::CursorTop - ($items.Count + 3)) }
            $key = [Console]::ReadKey($true)
            switch ($key.Key) {
                'UpArrow'   { $selected = ($selected - 1 + $items.Count) % $items.Count }
                'DownArrow' { $selected = ($selected + 1) % $items.Count }
                'Enter'     { return $items[$selected].Key }
                'Escape'    { return 'sair' }
                default {
                    for ($i = 0; $i -lt $items.Count; $i++) {
                        if ((Get-ItemNumber $items $i) -eq [string]$key.KeyChar) { return $items[$i].Key }
                    }
                }
            }
        }
    } finally {
        [Console]::CursorVisible = $true
    }
}

# Roda um modo. Devolve $true quando o menu deve fechar (o modo tomou o terminal).
function Invoke-Mode([string]$key) {
    Save-Usage $key
    switch ($key) {
        'local'      { Start-Local; return $true }
        'local-pair' { Start-Local -Pair; return $true }
        'pi'         { Start-Pi; Wait-Back }
        'pi-parar'   { Stop-Pi; Wait-Back }
        'pi-log'     { Show-PiLog }
        'status'     { Show-Status }
        'pi-chave'   { Set-PiKey; Wait-Back }
        'sair'       { return $true }
        default {
            Say "Modo desconhecido: $key" Red
            Say "Use: local, local-pair, pi, pi-parar, pi-log, status, pi-chave" Gray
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
