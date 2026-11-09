# Nexus — Segurança e Modelo de Confiança em Camadas

> Documento de trabalho. Captura o threat model, as correções aplicadas e o
> desenho dos **três tiers de confiança** (numeração igual à do Relatório Técnico, 4.5.1).
> A Fase 2 (ações reais / Tier 2, Seção 5)
> **já está implementada** — o texto ali foi atualizado de plano para retrospecto.
> As demais seções continuam válidas como referência de threat model.

## 1. Contexto e princípio

A tese do Nexus é "LLM orquestra ações reais no hardware". Isso cria uma tensão
inevitável: **um painel que faz coisas de verdade é um painel que pode fazer coisas
ruins**. A resposta não é "trancar tudo" (aí os widgets viram inúteis/genéricos) nem
"liberar tudo" (aí vira um vetor de ataque). É separar em **três níveis de confiança**:

- **Tier 1 — catálogo nativo pré-validado:** componentes React do Device; o LLM só preenche
  argumentos validados pelo backend, sem produzir código.
- **Tier 2 — capacidades confiáveis (curadas por você):** allow-list explícita.
- **Tier 3 — código NÃO confiável (gerado pelo LLM):** isolamento estrito.

O sandbox não limita o projeto; ele tranca o caminho *errado* (código arbitrário).
A capacidade real vem da whitelist do Tier 2, que é segura **porque é curada**.

## 2. Threat model (resumido)

**Ativos:** a máquina/host (exec como seu usuário), a `GEMINI_API_KEY` e a cota,
o layout/estado, a rede local.

**Atores realistas:** dispositivo na mesma LAN (Pi, notebook, IoT comprometido);
site malicioso aberto no seu navegador (CSRF/DNS-rebinding); dado externo envenenado
(prompt injection via `http_monitor`); o próprio LLM gerando código ruim.

**Superfície (antes destas correções):** API REST + Socket.IO em `0.0.0.0`, CORS `*`,
**sem autenticação** — qualquer um na rede dirigia o painel, queimava a cota e submetia
código ao sandbox. *O cofre (sandbox) estava blindado; a porta da frente, aberta.*

**Risco residual aceito (TCC):** o sandbox limita *tempo e memória*, não é fronteira de
privilégio de SO (sem cgroups/seccomp/container). A **aprovação humana** é a defesa final
para Tier 3 — e só vale se você revisar de fato.

## 3. Correções aplicadas (este round)

| Correção | Onde | Efeito |
|---|---|---|
| **Token compartilhado** (opt-in) | `nexus_auth.py`, `main.py` (dependency global), `socket_handlers.py` (handshake) | Fecha a porta: API e Socket.IO exigem `X-Nexus-Token` / `auth.token`. Defende inclusive CSRF (o site atacante não conhece o token). |
| **CORS configurável** | `nexus_auth.allowed_origins()` + `main.py` | Default = localhost dev; `NEXUS_ALLOWED_ORIGINS` p/ incluir o Pi; `*` só se você quiser. |
| **Limite de memória** | `sandbox_child.py` (`setrlimit`, Linux) | Mata o "memory bomb" (`"x"*10**9`) que estourava a RAM do Pi antes do timeout de 3s. |

**Design (não-quebra):** token **OFF por padrão** — sem `NEXUS_API_TOKEN`, tudo funciona
como antes. Para proteger em rede, define-se o token no backend e o MESMO valor nos apps.

## 4. Os três tiers (o coração do desenho)

> Até 2026-11-08 este documento numerava só dois tiers, com o código do LLM como Tier 1.
> A numeração foi alinhada ao Relatório Técnico: o código do LLM passou a ser o Tier 3.

### Tier 1 — Catálogo nativo pré-validado
- **O que é:** os widgets nativos pré-compilados no Device (relógio, timer, mídia, clima…).
- **Como o LLM acessa:** pelas tools dos plugins; o modelo só preenche argumentos, que o
  backend valida (`validate_widget`, coerção de tamanho por `intent`). Nenhum código gerado.
