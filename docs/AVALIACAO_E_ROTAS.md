# Nexus — Avaliação Geral e Rotas

> Documento-bússola. Não é escopo congelado — é um retrato honesto do que está bom, do
> que está ruim, e do leque de possibilidades, pra decidir foco e próximos passos.
> Atualizado: 2026-07-04.
>
> **SUPERADO PARA DECISÕES DO TCC — 2026-08-21:** este retrato preserva a avaliação de
> produto/UX de julho. Não usar sua frase de tese, contribuições, prioridades ou roadmap.
> As fontes ativas são [`TCC_NORTH_STAR.md`](TCC_NORTH_STAR.md) e
> [`experiments/policy-drift-preregistration.md`](experiments/policy-drift-preregistration.md).

---

## 1. Resumo executivo

O **Nexus não é "um app de acessibilidade" nem "um app de educação"**. O que foi
construído é um **motor de UI generativa em hardware real**: um LLM orquestra, em tempo
real e por linguagem natural, **componentes nativos validados** (não HTML cru) num painel
físico (Raspberry Pi), com **adaptação por perfil de usuário**. Essa é a contribuição — e
ela é domínio-agnóstica. O domínio é só o **palco** onde se prova o motor.

**Onde ele brilha como produto:** como **painel de mesa reconfigurável** — você fala e um
painel funcional aparece, com controles que realmente agem (mídia, deck de comandos,
abrir apps, monitores ao vivo). A combinação continua boa para demonstração, sem alegação
de exclusividade acadêmica.

**Onde ele NÃO brilha:** acessibilidade para baixa-visão e educação infantil, os dois
domínios em que estávamos mirando. Numa tela de 800×480, fonte gigante cabe pouco
conteúdo; sala de aula usa tablet/projetor; e a pedagogia é rasa. Não é que sejam
inválidos — é que o hardware não os favorece e a avaliação deles é cara.

**Recomendação central:** reposicionar o foco para o **cockpit** (painel do trabalhador do
conhecimento/dev) como pista primária, e transformar **acessibilidade em EIXO de
adaptação** (uma persona de contraste), não no tema da tese. Assim o palco vira o forte do
hardware, quase tudo que já existe é reaproveitado, e a adaptação por perfil continua
sendo uma parte demonstrável — sem ser tratada como inédita.

---

## 2. Reposicionamento — a contribuição e o palco

**A contribuição (frase da tese, revisada):**
> Um motor de **UI generativa** que, orquestrado por um LLM via **componentes nativos
> validados** (server-driven, não HTML cru), **monta e adapta** um painel de controle em
> **hardware físico** (Pi) em tempo real, guiado por **linguagem natural** e pelo **perfil
> do usuário** — demonstrado em um domínio primário (cockpit pessoal) e provado como
> generalizável por personas e domínios de contraste.

**Por que o palco antigo era fraco (honesto):**
- **Acessibilidade / baixa-visão:** 800×480 + fonte enorme = pouquíssimo conteúdo. O
  próprio `profile_theme.py` admite no comentário que não força tamanho de fonte pra não
  estourar o painel. Tecnologia assistiva séria pende pra voz/tela grande. O ganho
  demonstrável é modesto (escala + contraste).
- **Educação infantil:** forma errada (sala usa tablet/projetor) e pedagogia rasa
  (gamificação de superfície, como o "council" apontou). "UI generativa pra criança" é
  fofo, mas academicamente magro.
- **Avaliação cara:** medir ganho "modesto" com N idosos/crianças e ética formal é muito
  custo pra pouco brilho.

**Por que o cockpit é o palco certo:**
- **Fit de hardware perfeito:** painel de mesa ao lado do teclado — literalmente um Stream
  Deck que se programa sozinho quando você fala.
- **Quase tudo já existe:** mídia, monitores, timers/pomodoro, saúde de serviços (http),
  abrir apps (`open_app`), deck de macros — o kit de widgets atual JÁ É um cockpit.
- **Avaliação vencível:** "monte um painel funcional falando" vs. "configure um Stream
  Deck/dashboard na mão" — o Nexus domina a configuração manual. Comparação limpa.

---

## 3. Leque de aplicações — acumular e recomendar (não congelar)

