# Nexus TCC Architecture Diagram Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Criar uma figura acadêmica da arquitetura geral do Nexus em SVG vetorial, acompanhada de PNG em alta resolução e instruções de inserção no Word.

**Architecture:** O SVG será o arquivo mestre e conterá somente formas, linhas e textos vetoriais, organizados ao redor do Nexus Core. Um verificador temporário validará estrutura, conteúdo, geometria e ausência de recursos externos; o PNG será derivado do SVG com `sharp`, e a compatibilidade será testada importando a figura no Microsoft Word e exportando um PDF de inspeção.

**Tech Stack:** SVG 1.1/2 compatível com Microsoft Word, PowerShell 7, Node.js com `sharp`, Microsoft Word 16 via COM e Poppler para renderização do PDF de teste.

## Global Constraints

- Criar os entregáveis somente em `docs/tcc/figures/`.
- O arquivo mestre será `docs/tcc/figures/arquitetura-geral-nexus.svg`.
- O arquivo de compatibilidade será `docs/tcc/figures/arquitetura-geral-nexus.png`.
- O PNG terá fundo branco e largura de `3600` pixels, acima do mínimo aprovado de `3200` pixels.
- A documentação será `docs/tcc/figures/README.md`.
- Usar `viewBox="0 0 1800 1000"` e formato horizontal.
- Usar somente formas, linhas e textos vetoriais; não incluir `<image>`, `<foreignObject>`, `<script>`, recursos externos ou imagens raster embutidas.
- Usar Arial com fallbacks `Helvetica, sans-serif`.
- Manter usuário e Google Gemini fora do limite tracejado `Plataforma Nexus`.
- Manter Desktop, Nexus Core, Device, persistência e observabilidade dentro do limite da plataforma.
- Manter o Nexus Core como maior componente e centro visual.
- Usar somente seis relações: usuário–Desktop, Desktop–Core, Core–Device, Core–Gemini, Core–persistência e Core–observabilidade.
- Não incluir nomes de arquivos, portas, endpoints, eventos Socket.IO, lista de plugins ou detalhes de sandbox.
- O título e a numeração da figura não ficarão dentro do SVG.
- A legenda recomendada será controlada pelo Word.
- Preservar todas as alterações locais preexistentes do usuário.
- Não criar nem commitar testes unitários em `apps/*` ou `services/nexus-core/tests`.

---

### Task 1: Criar e validar o SVG mestre

**Files:**
- Create temporarily: `C:\tmp\nexus-tcc-figure\verify-architecture-figure.ps1`
- Create: `docs/tcc/figures/arquitetura-geral-nexus.svg`

**Interfaces:**
- Consumes: a especificação em `docs/superpowers/specs/2026-07-16-nexus-tcc-architecture-diagram-design.md`.
- Produces: SVG vetorial com IDs estáveis para sete componentes, limite da plataforma e seis relações.

- [ ] **Step 1: Criar o diretório temporário e o verificador estrutural**

Run:

```powershell
New-Item -ItemType Directory -Force -Path 'C:\tmp\nexus-tcc-figure' | Out-Null
```

Criar `C:\tmp\nexus-tcc-figure\verify-architecture-figure.ps1` com:

