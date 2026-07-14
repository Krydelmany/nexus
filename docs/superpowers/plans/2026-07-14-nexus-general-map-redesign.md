# Nexus General Map Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reorganizar o Mapa Geral do Nexus como uma sequência amigável de cinco etapas, compreensível em aproximadamente 15 segundos.

**Architecture:** O Canvas será uma linha do tempo horizontal com cinco cartões de texto e quatro conexões retas. Uma segunda faixa terá três portas de aprofundamento sem arestas, evitando cruzamentos e preservando a navegação por wikilinks.

**Tech Stack:** Obsidian JSON Canvas, Markdown em nós de texto e PowerShell para verificação estrutural.

## Global Constraints

- Modificar somente `C:\Users\giovani\Documents\Nexus — Manual do Giovani\01 · Mapas\Mapa Geral do Nexus.canvas` no Vault.
- Não alterar arquivos do projeto Nexus durante a implementação do Canvas.
- Usar cartões de texto; não usar nós `file`, que exibem o bloco `Propriedades`.
- Usar travessão somente dentro dos nomes reais de notas; os aliases visíveis não terão travessões.
- Manter cinco etapas principais, três cartões de aprofundamento e quatro arestas horizontais.
- Nenhuma aresta secundária será criada.
- Preservar links válidos para as notas técnicas existentes.

---

### Task 1: Substituir o mapa técnico pela linha do tempo amigável

**Files:**
- Create temporarily: `C:\tmp\nexus-vault-build\verify-general-map.ps1`
- Modify: `C:\Users\giovani\Documents\Nexus — Manual do Giovani\01 · Mapas\Mapa Geral do Nexus.canvas`
- Test: `C:\tmp\nexus-vault-build\verify-general-map.ps1`

**Interfaces:**
- Consumes: notas existentes do Vault referenciadas pelos wikilinks dos cartões.
- Produces: JSON Canvas com 11 nós, quatro arestas, zero nós `file` e oito cartões navegáveis.

- [ ] **Step 1: Criar o verificador estrutural que representa o design aprovado**

Criar `C:\tmp\nexus-vault-build\verify-general-map.ps1` com:

```powershell
param([Parameter(Mandatory = $true)][string]$VaultPath)

$ErrorActionPreference = 'Stop'
$canvasPath = Join-Path $VaultPath '01 · Mapas/Mapa Geral do Nexus.canvas'
$canvas = Get-Content -Raw -LiteralPath $canvasPath | ConvertFrom-Json
$errors = [System.Collections.Generic.List[string]]::new()

$expectedStages = @(
  @{ id = 'stage-request'; x = 0 },
  @{ id = 'stage-intent'; x = 580 },
  @{ id = 'stage-tool'; x = 1160 },
  @{ id = 'stage-layout'; x = 1740 },
  @{ id = 'stage-device'; x = 2320 }
)

if (@($canvas.nodes).Count -ne 11) { $errors.Add('O mapa deve ter 11 nós.') }
if (@($canvas.nodes | Where-Object type -eq 'file').Count -ne 0) { $errors.Add('O mapa não pode ter nós file.') }
if (@($canvas.nodes | Where-Object type -eq 'group').Count -ne 2) { $errors.Add('O mapa deve ter dois grupos.') }
if (@($canvas.edges).Count -ne 4) { $errors.Add('O mapa deve ter quatro arestas.') }

foreach ($expected in $expectedStages) {
  $node = $canvas.nodes | Where-Object id -eq $expected.id
  if ($null -eq $node) {
    $errors.Add("Etapa ausente: $($expected.id)")
    continue
  }
  if ($node.type -ne 'text' -or $node.x -ne $expected.x -or $node.y -ne 0) {
    $errors.Add("Geometria incorreta: $($expected.id)")
  }
  if ($node.width -lt 430 -or $node.height -lt 220) {
    $errors.Add("Cartão pequeno demais: $($expected.id)")
  }
}

$expectedEdges = @(
  @('stage-request', 'stage-intent'),
  @('stage-intent', 'stage-tool'),
  @('stage-tool', 'stage-layout'),
  @('stage-layout', 'stage-device')
)

foreach ($pair in $expectedEdges) {
  $edge = $canvas.edges | Where-Object { $_.fromNode -eq $pair[0] -and $_.toNode -eq $pair[1] }
  if ($null -eq $edge) {
    $errors.Add("Aresta ausente: $($pair[0]) -> $($pair[1])")
  } elseif ($edge.fromSide -ne 'right' -or $edge.toSide -ne 'left') {
    $errors.Add("Aresta não horizontal: $($pair[0]) -> $($pair[1])")
  }
}

$textNodes = @($canvas.nodes | Where-Object type -eq 'text')
foreach ($node in $textNodes) {
  $visibleText = [regex]::Replace($node.text, '\[\[[^\]|]+\|([^\]]+)\]\]', '$1')
  if ($visibleText.Contains('—')) {
    $errors.Add("Travessão visível no nó: $($node.id)")
  }
  foreach ($match in [regex]::Matches($node.text, '\[\[([^\]|#]+)')) {
    $target = $match.Groups[1].Value.Trim()
    $mdPath = Join-Path $VaultPath ($target + '.md')
    $canvasTarget = Join-Path $VaultPath ($target + '.canvas')
    if (-not (Test-Path -LiteralPath $mdPath) -and -not (Test-Path -LiteralPath $canvasTarget)) {
      $errors.Add("Wikilink ausente: $target")
    }
  }
}

if ($errors.Count -gt 0) {
  $errors | ForEach-Object { Write-Error $_ }
  exit 1
}

Write-Host 'PASS: mapa amigável com cinco etapas, três aprofundamentos e links válidos.'
```