O motor generaliza. Estes são os palcos alcançáveis, com recomendação explícita:

| Domínio | Fit HW | Já existe | Faltaria | Recomendação |
|---|---|---|---|---|
| **Cockpit pessoal / dev** ★ | Excelente | Mídia, monitores, timers, http, open_app, deck | Launcher polido, agenda | **Focar (primária)** |
| **Ops / monitoramento** ◐ | Ótimo | http_monitor, system_stats, risk engine, deck | Board de status, alertas | **Demo secundária forte** |
| **Casa inteligente** ◐ | Ótimo | Deck, media, Tier 2 (rascunho) | Integrações reais (webhooks) | Rota futura (custo médio) |
| **Ambiente / calm-tech** ○ | Bom | Clima, hora, media | Agenda, transporte | Vinheta / futuro |
| **Acessibilidade** ◐ | Fraco (tela pequena) | profile_theme, reminder, timer | Escala em todos os widgets | **Vira EIXO (persona), não tema** |
| **Educação** ○ | Fraco (forma) | Timer lúdico, ai_dynamic | Pedagogia real | Vinheta de alcance |

★ focar · ◐ demo secundária / rota · ○ vinheta

**Leitura:** focar cockpit; usar **ops** e **acessibilidade-como-eixo** como demos
secundárias que provam que o motor generaliza. Casa inteligente é a rota futura mais
promissora (grande apelo, mas exige integrações). Educação fica como vinheta.

---

## 4. O que está BOM (pontos fortes reais)

- **Motor de orquestração + function calling.** LLM escolhe e parametriza widgets nativos;
  meta-tools de layout (add/update/remove/reorder/swap/skin). Sólido e central.
- **Command registry + deck nativo + validação de fronteira.** Acabou com os "botões
  fake" (HTML bonito que não fazia nada): todo botão referencia um comando REAL, validado
  em múltiplas camadas. É um diferencial concreto e bem resolvido.
- **Sandbox de 3 camadas** (`ast_sandbox` + `sandbox_child` + limite de memória) pro
  `ai_dynamic`, com limitações documentadas honestamente. Segurança leva a sério sem se
  vender como "à prova de tudo".
- **Risk engine / tiers de auto-approve.** Decisão de aprovar automaticamente vs. pedir
  revisão humana é explícita e testada (`risk.py`).
- **Gravidade do grid** (`compact_layout`) — widgets "caem" e preenchem lacunas como a tela
  de apps do Android. Boa UX e bem isolada em algoritmo puro testável.
- **Adaptação determinística por perfil (`profile_theme.py`) JÁ LIGADA** de ponta a ponta:
  deriva tokens de CSS por perfil e o device aplica ao vivo na troca. Isso é o "P1" e já
  funciona — só está incompleto (ver §5).
- **Métricas ricas** (`metrics.jsonl`): tempo de LLM/plugin, tokens, risco, operação,
  perfil, saúde de API, tick loop. Base pronta pra avaliação SEM precisar de estudo formal.
- **Frontend do desktop recém-repaginado:** empty state vivo (constelação que se
  transforma + dropdowns estilo Claude), chat com markdown/streaming, grid preview do chat.
  Nível de acabamento alto.

---

## 5. O que está RUIM / incompleto (com severidade)

**🔴 Alta — atrapalha a frase da tese**
- **Adaptação `--ui-scale` só pega em 3 de ~11 widgets** (Reminder, Stat, Text). Timer,
  Pomodoro, deck (ButtonCard), MediaPlayer, SystemMonitor ficam com px fixo. Trocar pra
  Maria cresce o lembrete mas NÃO o timer nem os botões — justo os hero da acessibilidade.
  A demo entrega metade da promessa central ("adapta a interface ao perfil").
- **Modal de perfil subvende e não mostra a adaptação.** Diz só "influencia widgets do
  LLM" (desatualizado — também faz theming determinístico) e **não tem preview ao vivo**:
  troca de perfil e não se vê nada no desktop. Falta o "money shot" da defesa.