- **Governança:** Risk Engine marca adição de widget nativo como MEDIUM (auto + log).

### Tier 2 — Ações reais whitelisted (CONFIÁVEL, explícito)
- **O que é:** um conjunto FIXO de ações que *você* declara e implementa — não código
  arbitrário. Ex.: abrir um app de uma lista, disparar um webhook conhecido, trocar perfil,
  acionar um GPIO/LED, rodar uma macro ("modo foco").
- **Por que é seguro:** é uma allow-list auditável escrita por humano, com parâmetros
  validados — não uma superfície de execução genérica. Princípio do menor privilégio.
- **Como o LLM acessa:** via o **command registry** (já construído na Fase 1). Cada ação do
  Tier 2 é declarada por um plugin em `get_actions()` → entra no registro → fica deck-ável e
  validável. O LLM só consegue *referenciar* ações que existem; nunca inventa nem injeta código.

### Tier 3 — Código/HTML gerado pelo LLM (NÃO confiável)
- **Enforcement técnico:** sandbox AST + RestrictedPython + subprocesso morto no timeout
  (`ast_sandbox.py`, `sandbox_child.py`) + limite de memória; iframe `allow-scripts` sem
  `allow-same-origin`, com CSP `default-src 'none'` no documento do widget (bloqueia fetch/XHR/WebSocket); validação de comandos do HTML contra o registro. Estado interativo
  cruza a fronteira somente como objeto JSON via `postMessage`: o device confere o iframe
  de origem e o backend revalida tipo, profundidade e limite de 128 KiB.
- **Governança:** Risk Engine marca `ai_dynamic` como HIGH → **aprovação humana obrigatória**.
- **Capacidades:** computação/visual e estado JSON mediado pelo Nexus. SEM rede, SEM acesso
  direto a storage/filesystem e SEM shell. Apenas uma conexão registrada como `device`
  pode solicitar a gravação, e somente para um widget HTML existente.

**Superfície correlata — `notes` do perfil no prompt:** as observações de perfil
(`user_profile.notes`) são injetadas no system prompt e constituem uma superfície de
prompt injection *interna* (texto livre escrito por humano). Mitigação: são entrada
curada por quem opera o sistema (não vêm de fonte externa) e, desde o prompt v2.0.0,
sua precedência é **limitada às diretrizes de adaptação** — o texto do prompt declara
explicitamente que elas nunca anulam regras de segurança, sandbox, lista de comandos
válidos nem a escada de decisão.

**Vantagem central:** o LLM ganha "poder real" sem nunca executar código que ele mesmo
escreveu. O caminho perigoso (Tier 3) continua trancado; o caminho útil (Tier 2) é curado.

## 5. Implementação do Tier 2 — CONCLUÍDA

O plano abaixo (histórico) foi implementado com algumas diferenças em relação ao rascunho
original — registradas aqui para não perder o porquê das escolhas:

- **`plugins/system_actions.py`** — dois plugins, não um: `AppControlPlugin` (namespace
  `app`, cross-platform: `app_discovery` lê atalhos `.desktop` no Linux e shell:AppsFolder no Windows) e `SystemActionsPlugin` (namespace `system`, cross-platform). O
  rascunho previa um namespace único `shortcut`; separar ficou mais claro porque `app` tem
  um modelo de descoberta próprio (catálogo) enquanto `system` é puramente config-driven.
- **`open_app` não usa um mapa nome→caminho manual** como o rascunho sugeria
  (`{"vscode": "code"}`). Em vez disso, **`app_discovery.py`** descobre automaticamente os
  apps instalados (App Paths do registro do Windows + atalhos do Menu Iniciar) e monta um
  catálogo `{slug: {name, target}}` — o usuário só cura exceções (`add`/`hide`) se quiser.
  Resolve melhor o objetivo original ("sem shell arbitrário, só nomes de uma lista") sem
  exigir que alguém digite o caminho de cada programa à mão.
