# Nexus — Segurança e Modelo de Confiança em Camadas (RASCUNHO)

> Documento de trabalho. Captura o threat model, as correções aplicadas e o
> desenho dos **dois tiers de confiança** que guiam a Fase 2 (ações reais).
> Não é decisão final — é base pra iterar.

## 1. Contexto e princípio

A tese do Nexus é "LLM orquestra ações reais no hardware". Isso cria uma tensão
inevitável: **um painel que faz coisas de verdade é um painel que pode fazer coisas
ruins**. A resposta não é "trancar tudo" (aí os widgets viram inúteis/genéricos) nem
"liberar tudo" (aí vira um vetor de ataque). É separar em **dois níveis de confiança**:

- **Tier 1 — código NÃO confiável (gerado pelo LLM):** isolamento estrito.
- **Tier 2 — capacidades confiáveis (curadas por você):** allow-list explícita.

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
para Tier 1 — e só vale se você revisar de fato.

## 3. Correções aplicadas (este round)

| Correção | Onde | Efeito |
|---|---|---|
| **Token compartilhado** (opt-in) | `nexus_auth.py`, `main.py` (dependency global), `socket_handlers.py` (handshake) | Fecha a porta: API e Socket.IO exigem `X-Nexus-Token` / `auth.token`. Defende inclusive CSRF (o site atacante não conhece o token). |
| **CORS configurável** | `nexus_auth.allowed_origins()` + `main.py` | Default = localhost dev; `NEXUS_ALLOWED_ORIGINS` p/ incluir o Pi; `*` só se você quiser. |
| **Limite de memória** | `sandbox_child.py` (`setrlimit`, Linux) | Mata o "memory bomb" (`"x"*10**9`) que estourava a RAM do Pi antes do timeout de 3s. |

**Design (não-quebra):** token **OFF por padrão** — sem `NEXUS_API_TOKEN`, tudo funciona
como antes. Para proteger em rede, define-se o token no backend e o MESMO valor nos apps.

## 4. Os dois tiers (o coração do desenho)

### Tier 1 — Código/HTML gerado pelo LLM (NÃO confiável)
- **Enforcement técnico:** sandbox AST + RestrictedPython + subprocesso morto no timeout
  (`ast_sandbox.py`, `sandbox_child.py`) + limite de memória; iframe `allow-scripts` sem
  `allow-same-origin`; validação de comandos do HTML contra o registro.
- **Governança:** Risk Engine marca `ai_dynamic` como HIGH → **aprovação humana obrigatória**.
- **Capacidades:** computação pura, visual. SEM rede, SEM filesystem, SEM shell.

### Tier 2 — Ações reais whitelisted (CONFIÁVEL, explícito)
- **O que é:** um conjunto FIXO de ações que *você* declara e implementa — não código
  arbitrário. Ex.: abrir um app de uma lista, disparar um webhook conhecido, trocar perfil,
  acionar um GPIO/LED, rodar uma macro ("modo foco").
- **Por que é seguro:** é uma allow-list auditável escrita por humano, com parâmetros
  validados — não uma superfície de execução genérica. Princípio do menor privilégio.
- **Como o LLM acessa:** via o **command registry** (já construído na Fase 1). Cada ação do
  Tier 2 é declarada por um plugin em `get_actions()` → entra no registro → fica deck-ável e
  validável. O LLM só consegue *referenciar* ações que existem; nunca inventa nem injeta código.

**Vantagem central:** o LLM ganha "poder real" sem nunca executar código que ele mesmo
escreveu. O caminho perigoso (Tier 1) continua trancado; o caminho útil (Tier 2) é curado.

## 5. Plano do `system_actions` (Fase 2 = implementação do Tier 2)

- Novo `plugins/system_actions.py`, namespace ex. `shortcut`.
- Lê uma **whitelist declarativa** (config/env, NÃO hardcoded no código do LLM):
  ```jsonc
  // exemplo de whitelist (a definir com você)
  {
    "open_app":   { "vscode": "code", "spotify": "spotify" },   // só estes executáveis
    "webhook":    { "casa_luzes": "http://192.168.0.50/toggle" },// só estas URLs
    "profile":    true,                                          // trocar perfil ativo
    "macro":      { "foco": ["profile.set:ana-pro", "media.play_pause"] }
  }
  ```
- Cada entrada vira um `ActionSpec` (`scope: 'global'`) via `get_actions()` → registro.
- **Segurança:** sem shell arbitrário; `open_app` só nomes da lista (sem args de shell);
  `webhook` só URLs da lista; timeouts; log de auditoria de toda execução (telemetria).
- **Resultado:** "monta um deck do meu setup dev" passa a criar botões que **de fato** abrem
  o VS Code / disparam o webhook / trocam perfil — o diferencial "Pi com lógica local".

**Decisões abertas (pra gente bater):** quais ações entram primeiro; onde mora a whitelist
(arquivo `system_actions.json` vs `.env`); se `open_app` é permitido no alvo de deploy.

## 6. Referência de configuração (env)

| Var | Onde | Default | Função |
|---|---|---|---|
| `NEXUS_API_TOKEN` | `services/nexus-core/.env` | vazio (sem auth) | Token do backend |
| `VITE_NEXUS_TOKEN` | `apps/device/.env`, `apps/desktop/.env` | vazio | Mesmo token nos apps |
| `NEXUS_ALLOWED_ORIGINS` | `services/nexus-core/.env` | localhost dev | Origens CORS/Socket |

## 7. Como apresentar no TCC

Isto vira um **capítulo de segurança forte**: threat model explícito + defesa em
profundidade + human-in-the-loop + **limitações honestas** (o código já diz "limita tempo,
não é fronteira de privilégio"). O modelo de dois tiers é o argumento central: como dar
capacidade real a um agente LLM sem lhe dar execução arbitrária.