**🟠 Média — risco ou dívida visível**
- **Divisão de linguagem visual entre device e desktop.** O **device ainda usa o acento
  violeta antigo** (`--accent: #7c6ef0`, com rgba(124,110,240) hardcoded no empty state do
  `DeviceScreen`), enquanto o **desktop migrou pro mono/glassmorphism branco**. Os dois
  apps parecem de famílias diferentes. (O `profile_theme` sobrescreve o acento por perfil,
  então em uso adaptado melhora — mas o padrão neutro diverge.)
- **Confiabilidade/latência do LLM.** Histórico de vazamento de `tool_code` no chat e p95
  alto — mitigado (guarda de vazamento + fallback + timeout menor), mas depende de um
  **modelo único (Gemini)**. Multi-LLM é rota, não feito.
- **Empty state do device é pobre** perto do desktop: logo reimplementada inline (duplica a
  `NexusLogo` compartilhada), botão com violeta hardcoded, sem a mesma vida do desktop.
- **Escalar widgets SVG é mais trabalhoso** que os de texto: o `TimerWidget` usa raio/ticks
  fixos num viewBox — escalar por perfil exige mexer no SVG, não só multiplicar fonte.

**🟡 Baixa — dívida técnica**
- `desktop.ts`: `layoutUpdate: any` em `PendingWidget` — fortalecer pra `ConfigUpdatePayload`.
- `shared-types/dist` versionado: toda mudança de tipo exige rebuild+commit (risco de drift).
- `PLUGIN_LIST` hardcoded no `RightPanel` — não reflete os plugins reais (falta controls,
  weather, pomodoro, ai_dynamic). Cosmético; idealmente derivar do backend.
- Testes: cobertura boa em grid/ops/risk/sandbox, fraca em `chat_service`/`user_profile_store`.

---

## 6. Features que enriqueceriam o TCC (priorizadas)

Formato: **valor pro TCC · custo · risco · o que reusa**

- **★ Launcher de apps / ações do cockpit.** *Alto · Baixo · Baixo · reusa app_discovery +
  open_app + command registry + button_grid/ButtonCard.* "Monta meu painel de trabalho" →
  deck com os apps reais do usuário + ações-chave. É o hero widget que define o cockpit,
  sem auth externa. **Recomendado como próximo build.**
- **★ Completar adaptação nativa + preview ao vivo no modal.** *Alto · Médio · Baixo · reusa
  profile_theme + DeviceWidget.* Fecha o furo do §5 e torna a tese demonstrável. É o eixo.
- **★ Persona casual (3º contraste).** *Médio · Baixo · Baixo.* Home-office não-técnico
  (botões grandes, linguagem simples) — contraste real entre denso (ana-pro) e gigante
  (maria-75). Prova que a adaptação tem gradiente, não só 2 extremos.
- **Board de status de serviços.** *Médio · Médio · Baixo · reusa http_monitor.* Um "single
  pane of glass" glanceável — abre a demo secundária de ops.
- **Agenda / calendário glanceável.** *Médio · Médio · Médio (auth Google/ICS).* Conteúdo de
  cockpit genuinamente novo; puxa integração.
- **Roteamento de modelo (Flash orquestra / Pro gera HTML).** *Médio · Médio · Baixo.*
  Latência menor no caminho comum + qualidade onde importa. Vira capítulo de engenharia.
- **Multi-LLM (Claude/GPT/local).** *Alto (capítulo forte) · Alto · Médio.* Comparação
  multi-modelo é um capítulo de avaliação robusto. Rota futura.
- **Casa inteligente via webhooks (Tier 2).** *Alto · Alto · Médio.* Abre um domínio inteiro
  com ótimo fit de hardware. Precisa de integrações reais pra não ser mock.
- **Unificar linguagem visual device↔desktop.** *Médio (polimento) · Médio · Baixo.* Migrar o
  device pra mesma paleta/tokens do desktop (ou vice-versa) — coesão pra defesa.
- **Lógica local no Pi.** *Médio · Alto · Médio.* Ações processadas no device sem depender do
  backend — reforça o "device inteligente". Rota futura.

---

## 7. Revisão de visual / UX

**Forte:**
- Sistema de tema do desktop (mono/iOS, dark/light) bem estruturado em `themes.ts` +
  `ThemeContext`, com tokens consistentes (s1-s5, t1-t4, acento, semânticas) e glassmorphism
  coeso (acrylic, spring easing `cubic-bezier(0.16,1,0.3,1)`, `prefers-reduced-motion` global).
