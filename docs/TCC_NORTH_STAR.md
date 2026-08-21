# Nexus — North Star histórico do TCC (em revisão)

> **Status em 2026-08-20:** este escopo deixou de estar congelado. A segunda onda do
> mapeamento da issue #29 encontrou sobreposição direta com AEROS, ECM Contracts,
> Governed Capability Evolution, ContractHIL-HLS e trabalhos de UI adaptativa. As
> alegações de “novo” e “ninguém junta” abaixo não devem ser usadas na monografia ou na
> defesa. O documento preserva a direção de produto de julho; a reformulação acadêmica
> provisória e seus limites estão em
> [`research/sms/wave-2-assessment.md`](research/sms/wave-2-assessment.md).

> **Filtro histórico de produto.** Antes de construir, testar ou consertar algo ligado ao
> cockpit, pergunte:
> *"Isso serve à frase da tese E ao domínio primário (ou a um dos eixos de contraste)?"*
> Se não → **corta**. Para decisões acadêmicas e para as issues #23–#32, o parecer da
> segunda onda prevalece até a orientação congelar um novo North Star.
>
> **Histórico:** reescrito em 2026-07-06, substituindo o par de domínios Educação+Acessibilidade
> pelo enquadramento de plataforma + cockpit, com base na reavaliação honesta em
> `AVALIACAO_E_ROTAS.md` (2026-07-04) — que apontou que 800×480 + fonte gigante entrega
> pouco conteúdo (acessibilidade) e que sala de aula usa tablet/projetor, não um painel de
> mesa (educação). A versão anterior deste documento fica preservada no histórico do git.

---

## 1. Frase da tese (a afirmação que vamos defender)

> *Um motor de **UI generativa** — orquestrado por um LLM via **componentes nativos
> validados** (não HTML cru) — que **monta e adapta em tempo real** um painel de controle
> pessoal (cockpit) em **hardware físico** (Raspberry Pi), guiado por **linguagem natural**
> e pelo **perfil do usuário**, com a adaptação por perfil demonstrada como generalizável
> através de personas de contraste (incluindo acessibilidade).*

Esta continua sendo uma descrição válida do produto demonstrável, mas **não está
confirmada como contribuição acadêmica nova**.

## 2. Posicionamento (onde isso se encaixa na literatura)

Campo: **Generative UI / Generative Interfaces for LLMs** (área ativa 2025-2026).
**Posicionamento histórico, refutado como alegação de ineditismo:** a formulação de julho
comparava o Nexus a trabalhos que geravam markup/HTML cru ou rodavam em chat na nuvem e
tratava a combinação abaixo como nova. A busca atual encontrou antecedentes para cada
eixo e vizinhos que cobrem grande parte da combinação:

1. componentes **nativos** validados (server-driven, não "LLM pinta pixels");
2. em **hardware IoT físico** (Pi), não browser na nuvem;
3. com **adaptação por perfil** de usuário (tema determinístico + conteúdo);
4. provado em **múltiplas personas de contraste**, não um domínio isolado.

## 3. O domínio primário — Cockpit pessoal (perfil `ana-pro` / dev)

> **Por que cockpit:** fit de hardware perfeito (painel de mesa ao lado do teclado — um
> Stream Deck que se programa sozinho quando você fala), quase tudo já existe (mídia,
> monitores, timers/pomodoro, saúde de serviços, abrir apps, deck de macros), e a avaliação
> é vencível ("monte um painel falando" vs. "configure um Stream Deck/dashboard na mão").

- **Hero demo:** "monta meu painel de trabalho" → deck nativo com os apps reais do usuário
  (via `app_discovery`/`open_app`) + ações-chave (mídia, webhook, macro) + monitor de sistema.
- **Hero widgets/ações (já existem, salvo indicado):**
  1. Deck de botões nativo estilo Stream Deck (`controls`) — comandos reais, nunca fake
  2. Launcher de apps do cockpit (`app`/`app_discovery`) — **próximo build recomendado**
  3. Monitor de sistema (CPU/RAM/rede/disco) e monitor de serviços (`http_monitor`)
  4. Controle de mídia (`media`) — SMTC, thumbnail, volume
  5. Timer/Pomodoro para foco
  6. Ações de sistema reais via webhook/macro (`system`) — "modo foco", automações simples

## 4. Eixo de adaptação — perfil do usuário (não um domínio, uma dimensão transversal)

A MESMA frase gera interfaces diferentes dependendo do perfil ativo — isso é provado com
**personas de contraste**, não com um "domínio de acessibilidade" isolado:

- **`ana-pro` (padrão do cockpit):** interface densa, monocromática, foco em números.
- **`maria-75` (baixa visão/idosa) — eixo de acessibilidade:** fontes grandes, alto
  contraste, ≤3 elementos. Mesma frase ("preciso de um lembrete de remédio") gera um
  `reminder` gigante em vez de um deck denso. Prova o eixo — não é o palco principal.