- **Whitelist declarativa:** ficou em `system_actions.json` (gitignored — a opção que o
  rascunho cogitava, e não `.env`), com `system_actions.json.example` como template versionado.
  Cobre `webhooks` (nome → URL/método/payload) e `macros` (nome → sequência de comandos já
  registrados no Command Registry). `profile` (troca de perfil) não precisa de whitelist —
  resolve por id/nome contra os perfis já cadastrados.
- **Cada entrada vira um `ActionSpec` (`scope: 'global'`)** via `get_actions()` → Command
  Registry, exatamente como planejado. Nenhum dos dois plugins expõe `get_tool_schema()` —
  não são tools do LLM, só ações acionáveis por botão (montado pela tool
  `controls_deck_create`, plugin `controls`, também novo).
- **Segurança:** sem shell arbitrário; `open_app` só executa caminhos do catálogo
  (`os.startfile()`, sem linha de comando); `webhook` só URLs whitelisted com timeout de 8s;
  `macro` bloqueia recursão (`system.macro` não pode chamar `system.macro`) e para no
  primeiro passo que falhar sem derrubar os demais; toda execução vira evento de auditoria
  (`app_open`, `webhook_call`, `macro_run` em `logs/metrics.v1.jsonl`).
- **Resultado:** "monta um deck do meu setup dev" cria botões que **de fato** abrem o
  VS Code / disparam o webhook / trocam perfil — o diferencial "Pi com lógica local" já
  demonstrável.

### Broker experimental de pacotes

O Command Registry acima continua sendo o caminho das ações curadas do produto atual. A
issue #24 acrescenta uma fronteira separada para futuros pacotes não confiáveis:
`capability_broker/` aceita somente JSON versionado, liga cada sessão a um grant/hash ativo
e resolve adapters locais exclusivamente pelo registry Tier 2. Capability, operação,
binding, argumentos, rate, timeout, freshness e safe state são verificados no host.

Essa fundação já funciona com o pacote humano em subprocesso e FakeDht22/FakeLed, mas
ainda não está conectada ao lifecycle, à UI ou ao GPIO físico. O subprocesso continua no
mesmo usuário e não deve ser descrito como isolamento forte de SO. O desenho e os limites
estão em
[`experiments/capability-broker-v0.1.md`](experiments/capability-broker-v0.1.md).

## 6. Referência de configuração (env)

| Var | Onde | Default | Função |
|---|---|---|---|
| `NEXUS_API_TOKEN` | `services/nexus-core/.env` | vazio (sem auth) | Token do backend |
| `VITE_NEXUS_TOKEN` | `apps/device/.env`, `apps/desktop/.env` | vazio | Mesmo token nos apps |
| `NEXUS_ALLOWED_ORIGINS` | `services/nexus-core/.env` | localhost dev | Origens CORS/Socket |
| `NEXUS_LLM_PROVIDER` / `NEXUS_LLM_MODEL` / `NEXUS_LLM_BASE_URL` / `NEXUS_LLM_API_KEY` | `services/nexus-core/.env` | gemini / modelo default do provider | Provedor de LLM e credencial (`llm_providers/`); trocáveis em runtime por `/api/provider` |
| `NEXUS_LLM_FALLBACK_MODEL` / `NEXUS_LLM_FALLBACK_PROVIDER` | `services/nexus-core/.env` | fallback do gemini | Modelo/provedor de reserva quando o primário falha |

## 7. Como apresentar no TCC

Isto vira um **capítulo de segurança forte**: threat model explícito + defesa em
profundidade + human-in-the-loop + **limitações honestas** (o código já diz "limita tempo,
não é fronteira de privilégio"). O modelo de três tiers é o argumento central: como dar
capacidade real a um agente LLM sem lhe dar execução arbitrária.
