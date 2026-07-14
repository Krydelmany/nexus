# Nexus Obsidian Vault Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Criar um vault Obsidian pessoal, visual e verificável para Giovani estudar o Nexus em sessões curtas e preparar a defesa do TCC.

**Architecture:** O vault será montado primeiro em `C:\tmp\nexus-vault-build\Nexus — Manual do Giovani`, validado fora do repositório e então copiado para `C:\Users\giovani\Documents\Nexus — Manual do Giovani`. O repositório Nexus permanece como fonte técnica; o vault contém notas de aprendizagem com `source_path` absoluto e links `file:///`. Configuração, conteúdo, Canvases e plugins serão independentes de qualquer alteração local já existente no Nexus.

**Tech Stack:** Obsidian Markdown, JSON Canvas, CSS snippets, Templater 1.18.3, Dataview 0.5.67, Homepage 3.7.0, Iconize 2.8.1, PowerShell para validação.

## Global Constraints

- Vault final exato: `C:\Users\giovani\Documents\Nexus — Manual do Giovani`.
- Projeto-fonte exato: `C:\Users\giovani\Documents\Programming\nexus`.
- Não copiar notas ou configurações pessoais do `Giovani Vault`; copiar apenas os quatro diretórios de plugin aprovados.
- Não copiar nem linkar `.env`, chaves, tokens ou credenciais.
- Usar layout “Foco primeiro” e estilo “Constelação suave”.
- Manter o conteúdo útil quando plugins comunitários estiverem desabilitados.
- Não inicializar Git no vault e não criar site.
- Preservar todas as alterações locais já existentes no repositório Nexus.
- Usar inglês para nomes técnicos e português para explicações e rótulos de estudo.

---

## File Map

### Operação temporária

- Create: `C:\tmp\nexus-vault-build\verify-vault.ps1` — valida estrutura, JSON, links wiki, fontes e segredos.
- Create: `C:\tmp\nexus-vault-build\Nexus — Manual do Giovani\...` — árvore completa antes da entrega.

### Configuração Obsidian

- Create: `.obsidian/app.json` — leitura, propriedades, anexos e links.
- Create: `.obsidian/appearance.json` — tema, fontes e snippet ativo.
- Create: `.obsidian/core-plugins.json` — recursos nativos aprovados.
- Create: `.obsidian/community-plugins.json` — quatro plugins aprovados.
- Create: `.obsidian/templates.json` — pasta `_Sistema/Templates`.
- Create: `.obsidian/graph.json` — grupos por área do Nexus.
- Create: `.obsidian/types.json` — tipos das propriedades.
- Create: `.obsidian/plugins/*` — binários dos quatro plugins copiados do vault existente.
- Create: `.obsidian/plugins/homepage/data.json` — `00 · Hoje/Hoje.md` como home.
- Create: `.obsidian/plugins/templater-obsidian/data.json` — templates e criação assistida.
- Create: `.obsidian/plugins/obsidian-icon-folder/data.json` — ícones das pastas.
- Create: `.obsidian/snippets/nexus-constellation.css` — identidade visual e acessibilidade cognitiva.

### Conteúdo do vault

- Create: `00 · Hoje/Hoje.md` — pergunta atual e consultas de revisão.
- Create: `01 · Mapas/Mapa Geral do Nexus.canvas` — cinco camadas e ligações.
- Create: `01 · Mapas/Fluxo — Widget HTML.canvas` — geração em dois estágios até o iframe.
- Create: `01 · Mapas/Segurança — Fronteiras de Confiança.canvas` — entradas não confiáveis e controles.
- Create: `02 · Fluxos/*.md` — cinco fluxos aprovados.
- Create: `03 · Componentes/*.md` — dez componentes centrais.
- Create: `04 · Segurança/*.md` — sandbox Python, HTML/iframe e Risk Engine.
- Create: `05 · Evidências/Como provar que funciona.md` — mapa de testes e métricas.
- Create: `06 · Decisões/Por que o Nexus usa componentes nativos e HTML controlado.md` — decisão central.
- Create: `07 · TCC & Banca/*.md` — pitch, contribuição e perguntas difíceis.
- Create: `08 · Glossário/Glossário do Nexus.md` — conceitos centrais.
- Create: `09 · Diário/2026-07-14 — Pontapé inicial.md` — primeira sessão.
- Create: `90 · Referências/Fontes de verdade do Nexus.md` — índice de documentos do repositório.
- Create: `99 · Caixa de Entrada/Leia-me.md` — regra de captura.
- Create: `_Sistema/Templates/*.md` — componente, fluxo e sessão.
- Create: `_Sistema/Temas/Blueprint — futuro.md` — decisão adiada sem CSS ativo.

