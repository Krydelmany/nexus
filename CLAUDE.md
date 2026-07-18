# Nexus — TCC Engenharia da Computação 2026

Interface IoT reconfigurável via LLM. O backend Python orquestra plugins/widgets com base em comandos em linguagem natural; um Raspberry Pi funciona como Stream Deck inteligente com processamento próprio.

**Diferenciais do TCC:** LLM orquestra widgets em tempo real (Function Calling) + Pi como device com lógica local + perfis de usuário adaptativos — nenhum Stream Deck comum faz isso.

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
npm run start          # inicia backend (porta 8000) + frontend (5173/5174) via start.sh/start.ps1
npm run dev            # hot reload só nos workspaces Node (apps/*, packages/*) — NÃO sobe o backend Python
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
python -m pytest tests/ -v
# ou individualmente:
python -m pytest tests/test_layout_grid.py tests/test_layout_ops.py tests/test_ast_sandbox.py tests/test_llm_trace.py -v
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
│   │       │   ├── useDeviceController.ts        # socket + layout state
│   │       │   └── useMediaThumbnailCrossfade.ts # crossfade de thumbnail
│   │       ├── components/
│   │       │   ├── layout/
│   │       │   │   ├── DeviceStage.tsx           # palco fixo 800×480 (scale-to-fit em dev; no Pi = 1:1)
│   │       │   │   └── DeviceScreen.tsx          # grid fixo de widgets (4 linhas, sem scroll)
│   │       │   └── widgets/
│   │       │       ├── WidgetRenderer.tsx         # switch → componente certo
│   │       │       ├── ButtonWidget.tsx
│   │       │       ├── ButtonCard.tsx             # botão individual dentro de um button_grid
│   │       │       ├── ButtonGridWidget.tsx       # deck nativo estilo Stream Deck (grade de ButtonCard)
│   │       │       ├── SliderWidget.tsx
│   │       │       ├── TextWidget.tsx
│   │       │       ├── TimerWidget.tsx
│   │       │       ├── ReminderWidget.tsx         # lembrete recorrente nativo (estados done/due)
│   │       │       ├── StatWidget.tsx
│   │       │       ├── WeatherWidget.tsx          # hero card de clima (condição real, dia/noite, previsão)
│   │       │       ├── MediaPlayerWidget.tsx      # media player + crossfade
│   │       │       ├── PomodoroWidget.tsx         # timer pomodoro com fases
│   │       │       ├── SystemMonitorWidget.tsx    # CPU/RAM/NET/DISK
│   │       │       ├── HtmlWidget.tsx             # HTML gerado por LLM (iframe)
│   │       │       ├── ProgressBar.tsx            # imperativo via ref/rAF
│   │       │       └── TouchSlider.tsx
│   │       └── utils/
│   │           ├── mediaProgressLogic.ts          # lógica pura de interpolação
│   │           └── skinUtils.ts                   # srcDoc de skins (px vêm de shared-types)
│   │
│   └── desktop/                   # UI de controle (chat + aprovação)
│       └── src/                   # (principais arquivos — há outros componentes)
│           ├── App.tsx
│           ├── config.ts                     # SERVER_URL = VITE_BACKEND_URL ?? localhost:8000
│           ├── hooks/
│           │   ├── useDesktopController.ts   # orquestrador (thin)
│           │   ├── useSocketConnection.ts    # lifecycle do socket
│           │   ├── useChatService.ts         # chat + LLM + pending actions
│           │   └── useUserProfile.ts         # CRUD de perfis adaptativos
│           ├── components/
│           │   ├── chat/                     # ChatPanel + EmptyStateGreeting (estado vazio vivo,
│           │   │                             # saudação por horário) + GridPreviewVisual (diff do
│           │   │                             # grid nas mensagens) + ConstellationLogo
│           │   ├── layout/                   # DesktopNavbar, Sidebar, RightPanel (preview + aprovação)
│           │   ├── widgets/
│           │   │   ├── DeviceWidget.tsx              # espelhos ESTÁTICOS 1:1 dos widgets do device,
│           │   │   │                                 # nos px REAIS (célula 100/210px) — mudou no
│           │   │   │                                 # device, atualizar o espelho aqui
│           │   │   ├── DeviceMiniature.tsx           # DeviceMiniature (palco 800×450 em miniatura via
│           │   │   │                                 # transform scale — RightPanel) + WidgetMiniature
│           │   │   │                                 # (widget solto em px reais escalado — galeria)
│           │   │   ├── DynamicPluginReviewModal.tsx  # revisão do código ai_dynamic
│           │   │   └── HtmlConfigModal.tsx           # config de widgets HTML
│           │   ├── gallery/                  # WidgetGallery (página "Widgets": catálogo pré-pronto
│           │   │                             # — tamanho selecionável, add/remove sem LLM, estado
│           │   │                             # real do device) + AppDeckModal (deck de programas)
│           │   ├── skins/SkinsGallery.tsx    # galeria de skins (preview + aplicar)
│           │   ├── profile/                  # ProfileBadge, UserProfileModal
│           │   └── metrics/MetricsPanel.tsx  # dashboard de métricas (atualiza 15s)
│           └── types/desktop.ts              # tipos internos do desktop
│
├── packages/
│   └── shared-types/src/index.ts  # contrato TypeScript frontend↔backend
│
└── services/
    └── nexus-core/                # backend Python
        ├── main.py                # FastAPI + Socket.IO init, carrega plugins
        ├── nexus_context.py       # NexusContext: logger, plugins, layout, perfis
        ├── runtime.py             # tick_loop() 1s + lifespan startup
        ├── logger.py              # logging centralizado
        ├── socket_handlers.py     # eventos: register, button_press, disconnect
        ├── api_routes.py          # REST: chat, update_config, perfis, skins, métricas
        ├── chat_service.py        # orquestração: LLM → plugin → layout ops
        ├── llm.py                 # Gemini Function Calling + meta-tools de layout
        ├── llm_trace.py           # rastreamento de chamadas LLM para debug
        ├── layout_ops.py          # operações de layout (update/remove/reorder/swap/skin) + gravidade do grid pós-operação
        ├── layout_grid.py         # algoritmos puros de grid (posicionamento, colisão, compact_layout = gravidade)
        ├── layout_store.py        # persistência atômica em layout.json + histórico
        ├── widget_models.py       # TypedDicts Python + validate_widget()
        ├── user_profile_store.py  # persistência de perfis adaptativos em user_profile.json
        ├── skins_store.py         # biblioteca de skins HTML em skins.json
        ├── metrics.py             # eventos JSON Lines + leitura agregada
        ├── ast_sandbox.py         # sandbox do ai_dynamic: AST + RestrictedPython (Camadas 1+2)
        ├── sandbox_child.py       # subprocesso isolado de execução (Camada 3, morto no timeout)
        ├── risk.py                # Risk Engine: classifica risco das operações → auto_approve
        ├── widget_intent.py       # coerção de size por intent (widgets HTML do ai_dynamic)
        ├── command_registry.py    # registro único de comandos chamáveis (get_actions dos plugins)
        ├── nexus_auth.py          # token opt-in (NEXUS_API_TOKEN) + CORS configurável (NEXUS_ALLOWED_ORIGINS)
        ├── app_discovery.py       # descoberta de apps instalados no Windows (App Paths + atalhos) p/ open_app
        ├── html_lint.py           # linter estático do HTML do ai_dynamic (APIs bloqueadas, scroll, conteúdo vazio)
        ├── example_widgets.py     # biblioteca de widgets curados (few-shot do ai_dynamic_html_create)
        ├── profile_theme.py       # deriva tokens de CSS do perfil ativo (acessibilidade determinística)
        ├── profile_events.py      # broadcast/persistência compartilhada da troca de perfil ativo
        ├── system_actions_store.py # lê webhooks/macros de system_actions.json (whitelist curada)
        ├── prompts/               # prompts em DOIS ESTÁGIOS (PROMPT_VERSION logada nas métricas)
        │   ├── __init__.py
        │   ├── identity.py        # identidade e tom do assistente (estágio 1)
        │   ├── core_rules.py      # escada de decisão + roteamento de tools + tamanhos/grid (estágio 1)
        │   ├── html_guide.py      # estágio 2: HTML_GENERATOR_ROLE + restrições + guia de design completo
        │   │                      # + CSS_VARS_LIST (fonte única das CSS vars — espelha HtmlWidget.tsx)
        │   └── system_prompt.py   # build_full_prompt() (orquestrador, sem guia HTML) +
        │                          # build_html_generation_prompt() (gerador) + builders dinâmicos
        │                          # (layout com spans, dimensões por coluna, comandos, apps, ações, perfil)
        ├── plugins/
        │   ├── base.py            # classe abstrata BasePlugin
        │   ├── __init__.py        # AVAILABLE_PLUGINS lista todos os plugins
        │   ├── timer.py           # namespace: timer
        │   ├── pomodoro.py        # namespace: pomodoro
        │   ├── system_stats.py    # namespace: system_stats
        │   ├── weather.py         # namespace: weather
        │   ├── http_monitor.py    # namespace: http_monitor
        │   ├── ai_dynamic.py      # namespace: ai_dynamic (widgets HTML/Python via LLM + sandbox AST + subprocesso)
        │   ├── controls.py        # namespace: controls (deck nativo — button_grid, estilo Stream Deck)
        │   ├── reminder.py        # namespace: reminder (lembrete recorrente nativo, estado persiste)
        │   ├── system_actions.py  # namespaces: app + system (Tier 2 — open_app/webhook/set_profile/macro)
        │   └── media_control/     # namespace: media (Windows-only)
        │       ├── plugin.py      # MediaControlPlugin (SMTC polling)
        │       ├── state.py       # leitura assíncrona de metadados SMTC
        │       ├── thumbnail.py   # extração de thumbnail via WinRT
        │       ├── session.py     # session ID do SMTC
        │       └── volume.py      # controle de volume via pycaw
        ├── scripts/               # CLIs auxiliares (não são testes)
        │   ├── analyze_metrics.py # análise de métricas via CLI
        │   ├── eval_prompt.py     # avaliação de regressão do prompt contra o golden set (LLM real)
        │   ├── golden_set.json    # ~29 casos canônicos: frase → tool(s) esperada(s)
        │   └── smtc_scanner.py    # debug/monitoramento do SMTC (Windows-only)
        └── tests/                 # testes unitários (versionados)
