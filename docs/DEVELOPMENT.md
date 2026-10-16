# Nexus — Guia de Desenvolvimento

> Procedimentos de setup, testes, manutenção e debugging.
> Arquitetura fica em [`ARCHITECTURE.md`](ARCHITECTURE.md); segurança em [`SECURITY_TIERS.md`](SECURITY_TIERS.md).
>
> Última reorganização: 2026-08-07.

---

## 1. Pré-requisitos

- Node.js 18+
- Python 3.10+
- chave `GEMINI_API_KEY` no backend para fluxos que usam LLM real

O frontend usa npm workspaces (`apps/*`, `packages/*`). O backend mantém virtualenv próprio em `services/nexus-core/.venv`.

---

## 2. Setup

Na raiz:

```bash
npm run setup
```

O setup instala dependências Node, prepara o ambiente Python e copia o template de `.env` quando aplicável.

Depois configure pelo menos:

```text
services/nexus-core/.env
  GEMINI_API_KEY=...
```

Nunca versione `.env` nem credenciais.

---

## 3. Rodando o projeto

### Stack completa

```bash
npm run start
```

Esse é o caminho normal para subir backend e frontends com os scripts do repositório.

### Apenas workspaces Node

```bash
npm run dev
```

Esse comando não substitui o backend Python.

### Backend manual

Linux/macOS:

```bash
cd services/nexus-core
source .venv/bin/activate
uvicorn main:socket_app --reload --port 8000
```

Windows PowerShell:

```powershell
cd services/nexus-core
.\.venv\Scripts\activate
uvicorn main:socket_app --reload --port 8000
```

O entrypoint correto é `main:socket_app`, porque FastAPI é envolvido pelo Socket.IO.

---

## 4. Build, lint e typecheck

Na raiz:

```bash
npm run lint
npm run build
```

Typecheck direcionado:

```bash
cd apps/device
npx tsc --noEmit
```

```bash
cd apps/desktop
npx tsc --noEmit
```

Durante uma alteração pequena, prefira rodar primeiro a verificação do workspace afetado. Rode verificações mais amplas quando a mudança cruza módulos ou contratos compartilhados.

---

## 5. Testes

### Device

```bash
cd apps/device
npx vitest run
```

Exemplo direcionado:

```bash
npx vitest run src/__tests__/mediaProgressLogic.test.ts
```

### Backend

```bash
cd services/nexus-core
python -m pytest tests/ -v
```

Exemplos direcionados:

```bash
python -m pytest tests/test_layout_grid.py -v
python -m pytest tests/test_layout_ops.py -v
python -m pytest tests/test_ast_sandbox.py -v
python -m pytest tests/test_chat_service.py -v
```

Os testes fazem parte do repositório e devem acompanhar mudanças relevantes.

### Verificação do núcleo experimental

O workflow `.github/workflows/assurance.yml` usa Ubuntu 24.04 e Python 3.12 em PRs,
pushes na `main` que alterem o núcleo e execução manual. As dependências diretas
estão fixadas: `requirements-dev.txt` inclui produção e `pytest==8.4.2`; o export
de schemas usa `pydantic==2.12.5`. Dependências transitivas ainda não têm lockfile.
As actions são referenciadas por commit. Este job não configura proteção de branch.

Para reproduzir a seleção localmente, em um ambiente Python 3.12:

```bash
cd services/nexus-core
python -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python scripts/export_plugin_contracts.py --check
.venv/bin/python scripts/export_capability_broker_schemas.py --check
.venv/bin/python scripts/export_assurance_schemas.py --check
.venv/bin/python -m pytest -q tests/test_plugin_contracts.py tests/test_capability_broker.py tests/test_package_runtime.py tests/test_assurance.py tests/test_assurance_trials.py tests/test_package_artifacts.py tests/test_package_repository.py tests/test_package_gate.py tests/test_package_migration.py tests/test_package_execution.py tests/test_package_execution_migration.py tests/test_telemetry_schema.py tests/test_metrics.py
```

Os testes usam fakes e subprocessos locais, sem chave Gemini, GPIO ou chamadas LLM.
Não executar `scripts/eval_prompt.py` como substituto desta verificação. O job cobre
o núcleo experimental e sua telemetria, não o frontend nem o ensaio físico. Tempo e
UUID variam; o que se verifica é o comportamento e os contratos determinísticos.
Só considerar a execução remota aprovada quando o próprio GitHub Actions reportar sucesso.

---

