# Nexus

Interface IoT reconfigurável via LLM. Um backend Python orquestra plugins/widgets com base em comandos em linguagem natural, e um Raspberry Pi funciona como Stream Deck com processamento próprio — não só mapeamento de botões.

Projeto de TCC em Engenharia da Computação.

## Recorte atual do TCC

O experimento compara políticas independentes (B1) com políticas derivadas de um
`PluginSpec` canônico (B2), sob drift deliberado, no plugin `thermal-guardian`.
A UI reconfigurável é a plataforma de demonstração. A pergunta e os limites das
conclusões estão no [North Star](docs/TCC_NORTH_STAR.md) e no
[pré-registro](docs/experiments/policy-drift-preregistration.md).

Já existem contratos, broker local, pacote humano, adapters fake, runner B1/B2,
evidências verificáveis e armazenamento de pacotes em `draft` (C1/C2 da #25).
Rejeições antecipadas também são registradas como tentativas; há análise de cobertura
e pares e uma rotina de CI para o núcleo determinístico. C3 acrescenta avaliação pelo
host, revisão explícita e aprovação/grants persistentes pela CLI local. C4 acrescenta
seleção ativa/anterior, execução governada do snapshot e recuperação com fakes.
Catálogo/API e ensaio experimental integrado (C5), confirmação no Raspberry Pi e coleta
principal continuam pendentes. Veja os [comandos do lifecycle](docs/experiments/package-lifecycle-v0.1.md#c4--execução-governada-e-recuperação-local).

Para começar sem Gemini ou hardware, veja o
[runner local](docs/experiments/assurance-runner-v0.1.md) e os
[testes determinísticos](docs/DEVELOPMENT.md#verificação-do-núcleo-experimental).
O [mapa das issues](docs/GITHUB_ISSUES_OVERVIEW.md) separa o próximo passo das extensões futuras.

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

Para abrir a tela do device no celular (mesma rede Wi‑Fi), use o modo pair:

```bash
npm run start:pair
```

Ele expõe backend/device/desktop na LAN, configura as origens CORS e imprime as URLs. No celular, escaneie o QR em **Estúdio → Layout → "Abrir no celular"**.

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
