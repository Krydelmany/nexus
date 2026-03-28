# Nexus — TCC Engenharia da Computação 2026

Interface IoT reconfigurável via LLM. O backend Python orquestra plugins/widgets com base em comandos em linguagem natural; um Raspberry Pi funciona como Stream Deck inteligente com processamento próprio.

**Diferenciais do TCC:** LLM orquestra widgets em tempo real (Function Calling) + Pi como device com lógica local — nenhum Stream Deck comum faz isso.

---

## Stack

| Camada | Tecnologia | Localização | Porta dev |
|---|---|---|---|
| Device app (Raspberry Pi) | React 19 + TypeScript + Vite | `apps/device` | **5173** |
| Desktop app (controle) | React 19 + TypeScript + Vite | `apps/desktop` | **5174** |
| Tipos compartilhados | TypeScript | `packages/shared-types` | — |
| Backend core | Python 3.10+ + FastAPI + Socket.IO | `services/nexus-core` | **8000** |
| LLM | Google Gemini (Function Calling) | `services/nexus-core/llm.py` | — |

**Monorepo:** npm workspaces (`apps/*`, `packages/*`). Backend Python tem `venv` próprio em `services/nexus-core/.venv`.

---

## Pré-requisitos

- Node.js 18+
- Python 3.10+
- Chave de API do Google Gemini (`GEMINI_API_KEY` em `services/nexus-core/.env`)

---

## Comandos

### Setup (primeira vez)
```bash
npm run setup          # instala deps Node + Python venv + copia .env.example → .env
# Depois editar: services/nexus-core/.env → adicionar GEMINI_API_KEY
```

### Desenvolvimento
```bash
npm run start          # inicia backend (porta 8000) + frontend (5173/5174)
npm run dev            # hot reload em todos os workspaces
```

### Build & verificação
```bash
npm run build          # build de produção de todos os workspaces
npm run lint           # ESLint em todos os workspaces

# TypeScript sem compilar (por workspace):
cd apps/device && npx tsc --noEmit
cd apps/desktop && npx tsc --noEmit

# Testes unitários (device app):
cd apps/device && npx vitest run
cd apps/device && npx vitest run src/__tests__/mediaProgressLogic.test.ts

# Testes unitários (backend Python):
cd services/nexus-core
source .venv/bin/activate
python -m pytest tests/test_layout_grid.py tests/test_layout_ops.py -v
```

### Atualização de dependências
```bash
npm run update         # atualiza deps Node + Python
```

### Rodar o backend manualmente
```bash
cd services/nexus-core
source .venv/bin/activate   # Linux/Mac
.\.venv\Scripts\activate    # Windows PowerShell
uvicorn main:socket_app --reload --port 8000
```

---

## Estrutura de Arquivos