## 6. Estratégia de verificação

Use a menor verificação determinística capaz de pegar a regressão enquanto estiver iterando.

Ordem recomendada:

1. reproduzir o problema quando possível;
2. adicionar/ajustar teste direcionado;
3. aplicar a mudança;
4. rodar o teste direcionado;
5. rodar typecheck/lint do módulo afetado;
6. rodar uma suíte mais ampla quando o risco justificar.

Não execute chamadas a LLM real como verificação genérica de toda mudança.

---

## 7. Avaliação dos prompts

`scripts/eval_prompt.py` usa um LLM real e consome cota/tokens. Ele deve ser tratado como teste de avaliação, não como teste unitário comum.

Use quando alterar:

- `prompts/identity.py`;
- `prompts/core_rules.py`;
- `prompts/html_guide.py`;
- `prompts/system_prompt.py`;
- schemas/tool routing que alterem decisões do LLM;
- comportamento relevante do pipeline em dois estágios.

Exemplo:

```bash
cd services/nexus-core
python scripts/eval_prompt.py --runs 2
# compara o retorno cru do Gemini com o lote protegido pelo contrato do chat
python scripts/eval_prompt.py --mode both --case composto-monitor-tema-homem-de-ferro
```

O golden set fica em `scripts/golden_set.json`, e resultados históricos podem ser correlacionados por `PROMPT_VERSION`/métricas.

`raw` (padrão) mede somente as function calls do Gemini. `orchestrated` aplica a
seleção de schemas, as tools obrigatórias e o reparo de cobertura antes de pontuar
o lote que chegaria aos plugins; `both` registra as duas taxas em amostras
independentes. Nenhum desses modos executa plugins, persiste layout ou confirma
operações destrutivas.

Ao mudar conteúdo do prompt, incremente `PROMPT_VERSION` de acordo com a natureza da alteração.

---

## 8. Convenções de código

- nomes de arquivos, funções, classes e variáveis em inglês;
- TypeScript em strict mode;
- reutilizar contratos de `packages/shared-types` quando a estrutura é compartilhada;
- evitar `any` quando existe tipo conhecido;
- plugins devem devolver erros operacionais estruturados, por exemplo:

```json
{"status": "error", "message": "..."}
```

em vez de depender de exceções para fluxos normais de falha.

---

## 9. Criando ou alterando plugins

Antes de criar um plugin novo, confira os padrões em `services/nexus-core/plugins/base.py` e em um plugin semelhante.

Fluxo normal:

1. criar o módulo em `plugins/`;
2. implementar o contrato de `BasePlugin`;
3. registrar em `plugins/__init__.py`;
4. declarar `widget_type`/`is_singleton` corretamente;
5. expor `get_actions()` se houver comandos de controle;
6. implementar `on_tick()` apenas quando houver atualização periódica;
7. adicionar testes direcionados.

Não mantenha `WIDGET_TYPE_TO_PLUGIN` ou `SINGLETON_NAMESPACES` manualmente; eles são derivados no startup.

Ações de sistema reais devem respeitar o modelo Tier 2 de [`SECURITY_TIERS.md`](SECURITY_TIERS.md), não criar shell/exec genérico para simplificar implementação.

---

## 10. Frontend: regras importantes

### Tipos compartilhados

Widgets e payloads comuns devem usar `packages/shared-types`.

Quando houver colisão entre nome do componente React e interface:

```typescript
import type { TimerWidget as TimerWidgetData } from 'shared-types'
```

### Geometria

Não replique números de layout arbitrariamente. A fonte de geometria compartilhada do frontend é `GRID_GEOMETRY`, `SIZE_HEIGHT` e helpers relacionados em `packages/shared-types/src/index.ts`.

O device representa uma tela física 800×480. Mudanças no comportamento de tamanho/preview precisam ser verificadas tanto no device quanto no desktop.

### ProgressBar de mídia

A barra de progresso do media player usa atualização imperativa via ref/rAF. Não converta esse fluxo em `setState` por frame sem reavaliar o custo de renderização.

A interpolação usa posição recebida do backend mais tempo decorrido localmente; transições pause→play precisam resetar a âncora temporal.

---

## 11. Media plugin no Windows

`media_control` depende de APIs específicas do Windows:

- SMTC;
- WinRT;
- `pycaw` para volume.

O plugin pode ficar indisponível fora do Windows e isso não é, por si só, um erro de carregamento do backend.