---

### Task 1: Criar o validador e o esqueleto isolado

**Files:**
- Create: `C:\tmp\nexus-vault-build\verify-vault.ps1`
- Create: todos os diretórios listados no File Map dentro da raiz temporária

**Interfaces:**
- Consumes: especificação `docs/superpowers/specs/2026-07-14-nexus-obsidian-vault-design.md`.
- Produces: função PowerShell `Test-NexusVault -VaultPath <string> -ProjectPath <string>` e árvore vazia pronta para conteúdo.

- [ ] **Step 1: Escrever o verificador antes do vault**

O script deve falhar com mensagens específicas e verificar:

```powershell
param(
  [Parameter(Mandatory = $true)][string]$VaultPath,
  [Parameter(Mandatory = $true)][string]$ProjectPath
)

$errors = [System.Collections.Generic.List[string]]::new()

if (-not (Test-Path -LiteralPath $VaultPath)) {
  $errors.Add("Vault ausente: $VaultPath")
}

$requiredFolders = @(
  '00 · Hoje', '01 · Mapas', '02 · Fluxos', '03 · Componentes',
  '04 · Segurança', '05 · Evidências', '06 · Decisões',
  '07 · TCC & Banca', '08 · Glossário', '09 · Diário',
  '90 · Referências', '99 · Caixa de Entrada', '_Sistema'
)

foreach ($folder in $requiredFolders) {
  if (-not (Test-Path -LiteralPath (Join-Path $VaultPath $folder))) {
    $errors.Add("Pasta obrigatória ausente: $folder")
  }
}

$requiredFiles = @(
  '00 · Hoje/Hoje.md',
  '01 · Mapas/Mapa Geral do Nexus.canvas',
  '01 · Mapas/Fluxo — Widget HTML.canvas',
  '01 · Mapas/Segurança — Fronteiras de Confiança.canvas',
  '_Sistema/Templates/Template — Componente.md',
  '_Sistema/Templates/Template — Fluxo.md',
  '_Sistema/Templates/Template — Sessão.md'
)

foreach ($file in $requiredFiles) {
  if (-not (Test-Path -LiteralPath (Join-Path $VaultPath $file))) {
    $errors.Add("Arquivo obrigatório ausente: $file")
  }
}

Get-ChildItem -LiteralPath $VaultPath -File -Recurse -Filter '*.json' -ErrorAction SilentlyContinue |
  ForEach-Object {
    try { Get-Content -Raw -LiteralPath $_.FullName | ConvertFrom-Json | Out-Null }
    catch { $errors.Add("JSON inválido: $($_.FullName)") }
  }

Get-ChildItem -LiteralPath $VaultPath -File -Recurse -Filter '*.canvas' -ErrorAction SilentlyContinue |
  ForEach-Object {
    try {
      $canvas = Get-Content -Raw -LiteralPath $_.FullName | ConvertFrom-Json
      if ($null -eq $canvas.nodes -or $null -eq $canvas.edges) {
        $errors.Add("Canvas sem nodes/edges: $($_.FullName)")
      }
      foreach ($node in @($canvas.nodes | Where-Object { $_.type -eq 'file' })) {
        if (-not (Test-Path -LiteralPath (Join-Path $VaultPath $node.file))) {
          $errors.Add("Nó de arquivo ausente: $($node.file)")
        }
      }
    } catch { $errors.Add("Canvas inválido: $($_.FullName)") }
  }

Get-ChildItem -LiteralPath $VaultPath -File -Recurse -Filter '*.md' -ErrorAction SilentlyContinue |
  ForEach-Object {
    $content = Get-Content -Raw -LiteralPath $_.FullName
    if ($content -match '(?m)^source_path:\s*["'']?([^"''\r\n]+)') {
      $source = $Matches[1].Trim()
      if ($source -and -not (Test-Path -LiteralPath $source)) {
        $errors.Add("source_path ausente: $source")
      }
    }
  }

$secretPattern = 'GEMINI_API_KEY\s*=|AIza[0-9A-Za-z_-]{20,}|NEXUS_API_TOKEN\s*='
Get-ChildItem -LiteralPath $VaultPath -File -Recurse -ErrorAction SilentlyContinue |
  Where-Object { $_.FullName -notlike '*\.obsidian\plugins\*' } |
  Select-String -Pattern $secretPattern -ErrorAction SilentlyContinue |
  ForEach-Object { $errors.Add("Possível segredo: $($_.Path):$($_.LineNumber)") }

if ($errors.Count -gt 0) {
  $errors | ForEach-Object { Write-Error $_ }
  exit 1
}

Write-Host 'PASS: vault estruturalmente válido'
```