```

---

## Fluxo de Dados

### 1. Chat → Widget (fluxo principal)
```
Desktop: POST /api/chat { history: [...] }
  → chat_service.py: injeta perfil ativo no prompt + chama llm.py (Gemini Function Calling)
  → Gemini retorna: tool_call { name, args }   ← ESTÁGIO 1 (orquestrador, briefings)
  → se a tool carrega briefing de HTML (ai_dynamic_html_create / layout_update_html_widget /
    layout_apply_skin): _expand_html_briefs chama llm.generate_widget_html (ESTÁGIO 2,
    gerador dedicado) e injeta o HTML nos args antes de executar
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
runtime.py: tick_loop() a cada 1s — execução paralela com timeout 3s por plugin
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

### 5. Troca de perfil de usuário
```
Desktop: POST /api/user_profile/active { id: 'maria-75' }
  → user_profile_store.set_active()
  → sio.emit('user_profile_changed', { state, active_profile })
  → Próximas chamadas ao LLM injetam o novo perfil no system prompt
  → Widgets existentes não são regenerados (só afeta novos pedidos)
```

---

## Plugin System

### Interface (`plugins/base.py`)
```python
class BasePlugin(abc.ABC):
    @property
    @abc.abstractmethod
    def namespace(self) -> str: ...          # obrigatório — identificador único, ex: 'timer'

    @abc.abstractmethod
    def get_tool_schema(self) -> dict: ...   # obrigatório — schema JSON p/ Function Calling
                                              # (retorne {} se o plugin não expõe tool de criação — ex: system_actions/app)

    @abc.abstractmethod
    async def execute(self, action: str, args: dict) -> PluginResult: ...
    # PluginResult (TypedDict de widget_models.py). Formatos de retorno:
    #   {"widget": {...}} | {"widgets": [...]}
    #   {"status": "widget_update", "widget": {...}}  (usado no button_press)
    #   {"status": "error", "message": "..."}
    #   {"status": "success", "message": "..."}       (ação global sem widget — vira action_feedback no device)

    @property
    def widget_type(self) -> str | None: ... # default None — tipo gerado como handler primário
    @property
    def is_singleton(self) -> bool: ...      # default False — True = só um no layout
    def get_widget_sizes(self) -> dict[str, str]: ...  # opcional — tamanhos suportados p/ o LLM
    def get_actions(self) -> list[dict]: ...  # opcional — comandos chamáveis por botão/deck (ver Command Registry); default []

    # on_tick e attach_runtime NÃO estão em BasePlugin — são convenções opcionais detectadas via
    # hasattr(). Implemente `async def on_tick(self, widget: dict) -> dict` p/ atualização em tempo
    # real, e `def attach_runtime(self, ctx, sio) -> None` se o plugin precisar de perfis/plugins/
    # broadcast (ex: SystemActionsPlugin) — main.py injeta ambos logo após o startup.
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

| Namespace | Arquivo | Widget gerado | Singleton? | on_tick? |
|---|---|---|---|---|
| `timer` | `timer.py` | `type: timer` | sim | sim — countdown |
| `pomodoro` | `pomodoro.py` | `type: pomodoro` | sim | sim — fases/ciclos |
| `system_stats` | `system_stats.py` | `type: system_monitor` | sim | sim — CPU/RAM/NET/DISK |
| `http_monitor` | `http_monitor.py` | `type: stat` | não | sim — HTTP polling |
| `weather` | `weather.py` | `type: weather` (tipo próprio — condição/previsão/dia-noite) | não | sim — atualiza no `interval` |
| `ai_dynamic` | `ai_dynamic.py` | `type: html` | não | sim — re-executa código |
| `controls` | `controls.py` | `type: button_grid` (deck nativo estilo Stream Deck) | não | não |
| `reminder` | `reminder.py` | `type: reminder` (lembrete recorrente diário) | não | sim — recomputa due/reset diário |
| `app` | `system_actions.py` (`AppControlPlugin`) | nenhum — só ação (`open`) | — | não (Windows-only) |
| `system` | `system_actions.py` (`SystemActionsPlugin`) | nenhum — só ações (`webhook`/`set_profile`/`macro`) | — | não |
| `media` | `media_control/plugin.py` | `type: media_player` | sim | sim — SMTC polling (Windows-only) |

`app` e `system` têm `get_tool_schema()` vazio (`{}`) — não são chamáveis pelo LLM como tools de criação, só via botão/deck (`get_actions()` + Command Registry). Botões que os usam são montados pela tool `controls_deck_create`.

### WIDGET_TYPE_TO_PLUGIN e SINGLETON_NAMESPACES
Ambos os dicts em `layout_ops.py` são populados automaticamente em startup por `register_plugins()` (chamado em `main.py`), derivando das propriedades `widget_type` e `is_singleton` de cada plugin. **Não editar manualmente.**

Um widget pode sobrescrever o plugin responsável com `widget['_source_plugin'] = 'namespace'`.

### Command Registry (`command_registry.py`)
Fonte única de "o que um botão pode disparar" — resolve os botões fake que a IA inventava (`ns.action` ou comandos inexistentes que o `button_press` descartava em silêncio). Cada plugin declara seus comandos de CONTROLE via `get_actions()` (diferente das tools de CRIAÇÃO, tipo `timer_create`); `build_command_registry()` os agrega no startup (`main.py`). Consumido por: o prompt (`build_commands_context`), o plugin `controls` (deck nativo — rejeita comando inexistente na criação) e a validação de fronteira do `ai_dynamic` (sinaliza botões mortos no HTML gerado). `scope: 'global'` = chamável por qualquer deck; `scope: 'instance'` = precisa de um widget-alvo (ex: `timer.toggle`), não é deck-ável direto.

---

## Tipos de Widget (`packages/shared-types/src/index.ts`)

```typescript
type WidgetType = 'button' | 'button_grid' | 'slider' | 'text' | 'timer' | 'stat'
                | 'media_player' | 'html' | 'system_monitor' | 'pomodoro' | 'reminder' | 'weather'