```powershell
param(
  [Parameter(Mandatory = $true)][string]$FigureDir,
  [switch]$RequireExports
)

$ErrorActionPreference = 'Stop'
$errors = [System.Collections.Generic.List[string]]::new()
$svgPath = Join-Path $FigureDir 'arquitetura-geral-nexus.svg'
$pngPath = Join-Path $FigureDir 'arquitetura-geral-nexus.png'
$readmePath = Join-Path $FigureDir 'README.md'

if (-not (Test-Path -LiteralPath $svgPath)) {
  Write-Error "SVG ausente: $svgPath"
  exit 1
}

$raw = Get-Content -Raw -LiteralPath $svgPath
try {
  [xml]$svg = $raw
} catch {
  Write-Error "SVG inválido: $($_.Exception.Message)"
  exit 1
}

$root = $svg.DocumentElement
if ($root.LocalName -ne 'svg') {
  $errors.Add('O elemento raiz deve ser <svg>.')
}
if ($root.GetAttribute('viewBox') -ne '0 0 1800 1000') {
  $errors.Add('viewBox inesperado.')
}
if ($root.GetAttribute('width') -ne '1800' -or $root.GetAttribute('height') -ne '1000') {
  $errors.Add('Dimensões nominais inesperadas.')
}

$requiredIds = @(
  'background',
  'platform-boundary',
  'platform-label',
  'user',
  'desktop',
  'nexus-core',
  'device',
  'gemini',
  'persistence',
  'observability',
  'relation-user-desktop',
  'relation-desktop-core',
  'relation-core-device',
  'relation-core-gemini',
  'relation-core-persistence',
  'relation-core-observability'
)

foreach ($id in $requiredIds) {
  $nodes = @($svg.SelectNodes("//*[@id='$id']"))
  if ($nodes.Count -ne 1) {
    $errors.Add("ID ausente ou duplicado: $id")
  }
}

$forbiddenElements = @(
  $svg.SelectNodes("//*[local-name()='image']"),
  $svg.SelectNodes("//*[local-name()='foreignObject']"),
  $svg.SelectNodes("//*[local-name()='script']")
)
if (($forbiddenElements | ForEach-Object Count | Measure-Object -Sum).Sum -gt 0) {
  $errors.Add('O SVG contém elementos proibidos.')
}

$withoutNamespaces = $raw -replace 'xmlns(:[A-Za-z0-9_-]+)?="[^"]+"', ''
if ($withoutNamespaces -match 'https?://|data:image|file:') {
  $errors.Add('O SVG contém referência externa ou imagem embutida.')
}

$normalizedText = [regex]::Replace($svg.InnerText, '\s+', ' ').Trim()

$requiredText = @(
  'Plataforma Nexus',
  'Usuário',
  'Objetivo e decisão',
  'Aplicação Desktop',
  'Conversa com o sistema, apresenta mudanças e recebe aprovações.',
  'React 19 + TypeScript',
  'Nexus Core',
  'Orquestra a interface reconfigurável.',
  'Interpreta a intenção com o LLM',
  'Aciona plugins e comandos validados',
  'Controla layout, risco e perfis',
  'Python + FastAPI + Socket.IO',
  'Aplicação Device',
  'Exibe widgets e recebe interações na tela física.',
  'Raspberry Pi + React 19',
  'Google Gemini',
  'Interpretação de linguagem natural e Function Calling.',
  'Serviço externo',
  'Persistência',
  'Layouts, perfis e skins',
  'JSON local',
  'Observabilidade',
  'Eventos, traces e métricas',
  'JSON Lines',
  'Pedido e aprovação',
  'REST, SSE e Socket.IO',
  'Configuração e interação',
  'Gemini API e Function Calling',
  'Estado',
  'Telemetria'
)

foreach ($text in $requiredText) {
  if (-not $normalizedText.Contains($text)) {
    $errors.Add("Texto obrigatório ausente: $text")
  }
}

$boxGeometry = @{
  'user-box' = @('20', '440', '110', '150')
  'desktop-box' = @('220', '410', '350', '240')
  'core-box' = @('680', '335', '440', '400')
  'device-box' = @('1260', '410', '380', '240')
  'gemini-box' = @('690', '40', '420', '155')
  'persistence-box' = @('690', '795', '270', '125')
  'observability-box' = @('1010', '795', '270', '125')
}

foreach ($entry in $boxGeometry.GetEnumerator()) {
  $node = $svg.SelectSingleNode("//*[@id='$($entry.Key)']")
  if ($null -eq $node) {
    $errors.Add("Caixa ausente: $($entry.Key)")
    continue
  }
  $actual = @(
    $node.GetAttribute('x'),
    $node.GetAttribute('y'),
    $node.GetAttribute('width'),
    $node.GetAttribute('height')
  )
  if (($actual -join ',') -ne ($entry.Value -join ',')) {
    $errors.Add("Geometria inesperada: $($entry.Key)")
  }
}

if ($RequireExports) {
  if (-not (Test-Path -LiteralPath $pngPath)) {
    $errors.Add('PNG ausente.')
  } else {
    Add-Type -AssemblyName System.Drawing
    $image = [System.Drawing.Image]::FromFile($pngPath)
    try {
      if ($image.Width -ne 3600 -or $image.Height -ne 2000) {
        $errors.Add("PNG com dimensões inesperadas: $($image.Width)x$($image.Height)")
      }
    } finally {
      $image.Dispose()
    }
  }

  if (-not (Test-Path -LiteralPath $readmePath)) {
    $errors.Add('README ausente.')
  } else {
    $readme = Get-Content -Raw -LiteralPath $readmePath
    foreach ($required in @(
      'Arquitetura geral do Nexus',
      'Fonte: elaboração própria.',
      'Inserção no Word',
      'arquitetura-geral-nexus.svg',
      'arquitetura-geral-nexus.png'
    )) {
      if (-not $readme.Contains($required)) {
        $errors.Add("README incompleto: $required")
      }
    }
  }
}

if ($errors.Count -gt 0) {
  $errors | ForEach-Object { Write-Error $_ }
  Write-Host "FAIL: $($errors.Count) problema(s)"
  exit 1
}

Write-Host 'PASS: figura de arquitetura estruturalmente válida.'
```

