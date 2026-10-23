# Documentação do Nexus — Índice

> Este índice é o mapa da documentação do projeto. Ele separa fontes de verdade técnicas e de produto de materiais exploratórios/históricos.
>
> Regra de ouro: **código e contratos executáveis vencem documentação desatualizada**. Se um documento divergir do comportamento atual, corrija o documento junto com a mudança.

---

## Comece por aqui

Escolha o documento de acordo com a dúvida:

| Preciso entender... | Leia |
|---|---|
| **Onde o projeto está agora, decisões e pendências (sessão nova)** | [`STATUS.md`](STATUS.md) |
| O que é o Nexus e o que ele demonstra no TCC | [`TCC_OVERVIEW.md`](TCC_OVERVIEW.md) |
| Como backend, frontend, plugins, layout e LLM se conectam | [`ARCHITECTURE.md`](ARCHITECTURE.md) |
| Como configurar, rodar, testar e depurar | [`DEVELOPMENT.md`](DEVELOPMENT.md) |
| Segurança, sandbox, autenticação e Tier 1/Tier 2 | [`SECURITY_TIERS.md`](SECURITY_TIERS.md) |
| Internals profundos do `ai_dynamic` | [`../services/nexus-core/DESIGN_AI_DYNAMIC.md`](../services/nexus-core/DESIGN_AI_DYNAMIC.md) |
| Telemetria v1, migração e análise reprodutível | [`ARCHITECTURE.md`](ARCHITECTURE.md#17-métricas-e-observabilidade) |
| Escopo congelado da tese | [`TCC_NORTH_STAR.md`](TCC_NORTH_STAR.md) |
| Plano de recuperação: alinhar experimento e Relatório Técnico | [`RECOVERY_PLAN.md`](RECOVERY_PLAN.md) — plano ativo |
| Avaliação das conversas (35 cenários, Cap. 5.1) e a Conversa Principal | [`experiments/conversation-eval.md`](experiments/conversation-eval.md) · [desenho](superpowers/specs/2026-10-19-conversa-principal-design.md) |
| Desenho experimental B1/B2/B3 | [`experiments/policy-drift-preregistration.md`](experiments/policy-drift-preregistration.md) |
| Contrato técnico PluginSpec v0.2 (#23) | [`experiments/plugin-spec-v0.2.md`](experiments/plugin-spec-v0.2.md) |
| Capability Broker local v0.1 (#24) | [`experiments/capability-broker-v0.1.md`](experiments/capability-broker-v0.1.md) |
| Pacote humano e canal em subprocesso (#19-A/#24) | [`experiments/thermal-guardian-human-v0.1.md`](experiments/thermal-guardian-human-v0.1.md) |
| Runner B1/B2, falhas e evidências locais (#30) | [`experiments/assurance-runner-v0.1.md`](experiments/assurance-runner-v0.1.md) |
| Tentativas rejeitadas, cobertura e pares B1/B2 (#33) | [`experiments/assurance-runner-v0.1.md#registro-de-tentativas-e-pareamento`](experiments/assurance-runner-v0.1.md#registro-de-tentativas-e-pareamento) |
| Verificação automática de contratos e testes (#34) | [`DEVELOPMENT.md#verificação-do-núcleo-experimental`](DEVELOPMENT.md#verificação-do-núcleo-experimental) |
| Catálogo observacional de Plugins no Desktop | [`experiments/desktop-plugin-catalog.md`](experiments/desktop-plugin-catalog.md) |
| Próximas etapas após o catálogo: lifecycle, Pi, experimento e chat | [`experiments/plugin-next-steps.md`](experiments/plugin-next-steps.md) — planejamento |
| Chat consultando o plugin (somente leitura) | [`experiments/chat-plugin-observation.md`](experiments/chat-plugin-observation.md) — proposta para revisão |
| Aprovação e retirada online pelo owner residente | [`experiments/c5-online-decisions.md`](experiments/c5-online-decisions.md) — implementação local |
| Avaliações longas, concorrência e recuperação | [`experiments/c5-long-assessments.md`](experiments/c5-long-assessments.md) — implementação local |
| Artefato instalável e checkpoints do lifecycle (#25) | [`experiments/package-lifecycle-v0.1.md`](experiments/package-lifecycle-v0.1.md) |
| Próximo passo de C5: proprietário único e preparação para CLI online | [`experiments/c5-runtime-owner-next.md`](experiments/c5-runtime-owner-next.md) — plano, não entrega concluída |
| Evidência e vereditos atuais da issue #29 | [`research/sms/wave-2-assessment.md`](research/sms/wave-2-assessment.md) |
| Estado das issues e divergências tracker × código | [`GITHUB_ISSUES_OVERVIEW.md`](GITHUB_ISSUES_OVERVIEW.md) |
| Continuação de C5 após administração online parcial | [`experiments/c5-execution-plan-2026-09-14.md`](experiments/c5-execution-plan-2026-09-14.md) — sequência, dependências e aceite |
| Estratégia histórica de apresentação | [`guia-tcc-2026.md`](guia-tcc-2026.md) |
| Avaliação histórica de rotas de produto | [`AVALIACAO_E_ROTAS.md`](AVALIACAO_E_ROTAS.md) |

`AGENTS.md` e `CLAUDE.md` **não são documentação arquitetural**. Eles existem para orientar agentes de IA com contexto mínimo e devem permanecer pequenos.

---

## Fonte de verdade

### Técnica

| Documento | Papel |
|---|---|
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | Fluxos e responsabilidades entre módulos/camadas |
| [`DEVELOPMENT.md`](DEVELOPMENT.md) | Setup, testes, debugging, convenções e manutenção |
| [`SECURITY_TIERS.md`](SECURITY_TIERS.md) | Threat model e modelo de confiança |
| [`../services/nexus-core/DESIGN_AI_DYNAMIC.md`](../services/nexus-core/DESIGN_AI_DYNAMIC.md) | Design técnico detalhado do sandbox/`ai_dynamic` |

### Produto / TCC

| Documento | Papel |
|---|---|
| [`TCC_OVERVIEW.md`](TCC_OVERVIEW.md) | Estado funcional e visão geral do sistema |
| [`TCC_NORTH_STAR.md`](TCC_NORTH_STAR.md) | Fonte ativa do escopo e argumento central |
| [`experiments/policy-drift-preregistration.md`](experiments/policy-drift-preregistration.md) | Contrato do experimento e cortes de implementação |
| [`research/sms/`](research/sms/) | Protocolo, corpus e limites das alegações acadêmicas da #29 |
| [`AVALIACAO_E_ROTAS.md`](AVALIACAO_E_ROTAS.md) | Histórico de decisões de produto; não normativo |
| [`guia-tcc-2026.md`](guia-tcc-2026.md) | Estratégia de defesa superada; não normativa |
| [`GITHUB_ISSUES_OVERVIEW.md`](GITHUB_ISSUES_OVERVIEW.md) | Snapshot/documentação do tracker |

---

## Ideias / exploração — NÃO usar como estado atual

Documentos em `docs/ideas/` são brainstorms e explorações. Eles podem conter ideias úteis, mas não representam necessariamente decisões atuais.

| Documento | Conteúdo |
|---|---|
| [`ideas/tcc.md`](ideas/tcc.md) | Ideias de diferenciação e extensões possíveis |
| [`ideas/roadmap.md`](ideas/roadmap.md) | Planejamento exploratório antigo |
| [`ideas/debate-orientadores.md`](ideas/debate-orientadores.md) | Debate exploratório de direções do projeto |

Se uma ideia virar decisão real, mova a informação relevante para a fonte de verdade adequada em vez de fazer o agente depender do documento exploratório.

---

## Planos e specs históricos

`docs/superpowers/` contém planos/specs de sessões anteriores. Esses arquivos preservam raciocínio e histórico de implementação, mas **não devem ser usados como fonte primária do estado atual**.

Use-os para entender contexto histórico de uma decisão quando necessário; confirme o estado real no código e nos documentos de fonte de verdade.

---

## Como manter a documentação

Ao mudar o projeto, atualize apenas o documento que possui aquela responsabilidade:

| Tipo de mudança | Atualizar |
|---|---|
| Fluxo entre serviços, plugins, layout, eventos ou persistência | `ARCHITECTURE.md` |
| Setup, comandos, testes, troubleshooting ou convenções | `DEVELOPMENT.md` |
| Threat model, autenticação, sandbox, permissões ou ações reais | `SECURITY_TIERS.md` / `DESIGN_AI_DYNAMIC.md` |
| Capacidade demonstrável/estado funcional do Nexus | `TCC_OVERVIEW.md` |
| Escopo e argumento central da tese | `TCC_NORTH_STAR.md` |
| Nova ideia ainda não aprovada | `docs/ideas/` |

Evite copiar a mesma lista, schema ou explicação para vários documentos. Quando o detalhe puder ser descoberto diretamente do código (por exemplo, lista completa de endpoints ou interfaces TypeScript), prefira documentar **o papel e o fluxo** e apontar para a fonte executável.

---

## Documentação para agentes de IA

Na raiz do repositório:

- `AGENTS.md`: instruções compartilhadas e mínimas para coding agents;
- `CLAUDE.md`: instruções específicas do Claude, idealmente reutilizando `AGENTS.md`;
- `docs/README.md`: ponto de entrada para contexto técnico adicional sob demanda.

### Skills vendorizadas (`.agents/skills/`)

Skills de terceiros versionadas no repo (`frontend-design`, `typesafe-ai`), cada uma com `SKILL.md` + `LICENSE`. O `skills-lock.json` na raiz registra `source`/`sourcePath`/`computedHash` de cada skill. O lock hoje **não tem consumidor automático** (nenhum script ou job do CI o valida) — ao atualizar uma skill, regravar o lock à mão.

A intenção é progressive disclosure: agentes começam com pouco contexto e só carregam documentos especializados quando a tarefa exige.