Para leitura de estado, o desenho atual prefere polling. Evite introduzir listeners SMTC persistentes sem validar cuidadosamente o comportamento com diferentes players.

`scripts/smtc_scanner.py` é ferramenta de diagnóstico, não teste unitário.

---

## 12. Configuração de rede

O backend e os apps usam variáveis de ambiente para configuração de endereço/token.

Principais variáveis:

```text
GEMINI_API_KEY
NEXUS_API_TOKEN
NEXUS_ALLOWED_ORIGINS
VITE_BACKEND_URL
VITE_NEXUS_TOKEN
VITE_DESKTOP_URL
VITE_DESKTOP_URLS
VITE_DEVICE_URL
VITE_DEVICE_URLS
NEXUS_HTML_MODEL
NEXUS_LLM_TURN_BUDGET_S
NEXUS_LLM_EVENT_TIMEOUT_S
NEXUS_LLM_CIRCUIT_THRESHOLD
NEXUS_LLM_CIRCUIT_COOLDOWN_S
TYPESAFE_API_KEY
NEXUS_TYPESAFE_ENABLED
NEXUS_TYPESAFE_MODEL
NEXUS_TYPESAFE_TIMEOUT
NEXUS_TYPESAFE_CONVERSATIONAL_MIN
NEXUS_TYPESAFE_CONFIDENCE_MIN
```