- [ ] **Step 2: Executar o verificador e confirmar RED**

Run:

```powershell
& 'C:\tmp\nexus-tcc-figure\verify-architecture-figure.ps1' `
  -FigureDir 'C:\Users\giovani\Documents\Programming\nexus\docs\tcc\figures'
```

Expected:

```text
SVG ausente
Exit code: 1
```

- [ ] **Step 3: Criar o SVG mestre**

Run:

```powershell
New-Item -ItemType Directory -Force -Path 'docs\tcc\figures' | Out-Null
```

Criar `docs/tcc/figures/arquitetura-geral-nexus.svg` com:

```svg
<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg"
     width="1800"
     height="1000"
     viewBox="0 0 1800 1000"
     role="img"
     aria-labelledby="svg-title svg-description"
     shape-rendering="geometricPrecision"
     text-rendering="geometricPrecision">
  <title id="svg-title">Arquitetura geral do Nexus</title>
  <desc id="svg-description">Diagrama da plataforma Nexus com o Nexus Core ao centro, conectado ao usuário, à aplicação Desktop, ao Google Gemini, ao Raspberry Pi, à persistência e à observabilidade.</desc>

  <defs>
    <marker id="arrow-end"
            markerWidth="10"
            markerHeight="10"
            refX="9"
            refY="5"
            orient="auto"
            markerUnits="strokeWidth">
      <path d="M0,0 L10,5 L0,10 Z" fill="#50657A"/>
    </marker>
    <marker id="arrow-start"
            markerWidth="10"
            markerHeight="10"
            refX="1"
            refY="5"
            orient="auto"
            markerUnits="strokeWidth">
      <path d="M10,0 L0,5 L10,10 Z" fill="#50657A"/>
    </marker>
  </defs>

  <rect id="background" x="0" y="0" width="1800" height="1000" fill="#FFFFFF"/>

  <g id="platform-boundary">
    <rect x="150"
          y="250"
          width="1580"
          height="690"
          rx="24"
          fill="#FFFFFF"
          stroke="#9AA7B6"
          stroke-width="3"
          stroke-dasharray="12 10"/>
  </g>

  <g id="relations"
     fill="none"
     stroke="#50657A"
     stroke-width="3"
     stroke-linecap="round"
     stroke-linejoin="round">
    <line id="relation-user-desktop"
          x1="130"
          y1="515"
          x2="220"
          y2="515"
          marker-end="url(#arrow-end)"/>
    <line id="relation-desktop-core"
          x1="570"
          y1="515"
          x2="680"
          y2="515"
          marker-start="url(#arrow-start)"
          marker-end="url(#arrow-end)"/>
    <line id="relation-core-device"
          x1="1120"
          y1="515"
          x2="1260"
          y2="515"
          marker-start="url(#arrow-start)"
          marker-end="url(#arrow-end)"/>
    <line id="relation-core-gemini"
          x1="900"
          y1="195"
          x2="900"
          y2="335"
          marker-start="url(#arrow-start)"
          marker-end="url(#arrow-end)"/>
    <path id="relation-core-persistence"
          d="M810 735 V765 H825 V795"
          marker-start="url(#arrow-start)"
          marker-end="url(#arrow-end)"/>
    <path id="relation-core-observability"
          d="M990 735 V765 H1145 V795"
          marker-end="url(#arrow-end)"/>
  </g>

  <g id="diagram"
     font-family="Arial, Helvetica, sans-serif"
     fill="#182235">

    <g id="platform-label">
      <rect x="178" y="227" width="240" height="44" rx="8" fill="#FFFFFF"/>
      <text x="194" y="257" font-size="25" font-weight="700">Plataforma Nexus</text>
    </g>

    <g id="user">
      <rect id="user-box"
            x="20"
            y="440"
            width="110"
            height="150"
            rx="18"
            fill="#FFFFFF"
            stroke="#6F7D8D"
            stroke-width="3"/>
      <text x="75" y="493" text-anchor="middle" font-size="24" font-weight="700">Usuário</text>
      <text x="75" y="530" text-anchor="middle" font-size="17" fill="#4F5E6D">
        <tspan x="75" dy="0">Objetivo</tspan>
        <tspan x="75" dy="24">e decisão</tspan>
      </text>
    </g>

    <g id="desktop">
      <rect id="desktop-box"
            x="220"
            y="410"
            width="350"
            height="240"
            rx="20"
            fill="#EDF5FC"
            stroke="#4A7EA8"
            stroke-width="3"/>
      <text x="252" y="463" font-size="31" font-weight="700">Aplicação Desktop</text>
      <text x="252" y="510" font-size="21" fill="#46586A">
        <tspan x="252" dy="0">Conversa com o sistema,</tspan>
        <tspan x="252" dy="30">apresenta mudanças e</tspan>
        <tspan x="252" dy="30">recebe aprovações.</tspan>
      </text>
      <rect x="252" y="598" width="230" height="34" rx="17" fill="#DCEBFA"/>
      <text x="367" y="621" text-anchor="middle" font-size="16" font-weight="700" fill="#314A61">React 19 + TypeScript</text>
    </g>

    <g id="nexus-core">
      <rect id="core-box"
            x="680"
            y="335"
            width="440"
            height="400"
            rx="22"
            fill="#E7F0F7"
            stroke="#173F66"
            stroke-width="4"/>
      <rect x="680" y="335" width="440" height="76" rx="22" fill="#173F66"/>
      <rect x="680" y="383" width="440" height="28" fill="#173F66"/>
      <text x="720" y="386" font-size="38" font-weight="700" fill="#FFFFFF">Nexus Core</text>
      <text x="720" y="454" font-size="21" font-weight="700" fill="#263F56">Orquestra a interface reconfigurável.</text>

      <circle cx="731" cy="512" r="7" fill="#315F8B"/>
      <text x="754" y="520" font-size="20" fill="#33495E">Interpreta a intenção com o LLM</text>

      <circle cx="731" cy="572" r="7" fill="#315F8B"/>
      <text x="754" y="580" font-size="20" fill="#33495E">Aciona plugins e comandos validados</text>

      <circle cx="731" cy="632" r="7" fill="#315F8B"/>
      <text x="754" y="640" font-size="20" fill="#33495E">Controla layout, risco e perfis</text>

      <rect x="720" y="680" width="315" height="38" rx="19" fill="#D4E3EF"/>
      <text x="877.5" y="706" text-anchor="middle" font-size="16" font-weight="700" fill="#29455F">Python + FastAPI + Socket.IO</text>
    </g>

    <g id="device">
      <rect id="device-box"
            x="1260"
            y="410"
            width="380"
            height="240"
            rx="20"
            fill="#EAF7F2"
            stroke="#33836F"
            stroke-width="3"/>
      <text x="1292" y="463" font-size="31" font-weight="700">Aplicação Device</text>
      <text x="1292" y="510" font-size="21" fill="#46586A">
        <tspan x="1292" dy="0">Exibe widgets e recebe</tspan>
        <tspan x="1292" dy="30">interações na tela física.</tspan>
      </text>
      <rect x="1292" y="598" width="245" height="34" rx="17" fill="#D6EEE5"/>
      <text x="1414.5" y="621" text-anchor="middle" font-size="16" font-weight="700" fill="#28584C">Raspberry Pi + React 19</text>
    </g>

    <g id="gemini">
      <rect id="gemini-box"
            x="690"
            y="40"
            width="420"
            height="155"
            rx="20"
            fill="#FFF4D8"
            stroke="#B9852E"
            stroke-width="3"/>
      <text x="900" y="82" text-anchor="middle" font-size="32" font-weight="700">Google Gemini</text>
      <text x="900" y="116" text-anchor="middle" font-size="17" fill="#5C513B">
        <tspan x="900" dy="0">Interpretação de linguagem natural</tspan>
        <tspan x="900" dy="22">e Function Calling.</tspan>
      </text>
      <rect x="820" y="151" width="160" height="28" rx="14" fill="#F5E5B9"/>
      <text x="900" y="170" text-anchor="middle" font-size="14" font-weight="700" fill="#6C572B">Serviço externo</text>
    </g>

    <g id="persistence">
      <rect id="persistence-box"
            x="690"
            y="795"
            width="270"
            height="125"
            rx="18"
            fill="#F3F5F7"
            stroke="#7C8996"
            stroke-width="3"/>
      <text x="720" y="838" font-size="27" font-weight="700">Persistência</text>
      <text x="720" y="870" font-size="18" fill="#4F5E6D">Layouts, perfis e skins</text>
      <rect x="720" y="885" width="120" height="25" rx="12.5" fill="#E2E6EA"/>
      <text x="780" y="903" text-anchor="middle" font-size="14" font-weight="700" fill="#485563">JSON local</text>
    </g>

    <g id="observability">
      <rect id="observability-box"
            x="1010"
            y="795"
            width="270"
            height="125"
            rx="18"
            fill="#F3F5F7"
            stroke="#7C8996"
            stroke-width="3"/>
      <text x="1040" y="838" font-size="27" font-weight="700">Observabilidade</text>
      <text x="1040" y="870" font-size="18" fill="#4F5E6D">Eventos, traces e métricas</text>
      <rect x="1040" y="885" width="125" height="25" rx="12.5" fill="#E2E6EA"/>
      <text x="1102.5" y="903" text-anchor="middle" font-size="14" font-weight="700" fill="#485563">JSON Lines</text>
    </g>

    <g id="relation-labels" font-size="16" font-weight="700" fill="#425466">
      <rect x="105" y="365" width="140" height="45" rx="7" fill="#FFFFFF"/>
      <text x="175" y="384" text-anchor="middle">
        <tspan x="175" dy="0">Pedido e</tspan>
        <tspan x="175" dy="19">aprovação</tspan>
      </text>

      <rect x="578" y="454" width="94" height="54" rx="7" fill="#FFFFFF"/>
      <text x="625" y="473" text-anchor="middle">
        <tspan x="625" dy="0">REST, SSE e</tspan>
        <tspan x="625" dy="20">Socket.IO</tspan>
      </text>

      <rect x="1130" y="454" width="120" height="54" rx="7" fill="#FFFFFF"/>
      <text x="1190" y="473" text-anchor="middle">
        <tspan x="1190" dy="0">Configuração</tspan>
        <tspan x="1190" dy="20">e interação</tspan>
      </text>

      <rect x="925" y="228" width="220" height="54" rx="7" fill="#FFFFFF"/>
      <text x="1035" y="247" text-anchor="middle">
        <tspan x="1035" dy="0">Gemini API e</tspan>
        <tspan x="1035" dy="20">Function Calling</tspan>
      </text>

      <rect x="777" y="747" width="75" height="31" rx="7" fill="#FFFFFF"/>
      <text x="814.5" y="768" text-anchor="middle">Estado</text>

      <rect x="1003" y="747" width="105" height="31" rx="7" fill="#FFFFFF"/>
      <text x="1055.5" y="768" text-anchor="middle">Telemetria</text>
    </g>
  </g>