- [ ] **Step 2: Executar o verificador e confirmar a falha inicial**

Run:

```powershell
& 'C:\tmp\nexus-vault-build\verify-vault.ps1' `
  -VaultPath 'C:\tmp\nexus-vault-build\Nexus — Manual do Giovani' `
  -ProjectPath 'C:\Users\giovani\Documents\Programming\nexus'
```

Expected: exit `1` e mensagem `Vault ausente`.

- [ ] **Step 3: Criar a árvore completa**

Criar exatamente as pastas do File Map, incluindo `.obsidian/plugins`, `.obsidian/snippets`, `_Sistema/Anexos`, `_Sistema/Templates` e `_Sistema/Temas`.

- [ ] **Step 4: Executar o verificador novamente**

Expected: ainda falha apenas por arquivos obrigatórios que serão adicionados nas próximas tarefas; nenhuma pasta aprovada fica ausente.

### Task 2: Configurar o Obsidian e a identidade visual

**Files:**
- Create: todos os arquivos `.obsidian/*.json` do File Map
- Create: `.obsidian/snippets/nexus-constellation.css`
- Copy: quatro diretórios de plugin aprovados

**Interfaces:**
- Consumes: árvore temporária da Task 1 e plugins em `C:\Users\giovani\Documents\Giovani Vault\.obsidian\plugins`.
- Produces: vault reconhecível pelo Obsidian, com home e templates configurados.

- [ ] **Step 1: Criar configurações JSON mínimas**

Valores obrigatórios:

```json
{
  "attachmentFolderPath": "_Sistema/Anexos",
  "alwaysUpdateLinks": true,
  "readableLineLength": true,
  "showFrontmatter": true,
  "propertiesInDocument": "visible",
  "spellcheck": true,
  "showInlineTitle": true
}
```

`community-plugins.json` deve conter somente:

```json
["templater-obsidian", "dataview", "homepage", "obsidian-icon-folder"]
```

- [ ] **Step 2: Copiar somente os quatro plugins aprovados**

Copiar `templater-obsidian`, `dataview`, `homepage` e `obsidian-icon-folder`. Não copiar outros diretórios, `workspace.json` ou dados pessoais.

- [ ] **Step 3: Configurar Homepage, Templater e Iconize**

- Homepage aponta para `00 · Hoje/Hoje` em modo de arquivo e abre no startup.
- Templater usa `_Sistema/Templates` e não permite comandos de sistema.
- Iconize associa um ícone estável a cada pasta de primeiro nível.

- [ ] **Step 4: Criar `nexus-constellation.css`**

O snippet deve:

- limitar leitura a aproximadamente 72 caracteres;
- usar `Atkinson Hyperlegible`, `Inter`, `Segoe UI`, sans-serif;
- aumentar altura de linha para `1.65`;
- criar fundo de constelação de baixa opacidade somente em `.nexus-home`;
- estilizar `.nexus-focus`, `.nexus-evidence`, `.nexus-question` e estados textuais;
- respeitar `prefers-reduced-motion` e não criar animação contínua;
- funcionar em tema claro e escuro usando variáveis do Obsidian.

Base obrigatória do snippet:

