# Fundamentos de Python, FastAPI e async no Nexus

## Em uma frase

O backend usa módulos e objetos Python para organizar estado, FastAPI para associar funções a rotas HTTP e `async`/`await` para esperar I/O sem paralisar todo o servidor.

## Conceitos básicos necessários

- **Módulo:** cada arquivo Python reúne uma responsabilidade e pode importar símbolos de outro módulo.
- **Função e classe:** funções executam operações; `NexusContext` é uma classe que agrupa dependências e estado compartilhado.
- **Dicionário:** estrutura chave–valor usada nos layouts, widgets e payloads.
- **TypedDict:** descreve para ferramentas de tipagem quais chaves um dicionário deve ter; não valida sozinho em runtime. Os widgets e `PluginResult` estão em `services/nexus-core/widget_models.py`.
- **`async def` e `await`:** uma coroutine pode suspender enquanto aguarda socket, plugin ou timer, permitindo que o event loop trabalhe em outras tarefas.
- **Task:** `asyncio.create_task` inicia uma coroutine concorrente; o lifespan cria o `tick_loop`.
- **Decorator de rota:** `@app.get` ou `@app.post` registra a função logo abaixo como handler de um método e caminho HTTP.
- **Modelo Pydantic:** classes derivadas de `BaseModel`, como `ChatRequest`, convertem e validam a estrutura básica do corpo antes do handler.
- **Lifespan:** contexto de startup/shutdown do FastAPI; carrega estado, inicia tarefas e as cancela ao encerrar.

## Por que isso existe

Chat, sockets, plugins, persistência e ticks podem esperar recursos diferentes. Separar módulos reduz acoplamento, e a execução assíncrona permite atender outras operações durante essas esperas. [Evidência: `services/nexus-core/main.py:socket_app`; `services/nexus-core/runtime.py:tick_loop`.]

## Onde aparece no Nexus

`services/nexus-core/main.py` instancia plugins, Socket.IO, `NexusContext` e FastAPI. `services/nexus-core/api_routes.py:register_api_routes` registra handlers e seus modelos Pydantic. `services/nexus-core/runtime.py:create_lifespan` restaura estado e cria tarefas. `services/nexus-core/widget_models.py:validate_widget` complementa TypedDict com validação de runtime.

## Entrada → processamento → saída

1. O servidor ASGI recebe uma requisição e o FastAPI seleciona uma função registrada.
2. Pydantic constrói o modelo de entrada; o handler acessa seus atributos.
3. O handler aguarda serviços ou plugins com `await`.
4. O contexto protege estado compartilhado com locks assíncronos.
5. A função retorna um dicionário, convertido em JSON, ou uma resposta especializada como stream.

Em paralelo, `tick_loop` dorme um segundo, cria coroutines para widgets com `on_tick`, usa `asyncio.gather` e publica `config_update` quando o estado mudou.

## Arquivos e símbolos responsáveis

| Arquivo | Símbolo | Tipo | Status |
|---|---|---|---|
| `services/nexus-core/main.py` | `socket_app` | code | PASS |
| `services/nexus-core/api_routes.py` | `register_api_routes` | code | PASS |
| `services/nexus-core/runtime.py` | `create_lifespan` | code | PASS |
| `services/nexus-core/runtime.py` | `tick_loop` | code | PASS |
| `services/nexus-core/widget_models.py` | `validate_widget` | code | PASS |
| `services/nexus-core/nexus_context.py` | `NexusContext` | code | PASS |

## Chamado por / chama

O servidor ASGI expõe FastAPI e Socket.IO por `socket_app`. FastAPI chama handlers registrados por `register_api_routes`; eles chamam serviços de chat, stores, plugins e emissões Socket.IO. O lifespan chama loaders e writers e cria `tick_loop`.

## Estado e efeitos colaterais

`NexusContext` mantém plugins, layout, perfil e locks. Rotas podem persistir layout, perfis, métricas e skins ou emitir eventos. `tick_loop` pode substituir widgets em memória e transmitir um novo layout. A concorrência é protegida em pontos críticos por `layout_lock` e `user_profile_lock`.

## Erros e caminhos alternativos

Pydantic rejeita formatos incompatíveis antes do handler. Várias regras de domínio retornam dicionários com `status: error`; o chat captura exceções e retorna um campo de erro. No tick, `asyncio.gather(..., return_exceptions=True)` mantém os demais widgets mesmo quando um plugin falha, e `_tick_widget` impõe timeout.

## Fronteiras de confiança

Anotações Python e TypedDict orientam análise estática, mas dicionários externos continuam não confiáveis. Pydantic cobre os modelos declarados; validações de widget, autenticação, sandbox e regras de plugin continuam necessárias depois dessa fronteira.

## Como modificar com segurança

Defina claramente o modelo de entrada, mantenha operações de I/O aguardáveis e não bloqueie o event loop com trabalho síncrono demorado. Ao tocar no layout, preserve o lock e a persistência compartilhada. Ao alterar um widget, atualize TypedDict, validação e contrato TypeScript correspondente.

## Como provar que funciona

Compile os módulos Python, rode os testes do backend e exercite a rota com payload válido e inválido. Observe startup, tick e shutdown sem tarefas órfãs. Os módulos e fluxos citados estão **IMPLEMENTADO**; chamadas externas, concorrência prolongada e execução no ambiente final são **NÃO VERIFICADO EM RUNTIME** neste capítulo.

## Limitações e partes não verificadas

Este texto não mede carga, starvation, latência, cancelamento em falha abrupta nem comportamento de plugins dependentes de rede ou Windows. Esses resultados permanecem **NÃO VERIFICADO EM RUNTIME** até teste específico.

## Perguntas de revisão

1. Por que TypedDict não substitui validação de runtime?
2. O que acontece quando uma coroutine executa `await`?
3. Qual é o papel de um decorator FastAPI?
4. O que o lifespan inicia e encerra no Nexus?