</svg>
```

- [ ] **Step 4: Executar o verificador e confirmar GREEN**

Run:

```powershell
& 'C:\tmp\nexus-tcc-figure\verify-architecture-figure.ps1' `
  -FigureDir 'C:\Users\giovani\Documents\Programming\nexus\docs\tcc\figures'
```

Expected:

```text
PASS: figura de arquitetura estruturalmente válida.
```

- [ ] **Step 5: Abrir o SVG no navegador e realizar a primeira inspeção**

Abrir:

```powershell
Start-Process 'C:\Users\giovani\Documents\Programming\nexus\docs\tcc\figures\arquitetura-geral-nexus.svg'
```

Conferir:

- todos os sete componentes aparecem;
- Nexus Core é o centro visual;
- nenhuma caixa encosta em outra;
- os seis rótulos não cobrem componentes;
- nenhuma linha cruza outra;
- usuário e Gemini estão fora do limite tracejado;
- textos não estão cortados.

- [ ] **Step 6: Commitar o SVG mestre**

Run:

```powershell
git add -- 'docs/tcc/figures/arquitetura-geral-nexus.svg'
git diff --cached --check
git commit -m "docs: adiciona diagrama vetorial da arquitetura"
```

Expected: commit contendo somente o SVG.

---

### Task 2: Gerar PNG, documentar e validar no Word