type WidgetSize = 'small' | 'medium' | 'tall' | 'large' | 'full' | 'screen'

// Tamanhos padrão (DEFAULT_WIDGET_SIZE): button/stat/text=small, slider/html=medium,
// timer/media_player/system_monitor/button_grid/pomodoro/reminder/weather=large

// GRID_GEOMETRY / SIZE_HEIGHT / calcWidgetWidth: fonte ÚNICA de px do frontend
// (canvas 800×480 do Pi — ver "Geometria canônica do device" nas Convenções)

interface ButtonWidget       { type: 'button';         icon?, action: ActionPayload }
interface ButtonItem          { label, icon?, sublabel?, action: ActionPayload, accent? }
interface ButtonGridWidget    { type: 'button_grid';    buttons: ButtonItem[], columns?: 2|3|4 }
                              // deck nativo estilo Stream Deck (plugin `controls`) — cada botão
                              // referencia um `command` que DEVE existir no Command Registry
interface SliderWidget        { type: 'slider';         min, max, value, action }
interface TextWidget          { type: 'text';           content: string }
interface TimerWidget         { type: 'timer';          mode: 'countdown'|'alarm', duration, remaining, running }
interface StatWidget          { type: 'stat';           value, unit?, last_updated?, interval }
interface MediaPlayerWidget   { type: 'media_player';   title, artist, album, playing,
                                position_s, duration_s, volume, thumbnail_b64?, actions,
                                _skin_html?  // HTML de tema visual alternativo }
interface HtmlWidget          { type: 'html';           html: string,  // HTML completo gerado pelo LLM
                                _config_schema?, _config?, _dynamic_html?, _dynamic_description? }
interface PomodoroWidget      { type: 'pomodoro';       phase: 'focus'|'short_break'|'long_break',
                                remaining, running, sessions_completed, total_sessions,
                                work_duration, short_break_duration, long_break_duration, auto_advance }
interface SystemMonitorWidget { type: 'system_monitor'; cpu_percent, ram_used_mb, ram_total_mb,
                                net_sent_mb?, net_recv_mb?, disk_used_gb?, disk_total_gb?,
                                display_fields?: ('cpu'|'ram'|'net'|'disk'|'sparkline')[],
                                _skin_html?  // HTML de tema visual alternativo }
interface ReminderWidget      { type: 'reminder';       title, time (HH:MM), done, due, _last_reset? }
                              // lembrete recorrente nativo (plugin `reminder`) — estado persiste no
                              // backend, computa `due` no on_tick, reseta sozinho à meia-noite
interface WeatherWidget       { type: 'weather';        city, value, unit, condition: WeatherCondition,
                                is_day, temp_trend: 'up'|'down'|'same', forecast?: {label,temp}[],
                                last_updated?, interval }
                              // tipo próprio (não mais 'stat' genérico) — condição real via WMO
                              // weathercode dirige cor/ícone/animação no device
type WeatherCondition = 'clear' | 'clouds' | 'fog' | 'rain' | 'snow' | 'storm'

interface DeviceLayout    { widgets: Widget[], columns: 2|3|4, rows?: number, theme?: Record<string,string> }
interface ActionPayload   { command: string, args?: Record<string, any> }
interface ConfigUpdatePayload { version: string, layout: DeviceLayout }
```

**Campos comuns em `BaseWidget`:** `id`, `type`, `label?`, `gridColumn?`, `gridRow?`, `size?`, `_source_plugin?`, `_style?` (CSS custom properties escopadas ao wrapper do widget)

---

## API REST

### `POST /api/chat`
```json
Request:  { "history": [{ "role": "user|model", "content": "..." }] }
Response: {
  "text_response": "...",          // mensagem de texto do LLM (opcional) — só a voz do assistente
  "warnings": ["..."],             // avisos de sistema (opcional) — o desktop renderiza como nota
                                   // discreta (variant 'warning'), separada da bolha do assistente
  "generated_widget": {...},       // widget singular (opcional)
  "generated_widgets": [...],      // múltiplos widgets (opcional)
  "resulting_layout": {...},       // layout completo após operação
  "plugin_namespace": "media",
  "action": "create",
  "operation": "add_widget|update_widget|remove_widget|reorder_widget|apply_skin",
  "operation_summary": "...",
  "auto_approve": true,            // true = aplica automaticamente
  "risk_level": "low|medium|high|critical"  // nível do Risk Engine (risk.py)
}
// Telemetria (llm_call + trace) é emitida dentro do chat_service (_record_llm_call).
```

### `POST /api/chat/stream`
```
Request:  mesmo formato de /api/chat
Response: text/event-stream (SSE) — eventos: thinking, text, tool_call, complete, error
// O evento `complete` carrega o mesmo payload do /api/chat (inclui auto_approve/risk_level).
```

### `POST /api/update_config`
```json
Request:  { "version": "1.0", "layout": { "columns": 2, "widgets": [...] } }
Response: { "status": "ok", "message": "Broadcast sent" }
// Side effect: persiste layout.json + emite config_update via Socket.IO
```

### `GET /api/layout/history`
```json
Response: { "count": N, "entries": [{ "timestamp", "operation", "summary", "widget_count" }] }
```

### `POST /api/layout/rollback`
```json
Request:  { "steps": 1 }
Response: { "status": "ok", "steps_undone": 1, "layout": {...} }
// Desfaz as últimas N operações de layout
```

### `POST /api/quick_action`
```json
Request:  { "namespace": "media", "action": "create", "args": {}, "size": "large" }
          // size opcional — sobrescreve o default do plugin (usado pela galeria de widgets)
Response: { "status": "success", "layout": {...} }
        | { "status": "duplicate", "message": "..." }  // singleton já existe
        | { "status": "error", "message": "..." }
```

### `POST /api/widget/remove`
```json
Request:  { "widget_id": "..." }
Response: { "status": "ok", "layout": {...} } | { "status": "error", "message": "..." }
// Remoção direta pelo usuário (galeria) — reusa apply_layout_operation('remove_widget'):
// gravidade do grid + histórico de graça, sem passar pelo LLM/Risk Engine (ação humana explícita)
```

### `GET /api/apps`
```json
Response: { "apps": [{ "name": "Spotify" }, ...] }
// Catálogo de programas instalados (app_discovery, Windows-only) — só nomes, que é o que
// um botão app.open referencia. Consumido pelo AppDeckModal (deck de programas na galeria)
```

### `GET /api/model` / `POST /api/model`
```json
// GET:  { "current_model": "...", "current_label": "...", "available": [{ "id", "label" }] }
// POST: { "model_id": "gemini-2.5-pro" } → troca modelo ativo
```

### `GET /api/user_profile`
```json
Response: { "state": { "profiles": [...], "active_profile_id": "..." }, "active_profile": {...} }
```

### `POST /api/user_profile`
```json
Request:  { "id", "name", "age_range", "visual_needs", "tech_familiarity", "interaction_style", "context", "notes" }
Response: { "status": "ok", "state": {...}, "active_profile": {...} }
// Cria ou atualiza perfil (upsert por id)
```

### `POST /api/user_profile/active`
```json
Request:  { "id": "maria-75" }
Response: { "status": "ok", ... }
// Troca perfil ativo — não regenera widgets existentes
```

### `POST /api/user_profile/preview_theme`
```json
Request:  { "age_range": "elderly", "visual_needs": "low_vision", "tech_familiarity": "low", "interaction_style": "minimal" }
Response: { "status": "ok", "tokens": { "--bg": "#000000", "--accent": "#5ac8fa", "--ui-scale": "1.3", ... } }
// Tokens que ESTE perfil aplicaria no device (fonte única: profile_theme.derive_theme_tokens).
// Usado pelo preview ao vivo do modal de perfis; não persiste nada. Perfil neutro → tokens {}.
```

### `DELETE /api/user_profile/{profile_id}`
```json
Response: { "status": "ok" } | { "status": "error", "message": "..." }
// Não permite remover perfil 'default' nem perfil ativo
```

### `GET /api/skins` / `GET /api/skins/{skin_id}` / `POST /api/skins` / `DELETE /api/skins/{skin_id}`
```json
// GET /api/skins:            lista skins salvas (filtro opcional: ?widget_type=media_player) → { "skins": [...] }
// GET /api/skins/{skin_id}:  skin completa (com HTML) p/ preview → { "status": "ok", "skin": {...} }
// POST /api/skins:           { "widget_id": "...", "name": "..." } → salva _skin_html ativo → { "status": "ok", "skin": {...} }
// DELETE /api/skins/{skin_id}: remove skin por id → { "status": "ok" }
```

### `POST /api/skins/{skin_id}/apply` / `POST /api/skins/clear`
```json
// apply: { "widget_id": "..." } → aplica skin salva ao widget → { "status": "ok", "layout": {...} }
// clear: { "widget_id": "..." } → remove a skin do widget (volta ao tema nativo) → { "status": "ok", "layout": {...} }
```

### `GET /api/metrics?tail=2000`
```json
Response: stats agregados por tipo de evento (mean, p95)
```

### `POST /api/telemetry`
```json
Request:  { "type": "meu_evento", "data": { "campo": "valor" } }
Response: { "status": "ok" }
// Registra evento de telemetria do frontend
```

---

## Socket.IO Events

| Evento | Direção | Payload | Efeito |
|---|---|---|---|
| `register` | client→server | `{ type: 'device'\|'desktop' }` | Registra cliente; envia layout atual via `config_update` |
| `hello` | server→client | `{ msg: '...' }` | Confirmação de registro |
| `config_update` | server→clients | `{ layout: DeviceLayout }` | Atualiza grid no device/desktop (layout já vem com `theme` do perfil ativo mesclado — ver `profile_theme.with_profile_theme`) |
| `button_press` | device→server | `{ command: 'ns.action', args: {}, source?: 'touch' }` | Executa `plugin.execute()` (timeout 10s); `source` (default `'touch'`) vai para a métrica `user_action` |
| `action_feedback` | server→sid (quem tocou) | `{ command, status: 'success'\|'error', message }` | Toast de resultado p/ ações GLOBAIS sem widget (`app.open`, `system.webhook`/`set_profile`/`macro`) — sem isto quem aperta o botão não vê nada acontecer |
| `widget_pending` | server→clients | `{ namespace }` | Skeleton no device enquanto um `/api/quick_action` com I/O externo (ex: `weather`) processa |
| `widget_pending_clear` | server→clients | `{}` | Remove o skeleton — sucesso já limpa via o próprio `config_update`; erro limpa explicitamente com este evento |
| `user_profile_changed` | server→clients | `{ state, active_profile }` | Notifica troca de perfil ativo (dispara também um re-`config_update` com o tema do novo perfil — ver `profile_events.broadcast_profile_state`) |

---

## Frontend — Padrões e Hooks

### Desktop (`apps/desktop/src/hooks/`)
```
useDesktopController.ts   — orquestrador thin: une socket + chat, dono de deviceWidgets
  useSocketConnection.ts  — lifecycle do socket, recebe config_update
  useChatService.ts       — chat history, LLM calls, pendingActions, handleSend
  useUserProfile.ts       — CRUD de perfis, set active, recebe user_profile_changed
```
`SERVER_URL` vem de `apps/desktop/src/config.ts` (`import.meta.env.VITE_BACKEND_URL ?? 'http://localhost:8000'`); o device usa o mesmo padrão em `useDeviceController.ts`. Configurável via `.env` (`VITE_BACKEND_URL`), com fallback para localhost.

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
- **Plugins retornam:** `{"widget": {...}}` (singular), `{"widgets": [...]}` (múltiplos) ou `{"status": "widget_update", "widget": {...}}` (atualização in-place via `button_press`)
- **Erros em plugins:** retornar `{"status": "error", "message": "..."}` — nunca levantar exceção para o runtime

### Commits
- Prefixos: `feat:`, `fix:`, `chore:`, `refactor:`, `docs:`
- **Sem** linha `Co-Authored-By: Claude` nos commits
- Arquivos de teste (`.test.ts`, `__tests__/`, `tests/test_*.py`) são versionados junto com o código

### Geometria canônica do device — 800×480 (`shared-types GRID_GEOMETRY`)
A tela física do Pi (touchscreen 7", 800×480) é o canvas canônico de TODO o sistema:

```
Stage 800×480 · status bar 30px · padding 10px · gap 10px
Área do grid: 780×430 · 4 linhas FIXAS de 100px · SEM scroll
SIZE_HEIGHT: small/medium/full=100 · tall/large=210 · screen=430
```

- **Fonte única (frontend):** `GRID_GEOMETRY`/`SIZE_HEIGHT`/`calcWidgetWidth` em
  `packages/shared-types/src/index.ts` — consumidos por `HtmlWidget.tsx`, `skinUtils.ts`
  (device) e `htmlWidgetPreview.ts` (desktop). O backend espelha em
  `prompts/system_prompt.py` (`_GRID_TOTAL_W`/`_GRID_GAP`/`_SIZE_HEIGHT_PX`) — mudou
  num lado, mudar no outro.
- **Stage (DeviceStage.tsx):** o app renderiza num palco de exatamente 800×480,
  centralizado e escalado (`scale = min(vw/800, vh/480)`) — em dev vira um "emulador"
  pixel-perfect; no Pi a escala é 1. O transform ancora `position: fixed` dos
  descendentes (toast, modais) ao palco.
- **Grade fixa, sem scroll:** `gridTemplateRows: repeat(rows, 1fr)` + `overflow: hidden`.
  Widget novo que não cabe → `GridFullError` (`layout_grid.auto_position_widget`) →
  erro honesto ao LLM/usuário ("grade cheia — remova ou diminua algo"). A expansão de
  linhas antiga só sobrevive em `normalize_widget_positions` (migração de layouts
  legados, `expand_rows=True`); layouts legados com rows>4 comprimem no render.
- **Widgets nativos:** projetados para os orçamentos de 100px (1 linha) e 210px
  (2 linhas) — o grid antigo tinha linhas auto-expansíveis (`minmax(128px, auto)`),
  não confiar em altura "que cresce".

### Gravidade do grid (`layout_grid.compact_layout` + `layout_ops._should_compact`)
Após operações que abrem lacunas no grid, os widgets restantes "caem" para cima/esquerda
e preenchem o espaço — como a tela de apps do Android. `apply_layout_operation` chama
`compact_layout()` quando `_should_compact()` aprova:
- **Compacta:** `remove_widget`, `change_columns`, redimensionamento (`reorder_widget`/`update_html_widget` com `size`, ou `update_widget` com patch em `/size`).
- **NÃO compacta:** movimentação pura (gridColumn/gridRow, named/numeric position) e `swap_widgets` — a posição escolhida é respeitada.

`compact_layout` mantém a ordem de leitura visual (linha → coluna), reescreve gridColumn/gridRow
de cada widget para a primeira posição livre e não muta o layout original.

### Prompts em dois estágios (`prompts/`)
**Estágio 1 — orquestrador** (`build_full_prompt`, temp 0.3): IDENTIDADE (tom/voz) →
CORE_RULES (escada de decisão + roteamento) → contextos dinâmicos (layout com spans
pintados, dimensões por coluna, comandos, apps, ações, perfil no FIM). O orquestrador
NUNCA escreve HTML: as tools `ai_dynamic_html_create`/`layout_update_html_widget`/
`layout_apply_skin` recebem um **briefing** em português (`brief`/`change_brief`/
`skin_brief`).
**Estágio 2 — gerador de HTML** (`build_html_generation_prompt` +
`llm.generate_widget_html`, temp 0.75, sem tools): papel + restrições + guia de design
completo + exemplos few-shot + perfil. `chat_service._expand_html_briefs` converte os
briefings em HTML **antes** da execução — `layout_ops`/plugins seguem recebendo
`html`/`skin_html` e toda a validação existente (linter, autocrítica, comandos mortos)
fica intacta. Falha de geração = tool descartada + aviso honesto (nunca widget vazio).
- `NEXUS_HTML_MODEL` (env, opcional): modelo dedicado ao estágio 2 (rota
  "Flash orquestra / Pro gera HTML"); ausente/inválido → usa o modelo ativo.
- Idioma: 100% português. Dimensões em px têm UMA fonte: `build_dimensions_context` —
  **não** documentar px no texto estático.
- `PROMPT_VERSION`: bump a cada mudança de conteúdo (MAJOR reestruturação / MINOR regra
  / PATCH ajuste) — é logada em `llm_call` e no trace para correlacionar com métricas.
- Regressão: `python scripts/eval_prompt.py --runs 2` roda o golden set
  (`scripts/golden_set.json`) contra o LLM real e compara acerto/tokens com as execuções
  anteriores em `logs/eval_results/`. Rodar antes e depois de qualquer mudança de prompt.

### Auto-approve / Risk Engine (`risk.py` + `chat_service.py`)
A classificação de risco vive em `risk.py` (`classify_risk()` → `RiskLevel` LOW/MEDIUM/HIGH/CRITICAL; `is_auto_approved()` = nível ∈ {LOW, MEDIUM}). `chat_service.py` chama essas funções e popula `auto_approve` + `risk_level` na resposta. Regras:
- `ai_dynamic` (código/HTML gerado) → **HIGH** (sempre revisão humana)
- `remove_widget` isolado (sem `add_widget` nem `change_weather_city` junto) → **HIGH**
- qualquer `add_widget` → **MEDIUM** (auto)
- só operações visuais/posicionais (`reorder`/`update`/`swap`/`apply_skin`) → **LOW** (auto)

CRITICAL é política declarada para ações de sistema (shell/fs/net) — hoje inalcançável pela superfície de tools do LLM (as ações reais do Tier 2 não têm `get_tool_schema()`, só são acionáveis via botão/deck) e bloqueada pelo sandbox.

### Autenticação e CORS (`nexus_auth.py`)
Token compartilhado **opt-in**: sem `NEXUS_API_TOKEN` definido no `.env` do backend, API e Socket.IO não exigem nada (dev local inalterado). Definindo `NEXUS_API_TOKEN`, toda rota REST passa a exigir o header `X-Nexus-Token` (dependency global no FastAPI, `main.py`) e o handshake do Socket.IO exige `auth: { token }` (`socket_handlers.py`) — o mesmo valor deve ser configurado como `VITE_NEXUS_TOKEN` nos apps (`apps/device/.env`, `apps/desktop/.env`). CORS é restrito a localhost por padrão; `NEXUS_ALLOWED_ORIGINS` (lista separada por vírgula, ou `*`) libera outras origens — necessário para incluir o IP do Pi quando o backend roda em outra máquina da rede.

### Tier 2 — Ações de sistema reais (`system_actions.py` + `app_discovery.py`)
Modelo de confiança em dois níveis (ver `docs/SECURITY_TIERS.md`): Tier 1 é código/HTML gerado pelo LLM (não confiável, isolado pelo sandbox); Tier 2 é um conjunto FIXO de ações reais, curado por humano, que o LLM só pode *referenciar* por nome — nunca injetar. `AppControlPlugin` (namespace `app`, Windows-only) abre programas de um catálogo descoberto via `app_discovery.py` (registro App Paths + atalhos do Menu Iniciar); `os.startfile()` roda só sobre caminhos do catálogo, nunca string vinda do LLM. `SystemActionsPlugin` (namespace `system`) dispara webhooks, troca de perfil e macros (sequência de comandos já registrados) — tudo lido de `system_actions.json` (gitignored; ver `system_actions.json.example`). Nenhum dos dois expõe `get_tool_schema()`: os botões são montados pela tool `controls_deck_create` (plugin `controls`), não por chamada direta do LLM.

---

## Media Control Plugin — Notas Windows-only

O plugin `media` usa APIs exclusivas do Windows:
- **SMTC** (System Media Transport Controls) via `winrt-Windows.Media.Control`
- **WinRT async** via `winrt-runtime` — thumbnail extraction roda em thread separada (COM apartment)
- **pycaw** para controle de volume do dispositivo de áudio padrão

**Posição truncada:** `_read_timeline()` usa `int(timeline.position.total_seconds())` — valor inteiro em segundos. O frontend interpola suavemente entre ticks.

**Não usar** event listeners SMTC (causam loops infinitos em alguns players). Manter **polling** no `on_tick()`.

---

## Sistema de Perfis de Usuário

Persistência em `user_profile.json`. Cinco perfis seed pré-populados para o TCC
(`SEED_VERSION` em `user_profile_store.py` migra seeds NOVOS para instalações
existentes sem ressuscitar perfis apagados):

| ID | Perfil | Contexto |
|---|---|---|
| `default` | Padrão adulto | uso geral |
| `maria-75` | Idosa, baixa visão | cozinha doméstica — fontes grandes, alto contraste |
| `carlos-casual` | Home office não-técnico | 3º contraste do eixo — linguagem simples, botões grandes |
| `joao-8` | Criança, baixa familiaridade | sala de aula — cores vibrantes, linguagem lúdica |
| `ana-pro` | Profissional, alta familiaridade | monitoramento de serviços — interface densa, mono |

O perfil ativo é injetado via `build_user_profile_context()` no system prompt do Gemini. Perfis "neutros" (todos campos no default + sem notes) não inflam o prompt.

**Campos:** `id`, `name`, `age_range` (child/teen/adult/elderly), `visual_needs` (standard/low_vision/high_contrast), `tech_familiarity` (low/medium/high), `interaction_style` (playful/balanced/minimal), `context`, `notes`

---

## Sistema de Skins HTML

Widgets `media_player` e `system_monitor` suportam um campo `_skin_html` com HTML alternativo de tema visual. O HTML recebe dados reais do widget via `postMessage` (formato `nexus_media` / `nexus_sysmon`), permitindo temas completamente customizados sem alterar a lógica.

**Biblioteca de skins** (`skins.json`): skins nomeadas podem ser salvas via `POST /api/skins` e reaplicadas depois via `POST /api/skins/{id}/apply`. A meta-tool `layout_apply_skin` no `llm.py` permite que o Gemini aplique/remova skins por linguagem natural.

String vazia em `_skin_html` remove a skin e volta ao tema nativo do componente React.

---

## AI Dynamic Plugin (`ai_dynamic`)

Gera widgets `type: html` em que o código HTML+JS é criado pelo Gemini e re-executado a cada tick (`on_tick`). O Python dentro do widget é validado em sandbox (AST + RestrictedPython em `ast_sandbox.py`) e executado em **subprocesso isolado** (`sandbox_child.py`), morto no timeout de 3s — apenas operações seguras são permitidas (sem `import`, `exec`, `eval`, `open`) e loops infinitos/CPU-bound são efetivamente terminados.

`_dynamic_description`: descrição em linguagem natural do que o widget faz, usada pelo LLM para decidir se atualiza o código.
`_config_schema` / `_config`: campos configuráveis declarados pelo LLM, persistidos no layout.

---

## Pitfalls Conhecidos

| Problema | Causa | Como evitar |
|---|---|---|
| Barra de progresso adiantada após pausar e retomar | `anchorTimeRef` não resetado em `applyPlayingChange` | Já corrigido em `utils/mediaProgressLogic.ts` + Effect 2 `[widget.playing]` |
| Thumbnail não atualiza na troca de faixa | Cache `_cached_thumbnail_title` desatualizado | Verificar `state.py` — compara por título+artista |
| Plugin duplicado no layout | Falta verificar `SINGLETON_NAMESPACES` | Usar `check_duplicate_in()` antes de add |
| Layout perdido no restart | `.env` ausente ou `layout.json` corrompido | `layout_store.py` tem fallback — verificar logs |
| `socket_app` não `app` | FastAPI app é wrapeado pelo Socket.IO | Uvicorn deve apontar para `main:socket_app` |
| Skin não renderiza no device | HTML não recebe postMessage do wrapper | Verificar `HtmlWidget.tsx` — iframes sandboxados precisam de `allow-scripts` |
| Perfil ativo não reflete no LLM | `ctx.user_profile_state` desatualizado | Perfil é lido em `chat_service.py` a cada request — verificar `get_active_profile()` |
| Widget pedido não aparece no layout | Grade cheia (4 linhas fixas, sem scroll) — add rejeitado com `GridFullError` | Aviso "grade está cheia" vem na resposta do chat; remover/diminuir um widget antes |
| Plugin `media` não carrega no Linux | Dependência WinRT/SMTC Windows-only | Esperado — `plugins/__init__.py` só importa em `sys.platform == 'win32'` |

---

## Sistema de Métricas

Arquivo de eventos em JSON Lines: `services/nexus-core/logs/metrics.jsonl`

### Tipos de evento

| Tipo | Quem grava | Dados principais |
|---|---|---|
| `llm_call` | `chat_service.py` (`_record_llm_call` — vale para `/api/chat` e `/api/chat/stream`) | `t_llm_ms`, `t_plugin_ms`, `t_total_ms`, `tokens_in/out`, `plugin`, `action`, `operation`, `auto_approve`, `risk_level`, `widget_count`, `user_profile_id`, `prompt_version` |
| `html_generation` | `chat_service.py` (`_expand_html_briefs` — estágio 2) | `kind` (create/update/skin), `success`, `t_ms`, `tokens_in/out`, `model`, `label` |
| `user_action` | `socket_handlers.py` (`button_press`) | `command`, `source`, `t_response_ms` |
| `tick_cycle` | `runtime.py` (tick loop 1s) | `t_tick_ms`, `widget_count`, `slowest_plugin` |
| `api_health` | `plugins/http_monitor.py`, `weather.py` | `url`, `status_code`, `t_response_ms`, `success` |
| `layout_applied` | `api_routes.py` (`/api/update_config`) | `widget_count`, `rollback_steps?` |
| `layout_change` | `chat_service.py` | `operation`, `summary`, `columns`, `widget_count`, `widgets[]` com posição/tamanho |
| `user_profile_switched` | `api_routes.py` | `user_profile_id`, `name` |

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
- `layout.json`, `user_profile.json`, `skins.json` e `metrics.jsonl` estão no `.gitignore` — nunca commitar

---

## O que NÃO fazer

- **Não commitar** `layout.json`, `user_profile.json`, `skins.json` (estado local, no `.gitignore`)
- **Não commitar** `venv/`, `.venv/`, `__pycache__/`, `.env`
- **Não adicionar** dependências ao `requirements.txt` sem discussão — lista simplificada intencionalmente
- **Não remover** plugins sem checar `WIDGET_TYPE_TO_PLUGIN` e `SINGLETON_NAMESPACES` em `layout_ops.py`
- **Não usar** `as any` nos widget components — usar os tipos de `shared-types` com alias se necessário:
  ```typescript
  import type { TimerWidget as TimerWidgetData } from 'shared-types'
  ```
- **Não atualizar** a `ProgressBar` via setState/props — usar apenas o handle imperativo `ref.current.setProgress()`
- **Não executar** código Python arbitrário no `ai_dynamic` sem passar pelo sandbox (`ast_sandbox.py`) e pelo subprocesso isolado (`sandbox_child.py` via `execute_generate_isolated`)
- **Não remover** o perfil `default` — é sentinel garantido pelo `user_profile_store.py`

---

## Roadmap / Próximos Passos

### Documentação (`docs/`)
- Índice em `docs/README.md` — separa **fonte de verdade** (`TCC_OVERVIEW.md`, `guia-tcc-2026.md`, `GITHUB_ISSUES_OVERVIEW.md`, `SECURITY_TIERS.md`, `TCC_NORTH_STAR.md`, `AVALIACAO_E_ROTAS.md`, este `CLAUDE.md`, `DESIGN_AI_DYNAMIC.md`) de **ideias/exploração** (`docs/ideas/` — brainstorms NÃO seguidos: `tcc.md`, `roadmap.md`, `debate-orientadores.md`).
- **Reposicionamento (2026-07-06):** o domínio primário do TCC passou de Educação+Acessibilidade para **cockpit pessoal**, com acessibilidade como eixo de adaptação (persona `maria-75`), não domínio — ver `docs/TCC_NORTH_STAR.md` (reescrito) e `docs/AVALIACAO_E_ROTAS.md` (motivação).
- Ao mudar o código, sincronizar o doc de fonte de verdade correspondente. Nunca tratar `docs/ideas/` como decisão batida.

### Issues abertas (GitHub: Krydelmany/nexus)
- Verificar issues em: `gh issue list` ou `https://github.com/Krydelmany/nexus/issues`

### Features planejadas
- **Multi-LLM:** suporte a Claude, GPT e modelos locais (Ollama) além do Gemini
- **Lógica local no Pi:** processamento de ações no próprio device sem depender do backend
- **Novos plugins Tier 2:** lembretes (`reminder`) e ações de sistema (`system_actions`/`app_discovery`, webhook/set_profile/macro/open_app) já implementados; candidatos seguintes — Spotify via API direta (hoje o `media` é SMTC genérico), GPIO/sensores no Pi
- **Layout columns dinâmico:** o LLM já suporta `columns: 2|3|4` mas o desktop ainda não expõe controle manual

### Dívida técnica
- `VITE_BACKEND_URL` configurado via `.env` em `apps/device/` e `apps/desktop/`. Default: `http://localhost:8000`. Para rodar com backend no Pi, editar o `.env` ou usar o `.env.pi` como template (`cp apps/device/.env.pi apps/device/.env`)
- Testes unitários (versionados) cobrem: `mediaProgressLogic.ts`, `layout_grid`, `layout_ops`, `ast_sandbox` (inclui kill do subprocesso), `llm_trace`, `risk`, `widget_intent`, `chat_service`, `app_discovery`, `html_lint`, pipeline de dois estágios (`html_two_stage`, `prompt_assembly`), `reminder`, `weather`, `system_actions`, `llm_leak_guard`, `profile_theme` e os stores (`stores` — `user_profile_store`, `layout_store`, `skins_store`) — lacunas restantes: `socket_handlers`, `api_routes`, `runtime`

---

## Contexto do TCC

- **Dupla** — desenvolvimento colaborativo
- **Defesa:** 2026 — ainda em desenvolvimento ativo
- **Diferencial acadêmico:** LLM orquestrando hardware real (Pi) em tempo real + perfis adaptativos de usuário + widgets HTML gerados dinamicamente — combinação única sem equivalente comercial direto
- **LLM atual:** Gemini (tier gratuito, modelos configuráveis via `/api/model`) — funcional para demos e defesa
- **Branch principal:** `main` — desenvolvimento direto, sem feature branches por ora