```css
.nexus-home .markdown-preview-sizer,
.nexus-home .cm-contentContainer {
  max-width: 72ch;
  line-height: 1.65;
}

.nexus-home .markdown-preview-view,
.nexus-home .markdown-source-view {
  font-family: "Atkinson Hyperlegible", Inter, "Segoe UI", sans-serif;
}

.nexus-home .view-content {
  background:
    radial-gradient(circle at 78% 18%, color-mix(in srgb, var(--interactive-accent) 12%, transparent), transparent 25%),
    var(--background-primary);
}

.nexus-home .callout[data-callout="question"] {
  border-left-color: var(--interactive-accent);
}

@media (prefers-reduced-motion: reduce) {
  .nexus-home * { scroll-behavior: auto !important; transition: none !important; }
}
```

- [ ] **Step 5: Validar todo JSON da configuração**

Run: `verify-vault.ps1`.

Expected: nenhum `JSON inválido`.

### Task 3: Criar dashboard, templates e notas de base

**Files:**
- Create: `00 · Hoje/Hoje.md`
- Create: `_Sistema/Templates/Template — Componente.md`
- Create: `_Sistema/Templates/Template — Fluxo.md`
- Create: `_Sistema/Templates/Template — Sessão.md`
- Create: `99 · Caixa de Entrada/Leia-me.md`
- Create: `_Sistema/Temas/Blueprint — futuro.md`

**Interfaces:**
- Consumes: CSS e configuração da Task 2.
- Produces: workflow “uma pergunta por vez” e três formatos de nota.

- [ ] **Step 1: Criar o template de componente**

Frontmatter obrigatório:

```yaml
type: component
area: backend
understanding: unknown
risk: none
source_path: ""
reviewed_at: <% tp.date.now("YYYY-MM-DD") %>
```

Seções obrigatórias: Em uma frase, Entrada → Saída, Chamado por, Chama, Estado alterado, Segurança, Evidências, Ainda não entendo, Perguntas da banca e Teste de explicação.

- [ ] **Step 2: Criar os templates de fluxo e sessão**

O fluxo inclui caminho feliz, caminhos de erro, fronteiras de confiança e evidências. A sessão inclui pergunta, hoje entendi, evidência, artefato atualizado, ainda não entendo e próxima pergunta.

- [ ] **Step 3: Criar `Hoje.md` com fallback estático e Dataview**

O topo deve funcionar sem plugins:

```markdown
---
cssclasses:
  - nexus-home
---

# Nexus — Hoje

> [!question] Uma pergunta por vez
> **Como um pedido em linguagem natural vira um widget no device?**

> [!tip] Sessão de 25 minutos
> Abra [[Fluxo — Chat para Widget]], siga o código e atualize uma única nota.

## Começar

- [[../01 · Mapas/Mapa Geral do Nexus.canvas|Abrir mapa geral]]
- [[../09 · Diário/2026-07-14 — Pontapé inicial|Abrir sessão inicial]]
```

As consultas Dataview listam `understanding = "partial"` e `reviewed_at` mais antigo que 30 dias, sem esconder os links estáticos.

- [ ] **Step 4: Criar a Caixa de Entrada e registrar blueprint como futuro**

O Leia-me explica: capturar sem interromper a sessão, depois mover. A nota blueprint registra a preferência visual sem incluir CSS ativo.

- [ ] **Step 5: Verificar navegação sem plugins**

Desabilitar logicamente as dependências ao conferir que todos os destinos essenciais aparecem como links Markdown comuns fora de blocos Dataview.

### Task 4: Escrever conteúdo inicial baseado no código atual

**Files:**
- Create: cinco notas em `02 · Fluxos`
- Create: dez notas em `03 · Componentes`
- Create: três notas em `04 · Segurança`
- Create: uma nota em `05 · Evidências`
- Create: uma nota em `06 · Decisões`
- Create: três notas em `07 · TCC & Banca`
- Create: glossário, fontes e sessão inicial

**Interfaces:**
- Consumes: código e documentação atuais do Nexus.
- Produces: conjunto de estudo inicial com links e evidências reais.

- [ ] **Step 1: Escrever os cinco fluxos**

Cada fluxo usa `understanding: partial`, contém entrada, saída, passos, erros, fronteiras e fontes. Os fluxos são: Chat para Widget, Widget HTML em Dois Estágios, Pressionar Botão no Device, Tick Loop e Troca de Perfil.

- [ ] **Step 2: Escrever as dez notas de componente**