**Files:**
- Create temporarily: `C:\tmp\nexus-tcc-figure\render-svg.cjs`
- Create temporarily: `C:\tmp\nexus-tcc-figure\arquitetura-geral-nexus-cinza.png`
- Create temporarily: `C:\tmp\nexus-tcc-figure\word-import-test.docx`
- Create temporarily: `C:\tmp\nexus-tcc-figure\word-import-test.pdf`
- Create: `docs/tcc/figures/arquitetura-geral-nexus.png`
- Create: `docs/tcc/figures/README.md`
- Modify temporarily: `C:\tmp\nexus-tcc-figure\verify-architecture-figure.ps1`

**Interfaces:**
- Consumes: `docs/tcc/figures/arquitetura-geral-nexus.svg` da Task 1.
- Produces: PNG 3600×2000, documentação acadêmica e evidência de importação no Word.

- [ ] **Step 1: Criar o renderizador temporário**

Criar `C:\tmp\nexus-tcc-figure\render-svg.cjs` com:

```javascript
const sharp = require('sharp');

async function main() {
  const [svgPath, pngPath, grayscalePath] = process.argv.slice(2);

  if (!svgPath || !pngPath || !grayscalePath) {
    throw new Error('Uso: node render-svg.cjs <svg> <png> <grayscale>');
  }

  await sharp(svgPath, { density: 300 })
    .flatten({ background: '#ffffff' })
    .resize({ width: 3600, height: 2000, fit: 'fill' })
    .png({ compressionLevel: 9, adaptiveFiltering: true })
    .toFile(pngPath);

  await sharp(svgPath, { density: 220 })
    .flatten({ background: '#ffffff' })
    .resize({ width: 1800, height: 1000, fit: 'fill' })
    .greyscale()
    .png({ compressionLevel: 9, adaptiveFiltering: true })
    .toFile(grayscalePath);

  const metadata = await sharp(pngPath).metadata();
  console.log(`PASS: PNG ${metadata.width}x${metadata.height}`);
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
```

