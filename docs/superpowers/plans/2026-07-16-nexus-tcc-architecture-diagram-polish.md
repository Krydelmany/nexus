# Nexus TCC Architecture Diagram Polish Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Aplicar ao diagrama aprovado os microajustes finais de rótulos, espaçamento, tipografia e alinhamento do Nexus Core, regenerando o PNG e revalidando a importação no Word.

**Architecture:** O SVG permanece como fonte mestre e preserva a composição central existente. A revisão altera somente coordenadas, pesos tipográficos e posicionamento de rótulos; o PNG continua derivado do SVG com `sharp`.

**Tech Stack:** SVG vetorial, PowerShell, Node.js com `sharp`, Microsoft Word via COM e Poppler.

## Global Constraints

- Preservar os sete componentes, seis relações, textos e paleta aprovados.
- Manter `viewBox="0 0 1800 1000"`.
- Não incluir imagens, scripts, recursos externos ou elementos raster no SVG.
- Não usar fundos opacos atrás dos rótulos das relações.
- Manter o contorno tracejado integralmente visível.
- Manter pontos e frases das responsabilidades como pares inseparáveis.
- Gerar PNG com 3600×2000 pixels e fundo branco.

---

### Task 1: Refinar o SVG mestre

**Files:**
- Modify: `docs/tcc/figures/arquitetura-geral-nexus.svg`
- Modify: `docs/superpowers/specs/2026-07-16-nexus-tcc-architecture-diagram-design.md`

**Interfaces:**
- Consumes: composição e conteúdo do SVG já aprovado.
- Produces: SVG com IDs existentes preservados e geometria refinada.

- [x] **Step 1: Atualizar o SVG**

Aplicar as coordenadas aprovadas para:

- limite da plataforma em `x=170`, `y=260`, `width=1560`, `height=680`;
- Usuário em `x=20`, Desktop em `x=260`, Core em `x=720` e Device em `x=1320`;
- rótulos laterais em áreas livres acima das setas;
- rótulo do Gemini ao lado da conexão vertical, antes do limite tracejado;
- subtítulo do Core centralizado em `x=950`, `font-size=18`, `font-weight=600`;
- linhas das responsabilidades em `y=502`, `562` e `622`;
- marcadores das responsabilidades em `cy=496`, `556` e `616`.

- [x] **Step 2: Validar estrutura**

Run:

```powershell
& 'C:\Users\giovani\.codex\visualizations\2026\07\14\019f60ce-ee5b-77f1-9c3d-98cb70c71c16\nexus-tcc-figure\verify-architecture-figure.ps1' `
  -FigureDir 'C:\Users\giovani\.codex\visualizations\2026\07\14\019f60ce-ee5b-77f1-9c3d-98cb70c71c16\nexus-tcc-diagram-worktree\docs\tcc\figures'
```

Expected:

```text
PASS: figura de arquitetura estruturalmente válida.
```

- [x] **Step 3: Renderizar e inspecionar**

Gerar PNG colorido 3600×2000 e versão temporária em escala de cinza. Conferir:

- nenhum texto fora de uma caixa;
- nenhum rótulo sobre uma seta;
- tracejado integralmente visível;
- pontos alinhados às frases;
- distinção dos componentes em escala de cinza.

### Task 2: Validar compatibilidade e registrar a revisão

**Files:**
- Modify: `docs/tcc/figures/arquitetura-geral-nexus.png`
- Modify: `docs/tcc/figures/README.md`

**Interfaces:**
- Consumes: SVG refinado.
- Produces: PNG final e instruções coerentes com a revisão.

- [x] **Step 1: Revalidar no Word**

Importar o SVG em A4 paisagem com 24,5 cm de largura, exportar PDF e renderizar a página para inspeção.

- [x] **Step 2: Executar verificação completa**

Confirmar SVG, PNG 3600×2000, README, hashes e escopo Git.

- [x] **Step 3: Commitar**

```powershell
git add -- docs/superpowers/specs/2026-07-16-nexus-tcc-architecture-diagram-design.md docs/superpowers/plans/2026-07-16-nexus-tcc-architecture-diagram-polish.md docs/tcc/figures/arquitetura-geral-nexus.svg docs/tcc/figures/arquitetura-geral-nexus.png docs/tcc/figures/README.md
git diff --cached --check
git commit -m "docs: refina o diagrama de arquitetura do TCC"
```
