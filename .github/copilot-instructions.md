# Nexus — Interface Adaptativa IoT Guiada por IA

Dispositivo IoT físico (Raspberry Pi 4 + display LCD 7" em modo kiosk) reconfigurável por linguagem natural via LLM (Google Gemini). O usuário descreve o que quer no app Desktop — a IA gera widgets dinamicamente e os envia ao dispositivo em tempo real via Socket.IO.

**Este é um projeto de TCC de Engenharia da Computação.**

Como assistente deste projeto:
- Responda sempre em **Português Brasileiro**
- Atue como **orientador técnico**: implemente, sugira melhorias e aponte problemas
- **Questione decisões ruins** e explique o raciocínio das soluções
- Considere sempre: inovação acadêmica, manutenibilidade e potencial de defesa na banca

---

## Arquitetura

```
nexus/
├── apps/
│   ├── device/       # Tela do Raspberry Pi (React + Vite, kiosk)
│   └── desktop/      # Controlador do usuário (React + Vite → Tauri)
├── packages/
│   └── shared-types/ # Tipos TypeScript compartilhados (workspace local)
└── services/
    └── nexus-core/   # Backend Python (FastAPI + Socket.IO + Gemini)
```

### Fluxo principal

1. Usuário digita/fala comando no **Desktop**
2. **Backend** → Gemini processa → determina plugin → gera JSON do widget
3. **Desktop** → exibe widget em "Aprovação Pendente"
4. Usuário aprova → Backend emite `config_update` via Socket.IO
5. **Device** → recebe e renderiza widget dinamicamente

### Hardware target

- Raspberry Pi 4 Model B
- Display LCD 7" (800×480)
- App Device roda em Chromium modo kiosk — sem barra de endereço, tela cheia

---

## Sistema de Plugins

Todo plugin em `services/nexus-core/plugins/` estende `BasePlugin` e implementa:

- `namespace` — identificador único (ex: `"timer"`, `"http_monitor"`)
- `get_tool_schema()` — schema JSON para function calling do Gemini
- `execute(action, args)` — executa ação e retorna JSON do widget
- `on_tick(widget)` *(opcional)* — chamado a cada segundo para widgets com estado

**Registros obrigatórios ao criar novo plugin:**
1. `AVAILABLE_PLUGINS` em `plugins/__init__.py`
2. `WIDGET_TYPE_TO_PLUGIN` em `main.py` (se tiver `on_tick`)

**Plugins ativos:** `timer`, `media_control`, `http_monitor`, `system_stats`, `system`

**Plugin inativo (em desenvolvimento):** `ai_dynamic` — executa código Python gerado pelo LLM com sandbox AST (`sandbox.py`). Nunca remover ou enfraquecer as validações do `SecurityVisitor` — é o principal diferencial de segurança acadêmica do projeto.

---

## Decisões arquiteturais ativas

- **Layout operation system em implementação:** ADD / UPDATE / REMOVE / REORDER / REPLACE_ALL. Não usar replace_all como padrão — cada operação deve ser atômica.
- **current_layout deve ser injetado no contexto do Gemini** a cada chamada — sem isso o LLM não sabe o que está na tela e cria duplicatas.
- **Persistência:** layout salvo em JSON no disco via `layout_store.py` (em implementação).
- **Desktop migrando para Tauri** — não criar dependências de Node.js no backend. O Rust do Tauri será usado como camada de isolamento para execução do `ai_dynamic`.
- **Google Search Grounding** sendo adicionado ao Gemini para descoberta autônoma de APIs públicas — reduzir lista hardcoded no `system_prompt`.

---

## O que a IA costuma errar neste projeto

- `Socket.IO` está em **Python** (`python-socketio`), não Node.js — a API é diferente
- `shared-types` é um **workspace local**, nunca sugerir `npm install shared-types`
- **`npm install` sempre na raiz** do monorepo, nunca dentro de `apps/*/`
- O ambiente virtual Python é `.venv/` (com ponto), não `venv/`
- Novos tipos de widget precisam ser adicionados em **ambos** `packages/shared-types/src/index.ts` e nos renderers de `apps/device/src/App.tsx` e `apps/desktop/src/App.tsx`
- `media_control` usa WinRT + pycaw — **só funciona no Windows**. Implementar fallback gracioso para outros SOs antes de qualquer melhoria neste plugin

---

## Stack

| Camada | Tecnologia |
|--------|-----------|
| Backend | Python 3.10+, FastAPI, python-socketio, Google Gemini (`google-genai`) |
| Device | React 19, TypeScript, Vite, Tailwind CSS v4 |
| Desktop | React 19, TypeScript, Vite, Tailwind CSS v4 → Tauri |
| Tipos | `shared-types` (workspace, não npm) |
| LLM | Google Gemini 2.5 Flash com function calling |
| Env | `services/nexus-core/.env` com `GEMINI_API_KEY` |