```
nexus/
├── apps/
│   ├── device/                    # UI do Raspberry Pi
│   │   └── src/
│   │       ├── App.tsx            # root component
│   │       ├── hooks/
│   │       │   └── useDeviceController.ts   # socket + layout state
│   │       ├── components/
│   │       │   ├── layout/
│   │       │   │   └── DeviceScreen.tsx     # grid de widgets
│   │       │   └── widgets/
│   │       │       ├── WidgetRenderer.tsx   # switch → componente certo
│   │       │       ├── ButtonWidget.tsx
│   │       │       ├── SliderWidget.tsx
│   │       │       ├── TextWidget.tsx
│   │       │       ├── TimerWidget.tsx
│   │       │       ├── StatWidget.tsx
│   │       │       ├── MediaPlayerWidget.tsx  # media player + crossfade
│   │       │       ├── ProgressBar.tsx        # imperativo via ref/rAF
│   │       │       └── TouchSlider.tsx
│   │       ├── hooks/
│   │       │   └── useMediaThumbnailCrossfade.ts  # crossfade de thumbnail
│   │       └── utils/
│   │           └── mediaProgressLogic.ts     # lógica pura de interpolação
│   │
│   └── desktop/                   # UI de controle (chat + aprovação)
│       └── src/
│           ├── App.tsx
│           ├── hooks/
│           │   ├── useDesktopController.ts   # orquestrador (thin)
│           │   ├── useSocketConnection.ts    # lifecycle do socket
│           │   └── useChatService.ts         # chat + LLM + pending actions
│           ├── components/
│           │   ├── chat/ChatPanel.tsx
│           │   ├── layout/
│           │   │   ├── DesktopNavbar.tsx
│           │   │   └── RightPanel.tsx        # preview + aprovação
│           │   └── widgets/DeviceWidget.tsx
│           └── types/desktop.ts              # tipos internos do desktop
│
├── packages/
│   └── shared-types/src/index.ts  # contrato TypeScript frontend↔backend
│
└── services/
    └── nexus-core/                # backend Python
        ├── main.py                # FastAPI + Socket.IO init, carrega plugins
        ├── nexus_context.py       # NexusContext: logger, plugins, layout
        ├── runtime.py             # tick_loop() 1s + lifespan startup
        ├── logger.py              # logging centralizado
        ├── socket_handlers.py     # eventos: register, button_press, disconnect
        ├── api_routes.py          # REST: /api/chat, /api/update_config, /api/quick_action
        ├── chat_service.py        # orquestração: LLM → plugin → layout ops
        ├── llm.py                 # Gemini Function Calling + meta-tools de layout
        ├── layout_ops.py          # operações de layout (update/remove/reorder/swap)
        ├── layout_grid.py         # algoritmos puros de grid (posicionamento, colisão)
        ├── layout_store.py        # persistência atômica em layout.json
        ├── widget_models.py       # TypedDicts Python + validate_widget()
        ├── prompts/
        │   ├── __init__.py
        │   └── system_prompt.py   # SYSTEM_PROMPT, build_layout_context(), build_full_prompt()
        └── plugins/
            ├── base.py            # classe abstrata BasePlugin
            ├── __init__.py        # AVAILABLE_PLUGINS lista todos os plugins
            ├── timer.py           # namespace: timer
            ├── system_stats.py    # namespace: system_stats
            ├── weather.py         # namespace: weather
            ├── http_monitor.py    # namespace: http_monitor
            └── media_control/     # namespace: media
                ├── plugin.py      # MediaControlPlugin (SMTC polling)
                ├── state.py       # leitura assíncrona de metadados SMTC
                ├── thumbnail.py   # extração de thumbnail via WinRT
                ├── session.py     # session ID do SMTC
                └── volume.py      # controle de volume via pycaw
```

---

## Fluxo de Dados

### 1. Chat → Widget (fluxo principal)
```
Desktop: POST /api/chat { history: [...] }
  → chat_service.py: chama llm.py (Gemini Function Calling)
  → Gemini retorna: tool_call { name, args }
  → plugin.execute(action, args) → { widget: {...} }
  → layout_ops.apply_layout_operation() se for operação de layout
  → Resposta: { text_response?, generated_widget?, resulting_layout, auto_approve }
  → Se auto_approve=true: Desktop chama /api/update_config automaticamente
  → Se auto_approve=false: Desktop mostra card de aprovação pendente
  → /api/update_config → layout_store.save_layout() + sio.emit('config_update')
  → Device recebe config_update → atualiza grid
```

### 2. Botão no Device
```
Device: sio.emit('button_press', { command: 'media.play_pause', args: {} })
  → socket_handlers.py: split 'namespace.action'
  → plugin.execute('play_pause', {})
  → Se retorna widget_update: atualiza layout em memória + broadcast config_update
```

### 3. Tick loop (1 segundo)
```
runtime.py: tick_loop() a cada 1s
  → Para cada widget no layout atual:
      determina plugin via widget._source_plugin OU WIDGET_TYPE_TO_PLUGIN
      chama plugin.on_tick(widget)
      se estado mudou: broadcast config_update para todos os clientes
```

### 4. Reconexão de cliente
```
Cliente conecta → emite register { type: 'device' | 'desktop' }
  → socket_handlers.py verifica se há layout persistido
  → Envia config_update com layout atual imediatamente
```

---

## Plugin System

### Interface obrigatória (`plugins/base.py`)
```python
class BasePlugin:
    @property
    def namespace(self) -> str: ...          # identificador único, ex: 'timer'

    @property
    def widget_type(self) -> str | None: ... # tipo de widget gerado, ex: 'timer' (None se não gera widget)

    @property
    def is_singleton(self) -> bool: ...      # True = só pode existir um no layout

    def get_tool_schema(self) -> dict: ...   # schema JSON para Function Calling

    async def execute(self, action: str, args: dict) -> dict: ...
    # retorna: {"widget": {...}} ou {"widgets": [...]} ou {"status": "error", "message": "..."}

    async def on_tick(self, widget: dict) -> dict: ...  # opcional, atualiza em tempo real
```

