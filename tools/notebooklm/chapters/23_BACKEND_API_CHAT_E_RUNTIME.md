# 23 — Backend, API, chat e runtime

## Em uma frase

FastAPI e Socket.IO expõem chat/configuração enquanto o runtime atualiza widgets periódicos.

## Conceitos básicos necessários

`NexusContext` concentra layout, plugins, locks e estado de perfil; APIs REST entregam request/response e SSE entrega eventos incrementais.

## Por que isso existe

O núcleo separa proposta de chat, aplicação persistente e atualização de tempo real, evitando que um cliente seja fonte única da verdade.

## Onde aparece no Nexus

`main.py` cria app; `api_routes.py` registra rotas; `chat_service.py` orquestra; `runtime.py` tem `tick_loop`; `metrics.py` registra evidência.

## Entrada → processamento → saída

`/api/chat` chama `process_chat_request`; `/api/chat/stream` emite SSE; `/api/quick_action` cria ação direta; `/api/update_config` aplica/persiste/broadcast. `tick_loop` executa `on_tick` com timeout e transmite alterações.

## Arquivos e símbolos responsáveis

| Arquivo | Símbolo | Evidência |
|---|---|---|
| `main.py` | `socket_app` | composição da aplicação |
| `api_routes.py` | `register_api_routes` | `/api/chat` e `/api/update_config` |
| `chat_service.py` | `process_chat_request`, `stream_chat_request` | turno de chat |
| `runtime.py` | `tick_loop` | timeout e atualização |
| `metrics.py` | writers/leituras | metrics JSONL |

## Chamado por / chama

Rotas chamam serviço; serviço chama LLM/plugins/layout; aplicação chama store e Socket.IO; lifespan inicia `tick_loop`.

## Estado e efeitos colaterais

`NexusContext` muta layout e perfis somente nas fronteiras autorizadas. Persistência, Socket.IO, metrics e rede são efeitos explícitos.

## Erros e caminhos alternativos

Payloads/ações inválidas retornam erro; SSE produz `error`; falha de plugin/tick é isolada com timeout/log para não paralisar o loop.

## Fronteiras de confiança

HTTP, SSE, Socket.IO e saída LLM são externos. Rotas, validação, locks e plugins controlados são a fronteira do servidor.

## Como modificar com segurança

Preserve a separação working layout/applied layout e atualize produtor/consumidor de evento juntos. Não esconda timeout ou falha de persistência.

## Como provar que funciona

Teste rotas, SSE, quick action, update config e `tick_loop` com plugins lentos. O núcleo está **IMPLEMENTADO**; rede e clientes reais são **NÃO VERIFICADO EM RUNTIME**.

## Limitações e partes não verificadas

Carga prolongada, reconexão e durabilidade sob falha são **NÃO VERIFICADO EM RUNTIME**.

## Perguntas de revisão

1. Qual rota aplica configuração?
2. Onde há timeout?
3. Quem é dono de metrics?

