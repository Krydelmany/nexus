# Nexus — Visão Geral das GitHub Issues

> **SNAPSHOT HISTÓRICO SUPERADO:** este arquivo retrata o tracker em 2026-06-14 e não
> inclui o recorte causal adotado em 2026-08-21. Não usar seus totais, diferenciais ou
> prioridades como estado atual. Consultar [`TCC_NORTH_STAR.md`](TCC_NORTH_STAR.md),
> [`experiments/policy-drift-preregistration.md`](experiments/policy-drift-preregistration.md)
> e o GitHub.

> Contexto para geração de slides. Repositório: **Krydelmany/nexus** — TCC Engenharia da Computação 2026.
> **Fonte:** regenerado de `gh issue list --state all` em **2026-06-14** (estado real do tracker).
> **Total:** 19 issues · 9 fechadas (✅) · 10 abertas (🔵) · 3 milestones.
>
> ⚠️ Antes de usar em slides, ler a seção **"Divergências tracker × código"** — algumas
> issues têm status no GitHub que não bate com o que está realmente implementado.

---

## 1. Tabela-resumo (todas as issues)

| # | Título | Status | Milestone | Responsável | Labels |
|---|---|---|---|---|---|
| 2 | [ARCH] Sistema de operações de layout (ADD/UPDATE/REMOVE/REORDER) | ✅ Fechada | v1.0 | — | — |
| 3 | [ARCH] Persistir current_layout em JSON no disco | ✅ Fechada | v1.0 | — | — |
| 4 | [ARCH] Passar current_layout como contexto para o Gemini | ✅ Fechada | v1.0 | Gabriel Cerqueira | — |
| 5 | [PLUGIN] on_tick ao SystemStatsPlugin | ✅ Fechada | v1.0 | — | — |
| 6 | [PLUGIN] Finalizar e expor AiDynamicPlugin com sandbox AST | 🔵 Aberta | v1.0 | Giovani Moraes | enhancement, help wanted, Prioridade agora |
| 7 | [PLUGIN] Google Search Tool no Gemini (descoberta de APIs) | ✅ Fechada | v1.0 | — | — |
| 8 | [PLUGIN] Modo stopwatch + alerta visual no TimerPlugin | ✅ Fechada | v1.0 | — | — |
| 9 | [UX] Animar entrada de widgets novos no Device | 🔵 Aberta | v1.2 | — | — |
| 10 | [UX] Streaming de resposta via SSE | 🔵 Aberta | v1.2 | — | — |
| 11 | [PLUGIN] Widget de gráfico com histórico de valores | 🔵 Aberta | v1.3 | — | — |
| 12 | [PLUGIN] NotificationPlugin com TTL automático | ✅ Fechada | v1.3 | Gabriel Cerqueira | — |
| 13 | [ARCH] Comportamento inteligente quando layout está lotado | 🔵 Aberta | — | Gabriel Cerqueira | Prioridade agora |
| 14 | [DESKTOP] Migrar app Desktop para Tauri | ✅ Fechada | v1.2 | — | — |
| 16 | [ARCH] Sistema de métricas para avaliação acadêmica | ✅ Fechada | v1.0 | Giovani Moraes | enhancement, Prioridade agora |
| 17 | [ARCH] LLM como agente contextual (sugestões proativas + multi-step) | 🔵 Aberta | v1.0 | — | enhancement |
| 18 | [HARDWARE] Sensor de presença PIR — tela inteligente | 🔵 Aberta | v1.3 | — | — |
| 19 | [HARDWARE] Sensor de temperatura ambiente (DHT22) | 🔵 Aberta | v1.3 | — | — |
| 20 | [HARDWARE] Botões físicos GPIO + potenciômetro mapeáveis via LLM | 🔵 Aberta | v1.2 | — | — |
| 21 | [ARCH] Fallback offline no Raspberry Pi | 🔵 Aberta | v1.3 | — | — |

> Não existem issues #1 e #15 no repositório.

---