- **Persona casual (3º contraste, a construir):** home-office não-técnico — botões grandes,
  linguagem simples, sem jargão. Fecha o gradiente entre denso (`ana-pro`) e gigante
  (`maria-75`), evitando "só dois extremos".
- **`joao-8` (criança):** mantido como vinheta de alcance (não é hero, não é medido a fundo).

**Pré-requisito honesto (P1) — FECHADO em 2026-07-11:** `--ui-scale` agora se aplica aos
9 widgets nativos com texto/toque (Reminder, Stat, Text, Weather + Timer, Pomodoro,
ButtonCard/deck, MediaPlayer, SystemMonitor — os anéis SVG escalam via CSS mantendo o
viewBox). Trocar para `maria-75` cresce fontes E alvos de toque na tela inteira, e o
modal de perfis mostra a prévia ao vivo antes de salvar.

## 5. Vinhetas de alcance (mostram que o motor generaliza — NÃO são avaliadas a fundo)

- **Ops / monitoramento** — `http_monitor` + `system_stats` + risk engine + deck já cobrem
  um "single pane of glass" de infraestrutura. Demo secundária forte, custo baixo.
- **Educação** (`joao-8`) — timer lúdico + `ai_dynamic` já cobrem casos simples. Vinheta,
  não tema: a forma do hardware (tela 800×480) e a pedagogia rasa não favorecem aprofundar.
- **Casa inteligente** — Tier 2 (`system.webhook`) já tem o mecanismo; falta integração real
  para não virar mock. Rota futura, não desta fase.

## 6. Fora do escopo (explícito — é o que para o whack-a-mole)
- ❌ Widget por caso isolado (poema, etc.).
- ❌ Perseguir cada quebra de HTML cru / "perfeição" do HTML.
- ❌ Segurança exaustiva além dos 2 tiers já implementados.
- ❌ "Cobrir todo mundo" criando mais widgets sem ligação com o cockpit ou o eixo de perfil.
- ❌ Educação como domínio de avaliação a fundo (fica vinheta — ver §5).
- ❌ Estudo formal com N pessoas + CEP nesta fase — ver §7 para as alternativas viáveis.

## 7. O que vamos MEDIR (a avaliação = o que vira capítulo)

CEP/Plataforma Brasil só é exigido para pesquisa formal com seres humanos — peso demais
pro momento e **não necessário** para defender o TCC. Em vez disso:

- **Métricas do próprio sistema** (já logadas em `metrics.jsonl`): tempo de tarefa, taxa de
  coerção/quebra de widget, acerto de tool-call, latência (p50/p95), **correção da adaptação
  por perfil**, tokens/custo.
- **Avaliação heurística / walkthrough cognitivo** (Nielsen), feito pela dupla/orientador —
  método aceito, sem sujeitos humanos.
- **Demonstração das personas de contraste** (`ana-pro` / `maria-75` / casual): a MESMA
  frase gera interfaces diferentes — registrar antes/depois é evidência qualitativa do eixo.
- **Comparação de configuração** (opcional): "montar painel falando" vs. "configurar na mão",
  cronometrado pela própria dupla — ainda sem CEP por ser auto-demonstração.
- (Opcional, forte) **comparação multi-modelo** (Gemini vs Claude vs local) como capítulo.
- Estudo formal com N pessoas + CEP: só como **rota futura**, se houver fôlego — nunca como
  dependência de prazo.

## 8. Motor já pronto (NÃO se reconstrói — só se usa)
Orquestração LLM + function calling · command registry + deck nativo + validação (fim dos
botões fake) · perfis adaptativos no prompt + tema determinístico por perfil (`profile_theme`,
já ligado ponta a ponta) · lembretes nativos (`reminder`) · ações de sistema reais Tier 2
(`system_actions`/`app_discovery` — webhook/set_profile/macro/open_app) · auto-fit + dimensões
cientes de coluna · segurança (token + CORS + sandbox + memória + 2 tiers) · métricas ricas.

## 9. Decisões
- [x] **Domínio primário: cockpit pessoal** (substituindo Educação+Acessibilidade) ✓ — 2026-07-06
- [x] **Acessibilidade vira EIXO de adaptação** (persona `maria-75`), não domínio de tese ✓
- [ ] Confirmar o reposicionamento com a coordenadora — vale o custo político de sair de
  "acessibilidade/educação"?
- [x] Completar `--ui-scale` em todos os hero widgets + preview ao vivo no modal de perfil (P1)
  ✓ — 2026-07-11 (Timer/Pomodoro/ButtonCard/MediaPlayer/SystemMonitor escalam; modal tem
  prévia ao vivo via `/api/user_profile/preview_theme`)
- [x] Persona casual (3º contraste) — `carlos-casual` seed ✓ — 2026-07-11
- [ ] Launcher de apps do cockpit — próximo build recomendado
- [x] Onde mora a whitelist do `system_actions` — **resolvido:** `system_actions.json`
  (ver `docs/SECURITY_TIERS.md` §5)
- [ ] Modelo para orquestração rápida (Fase 3 / roteamento Flash-orquestra / Pro-gera-HTML)
