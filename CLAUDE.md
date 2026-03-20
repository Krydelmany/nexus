# Nexus — TCC Engenharia da Computação 2026

Projeto de conclusão de curso em dupla. A ideia central é criar uma interface inteligente e bonita que **orquestra plugins/widgets via LLM**, fazendo algo que nenhum outro projeto faz: unir automação real, IA contextual e um Raspberry Pi funcionando como um Stream Deck inteligente (com processamento próprio, não apenas mapeamento de botões).

---

## Stack

**Monorepo npm workspaces**

| Camada | Tecnologia | Localização |
|---|---|---|
| Desktop app | React + TypeScript (Tauri) | `apps/desktop` |
| Device app (Raspberry Pi) | React + TypeScript | `apps/device` |
| Backend core | Python + FastAPI + Socket.IO | `services/nexus-core` |
| Comunicação | Socket.IO (tempo real) + REST | `main.py` |
| LLM | Gemini (dev, free tier) — multi-LLM no futuro | `services/nexus-core/llm.py` |

---

## Arquitetura do Backend

### Fluxo principal

```
Device (Pi) / Desktop
    │
    ▼ Socket.IO / REST
main.py (FastAPI + Socket.IO)
    │
    ├── tick_loop() — atualiza widgets a cada 1s via on_tick()
    ├── /api/chat — recebe histórico, chama LLM, retorna widget gerado
    ├── /api/update_config — Desktop envia layout aprovado, persiste no disco
    └── plugins[namespace].execute(action, args) — executa ação
```

### Sistema de Plugins

Cada plugin herda de `BasePlugin` (`plugins/base.py`) e deve implementar:

```python
@property
def namespace(self) -> str: ...         # ex: 'media', 'timer'
def get_tool_schema(self) -> dict: ...  # schema para Function Calling do LLM
async def execute(self, action, args) -> dict: ...  # retorna widget ou widgets
async def on_tick(self, widget) -> dict: ...         # opcional, chamado a cada 1s
```

**Plugins ativos:**

| Namespace | Arquivo | O que faz |
|---|---|---|
| `timer` | `timer.py` | Widget de cronômetro/timer |
| `system_stats` | `system_stats.py` | CPU, RAM em tempo real (on_tick) |
| `media` | `media_control.py` | Controle de mídia via SMTC (Windows) |
| `http_monitor` | `http_monitor.py` | Monitora endpoints HTTP |
| `weather` | `weather.py` | Widget de clima |

**Mapeamento widget type → plugin** (em `main.py`):
```python
WIDGET_TYPE_TO_PLUGIN = {
    'timer': 'timer',
    'stat': 'http_monitor',
    'media_player': 'media',
    'text': 'system_stats',
}
```

Um widget pode sobrescrever o plugin com o campo `_source_plugin`.

### Persistência de Layout

`layout_store.py` salva/carrega o layout em `layout.json` (ignorado no git).
O layout é restaurado automaticamente no startup e enviado para clientes reconectados.

### Comunicação Socket.IO

| Evento | Direção | O que faz |
|---|---|---|
| `register` | client → server | Registra como `desktop` ou `device` |
| `config_update` | server → clients | Envia layout atualizado |
| `button_press` | device → server | Executa ação `namespace.action` |
| `hello` | server → client | Confirmação de registro |

---

## Comandos

```bash
npm run setup    # Instala todas as dependências (Node + Python venv)
npm run start    # Inicia backend (Python) + frontend (Tauri/React)
npm run dev      # Modo dev com hot reload
npm run build    # Build de produção
npm run update   # Atualiza dependências
```

O backend roda na porta **8000**. O frontend conecta via Socket.IO nessa porta.

---

## Como criar um novo Plugin

1. Crie `services/nexus-core/plugins/meu_plugin.py` herdando de `BasePlugin`
2. Implemente `namespace`, `get_tool_schema()` e `execute()`
3. Se precisar de atualização em tempo real, implemente `on_tick(widget)`
4. Registre em `plugins/__init__.py` (import + lista `AVAILABLE_PLUGINS`)
5. Se for um novo tipo de widget, adicione o mapeamento em `WIDGET_TYPE_TO_PLUGIN` no `main.py`

---

## Convenções

- **Commits**: `feat:`, `fix:`, `chore:`, `refactor:`, `docs:` — sem co-autoria do Claude
- **Idioma do código**: inglês para variáveis/funções, português nos comentários e commits
- **Plugins retornam widgets**: `{"widget": {...}}` (singular) ou `{"widgets": [...]}` (múltiplos)
- **Erros nos plugins**: retornar `{"status": "error", "message": "..."}` — nunca lançar exceção direto
- **LLM via Function Calling**: o LLM escolhe qual plugin/ação usar com base no schema de cada plugin

---

## Contexto do TCC

- **Diferencial**: orquestração inteligente de widgets via LLM + Raspberry Pi como Stream Deck com processamento próprio
- **LLM atual**: Gemini (tier gratuito para desenvolvimento). Meta futura: suporte multi-LLM
- **Raspberry Pi**: funciona como `device` — roda `apps/device`, envia `button_press`, recebe `config_update`. A ideia é aproveitar o processamento do Pi para lógica local, diferente de um Stream Deck comum
- **Fase**: desenvolvimento ativo — features novas em andamento

---

## O que NÃO fazer

- Não commitar `layout.json` (é estado local, está no `.gitignore`)
- Não commitar `venv/`, `__pycache__/`, `.env`
- Não adicionar dependências ao `requirements.txt` sem discutir — a lista foi simplificada intencionalmente
- Não remover plugins sem verificar se ainda são referenciados no `WIDGET_TYPE_TO_PLUGIN`
