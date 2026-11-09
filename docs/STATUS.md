# Estado do projeto — comece por aqui

Atualizado em 2026-11-08. Leia este arquivo ao abrir uma sessão nova: ele diz o que vale
agora, onde está cada coisa e o que falta. Detalhes ficam nos links.

## Onde estamos

- **Experimento do TCC** (B1×B2, thermal-guardian, DHT22 + LED no Raspberry Pi): software
  pronto e ensaiado com fakes; o candidato da IA (L) foi gerado e congelado. O **DHT22 foi
  montado e lido no Pi em 2026-11-08** ([runbook §9.1](experiments/thermal-guardian-pi-runbook.md)).
  No mesmo dia passaram o ciclo nominal e o benchmark com o DHT22 real e as matrizes de safe state (10/10) e de falhas de pacote (5/5), que usam o LED real e falhas do sensor injetadas por software ([§9.2](experiments/thermal-guardian-pi-runbook.md)).
  **Holdout (2026-11-09):** notas N1–N6 aprovadas e emenda pré-holdout escrita
  ([pré-registro](experiments/policy-drift-preregistration.md)); a tentativa 1 do gabarito
  humano foi descartada antes de rodar, e a página foi revisada para a tentativa 2. O runner
  aceita o gabarito humano (`human-v1`) e há `run_holdout_matrix.py`, `build_holdout_suite.py`
  e `analyze_holdout.py`. Nenhuma situação do holdout rodou. Plano vivo:
  [`RECOVERY_PLAN.md`](RECOVERY_PLAN.md).
- **Chat ("Conversa Principal")**: reescrito em 2026-10-19 — a IA vê todas as ferramentas,
  confere o resultado de cada ação antes de responder e o roteador por palavras saiu.
  Medido em 35 cenários: 82,9% → 97,1%. Ver
  [`experiments/conversation-eval.md`](experiments/conversation-eval.md) e o
  [desenho](superpowers/specs/2026-10-19-conversa-principal-design.md).
- **Demo do plugin de botão** ("luz de foco", LED na tela): a IA escreve o código e a
  pessoa aprova na tela de Plugins. É paralela ao experimento e não pode atrasá-lo.
  Direção nova (2026-10-26): a pessoa escolhe entre colar o próprio código ou pedir em
  português, e o primeiro gatilho além do botão é o widget de Mídia (ex.: LED aceso
  enquanto a mídia está pausada). Passo 1 feito: ActionSpec v0.2 com
  `listens_to: ["media"]` (o plugin recebe só `playing`/`paused`/`none`) e limite fixo
  do host de 3 piscadas por segundo. Passo 2 feito: contrato `media-light` (7 situações),
  "Escrever meu código" na tela de Plugins com as mesmas conferências e a mesma aprovação
  por hash do código da IA (`action_packages/pasted.py`), e um LED com um dono só
  (`/activate`; a escolha fica em `led-owner.json`). Passo 3 feito: "Criar um plugin
  novo" na tela de Plugins (e `/plugin <pedido>` no chat, que só abre essa caixa
  preenchida). A IA propõe ficha + texto para a IA programadora + situações de teste,
  sem código (`action_packages/proposal.py`, prompt `action-proposal-1.0.0`); o host
  confere e a pessoa aprova pelo hash; vira contrato em `<root>/contracts/`. Falta:
  rodar uma proposta com a IA de verdade (custo) e testar no Pi com a mídia real.
- **Relatório Técnico**: v2.9 (`~/Desktop/Relatorio/Relatório Técnico_EGC-2026-11-08_v2.9.docx`,
  fora do repositório) = v2.8 aceita pelo usuário + 25 alterações rastreadas (autor "Claude")
  vindas de uma revisão independente: os 15 casos de falha usam sensor injetado por
  software (só o LED é físico), contribuição 4, objetivos parciais no 6.1, 56 MiB no ciclo
  nominal, siglas. 5.2 = exploratório; holdout como trabalho futuro até decidir. Os números dos Caps. 5.1 e 5.2 já são os medidos e
  conferem com os artefatos. Falta: nomes da banca, grau oficial, estilo de alguns títulos
  de 3º nível (Título 4 → Título 3) e atualizar o sumário (F9). A numeração dos Tiers em
  [`SECURITY_TIERS.md`](SECURITY_TIERS.md) foi alinhada à do relatório (1 nativo, 2 curado,
  3 código da IA).

## Decisões que valem

| Decisão | Por quê | Onde |
|---|---|---|
| **O Nexus Core roda no Raspberry Pi.** Ações do Windows (abrir programas, mídia, CPU/RAM do PC, macros) vão para um **Nexus Agent** no PC | O safe state do LED/sensor precisa do Core junto do hardware; o Core é leve (~103 MB de RAM, ~2% de CPU; a IA roda na nuvem) | #31, #69 |
| O chat não decide por palavras: o modelo vê o catálogo inteiro (16 tools, 3 de layout) e o host devolve fatos | Os erros reais vinham do roteador por palavras | #65 |
| O experimento B1×B2 é o que o relatório promete; produto novo fica fora do caminho crítico | Defesa em dezembro de 2026 | [`RECOVERY_PLAN.md`](RECOVERY_PLAN.md) |
| Provedor de IA: **OpenCode Go + DeepSeek V4.1 Flash** | Gemini sem créditos (402) | Configurações → Modelo de IA |
| A IA nunca aprova o próprio código; a pessoa aprova pelo hash | Regra do experimento e da demo | `action_packages/`, #68 |