- [ ] **Step 2: Renderizar PNG colorido e versão temporária em escala de cinza**

Run:

```powershell
$node = 'C:\Users\giovani\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe'
$env:NODE_PATH = 'C:\Users\giovani\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\node_modules'

& $node `
  'C:\tmp\nexus-tcc-figure\render-svg.cjs' `
  'C:\Users\giovani\Documents\Programming\nexus\docs\tcc\figures\arquitetura-geral-nexus.svg' `
  'C:\Users\giovani\Documents\Programming\nexus\docs\tcc\figures\arquitetura-geral-nexus.png' `
  'C:\tmp\nexus-tcc-figure\arquitetura-geral-nexus-cinza.png'
```

Expected:

```text
PASS: PNG 3600x2000
```

- [ ] **Step 3: Criar o README da figura**

Criar `docs/tcc/figures/README.md` com:

```markdown
# Figuras do TCC

## Arquitetura geral do Nexus

### Arquivos

- `arquitetura-geral-nexus.svg`: arquivo mestre vetorial.
- `arquitetura-geral-nexus.png`: exportação em alta resolução, 3600×2000 pixels.

### Objetivo

A figura apresenta os principais componentes da plataforma Nexus e suas relações. O Nexus Core aparece no centro porque concentra a orquestração do LLM, os plugins, o controle do layout, o Risk Engine e os perfis de usuário.

O diagrama é uma visão de arquitetura. O fluxo detalhado de uma solicitação, o sandbox e a aprovação humana devem ser explicados em figuras específicas.

### Capítulo sugerido

Capítulo `Arquitetura do Nexus`, seção `Visão geral do sistema`.

### Legenda recomendada

> **Figura X — Arquitetura geral do Nexus e comunicação entre seus principais componentes.**
>
> Fonte: elaboração própria.

### Inserção no Word

1. Use **Inserir → Imagens → Este Dispositivo**.
2. Selecione `arquitetura-geral-nexus.svg`.
3. Mantenha a proporção original.
4. Ajuste a largura para a área útil da página, normalmente entre 15,5 e 16 cm.
5. Use a legenda do Word fora da imagem.
6. Exporte o documento para PDF e confira a nitidez em zoom de 200%.

Se o Word não importar o SVG corretamente, use `arquitetura-geral-nexus.png`.

### Significado visual

- azul-marinho: Nexus Core;
- azul-claro: aplicação Desktop;
- verde-azulado: aplicação Device no Raspberry Pi;
- âmbar: serviço externo Google Gemini;
- cinza: persistência e observabilidade;
- contorno tracejado: limite da plataforma Nexus.

As cores não são o único indicador: cada componente possui título, descrição e tecnologia.

### Relações

- usuário → Desktop: pedido e aprovação;
- Desktop ↔ Nexus Core: REST, SSE e Socket.IO;
- Nexus Core ↔ Device: configuração e interação;
- Nexus Core ↔ Google Gemini: Gemini API e Function Calling;
- Nexus Core ↔ persistência: estado;
- Nexus Core → observabilidade: telemetria.

### Geração

O PNG foi renderizado diretamente do SVG com fundo branco. O SVG não depende de fontes, scripts, imagens ou recursos externos.
```