`TYPESAFE_API_KEY` é opcional e habilita o roteamento semântico descrito em
[`ARCHITECTURE.md`](ARCHITECTURE.md#seleção-de-tools-e-roteamento-semântico-opcional);
sem ela o Nexus usa apenas o roteador de regex. Os parâmetros restantes de TypeSafe
(`NEXUS_TYPESAFE_*`) ajustam modelo, timeout e pisos de confiança; os valores default
estão em `typesafe_router.py` e em `.env.example`.

Detalhes de segurança de token/CORS ficam em [`SECURITY_TIERS.md`](SECURITY_TIERS.md).

Para executar o frontend em uma máquina e backend em outra, configure `VITE_BACKEND_URL` e inclua a origem correta no CORS do backend.

`VITE_DESKTOP_URLS`/`VITE_DESKTOP_URL` são opcionais e só afetam o device: quando definidas, o painel de espera (tela sem widgets) mostra um QR por URL apontando para o desktop. Sem elas, o QR não aparece. Para o celular alcançar o desktop na mesma rede, o Vite precisa expor o host (`npm run dev --workspace=desktop -- --host`) e as URLs devem usar IPs da máquina (ex.: `http://192.168.0.10:5174`), não `localhost`.

#### Rodar o device no celular

O jeito mais simples é o modo pair, que sobe tudo já configurado:

```text
npm run start:pair
```

Ele detecta os IPs da LAN (ignorando loopback, Tailscale/CGNAT e adaptadores virtuais — a rota default
pode sair por uma VPN), liga o backend em `0.0.0.0:8000`, sobe device/desktop com `--host`, injeta
`NEXUS_ALLOWED_ORIGINS` (localhost + IPs da LAN, sem editar `.env`) e pré-configura
`VITE_DESKTOP_URLS`/`VITE_DEVICE_URLS` com todos os candidatos. Quando o Tailscale está ativo, o IPv4
do tailnet (`tailscale ip -4`) entra como candidato extra: `tailscale0` não é gerenciado pelo
firewalld, então o celular com o app Tailscale ligado acessa o device sem hotspot e sem alterar
firewall/rotas (o QR 100.x aparece marcado como Tailscale no painel). O device deriva o backend do
host que o serve (`VITE_BACKEND_URL` vazio no modo pair). No fim, imprime as URLs de pareamento. No
celular: escaneie em **Estúdio → Layout → "Abrir no celular"** o QR do endereço da rede em que o
celular está (o painel mostra um QR por IP).

Se preferir subir na mão, os requisitos são:

- `VITE_DEVICE_URLS` (desktop, opcional; lista separada por vírgula) define as URLs do device usadas no QR — uma por candidato. `VITE_DEVICE_URL` (uma só) continua aceita. Sem elas, a URL é derivada do host que serve o desktop (`http://<host>:5173`); em `localhost` o QR não pode existir e o painel explica como habilitar.
- O device dev server precisa expor o host: `npm run dev --workspace=device -- --host`.
- Sem `VITE_BACKEND_URL`, o app do device usa o **mesmo host que o serve** apontando para a porta 8000. Assim, aberto pelo IP da LAN no celular, ele conecta ao backend sem configuração extra; no Pi/desktop isso continua resolvendo para `localhost:8000`.

O backend precisa estar acessível na LAN e aceitar a origem do celular:

```text
uvicorn main:socket_app --host 0.0.0.0 --port 8000 --reload
NEXUS_ALLOWED_ORIGINS=http://192.168.0.10:5173   # inclua a origem do device no celular
```

O default de `NEXUS_ALLOWED_ORIGINS` é só `localhost`/`127.0.0.1` (5173/5174) — sem incluir a origem do celular, o CORS/Socket recusa a conexão. Se a auth estiver ligada, o `VITE_NEXUS_TOKEN` do device precisa bater com o `NEXUS_API_TOKEN`.

Se o celular está no **hotspot do próprio PC** e não abre a página, o firewall pode estar bloqueando a interface do hotspot: o firewalld coloca conexões compartilhadas na zona `nm-shared`, que só libera DHCP/DNS/ICMP/SSH. Coloque o perfil na zona `trusted` (persiste no perfil):

```text
nmcli connection modify <nome-do-hotspot> connection.zone trusted
```

Se a máquina usa Tailscale com **exit node**, o tráfego da própria LAN é roteado para dentro do túnel e nem o PC alcança a rede local (o celular também não chega no dev server). Corrija com:

```text
tailscale set --exit-node-allow-lan-access=true
```

### Logs

O backend loga num único namespace, `nexus.<módulo>`, com dois destinos:

```text
2026-10-01 14:03:22.114 | INFO     | nexus.plugins.timer | Timer iniciado widget=abc
```

- **terminal (stderr)**: cor **apenas** quando o destino é um TTY — pytest, CI e saída redirecionada ficam sem cor;
- **arquivo**: `services/nexus-core/logs/nexus_runtime.log`, rotação à meia-noite com 14 dias de retenção, sempre sem cor;
- **uvicorn/Socket.IO**: `uvicorn`, `uvicorn.error`, `uvicorn.access`, `engineio` e `socketio` usam o mesmo formatter e destino (o access log sai do stdout). No modo `--reload`, as 3 linhas do processo supervisor mantêm o formato do uvicorn — ele não importa o app, então não passa pelo `setup_logging()`.

O stdout nunca é usado para log: os scripts de `scripts/` publicam JSON em stdout como contrato de máquina.

| Variável | Default | Efeito |
| --- | --- | --- |
| `NEXUS_LOG_LEVEL` | `INFO` | nível mínimo do namespace `nexus` |
| `NEXUS_LOG_FORMAT` | `text` | `json` grava uma linha JSON por evento **no arquivo** |
| `NEXUS_LOG_FILE` | — | `0` desliga o arquivo (útil em CLI/testes) |
| `NEXUS_LOG_BACKUP_COUNT` | `14` | dias de rotações mantidas |

Padrão das mensagens:

- prosa em PT-BR e campos em `snake_case` inglês (`id=`, `label=`, `interval_s=`, `temp_c=`);
- sem tag manual no início (`[AI_DYNAMIC]`, `[APP]`) — a origem já vem no `%(name)s`; sub-contexto real vira logger próprio (ex.: `nexus.llm.stream`);
- sem emoji nem caractere fora do cp1252: o arquivo é UTF-8, mas o `stderr` redirecionado no Windows codifica em cp1252 e um `→`/`✅` faz o handler falhar;
- formatação `%`-style com args (`"id=%s", widget_id`), não f-string — não monta a string quando o nível está desligado;
- dentro de `except`, use `logger.exception(...)` em vez de `logger.error(f"...: {e}")` para preservar o traceback.

Para logar num módulo novo:

```python
from logger import setup_logger

logger = setup_logger()  # nome derivado do módulo → nexus.<modulo>
logger.info("Rollback %s passos", steps)
```

`setup_logger()` configura o logging (idempotente) e aceita um nome explícito; módulos carregados por CLIs/testes podem usar `get_logger(nome)`, que devolve o logger **sem** configurar handlers. Prefira formatação `%`-style (não monta a string quando o nível está desligado) e `logger.exception(...)` dentro de `except` para preservar o traceback.

---

## 13. Estado local que não deve ser commitado

Não versione dados locais/segredos/artefatos como:

- `.env`;
- `venv/` / `.venv/`;
- `__pycache__/`;
- `layout.json`;
- `user_profile.json`;
- `skins.json`;
- `system_actions.json`;
- `logs/metrics.jsonl` e `logs/metrics.v1.jsonl`;
- tokens/chaves/credenciais.

Os arquivos de exemplo versionados (`.env.example`, `system_actions.json.example`, etc.) são a forma adequada de documentar configuração reproduzível.

---

## 14. Pitfalls conhecidos

### Backend inicia com target errado

Sintoma: FastAPI/Socket.IO não funciona como esperado.

Verifique se o Uvicorn aponta para:

```text
main:socket_app
```

### Widget não cabe

O grid do device é fixo. Quando não existe espaço, `layout_grid.auto_position_widget` pode gerar `GridFullError`. Não masque esse erro aumentando silenciosamente o número de linhas.

### Widget singleton duplicado

Use as regras derivadas pelos plugins e os helpers de layout existentes. Não implemente uma segunda lista manual de singletons.

### Layout não reaparece após restart

Inspecione persistência/logs e estado local antes de assumir falha de Socket.IO.

### Skin não recebe dados

Skins dependem do fluxo de `postMessage` no iframe. Verifique wrapper/sandbox e o formato esperado para o tipo de widget.

### Perfil não afeta nova chamada ao LLM

O perfil ativo deve ser lido no fluxo de chat; confira `user_profile_store`/`chat_service` e o contexto construído para a chamada.

### Media indisponível em Linux

No Linux o widget `media_player` usa MPRIS: prefere o CLI `playerctl`
(`sudo apt install playerctl` no Raspberry Pi OS) e cai para `dbus-send` quando ele
não existe. Sem player MPRIS ativo o comando devolve erro estruturado — não é bug.
Volume usa `pactl`/`wpctl`/`amixer` em ordem de disponibilidade. No Windows o
caminho continua sendo SMTC/WinRT.

---

## 15. Alterações no sistema de IA

O pipeline do Nexus usa dois estágios: decisão/orquestração e, quando necessário, geração HTML dedicada.

Ao alterar esse sistema:

- evite colocar o guia HTML inteiro de volta no prompt principal;
- preserve a separação entre briefing e geração;
- mantenha schemas de tools enxutos e coerentes;
- verifique vazamento de HTML/texto onde deveria haver briefing;
- compare métricas de tokens/latência quando a mudança pretende otimizar custo;
- rode `eval_prompt.py` apenas quando a alteração realmente afeta comportamento do LLM.

Detalhes do fluxo estão em [`ARCHITECTURE.md`](ARCHITECTURE.md).

---

## 16. Segurança durante desenvolvimento

Não enfraqueça controles para "fazer funcionar".

Em especial:

- não execute Python arbitrário do `ai_dynamic` fora do sandbox;
- não adicione `eval`, `exec`, shell genérico ou filesystem arbitrário à superfície do LLM;
- não transforme ações Tier 2 em comandos textuais livres;
- não exponha chaves em logs/métricas;
- preserve aprovação humana onde o Risk Engine exige revisão.

Para detalhes e justificativas, leia [`SECURITY_TIERS.md`](SECURITY_TIERS.md) e [`../services/nexus-core/DESIGN_AI_DYNAMIC.md`](../services/nexus-core/DESIGN_AI_DYNAMIC.md).

---

## 17. Commits

Prefixos usados pelo projeto:

```text
feat:
fix:
refactor:
docs:
chore:
```

Não adicione linhas `Co-Authored-By` atribuídas a agentes de IA.

Antes de concluir uma mudança significativa:

1. revise o diff;
2. confirme que não há arquivos locais/segredos;
3. liste os testes realmente executados;
4. não afirme que algo passou se não foi executado.

---

## 18. Onde documentar cada mudança

| Mudança | Documento |
|---|---|
| Fluxo entre módulos/camadas | `ARCHITECTURE.md` |
| Setup, testes, debugging, convenções | `DEVELOPMENT.md` |
| Segurança/threat model | `SECURITY_TIERS.md` |
| Internals profundos do `ai_dynamic` | `services/nexus-core/DESIGN_AI_DYNAMIC.md` |
| Escopo/capacidades do produto/TCC | `TCC_OVERVIEW.md` |
| Direção estratégica da tese | `TCC_NORTH_STAR.md` |
| Brainstorm não aprovado | `docs/ideas/` |

Evite colocar documentação técnica detalhada em `AGENTS.md` ou `CLAUDE.md`; esses arquivos devem continuar pequenos e voltados à orientação automática dos agentes.
