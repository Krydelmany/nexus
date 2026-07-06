# Documentação do Nexus — Índice

> Este índice é o mapa dos documentos do projeto. Ele separa o que é **fonte de verdade**
> (mantido em sincronia com o código) do que é **ideia/exploração** (brainstorms que
> **não** refletem o estado atual nem decisões batidas).
>
> Regra de ouro: se um doc de ideias conflitar com o código ou com a fonte de verdade,
> **o código e a fonte de verdade vencem**.

---

## ✅ Fonte de verdade (mantida em sincronia com o código)

Atualizar **junto** com mudanças de código.

| Documento | O que é | Última verificação |
|---|---|---|
| [`../CLAUDE.md`](../CLAUDE.md) | Instruções do codebase para devs e agentes — stack, fluxo de dados, plugins, convenções, pitfalls. | 2026-07-06 |
| [`TCC_OVERVIEW.md`](TCC_OVERVIEW.md) | O que o sistema **é e faz** hoje — visão geral para a dupla (camadas, plugins, segurança, estado atual). | 2026-07-06 |
| [`guia-tcc-2026.md`](guia-tcc-2026.md) | Guia estratégico de defesa — capacidades, FAQ da banca, referências. Mantido; partes prospectivas descrevem metas, não estado atual. | 2026-06-14 |
| [`GITHUB_ISSUES_OVERVIEW.md`](GITHUB_ISSUES_OVERVIEW.md) | Estado real das issues (regenerado de `gh issue list`) + divergências tracker × código. | 2026-07-06 (conferido contra `gh issue list --state all` — sem mudanças desde 06-14) |
| [`SECURITY_TIERS.md`](SECURITY_TIERS.md) | Threat model + modelo de dois tiers de confiança (sandbox vs. ações whitelisted). | 2026-07-06 |
| [`TCC_NORTH_STAR.md`](TCC_NORTH_STAR.md) | Escopo congelado da tese — cockpit pessoal como domínio primário, acessibilidade como eixo de adaptação (reescrito 2026-07-06). | 2026-07-06 |
| [`AVALIACAO_E_ROTAS.md`](AVALIACAO_E_ROTAS.md) | Reavaliação que motivou o reposicionamento acima — pontos fortes/fracos do projeto e roadmap priorizado (features §6, rotas §8). | 2026-07-06 |
| [`../services/nexus-core/DESIGN_AI_DYNAMIC.md`](../services/nexus-core/DESIGN_AI_DYNAMIC.md) | Design técnico do AiDynamicPlugin (sandbox em camadas, subprocesso, fluxo). | 2026-06-14 |

---

## 💡 Ideias / exploração (NÃO seguir como verdade)

Brainstorms gerados em sessões de exploração (2026-03-24). Banco de ideias para consulta
ou implementação futura — **não** são roadmap ativo nem decisões finais. Cada um tem um
banner de aviso no topo.

| Documento | O que é |
|---|---|
| [`ideas/tcc.md`](ideas/tcc.md) | Brainstorm de 12 ideias de diferenciação (AiDynamic, contexto ambiental, RAG, MCP Bridge, LLM local, anomalias, ticker…). |
| [`ideas/roadmap.md`](ideas/roadmap.md) | Sprint plan explorado em uma sessão — **não está sendo seguido**. |
| [`ideas/debate-orientadores.md`](ideas/debate-orientadores.md) | Debate exploratório de 3 perspectivas + "decisões" daquela sessão (Opção B no Pi, MCP, etc.). |

---

## Como manter este índice

- **Mudou o código?** Atualize o doc de fonte de verdade correspondente e a data de
  "Última verificação".
- **Teve uma ideia nova / sessão de brainstorm?** Salve em `docs/ideas/` com o banner de
  aviso no topo — nunca misture com a fonte de verdade.
- **Uma ideia virou realidade?** Mova o conteúdo relevante para a fonte de verdade
  (TCC_OVERVIEW / CLAUDE / DESIGN) e feche/atualize a issue correspondente.