### Como criar um novo plugin
1. Crie `services/nexus-core/plugins/meu_plugin.py` herdando de `BasePlugin`
2. Implemente `namespace`, `widget_type`, `is_singleton`, `get_tool_schema()` e `execute()`
3. Se precisar de atualização em tempo real, implemente `on_tick(widget)`
4. Registre em `plugins/__init__.py`:
   ```python
   from .meu_plugin import MeuPlugin
   AVAILABLE_PLUGINS = [..., MeuPlugin]
   ```

`WIDGET_TYPE_TO_PLUGIN` e `SINGLETON_NAMESPACES` em `layout_ops.py` são construídos automaticamente em startup via `register_plugins()` — **não editar manualmente**.

### Plugins ativos

| Namespace | Arquivo | Widget gerado | on_tick? |
|---|---|---|---|
| `timer` | `timer.py` | `type: timer` | sim — countdown |
| `system_stats` | `system_stats.py` | `type: text` | sim — CPU/RAM |
| `media` | `media_control/plugin.py` | `type: media_player` | sim — SMTC polling |
| `http_monitor` | `http_monitor.py` | `type: stat` | sim — HTTP polling |
| `weather` | `weather.py` | `type: stat` | não |

### WIDGET_TYPE_TO_PLUGIN e SINGLETON_NAMESPACES
Ambos os dicts em `layout_ops.py` são populados automaticamente em startup por `register_plugins()` (chamado em `main.py`), derivando das propriedades `widget_type` e `is_singleton` de cada plugin. **Não editar manualmente.**

Um widget pode sobrescrever o plugin responsável com `widget['_source_plugin'] = 'namespace'`.

---

## Tipos de Widget (`packages/shared-types/src/index.ts`)

```typescript
type WidgetType = 'button' | 'slider' | 'text' | 'timer' | 'stat' | 'media_player'

interface ButtonWidget    { type: 'button';       icon?, action: ActionPayload }
interface SliderWidget    { type: 'slider';       min, max, value, action }
interface TextWidget      { type: 'text';         content: string }
interface TimerWidget     { type: 'timer';        mode, duration, remaining, running }
interface StatWidget      { type: 'stat';         value, unit?, last_updated?, interval }
interface MediaPlayerWidget { type: 'media_player'; title, artist, album, playing,
                              position_s, duration_s, volume, thumbnail_b64?, actions }

interface DeviceLayout    { widgets: Widget[], columns: 2 | 3 | 4 }
interface ActionPayload   { command: string, args?: Record<string, any> }
interface ConfigUpdatePayload { version: string, layout: DeviceLayout }
```

---

## API REST

### `POST /api/chat`
```json
Request:  { "history": [{ "role": "user|model", "content": "..." }] }
Response: {
  "text_response": "...",          // mensagem de texto do LLM (opcional)
  "generated_widget": {...},       // widget singular (opcional)
  "generated_widgets": [...],      // múltiplos widgets (opcional)
  "resulting_layout": {...},       // layout completo após operação
  "plugin_namespace": "media",
  "action": "create",
  "operation": "add_widget|update_widget|remove_widget|reorder_widget",
  "operation_summary": "...",
  "auto_approve": true             // true = aplica automaticamente
}
```

### `POST /api/update_config`
```json
Request:  { "version": "1.0", "layout": { "columns": 2, "widgets": [...] } }
Response: { "status": "ok" }
// Side effect: persiste layout.json + emite config_update via Socket.IO
```

### `POST /api/quick_action`
```json
Request:  { "namespace": "media", "action": "create", "args": {} }
Response: { "layout": {...} }           // sucesso
        | { "status": "duplicate", "message": "..." }  // singleton já existe
        | { "status": "error", "message": "..." }
```

---

## Socket.IO Events

| Evento | Direção | Payload | Efeito |
|---|---|---|---|
| `register` | client→server | `{ type: 'device'\|'desktop' }` | Registra cliente; envia layout atual via `config_update` |
| `hello` | server→client | `{ message: '...' }` | Confirmação de registro |
| `config_update` | server→clients | `{ layout: DeviceLayout }` | Atualiza grid no device/desktop |
| `button_press` | device→server | `{ command: 'ns.action', args: {} }` | Executa `plugin.execute()` |

