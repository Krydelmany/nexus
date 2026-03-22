# Nexus

Interface IoT reconfigurável via LLM. Um backend Python orquestra plugins/widgets com base em comandos em linguagem natural, e um Raspberry Pi funciona como Stream Deck com processamento próprio — não só mapeamento de botões.

Projeto de TCC em Engenharia da Computação.

---

## Pré-requisitos

- Node.js v18+
- Python 3.10+
- Chave de API do Google Gemini

---

## Setup

```bash
npm run setup
```

O script instala as dependências Node e Python, cria o virtualenv e gera o `.env` a partir do `.env.example`. Depois disso, edite `services/nexus-core/.env` e adicione sua `GEMINI_API_KEY`.

---

## Rodar

```bash
npm run start
```

O backend sobe na porta 8000. O app desktop fica em `http://localhost:5174` e o device em `http://localhost:5173`.

---

## Estrutura

```
apps/
  desktop/   — interface de controle (React + Vite)
  device/    — tela do dispositivo IoT / Raspberry Pi (React + Vite)
services/
  nexus-core/ — backend FastAPI + Socket.IO + plugins
packages/
  shared-types/ — tipos TypeScript compartilhados
```

---

## Como funciona

O desktop envia um comando em texto para o backend (`/api/chat`). O backend usa o Gemini via Function Calling para decidir qual plugin executar e retorna um widget gerado. O layout é enviado via Socket.IO para o device em tempo real e persiste entre sessões.

Plugins disponíveis: `timer`, `system_stats`, `media`, `http_monitor`, `weather`.

Para criar um novo plugin, veja `services/nexus-core/plugins/base.py` e siga o padrão dos plugins existentes.