- [ ] **Step 2: Executar o verificador e confirmar que o mapa atual falha**

Run:

```powershell
& 'C:\tmp\nexus-vault-build\verify-general-map.ps1' `
  -VaultPath 'C:\Users\giovani\Documents\Nexus — Manual do Giovani'
```

Expected: FAIL informando que existem nós `file`, mais de quatro arestas e ausência das etapas `stage-*`.

- [ ] **Step 3: Substituir o conteúdo do Canvas pelo layout aprovado**

Escrever o seguinte JSON completo em `Mapa Geral do Nexus.canvas`:

```json
{
  "nodes": [
    {
      "id": "title",
      "type": "text",
      "text": "# Mapa Geral do Nexus\nVeja como uma ideia vira uma interface no Raspberry Pi.",
      "x": 850,
      "y": -520,
      "width": 1020,
      "height": 170,
      "color": "4"
    },
    {
      "id": "main-flow",
      "type": "group",
      "label": "O caminho principal",
      "x": -120,
      "y": -140,
      "width": 2990,
      "height": 500,
      "color": "4"
    },
    {
      "id": "stage-request",
      "type": "text",
      "text": "## 1. Você faz um pedido\nDescreva no Desktop o que precisa ver ou controlar.\n\n[[02 · Fluxos/Fluxo — Chat para Widget|Ver o fluxo completo]]\n[[03 · Componentes/useChatService.ts|Abrir o Desktop]]",
      "x": 0,
      "y": 0,
      "width": 430,
      "height": 230,
      "color": "4"
    },
    {
      "id": "stage-intent",
      "type": "text",
      "text": "## 2. Nexus entende a intenção\nO Gemini escolhe uma ferramenta usando Function Calling.\n\n[[03 · Componentes/llm.py|Como a IA decide]]\n[[03 · Componentes/chat_service.py|Ver a orquestração]]",
      "x": 580,
      "y": 0,
      "width": 430,
      "height": 230,
      "color": "4"
    },
    {
      "id": "stage-tool",
      "type": "text",
      "text": "## 3. Uma ferramenta executa\nUm plugin cria ou atualiza o widget dentro de contratos conhecidos.\n\n[[03 · Componentes/ai_dynamic.py|Conhecer um plugin dinâmico]]",
      "x": 1160,
      "y": 0,
      "width": 430,
      "height": 230,
      "color": "4"
    },
    {
      "id": "stage-layout",
      "type": "text",
      "text": "## 4. O layout é validado\nO grid e o risco são verificados antes da mudança ser aplicada.\n\n[[03 · Componentes/layout_ops.py|Entender o layout]]\n[[03 · Componentes/risk.py|Entender o risco]]",
      "x": 1740,
      "y": 0,
      "width": 430,
      "height": 230,
      "color": "4"
    },
    {
      "id": "stage-device",
      "type": "text",
      "text": "## 5. O Device atualiza\nO Raspberry Pi recebe a configuração e mostra a nova interface.\n\n[[03 · Componentes/useSocketConnection.ts|Ver a atualização]]\n[[03 · Componentes/HtmlWidget.tsx|Ver a renderização]]",
      "x": 2320,
      "y": 0,
      "width": 430,
      "height": 230,
      "color": "4"
    },
    {
      "id": "deep-dive",
      "type": "group",
      "label": "Explore quando precisar",
      "x": -120,
      "y": 520,
      "width": 2990,
      "height": 480
    },
    {
      "id": "detail-security",
      "type": "text",
      "text": "## Segurança e aprovação\nSchemas, Risk Engine, sandbox e confirmação humana limitam o que pode acontecer.\n\n[[01 · Mapas/Segurança — Fronteiras de Confiança|Abrir o mapa de segurança]]",
      "x": 100,
      "y": 670,
      "width": 650,
      "height": 230,
      "color": "1"
    },
    {
      "id": "detail-touch",
      "type": "text",
      "text": "## Interação por toque\nQuando alguém toca no Device, a ação volta ao plugin responsável.\n\n[[02 · Fluxos/Fluxo — Pressionar Botão no Device|Entender o retorno]]",
      "x": 1050,
      "y": 670,
      "width": 650,
      "height": 230,
      "color": "5"
    },
    {
      "id": "detail-evidence",
      "type": "text",
      "text": "## Testes e evidências\nTestes, traces e métricas mostram se o comportamento é reproduzível.\n\n[[05 · Evidências/Como provar que funciona|Ver o plano de evidências]]",
      "x": 2000,
      "y": 670,
      "width": 650,
      "height": 230,
      "color": "2"
    }
  ],
  "edges": [
    {
      "id": "main-1",
      "fromNode": "stage-request",
      "fromSide": "right",
      "toNode": "stage-intent",
      "toSide": "left",
      "label": "interpreta"
    },
    {
      "id": "main-2",
      "fromNode": "stage-intent",
      "fromSide": "right",
      "toNode": "stage-tool",
      "toSide": "left",
      "label": "executa"
    },
    {
      "id": "main-3",
      "fromNode": "stage-tool",
      "fromSide": "right",
      "toNode": "stage-layout",
      "toSide": "left",
      "label": "valida"
    },
    {
      "id": "main-4",
      "fromNode": "stage-layout",
      "fromSide": "right",
      "toNode": "stage-device",
      "toSide": "left",
      "label": "envia"
    }
  ]
}
```

- [ ] **Step 4: Executar o verificador específico e o verificador completo do Vault**

Run:

```powershell
& 'C:\tmp\nexus-vault-build\verify-general-map.ps1' `
  -VaultPath 'C:\Users\giovani\Documents\Nexus — Manual do Giovani'

& 'C:\tmp\nexus-vault-build\verify-vault.ps1' `
  -VaultPath 'C:\Users\giovani\Documents\Nexus — Manual do Giovani' `
  -ProjectPath 'C:\Users\giovani\Documents\Programming\nexus'
```

Expected:

```text
PASS: mapa amigável com cinco etapas, três aprofundamentos e links válidos.
PASS: vault estruturalmente válido
```

- [ ] **Step 5: Abrir o Canvas no Obsidian e conferir a leitura visual**

Abrir o arquivo por URI:

```powershell
$note = 'C:\Users\giovani\Documents\Nexus — Manual do Giovani\01 · Mapas\Mapa Geral do Nexus.canvas'
$uri = 'obsidian://open?path=' + [Uri]::EscapeDataString($note)
Start-Process -FilePath 'C:\Users\giovani\AppData\Local\Programs\Obsidian\Obsidian.exe' -ArgumentList $uri
```

Conferir no Obsidian:

- As cinco etapas formam uma linha única.
- Há espaço visível entre todos os cartões.
- As quatro conexões não se cruzam.
- Os três aprofundamentos ficam claramente separados.
- Nenhum cartão mostra `Propriedades`.
- Os títulos visíveis não usam travessões.

Não há commit do Canvas porque o Vault fica fora do repositório Git. O plano e a especificação são os únicos arquivos versionados no projeto.