---

## Frontend — Padrões e Hooks

### Desktop (`apps/desktop/src/hooks/`)
```
useDesktopController.ts   — orquestrador thin: une socket + chat, dono de deviceWidgets
  useSocketConnection.ts  — lifecycle do socket, recebe config_update
  useChatService.ts       — chat history, LLM calls, pendingActions, handleSend
```
`SERVER_URL = 'http://localhost:8000'` definido como constante em cada hook (não env var por ora).

### Device (`apps/device/src/`)
```
hooks/useDeviceController.ts          — socket + layout state + dispatch de actions
hooks/useMediaThumbnailCrossfade.ts   — crossfade de thumbnail (preload + fade out)
utils/mediaProgressLogic.ts           — lógica pura testável de interpolação da barra
```

### ProgressBar imperativa (`ProgressBar.tsx`)
Atualizada via `ref.current.setProgress(pct, currentSec, durationSec)` direto do rAF — **sem setState/re-render por frame**. Nunca atualizar via props/state, sempre via o handle imperativo.

### MediaPlayerWidget — interpolação da barra de progresso
Usa `anchorPos + elapsed` para interpolar suavemente entre ticks do servidor.
- **Effect 1** `[widget.position_s]`: reseta âncora quando servidor envia nova posição
- **Effect 2** `[widget.playing]`: ao retomar (false→true) reseta `anchorTimeRef = Date.now()` para não incluir tempo de pausa no elapsed

---

## Convenções

### Código
- **Idioma:** inglês para nomes de variáveis/funções/arquivos; português nos comentários e mensagens de commit
- **TypeScript:** strict mode ativo; usar tipos de `shared-types` nos widgets, nunca `widget: any`
- **Plugins retornam:** `{"widget": {...}}` (singular) ou `{"widgets": [...]}` (múltiplos)
- **Erros em plugins:** retornar `{"status": "error", "message": "..."}` — nunca levantar exceção para o runtime

### Commits
- Prefixos: `feat:`, `fix:`, `chore:`, `refactor:`, `docs:`
- **Sem** linha `Co-Authored-By: Claude` nos commits
- **Não commitar** arquivos de teste unitário (`.test.ts`, `__tests__/`) — ficam localmente

### Auto-approve (chat_service.py)
O backend decide `auto_approve=true` para operações não destrutivas (add, update). Operações `remove_widget` e `reorder_widget` sem add simultâneo vão para aprovação manual no desktop.

---

## Media Control Plugin — Notas Windows-only

O plugin `media` usa APIs exclusivas do Windows:
- **SMTC** (System Media Transport Controls) via `winrt-Windows.Media.Control`
- **WinRT async** via `winrt-runtime` — thumbnail extraction roda em thread separada (COM apartment)
- **pycaw** para controle de volume do dispositivo de áudio padrão

**Posição truncada:** `_read_timeline()` usa `int(timeline.position.total_seconds())` — valor inteiro em segundos. O frontend interpola suavemente entre ticks.

**Não usar** event listeners SMTC (causam loops infinitos em alguns players). Manter **polling** no `on_tick()`.

---

## Pitfalls Conhecidos

| Problema | Causa | Como evitar |
|---|---|---|
| Barra de progresso adiantada após pausar e retomar | `anchorTimeRef` não resetado em `applyPlayingChange` | Já corrigido em `utils/mediaProgressLogic.ts` + Effect 2 `[widget.playing]` |
| Thumbnail não atualiza na troca de faixa | Cache `_cached_thumbnail_title` desatualizado | Verificar `state.py` — compara por título+artista |
| Plugin duplicado no layout | Falta verificar `SINGLETON_NAMESPACES` | Usar `check_duplicate_in()` antes de add |
| Layout perdido no restart | `.env` ausente ou `layout.json` corrompido | `layout_store.py` tem fallback — verificar logs |
| `socket_app` não `app` | FastAPI app é wrapeado pelo Socket.IO | Uvicorn deve apontar para `main:socket_app` |

---

## Sistema de Métricas (Issue #16 — implementado)