- [ ] **Step 4: Executar a verificação completa dos entregáveis**

Run:

```powershell
& 'C:\tmp\nexus-tcc-figure\verify-architecture-figure.ps1' `
  -FigureDir 'C:\Users\giovani\Documents\Programming\nexus\docs\tcc\figures' `
  -RequireExports
```

Expected:

```text
PASS: figura de arquitetura estruturalmente válida.
```

- [ ] **Step 5: Inspecionar as versões colorida e em escala de cinza**

Abrir com a ferramenta de inspeção de imagem:

```text
C:\Users\giovani\Documents\Programming\nexus\docs\tcc\figures\arquitetura-geral-nexus.png
C:\tmp\nexus-tcc-figure\arquitetura-geral-nexus-cinza.png
```

Conferir nas duas:

- títulos legíveis;
- responsabilidades do Nexus Core legíveis;
- diferença perceptível entre os contornos;
- ausência de sobreposição;
- setas e rótulos discerníveis;
- limite da plataforma visível;
- fundo totalmente branco.

- [ ] **Step 6: Criar documento temporário de compatibilidade no Word**

Run com permissão para automação de aplicativo:

```powershell
$svgPath = 'C:\Users\giovani\Documents\Programming\nexus\docs\tcc\figures\arquitetura-geral-nexus.svg'
$docxPath = 'C:\tmp\nexus-tcc-figure\word-import-test.docx'
$pdfPath = 'C:\tmp\nexus-tcc-figure\word-import-test.pdf'

$word = New-Object -ComObject Word.Application
$word.Visible = $false

try {
  $document = $word.Documents.Add()
  $section = $document.Sections.Item(1)
  $section.PageSetup.PaperSize = 7
  $section.PageSetup.Orientation = 0
  $section.PageSetup.TopMargin = $word.CentimetersToPoints(2.5)
  $section.PageSetup.BottomMargin = $word.CentimetersToPoints(2.5)
  $section.PageSetup.LeftMargin = $word.CentimetersToPoints(2.5)
  $section.PageSetup.RightMargin = $word.CentimetersToPoints(2.5)

  $range = $document.Range(0, 0)
  $shape = $document.InlineShapes.AddPicture($svgPath, $false, $true, $range)
  $shape.LockAspectRatio = -1
  $shape.Width = $word.CentimetersToPoints(16)

  $document.SaveAs2($docxPath, 16)
  $document.ExportAsFixedFormat($pdfPath, 17)

  Write-Host "PASS: Word importou SVG com largura $([math]::Round($shape.Width, 1)) pt"
  $document.Close($false)
} finally {
  $word.Quit()
  [Runtime.InteropServices.Marshal]::ReleaseComObject($word) | Out-Null
}
```

