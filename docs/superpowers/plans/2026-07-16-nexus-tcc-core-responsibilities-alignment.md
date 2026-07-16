# Nexus TCC Core Responsibilities Alignment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deslocar exclusivamente os três pares ponto–frase das responsabilidades do Nexus Core 14 px para a direita.

**Architecture:** O SVG continua sendo a fonte mestre. A alteração modifica apenas as coordenadas horizontais dos seis elementos do bloco de responsabilidades, preservando todas as coordenadas verticais, dimensões, textos e demais componentes; o PNG é regenerado diretamente do SVG.

**Tech Stack:** SVG vetorial, PowerShell, Node.js com `sharp`.

## Global Constraints

- Alterar somente os três marcadores e as três frases dentro do Nexus Core.
- Mover cada marcador de `x=731` para `x=745`.
- Mover cada frase de `x=754` para `x=768`.
- Preservar as coordenadas verticais atuais.
- Preservar todos os demais elementos do SVG sem alteração visual.
- Regenerar o PNG com 3600×2000 pixels e fundo branco.

---

### Task 1: Ajustar o bloco de responsabilidades

**Files:**
- Modify: `docs/tcc/figures/arquitetura-geral-nexus.svg`
- Modify: `docs/tcc/figures/arquitetura-geral-nexus.png`
- Modify: `docs/superpowers/specs/2026-07-16-nexus-tcc-architecture-diagram-design.md`

**Interfaces:**
- Consumes: IDs `responsibility-*-dot` e `responsibility-*-text` do SVG aprovado.
- Produces: os mesmos IDs com novas coordenadas horizontais e PNG correspondente.

- [x] **Step 1: Atualizar a validação estrutural para a nova geometria**

No verificador temporário, exigir `cx=745` para os três marcadores e `x=768` para as três frases.

- [x] **Step 2: Executar a validação e confirmar a falha**

Run:

```powershell
& 'C:\Users\giovani\.codex\visualizations\2026\07\14\019f60ce-ee5b-77f1-9c3d-98cb70c71c16\nexus-tcc-figure\verify-architecture-figure.ps1' `
  -FigureDir 'C:\Users\giovani\.codex\visualizations\2026\07\14\019f60ce-ee5b-77f1-9c3d-98cb70c71c16\nexus-tcc-diagram-worktree\docs\tcc\figures'
```

Expected: FAIL informando geometria inesperada em um marcador ou texto de responsabilidade.

- [x] **Step 3: Aplicar o deslocamento horizontal mínimo**

Alterar somente:

```xml
cx="731" → cx="745"
x="754" → x="768"
```

nos três pares de responsabilidades.

- [x] **Step 4: Executar a validação estrutural**

Run:

```powershell
& 'C:\Users\giovani\.codex\visualizations\2026\07\14\019f60ce-ee5b-77f1-9c3d-98cb70c71c16\nexus-tcc-figure\verify-architecture-figure.ps1' `
  -FigureDir 'C:\Users\giovani\.codex\visualizations\2026\07\14\019f60ce-ee5b-77f1-9c3d-98cb70c71c16\nexus-tcc-diagram-worktree\docs\tcc\figures'
```

Expected:

```text
PASS: figura de arquitetura estruturalmente válida.
```

- [x] **Step 5: Regenerar e revisar o PNG**

Renderizar o SVG final em 3600×2000 e conferir visualmente que:

- os pontos não parecem encostados à borda esquerda;
- a distância entre ponto e frase permanece igual;
- nenhuma frase ultrapassa a borda direita do Nexus Core;
- todo o restante do diagrama permanece visualmente idêntico.

- [x] **Step 6: Verificar e criar o commit**

Run:

```powershell
git diff --check
git diff --stat
git status --short
git add -- docs/superpowers/specs/2026-07-16-nexus-tcc-architecture-diagram-design.md docs/superpowers/plans/2026-07-16-nexus-tcc-core-responsibilities-alignment.md docs/tcc/figures/arquitetura-geral-nexus.svg docs/tcc/figures/arquitetura-geral-nexus.png
git commit -m "docs: alinha responsabilidades do Nexus Core"
```