Arquivo de eventos em JSON Lines: `services/nexus-core/logs/metrics.jsonl`

### Tipos de evento

| Tipo | Quem grava | Dados principais |
|---|---|---|
| `llm_call` | `api_routes.py` (`/api/chat`) | `t_llm_ms`, `t_total_ms`, `tokens_in/out`, `plugin`, `auto_approve` |
| `user_action` | `socket_handlers.py` (`button_press`) | `command`, `t_response_ms` |
| `tick_cycle` | `runtime.py` (tick loop 1s) | `t_tick_ms`, `widget_count`, `slowest_plugin` |
| `api_health` | `plugins/http_monitor.py`, `weather.py` | `url`, `status_code`, `t_response_ms`, `success` |
| `layout_applied` | `api_routes.py` (`/api/update_config`) | `widget_count` |
| `layout_change` | `chat_service.py` (após toda operação de layout) | `operation`, `summary`, `columns`, `widget_count`, `widgets[]` com posição/tamanho |

### Como usar

```python
from metrics import log_event
log_event('meu_evento', campo1=valor1, campo2=valor2)
```

### API e dashboard

- `GET /api/metrics?tail=2000` — retorna stats agregados por tipo
- `MetricsPanel.tsx` — dashboard no desktop, atualiza a cada 15s
- `scripts/analyze_metrics.py` — análise via CLI
- `scripts/smtc_scanner.py` — debug/monitoramento do SMTC (Windows-only, não é teste unitário)

### Pitfall

- **Não adicionar** imports circulares — `metrics.py` não deve importar nada do projeto
- **Não logar** dados sensíveis (senhas, tokens) nos eventos
- `layout.json` e `metrics.jsonl` estão no `.gitignore` — nunca commitar

---

## O que NÃO fazer

- **Não commitar** `layout.json` (estado local, está no `.gitignore`)
- **Não commitar** `venv/`, `.venv/`, `__pycache__/`, `.env`
- **Não adicionar** dependências ao `requirements.txt` sem discussão — lista simplificada intencionalmente
- **Não remover** plugins sem checar `WIDGET_TYPE_TO_PLUGIN` e `SINGLETON_NAMESPACES` em `layout_ops.py`
- **Não usar** `as any` nos widget components — usar os tipos de `shared-types` com alias se necessário:
  ```typescript
  import type { TimerWidget as TimerWidgetData } from 'shared-types'
  ```
- **Não atualizar** a `ProgressBar` via setState/props — usar apenas o handle imperativo `ref.current.setProgress()`

---

## Roadmap / Próximos Passos

### Issues abertas (GitHub: Krydelmany/nexus)
- Verificar issues em: `gh issue list` ou `https://github.com/Krydelmany/nexus/issues`

### Features planejadas
- **Multi-LLM:** suporte a Claude, GPT e modelos locais (Ollama) além do Gemini
- **Lógica local no Pi:** processamento de ações no próprio device sem depender do backend
- **Novos plugins:** candidatos baseados no uso — notificações, Spotify direto, integração com home automation
- **Layout columns dinâmico:** o LLM já suporta `columns: 2|3|4` mas o desktop ainda não expõe controle manual
- **change_weather_city invisível:** TODO em `layout_ops.py:148` — operação não deve gerar card de aprovação

### Dívida técnica
- `VITE_BACKEND_URL` configurado via `.env` em `apps/device/` e `apps/desktop/`. Default: `http://localhost:8000`. Para rodar com backend no Pi, editar o `.env` ou usar o `.env.pi` como template (`cp apps/device/.env.pi apps/device/.env`)
- Testes unitários existem apenas para `mediaProgressLogic.ts` — expandir cobertura para `layout_ops.py` e `chat_service.py`
- `desktop.ts`: `layoutUpdate: any` no tipo `PendingWidget` — fortalecer para `ConfigUpdatePayload`

---

## Contexto do TCC

- **Dupla** — desenvolvimento colaborativo
- **Defesa:** 2026 — ainda em desenvolvimento ativo
- **Diferencial acadêmico:** a combinação de LLM orquestrando hardware real (Pi) em tempo real é o ponto central da apresentação
- **LLM atual:** Gemini (tier gratuito) — funcional para demos e defesa
- **Branch principal:** `main` — desenvolvimento direto, sem feature branches por ora
