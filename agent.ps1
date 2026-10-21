# Liga o Nexus Agent neste PC (mídia, abrir programas, CPU/RAM) e conecta no Core do Pi.
# Uso: npm run agent                         (lê ~/.nexus/agent.env)
#      npm run agent -- -Core http://192.168.1.31:8000
param([string]$Core)

$python = Join-Path $PSScriptRoot 'services\nexus-core\.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    Write-Host 'ERRO: ambiente Python nao encontrado. Rode primeiro: npm run setup' -ForegroundColor Red
    exit 1
}

$agentArgs = @('-m', 'nexus_agent')
if ($Core) { $agentArgs += @('--core', $Core) }

Push-Location (Join-Path $PSScriptRoot 'services\nexus-core')
try {
    & $python @agentArgs
} finally {
    Pop-Location
}