## 2. ⚠️ Divergências tracker × código (ler antes dos slides)

O status no GitHub nem sempre reflete o código. Confirmar estes pontos antes de afirmar
qualquer coisa para a banca:

- **#14 Tauri — fechada no tracker, mas o desktop NÃO é Tauri.** O app desktop atual roda
  como aplicação **React + Vite no browser** (porta 5174), conforme `CLAUDE.md`. Não há
  bundle Tauri/Rust no repositório. **Não apresentar "desktop em Tauri" como feito** — ou
  reabrir a issue, ou descrever honestamente como "explorado/descartado por ora".
- **#10 SSE — aberta no tracker, mas JÁ implementada e em uso.** Existe `/api/chat/stream`
  (`api_routes.py`) consumido via `EventSource`/fetch no desktop (`useChatService.ts`).
  Candidata a **fechar**.
- **#6 AiDynamic — aberta, mas substancialmente implementada.** Plugin (`ai_dynamic.py`),
  sandbox (`ast_sandbox.py` AST + RestrictedPython) e execução isolada em subprocesso
  (`sandbox_child.py`, morto no timeout) já existem e têm testes. O que pode faltar é
  polimento do modal de revisão no desktop. Reavaliar o escopo restante antes de slides.
- **#16 Métricas — fechada e funcional.** Recentemente o caminho de streaming passou a
  gravar `llm_call` + trace (antes só o endpoint não-stream gravava).

---

## 3. Milestones (eixos narrativos)

### 🏗️ v1.0 — Core Architecture
Base que torna o LLM um orquestrador real de layout, com estado persistente e instrumentação.
- Fechadas: **#2** ops de layout · **#3** persistência · **#4** layout no prompt ·
  **#5** on_tick stats · **#7** Google Search Tool · **#16** métricas.
- Abertas: **#6** ⭐ AiDynamicPlugin (ver divergências) · **#17** LLM como agente contextual.

### 🎨 v1.2 — UX & Demo Polish
- Fechada: **#14** Tauri (ver divergências — não está no código).
- Abertas: **#9** animação de entrada · **#10** SSE (ver divergências — já implementada) ·
  **#20** botões GPIO + potenciômetro via LLM.

### 🎓 v1.3 — Academic Depth
- Fechada: **#12** NotificationPlugin com TTL.
- Abertas: **#11** widget de gráfico · **#18** PIR · **#19** DHT22 · **#21** fallback offline.

### Sem milestone
- **#13** comportamento inteligente quando o layout está lotado (Prioridade agora).

---

## 4. Os 3 diferenciais acadêmicos que emergem das issues

1. **LLM como orquestrador, não router** (#4, #13, #17) — o modelo enxerga o layout,
   raciocina sobre conflitos/capacidade, sugere proativamente e planeja múltiplos passos.
2. **Metaprogramação guiada por linguagem natural + sandbox** (#6) — LLM gera código Python
   em runtime, validado por AST + RestrictedPython, executado em subprocesso isolado, com
   human-in-the-loop. *É o diferencial mais forte do TCC.*
3. **Hardware real como device inteligente** (#18, #19, #20, #21) — Pi com sensores (PIR,
   DHT22), botões GPIO mapeáveis via LLM e fallback offline (edge computing).

Transversal a tudo: **#16 métricas** fornece os dados quantitativos que a banca vai exigir.

---

## 5. Narrativa sugerida para o deck

1. **Fundação pronta (v1.0):** o LLM enxerga e orquestra o layout, com estado persistente e métricas.
2. **Inteligência emergente:** decisões ficam no LLM (#13, #17), não em regras fixas.
3. **O grande diferencial:** metaprogramação + sandbox (#6) — IA gera e executa código com
   segurança em camadas (AST + RestrictedPython + subprocesso + revisão humana).
4. **Hardware real:** Pi como device inteligente com sensores, botões e edge computing (#18-#21).
5. **Polimento de demo:** streaming (#10, já feito), animações (#9) — produto, não protótipo.