Expected:

```text
PASS: Word importou SVG
```

- [ ] **Step 7: Renderizar o PDF do Word e inspecionar a página**

Run:

```powershell
pdftoppm `
  -png `
  -r 180 `
  -f 1 `
  -singlefile `
  'C:\tmp\nexus-tcc-figure\word-import-test.pdf' `
  'C:\tmp\nexus-tcc-figure\word-import-test'
```

Inspecionar:

```text
C:\tmp\nexus-tcc-figure\word-import-test.png
```

Conferir:

- a figura ocupa aproximadamente 16 cm;
- nenhum elemento foi removido pelo Word;
- textos continuam nítidos;
- a proporção foi preservada;
- nenhuma caixa ou seta mudou de posição;
- a figura cabe em uma página A4 com margens de 2,5 cm.

- [ ] **Step 8: Commitar PNG e documentação**

Run:

```powershell
git add -- `
  'docs/tcc/figures/arquitetura-geral-nexus.png' `
  'docs/tcc/figures/README.md'

git diff --cached --check
git commit -m "docs: adiciona exportação do diagrama para o Word"
```

Expected: commit contendo somente PNG e README.

---

### Task 3: Verificação final e entrega

**Files:**
- Verify: `docs/tcc/figures/arquitetura-geral-nexus.svg`
- Verify: `docs/tcc/figures/arquitetura-geral-nexus.png`
- Verify: `docs/tcc/figures/README.md`

**Interfaces:**
- Consumes: todos os entregáveis das Tasks 1 e 2.
- Produces: pacote final pronto para Word e revisão acadêmica.

- [ ] **Step 1: Executar novamente o verificador completo**

Run:

```powershell
& 'C:\tmp\nexus-tcc-figure\verify-architecture-figure.ps1' `
  -FigureDir 'C:\Users\giovani\Documents\Programming\nexus\docs\tcc\figures' `
  -RequireExports
```

Expected:

```text
PASS: figura de arquitetura estruturalmente válida.
```

- [ ] **Step 2: Confirmar arquivos e hashes**

Run:

```powershell
Get-FileHash `
  'docs\tcc\figures\arquitetura-geral-nexus.svg', `
  'docs\tcc\figures\arquitetura-geral-nexus.png' `
  -Algorithm SHA256

Get-Item `
  'docs\tcc\figures\arquitetura-geral-nexus.svg', `
  'docs\tcc\figures\arquitetura-geral-nexus.png', `
  'docs\tcc\figures\README.md' |
  Select-Object FullName, Length
```

Expected: três arquivos presentes, não vazios, com hashes para SVG e PNG.

- [ ] **Step 3: Conferir escopo Git**

Run:

```powershell
git status --short
git log -2 --oneline
```

Conferir:

- os commits da figura contêm somente os arquivos planejados;
- alterações locais preexistentes continuam preservadas;
- nenhum arquivo temporário em `C:\tmp\nexus-tcc-figure` foi adicionado ao Git.

- [ ] **Step 4: Apresentar os entregáveis**

Entregar links para:

```text
docs/tcc/figures/arquitetura-geral-nexus.svg
docs/tcc/figures/arquitetura-geral-nexus.png
docs/tcc/figures/README.md
```

Informar:

- SVG é a opção recomendada para o Word;
- PNG é a alternativa de compatibilidade;
- o teste de importação no Word e exportação para PDF foi executado;
- a legenda recomendada está no README.
