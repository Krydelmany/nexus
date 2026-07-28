# Comunicação HTTP, SSE e Socket.IO no Nexus

## Em uma frase

O Nexus usa REST para operações pontuais, SSE para acompanhar uma resposta de chat progressiva e Socket.IO para eventos bidirecionais e atualizações espontâneas entre backend, desktop e device.

## Conceitos básicos necessários

- **REST sobre HTTP:** o cliente envia método, caminho, headers e corpo; o servidor devolve status e corpo. É adequado a uma operação com uma resposta final, como `POST /api/update_config`.
- **SSE:** uma resposta HTTP permanece aberta e o servidor envia eventos textuais na direção servidor → cliente. O Nexus usa `POST /api/chat/stream`, `StreamingResponse` e eventos `thinking`, `text`, `tool_call`, `complete` e `error`.
- **Socket.IO:** conexão orientada a eventos nos dois sentidos, com reconexão. Clientes emitem `register` e `button_press`; o servidor emite `config_update`, `action_feedback` e eventos de perfil ou pendência.
- **Payload:** objeto que carrega dados. `ConfigUpdatePayload`, `ActionPayload`, `ChatRequest` e as verificações do handler estabelecem formatos em pontos diferentes.

SSE não substitui Socket.IO: o stream pertence a um pedido de chat específico; Socket.IO mantém um canal para eventos independentes desse pedido. REST continua simples para CRUD e comandos com resposta única.

## Por que isso existe

Uma única interação pode precisar de três ritmos: enviar uma operação e aguardar resultado, mostrar progresso do LLM, e atualizar vários clientes quando o layout muda. Cada mecanismo atende um desses padrões sem forçar tudo em uma conexão única. [Evidência: `services/nexus-core/api_routes.py:register_api_routes`; `services/nexus-core/socket_handlers.py:register_socket_handlers`.]

## Onde aparece no Nexus

As rotas REST e SSE são registradas em `services/nexus-core/api_routes.py:register_api_routes`. O gerador SSE está em `services/nexus-core/chat_service.py:stream_chat_request`. Eventos do servidor ficam em `services/nexus-core/socket_handlers.py:register_socket_handlers`. Desktop e device conectam pelos hooks `apps/desktop/src/hooks/useSocketConnection.ts:useSocketConnection` e `apps/device/src/hooks/useDeviceController.ts:useDeviceController`.

## Entrada → processamento → saída

**REST:** o desktop envia JSON; FastAPI/Pydantic interpreta; o handler executa a operação; retorna JSON. Em `update_config`, o backend persiste o layout e emite `config_update`.

**SSE:** o desktop faz `fetch` POST para `/api/chat/stream`, lê `response.body` em partes e separa eventos. `stream_chat_request` produz progresso e termina em `complete` ou `error`.

**Socket.IO:** ao conectar, cada cliente emite `register` com papel. O servidor salva o papel na sessão e responde com estado atual. Um toque no device emite `button_press`; o handler valida papel, payload e comando. Args que não são dicionário são normalizados antes da execução do plugin, que pode emitir atualização ou feedback.

## Arquivos e símbolos responsáveis

| Arquivo | Símbolo | Tipo | Status |
|---|---|---|---|
| `services/nexus-core/api_routes.py` | `register_api_routes` | code | PASS |
| `services/nexus-core/chat_service.py` | `stream_chat_request` | code | PASS |
| `services/nexus-core/socket_handlers.py` | `register_socket_handlers` | code | PASS |
| `apps/desktop/src/hooks/useSocketConnection.ts` | `useSocketConnection` | code | PASS |
| `apps/device/src/hooks/useDeviceController.ts` | `useDeviceController` | code | PASS |
| `packages/shared-types/src/index.ts` | `ConfigUpdatePayload` | code | PASS |

## Chamado por / chama

Os clientes chamam rotas com `fetch`. `register_api_routes` chama serviços e stores e emite eventos. O desktop consome o SSE no serviço de chat. Os hooks abrem Socket.IO; `register_socket_handlers` chama plugins e publica resultados aos clientes.

## Estado e efeitos colaterais

REST pode persistir configuração e métricas. SSE mantém uma resposta aberta durante o turno e registra telemetria. Socket.IO mantém sessão e papel por conexão; seus eventos atualizam estado React. Ao desconectar, hooks marcam `connected=false` e a biblioteca tenta reconectar com atraso crescente.

Na reconexão, o listener de `connect` emite `register` novamente. O backend então envia `hello`, o layout atual por `config_update` quando existente e o perfil atual quando carregado. [Evidência: `services/nexus-core/socket_handlers.py:register_socket_handlers`.]

## Erros e caminhos alternativos

Uma resposta REST não OK deve ser tratada pelo cliente. O SSE pode emitir `error` e encerrar. `button_press` rejeita cliente sem papel device, payload que não é dicionário e comando sem `namespace.action`. Args que não são dicionário são registrados em warning, normalizados para `{}` e a execução continua; portanto, o plugin recebe argumentos vazios e pode seguir seus defaults. Falhas do plugin podem virar `action_feedback`. Ausência de plugin apenas gera aviso no servidor no caminho atual.

## Fronteiras de confiança

Corpo HTTP, eventos Socket.IO e mensagens de navegador são entradas não confiáveis. Normalizar args inválidos para `{}` evita um crash, mas não transforma os dados recebidos em confiáveis: autorização pelo papel e validações do comando e do plugin continuam necessárias. A API possui dependência global de token opcional e CORS configurável; o handshake Socket.IO também verifica token quando a proteção está ativa. Tipo TypeScript no cliente não autentica nem valida o servidor.

## Como modificar com segurança

Ao mudar um payload, atualize produtor, consumidor e contrato compartilhado. Preserve nomes de eventos e registre compatibilidade de reconexão. Em SSE, mantenha formato e evento terminal. Em Socket.IO, valide papel e dados antes de executar plugin; em REST, mantenha modelo Pydantic e tratamento de erro.

## Como provar que funciona

Teste REST com corpos válidos e inválidos; teste o parser SSE com eventos fracionados; conecte desktop e device, reinicie o backend e confirme novo `register` seguido de `config_update`. O código dos três canais está **IMPLEMENTADO**; rede real, proxy, perda prolongada, autenticação ativada e Raspberry Pi são **NÃO VERIFICADO EM RUNTIME** neste capítulo.

## Limitações e partes não verificadas

Não há evidência aqui de throughput, ordenação sob concorrência, comportamento atrás de proxy, retomada de SSE após queda ou reconexão em rede instável. Esses pontos permanecem **NÃO VERIFICADO EM RUNTIME**.

## Perguntas de revisão

1. Por que uma atualização de layout usa REST e também gera Socket.IO?
2. Por que o chat progressivo usa SSE em vez de uma resposta JSON única?
3. O que acontece quando desktop ou device reconecta?
4. Qual validação ainda é necessária mesmo com tipos TypeScript?