## Como rodar hoje

- **Atalho no Windows:** `npm run nexus` abre um menu (setas + Enter, ou a tecla de cada item).
  - **Modos de subir:** Raspberry Pi, Este PC e Este PC + celular (teclas 1 a 3; o mais usado sobe).
  - **Ferramentas:**
    - `r` reinicia o que estiver ligado;
    - `p` puxa alterações: `git pull` aqui e no Pi, instala só as dependências que mudaram e reinicia;
    - `e` envia ao Pi o que mudou aqui e ainda não tem commit, conferindo arquivo por arquivo;
    - `a` abre o Desktop;
    - `s` mostra o que está ligado;
    - `l` mostra o log do Pi;
    - `d` desliga tudo.
  - **Direto:** `npm run nexus -- pi | local | local-pair | reiniciar | atualizar | enviar | abrir | desligar | parar | pi-parar | pi-log | status`.
  - O IP do Pi vem de `~/.nexus/agent.env`. Na primeira vez: `npm run nexus -- pi-chave` (chave SSH).
- **Backend no Windows** (`npm run start`): mídia e atalhos funcionam; o executor de
  pacotes (plugin do LED, lifecycle) não roda no Windows.
- **Backend no Linux (WSL)**, venv em `~/nexus-venv`, porta 8000:

  ```bash
  cd /mnt/c/<repo>/services/nexus-core
  NEXUS_LIFECYCLE_ROOT=~/nexus-lifecycle-demo ~/nexus-venv/bin/uvicorn main:socket_app --host 0.0.0.0 --port 8000
  ```

  O plugin do LED funciona; mídia e "abrir programa" falham (catálogo e player do Linux).
  Até existir o Nexus Agent (#31), escolha pelo que vai testar.
- **No Raspberry Pi** (`ssh nexus@<ip-do-pi>`): `nexus-tcc` liga Core + Device + Desktop no
  modo pair (`nexus-tcc parar|status|log`). Desktop no PC em `http://<ip-do-pi>:5174`,
  Device no celular em `http://<ip-do-pi>:5173`. `pisca <pino>` testa o LED (pino 11).
  Para mídia, abrir programas e CPU/RAM do PC, rode `npm run agent` no Windows (lê
  `~/.nexus/agent.env`; o token é o `NEXUS_AGENT_TOKEN` do Core).
- **Testes:** backend no WSL (`~/nexus-venv/bin/python -m pytest tests/`, ~12 min, ~1.540
  testes); Desktop com `npx vitest run` e `npx tsc -b --noEmit` em `apps/desktop`.
- **Avaliação das conversas** (chama a IA de verdade, só com autorização):
  `python scripts/eval_conversation.py --split calibration` para iterar;
  `--split all --runs 3` para medir. Os cegos estão congelados por hash.

## Pendências

| O quê | Issue | Prioridade |
|---|---|---|
| DHT22 no Pi e fase física (safe state, falhas, overhead) | #19 | P1 |
| Piloto, emenda pré-holdout, holdout B1×B2 e análise | #28 | P3 (depois do #19) |
| Conjunto cego novo do chat (D4; os números do 5.1 já estão no relatório) | #64 | P2 |
| Correções do relatório que não dependem de dados (Fase 1) | [`RECOVERY_PLAN.md`](RECOVERY_PLAN.md) | P1 |
| Rede USB CDC-NCM entre Pi e PC | #69 | P1 |
| Nexus Agent no Windows (mídia, abrir programas, CPU/RAM do PC) — em andamento desde 2026-10-21 enquanto o DHT22 não chega; [desenho](superpowers/specs/2026-10-21-nexus-agent-design.md) | #31 | P2 |
| Lifecycle C5 e broker integrados | #25, #24 | P1 |
| Chat: custo de tokens e falhas restantes | #65 | P2 |
| Organizar a raiz do backend em pacotes | #66 | P2 |
| Teste instável `test_package_control_online` | #67 | P2 |
| Plugin de botão: chat criando o plugin (LED real no pino 11 feito em 2026-10-21 com `NEXUS_ACTION_LED_GPIO=17` no Pi) | #68 | P3 |
| Apresentação do plugin na UI / mapeamento da literatura | #26, #29 | P3 |

## Onde está cada coisa

| Assunto | Caminho |
|---|---|
| Turno do chat (fluxo, laço, execução, tools de layout) | `services/nexus-core/conversation/` |
| Prompt do orquestrador (versão em `system_prompt.py`) | `services/nexus-core/prompts/` |
| Providers e failover de IA | `services/nexus-core/llm.py`, `llm_providers/` |
| Avaliação de conversas e resultados | `scripts/eval_conversation.py`, `scripts/conversation_set.json`, `docs/experiments/conversation-eval/` |
| Plugin de botão (contrato, host, IA, aprovação) | `services/nexus-core/action_packages/`, tela Plugins do Desktop |
| Experimento (contrato, broker, assurance, lifecycle) | `plugin_contracts/`, `capability_broker/`, `assurance/`, `package_runtime/`, `package_lifecycle/`, `reference_packages/` |
| Candidato L congelado (não editar) | `reference_packages/thermal_guardian_llm/thermal_guardian/backend.py` |

## Branches

- `integracao/2026-10-07`: branch de trabalho. Em 2026-10-19 estava **à frente do
  `origin`** (commits locais ainda sem push).
- `feat/conversa-principal`: worktree em `.claude/worktrees/conversa-principal`, já juntada
  na integração.