Usar os arquivos exatos listados na especificação. Cada nota deve conter no mínimo uma entrada, uma saída, uma relação, uma evidência e uma dúvida honesta.

- [ ] **Step 3: Escrever o pacote de segurança**

Registrar corretamente:

- Python: validação AST, compilação RestrictedPython e subprocesso morto no timeout; aprovação humana é controle adicional do fluxo.
- HTML: `html_lint` produz avisos e autocorreção condicional; `HtmlWidget.tsx` usa `srcDoc` com `sandbox="allow-scripts"`.
- Risk Engine: `LOW` e `MEDIUM` são autoaprovados; `HIGH` e `CRITICAL` exigem confirmação.

- [ ] **Step 4: Escrever TCC, evidências, decisão e glossário**

O pitch usa o enquadramento atual de cockpit pessoal. A contribuição destaca LLM + componentes validados + hardware físico + adaptação por perfil. O glossário inclui Function Calling, plugin, widget, layout, Risk Engine, AST, RestrictedPython, subprocesso, iframe, Socket.IO, SSE, human-in-the-loop e fronteira de confiança.

- [ ] **Step 5: Validar todas as fontes**

Para cada `source_path`, executar `Test-Path -LiteralPath`. Expected: todos `True`.

### Task 5: Criar os três Canvases

**Files:**
- Create: `01 · Mapas/Mapa Geral do Nexus.canvas`
- Create: `01 · Mapas/Fluxo — Widget HTML.canvas`
- Create: `01 · Mapas/Segurança — Fronteiras de Confiança.canvas`

**Interfaces:**
- Consumes: notas criadas nas Tasks 3 e 4.
- Produces: mapas JSON Canvas com nós de arquivo clicáveis.

- [ ] **Step 1: Criar o mapa geral**

Usar cinco grupos visuais: Device, Desktop, Comunicação, Backend e LLM. Rotular arestas com `POST /api/chat`, Function Calling, execução de plugin, persistência e `config_update`.

- [ ] **Step 2: Criar o fluxo HTML**

Nós: pedido → `useChatService` → `chat_service` → Gemini orquestrador → gerador HTML → `ai_dynamic` → `html_lint` → Risk Engine → aprovação → `update_config` → Socket.IO → `HtmlWidget` → iframe.

- [ ] **Step 3: Criar o mapa de segurança**

Marcar usuário, Gemini, HTML, desktop e iframe como fronteiras; associar AST, RestrictedPython, subprocesso, linter, Risk Engine e sandbox do iframe aos riscos correspondentes.

- [ ] **Step 4: Validar JSON Canvas e destinos de nós de arquivo**

Run: `verify-vault.ps1`.

Expected: nenhum Canvas inválido e nenhum destino ausente.

### Task 6: Verificar, copiar para Documents e revisar no Obsidian

**Files:**
- Copy: raiz temporária completa para `C:\Users\giovani\Documents\Nexus — Manual do Giovani`

**Interfaces:**
- Consumes: build validado das Tasks 1–5.
- Produces: vault final utilizável no local pedido pelo usuário.

- [ ] **Step 1: Executar verificação completa no build temporário**

Expected: `PASS: vault estruturalmente válido` e exit `0`.

- [ ] **Step 2: Confirmar que o destino não existe ou está vazio**

Se existir conteúdo não criado por esta execução, parar sem sobrescrever. Se estiver ausente, criar o diretório final.

- [ ] **Step 3: Copiar o build validado para Documents**

Copiar a raiz inteira preservando UTF-8, nomes Unicode e diretórios ocultos.

- [ ] **Step 4: Executar o verificador contra o destino final**

Expected: `PASS: vault estruturalmente válido`.

- [ ] **Step 5: Abrir o vault no Obsidian e revisar visualmente**

Verificar:

- Homepage abre `Hoje.md`;
- CSS Constelação suave está ativo;
- pergunta atual domina a página;
- templates aparecem;
- três Canvases abrem e seus nós de arquivo funcionam;
- não existe rolagem horizontal;
- conteúdo continua navegável com plugins comunitários desabilitados.

- [ ] **Step 6: Entregar o caminho final e a primeira sessão**

Informar o caminho clicável e orientar: abrir `Hoje.md`, iniciar a sessão “Como um pedido vira um widget?” e atualizar somente `Fluxo — Chat para Widget`.