- Empty state do chat (constelação viva + dropdowns) e o chat em si (markdown, streaming,
  grid preview) estão em nível de produto.
- Device: widgets têm "personalidade" (timer com anel/ticks vivo, media com crossfade de
  thumbnail, progress bar imperativa sem re-render por frame) — acabamento acima da média.

**Fraco / oportunidades:**
- **Coesão device↔desktop (a maior).** Device = violeta `#7c6ef0`; desktop = mono/branco.
  Escolher UMA linguagem e unificar. Recomendo levar o device pro sistema de tokens do
  desktop (o device já consome CSS vars, então é sobretudo trocar a paleta base).
- **Empty state do device** merece o mesmo tratamento do desktop (hoje é logo inline +
  violeta hardcoded + botão "Abrir Desktop" com rgba fixo). Reusar a `NexusLogo`
  compartilhada e os tokens.
- **Escala visual inconsistente** (§5): quando o perfil sobe `--ui-scale`, só 3 widgets
  crescem — visualmente quebra a sensação de "a tela inteira se adaptou".
- **`RightPanel`/`Sidebar`:** vários itens de nav desabilitados (Dispositivo, Plugins,
  Console) e `PLUGIN_LIST` desatualizado — dá sensação de "em obras". Esconder o que não
  existe ou implementar.
- **Modal de perfil:** funcional e limpo, mas sem preview (§5) e com radios simples — cabe
  o preview ao vivo + chips de token pra virar peça de demonstração.

---

## 8. Rotas — agora / próximo / futuro

**Agora (recomendado, alto valor / baixo-médio custo):**
1. Reescrever o north-star pro enquadramento de plataforma + cockpit (este doc é a base).
2. Completar `--ui-scale` nos hero widgets + **preview ao vivo no modal** de perfil.
3. Persona casual (3º contraste).
4. Launcher de apps do cockpit (reusa app_discovery + open_app + deck).

**Próximo:**
5. Board de status → demo secundária de ops.
6. Roteamento de modelo (latência).
7. Unificar linguagem visual device↔desktop + repaginar empty state do device.

**Futuro (aberto, maior custo/risco):**
8. Casa inteligente (webhooks Tier 2) · Multi-LLM (capítulo de comparação) · Agenda/
   calendário · Lógica local no Pi · Estudo formal de usuário (só se sobrar fôlego — ver §9).

---

## 9. Como avaliar SEM CEP (defesa leve e viável)

O CEP/Plataforma Brasil só é exigido para **pesquisa formal com seres humanos** (recrutar
participantes, coletar dados de SUS/NASA-TLX etc.). Considerado peso demais pro momento — e
**não é necessário** pra defender o TCC. Alternativas fortes e feasíveis:

- **Métricas do próprio sistema** (`metrics.jsonl`, já logadas): tempo de tarefa, taxa de
  coerção/quebra de widget, acerto de tool-call, latência (p50/p95), **correção da adaptação
  por perfil**, tokens/custo. Dá gráficos e números objetivos sem envolver terceiros.
- **Avaliação heurística / walkthrough cognitivo** (Nielsen) feito por você/orientador —
  método aceito, sem sujeitos humanos.
- **Demonstração dos 3 cenários de persona** (ana-pro / maria-75 / casual): a MESMA frase
  gera interfaces diferentes — registrar antes/depois é evidência qualitativa do eixo.
- **Comparação de configuração** (opcional, ainda sem CEP se for auto-demonstração):
  "montar painel falando vs. na mão" cronometrado por você.
- **Estudo formal com N pessoas + CEP:** só como **rota futura**, se houver fôlego — nunca
  como dependência de prazo.

---

## 10. Decisões em aberto (pra conversar)

- [ ] Confirmar o reposicionamento (cockpit primário + acessibilidade como eixo) com a
  coordenadora — vale o custo político de sair de "acessibilidade/educação"?
- [ ] Escolher a linguagem visual única (device adota tokens do desktop?).
- [ ] Qual hero widget de cockpit primeiro: launcher (recomendado) ou agenda?
- [ ] Onde mora a whitelist do `system_actions` (arquivo vs `.env`).
- [ ] Modelo pra orquestração rápida (Fase 3 / roteamento).
