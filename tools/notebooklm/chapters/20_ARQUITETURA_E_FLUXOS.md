# Arquitetura e fluxos do Nexus

## Em uma frase

O Nexus liga dois clientes React a um backend FastAPI/Socket.IO que usa Function Calling para selecionar plugins, aplica regras determinísticas de layout e persiste somente o estado aprovado.

## Conceitos básicos necessários

As cinco camadas lógicas são: **clientes** (desktop e device), **transporte/API** (REST, SSE e Socket.IO), **orquestração** (`process_chat_request` e `_execute_function_calls`), **domínio/runtime** (plugins, risco, grid, perfis e tick) e **persistência/evidência** (stores, métricas e traces). A saída probabilística do LLM vira proposta; validações e operações Python controlam o efeito real.

## Por que isso existe

A separação permite trocar a interface, o modelo ou um plugin sem entregar ao LLM acesso direto ao sistema. Também distingue uma proposta ainda não aprovada do layout persistido e transmitido aos clientes.

## Onde aparece no Nexus

Nos dois clientes, `main.tsx` é o entrypoint de processo e `App.tsx` é o componente raiz: `apps/desktop/src/main.tsx` monta `apps/desktop/src/App.tsx`, enquanto `apps/device/src/main.tsx` monta `apps/device/src/App.tsx`. `services/nexus-core/main.py` monta o servidor; `api_routes.py` e `socket_handlers.py` expõem fronteiras; `chat_service.py`, `layout_ops.py` e os plugins executam regras; `runtime.py` mantém atualizações; stores e telemetria registram efeitos.

## Entrada → processamento → saída

Os 18 mapas abaixo usam exatamente os ids e títulos de `critical_flows` em `tools/notebooklm/pack.json`.

### Fluxo 1 — Inicialização do backend e plugins

- **Entrypoint:** `services/nexus-core/main.py`.
- **Happy path:** instancia `AVAILABLE_PLUGINS`, cria `NexusContext`, chama `register_plugins`, `attach_runtime`, `build_command_registry`, registra handlers e expõe `socket_app`.
- **Error path:** falha de importação, construção ou registro interrompe a inicialização; não há fallback silencioso.
- **Mutação de estado:** preenche `ctx.plugins`, `ctx.widget_type_to_plugin` e `ctx.singleton_namespaces`.
- **Evento emitido:** nenhum evento de aplicação; apenas logs de startup.
- **Verificação em runtime:** **IMPLEMENTADO**; inicialização completa fora do ambiente de teste é **NÃO VERIFICADO EM RUNTIME**.

### Fluxo 2 — Chat REST até plugin e layout

- **Entrypoint:** `services/nexus-core/api_routes.py`, `POST /api/chat`.
- **Happy path:** converte histórico, chama `process_chat_request`, obtém Function Calls, executa `_execute_function_calls` e devolve texto, proposta de layout, risco e resumo.
- **Error path:** exceção vira `{"error": ...}`; falhas do modelo, plugin, validação ou grade viram erro/aviso no payload.
- **Mutação de estado:** monta `working_layout` em memória; este serviço não persiste nem emite Socket.IO.
- **Evento emitido:** telemetria `llm_call`; nenhum evento Socket.IO direto.
- **Verificação em runtime:** **IMPLEMENTADO**; Gemini e fluxo HTTP real são **NÃO VERIFICADO EM RUNTIME**.

### Fluxo 3 — Chat SSE e eventos

- **Entrypoint:** `services/nexus-core/api_routes.py`, `POST /api/chat/stream`.
- **Happy path:** `stream_chat_request` produz `thinking`, progresso de texto/tool e termina em `complete`.
- **Error path:** captura falhas e produz evento SSE `error`.
- **Mutação de estado:** mantém somente o estado transitório do turno e a telemetria.
- **Evento emitido:** eventos SSE `thinking`, `text`, `tool_call`, `complete` ou `error`.
- **Verificação em runtime:** **IMPLEMENTADO**; streaming por rede/proxy é **NÃO VERIFICADO EM RUNTIME**.

### Fluxo 4 — Expansão HTML em dois estágios

- **Entrypoint:** `services/nexus-core/chat_service.py`, `_execute_function_calls`.
- **Happy path:** o estágio 1 entrega briefing; `_generate_html_from_brief` chama `generate_widget_html`; o HTML é injetado em criação, atualização ou skin antes da operação determinística.
- **Error path:** briefing vazio ou geração vazia descarta a chamada e acrescenta aviso honesto.
- **Mutação de estado:** altera argumentos do turno e, se válido, o `working_layout`.
- **Evento emitido:** nenhum direto; o resultado segue no payload do chat.
- **Verificação em runtime:** **IMPLEMENTADO**; geração Gemini real e renderização visual são **NÃO VERIFICADO EM RUNTIME**.

### Fluxo 5 — Aprovação pelo Risk Engine

- **Entrypoint:** `services/nexus-core/chat_service.py`, após `_execute_function_calls`.
- **Happy path:** `classify_risk` classifica as operações e define `auto_approve`.
- **Error path:** operação arriscada não é aplicada automaticamente e retorna como pendência para revisão.
- **Mutação de estado:** adiciona metadados de risco ao resultado; não persiste layout.
- **Evento emitido:** telemetria do turno; nenhum Socket.IO direto.
- **Verificação em runtime:** **IMPLEMENTADO**; decisão integrada na UI com ações reais é **NÃO VERIFICADO EM RUNTIME**.

### Fluxo 6 — Persistência e broadcast de configuração

- **Entrypoint:** `services/nexus-core/api_routes.py`, `POST /api/update_config` e `_apply_layout`.
- **Happy path:** atualiza `ctx.current_layout`, chama `save_layout`, injeta tema apenas no payload e emite `config_update`.
- **Error path:** `save_layout` captura falhas de validação/I/O e retorna `False`, mas `_apply_layout` atualmente ignora esse retorno; portanto ainda emite `config_update` com o estado em memória. Além disso, `save_layout` chama `push_history` antes de backup, escrita temporária e `os.replace`: uma falha posterior pode retornar `False` com o histórico já alterado. Esse é um risco real de divergência entre clientes, disco e histórico, a ser observado por log e inspeção dos arquivos.
- **Mutação de estado:** troca o layout corrente antes da persistência; `push_history` pode alterar o histórico antes de uma falha, o backup recebe e preserva explicitamente o layout anterior, e somente `layout.json` recebe o novo conteúdo após `os.replace` bem-sucedido.
- **Evento emitido:** Socket.IO `config_update` e métrica `layout_applied`.
- **Verificação em runtime:** **IMPLEMENTADO**; durabilidade e broadcast multicliente reais são **NÃO VERIFICADO EM RUNTIME**.

### Fluxo 7 — Reconexão de device e desktop

- **Entrypoint:** `services/nexus-core/socket_handlers.py`, eventos `connect` e `register`.
- **Happy path:** valida token opcional, grava o papel na sessão e envia `hello`, layout atual e perfil ativo ao cliente.
- **Error path:** token inválido recusa handshake; tipo de cliente inválido apenas gera warning.
- **Mutação de estado:** guarda `role` na sessão Socket.IO.
- **Evento emitido:** `hello`, `config_update` e `user_profile_changed`, quando houver dados.
- **Verificação em runtime:** **IMPLEMENTADO**; reconexão sob queda de rede é **NÃO VERIFICADO EM RUNTIME**.

### Fluxo 8 — Botão do device até plugin

- **Entrypoint:** `apps/device/src/hooks/useDeviceController.ts`, emissão de `button_press`.
- **Happy path:** backend confirma papel `device`, separa `namespace.action`, executa o plugin com timeout e aplica `widget_update`.
- **Error path:** papel, payload ou comando inválido é rejeitado; exceção gera feedback; namespace ausente fica em warning.
- **Mutação de estado:** pode substituir um widget em `ctx.current_layout`.
- **Evento emitido:** `config_update` para atualização ou `action_feedback` para resultado/erro.
- **Verificação em runtime:** **IMPLEMENTADO**; toque físico e plugins do host são **NÃO VERIFICADO EM RUNTIME**.

### Fluxo 9 — Ação global e feedback

- **Entrypoint:** `services/nexus-core/socket_handlers.py`, branch de resultado com `message`.
- **Happy path:** `app.open` ou ação `system.*` executa e envia resultado somente ao device originador.
- **Error path:** retorno `status:error`, timeout ou exceção vira `action_feedback` de erro.
- **Mutação de estado:** pode produzir efeito externo; não precisa alterar widget.
- **Evento emitido:** Socket.IO `action_feedback`.
- **Verificação em runtime:** **IMPLEMENTADO**; abertura, webhook, macro e troca real no host são **NÃO VERIFICADO EM RUNTIME**.

### Fluxo 10 — Tick loop dos widgets

- **Entrypoint:** `services/nexus-core/runtime.py`, `tick_loop`.
- **Happy path:** a cada segundo tira snapshot, roda `on_tick` em paralelo com timeout de 3 s, aplica resultados por id sob lock e publica mudanças.
- **Error path:** exceções são coletadas e registradas sem bloquear outros plugins.
- **Mutação de estado:** substitui widgets alterados em `ctx.current_layout`.
- **Evento emitido:** `config_update` se houve mudança e métrica `tick_cycle`.
- **Verificação em runtime:** **IMPLEMENTADO**; execução prolongada com todos os plugins é **NÃO VERIFICADO EM RUNTIME**.

### Fluxo 11 — Grade, colisão e compactação

- **Entrypoint:** `services/nexus-core/layout_ops.py`, `apply_layout_operation`.
- **Happy path:** handlers operam sobre cópia profunda; `layout_grid.py` normaliza, detecta ocupação/colisão e compacta quando aplicável.
- **Error path:** alvo ausente, patch inválido, operação desconhecida ou falta de espaço retorna `status:error`/`GridFullError`.
- **Mutação de estado:** devolve novo `resulting_layout`; não altera o original.
- **Evento emitido:** nenhum; persistência e broadcast pertencem ao chamador.
- **Verificação em runtime:** **IMPLEMENTADO**; composição visual no device físico é **NÃO VERIFICADO EM RUNTIME**.

### Fluxo 12 — Perfis, tema e broadcast

- **Entrypoint:** `services/nexus-core/api_routes.py`, rotas `/api/user_profile`.
- **Happy path:** altera o perfil sob lock, persiste estado, deriva tokens e chama `broadcast_profile_state`.
- **Error path:** perfil inválido, protegido ou ausente retorna `status:error`.
- **Mutação de estado:** atualiza `ctx.user_profile_state`; tema é mesclado no payload, não no layout persistido.
- **Evento emitido:** `user_profile_changed`, novo `config_update` e métrica de troca.
- **Verificação em runtime:** **IMPLEMENTADO**; acessibilidade em usuários/displays reais é **NÃO VERIFICADO EM RUNTIME**.

### Fluxo 13 — Skins, preview e aplicação

- **Entrypoint:** `services/nexus-core/api_routes.py`, rotas `/api/skins`.
- **Happy path:** salva skin ativa, consulta preview ou usa `apply_layout_operation('apply_skin')`, persiste e transmite o layout.
- **Error path:** skin/widget inexistente ou tipo incompatível retorna erro; duplicata é reportada sem nova entrada.
- **Mutação de estado:** altera biblioteca de skins ou `_skin_html` do widget.
- **Evento emitido:** `config_update` ao aplicar/limpar.
- **Verificação em runtime:** **IMPLEMENTADO**; fidelidade visual e biblioteca local real são **NÃO VERIFICADO EM RUNTIME**.

### Fluxo 14 — Métricas, traces e diagnóstico

- **Entrypoint:** `services/nexus-core/metrics.py` e pontos que chamam `log_event`.
- **Happy path:** writers assíncronos registram eventos; `llm_trace.py` grava detalhes e `/api/metrics` agrega uma cauda.
- **Error path:** falha de telemetria deve permanecer fora do caminho crítico e ser diagnosticada por log/arquivo.
- **Mutação de estado:** acrescenta registros JSONL locais e atualiza filas dos writers.
- **Evento emitido:** eventos internos como `llm_call`, `tick_cycle`, `user_action` e `layout_applied`.
- **Verificação em runtime:** **IMPLEMENTADO**; retenção e carga prolongada são **NÃO VERIFICADO EM RUNTIME**.

### Fluxo 15 — Sandbox Python, linter e iframe

- **Entrypoint:** `services/nexus-core/ast_sandbox.py`.
- **Happy path:** valida AST, executa geração isolada em subprocesso, passa HTML por lint e o device renderiza `HtmlWidget` em iframe.
- **Error path:** nó/API proibida, timeout, processo ou lint inválido impede ou sinaliza o resultado.
- **Mutação de estado:** um HTML aceito entra no widget proposto e depois no layout aprovado.
- **Evento emitido:** nenhum direto; aplicação posterior pode emitir `config_update`.
- **Verificação em runtime:** **IMPLEMENTADO**; isolamento adversarial e iframe em hardware são **NÃO VERIFICADO EM RUNTIME**.

### Fluxo 16 — Recursos condicionados ao Windows

- **Entrypoint:** `services/nexus-core/plugins/system_actions.py`.
- **Happy path:** detecta plataforma e executa ação permitida de app/sistema ou mídia por implementação Windows.
- **Error path:** plataforma incompatível, alvo não permitido ou integração indisponível retorna `status:error`.
- **Mutação de estado:** pode alterar aplicativo, mídia ou perfil fora do layout.
- **Evento emitido:** no caminho de botão, `action_feedback`; mídia pode gerar `config_update` por tick.
- **Verificação em runtime:** **IMPLEMENTADO**; integrações Windows reais são **NÃO VERIFICADO EM RUNTIME**.

### Fluxo 17 — Inicialização e estado do desktop

- **Entrypoint:** `apps/desktop/src/main.tsx`; ele cria a raiz React e monta o componente `App` de `apps/desktop/src/App.tsx`.
- **Happy path:** monta a interface; `useDesktopController` combina socket, chat, perfis e widgets; `useChatService` envia/restaura turnos válidos.
- **Error path:** falhas HTTP/stream/socket atualizam estado de erro sem aplicar proposta inválida.
- **Mutação de estado:** altera estado React de conexão, histórico, ações pendentes, layout e perfil.
- **Evento emitido:** `register` como `desktop` e requisições REST/SSE.
- **Verificação em runtime:** **IMPLEMENTADO**; sessão completa em navegador real é **NÃO VERIFICADO EM RUNTIME**.

### Fluxo 18 — Inicialização, renderização e ações do device

- **Entrypoint:** `apps/device/src/main.tsx`; ele cria a raiz React e monta o componente `App` de `apps/device/src/App.tsx`.
- **Happy path:** `useDeviceController` registra o device, recebe layout, `WidgetRenderer` escolhe componente e ações emitem `button_press`.
- **Error path:** desconexão usa estado local; widget/tipo ou ação inválida recebe fallback/feedback.
- **Mutação de estado:** atualiza layout, conexão e feedback no React; ações podem alterar backend.
- **Evento emitido:** `register` como `device` e `button_press`; consome `config_update` e `action_feedback`.
- **Verificação em runtime:** **IMPLEMENTADO**; touchscreen e Raspberry Pi reais são **NÃO VERIFICADO EM RUNTIME**.

## Arquivos e símbolos responsáveis

| Arquivo | Símbolo | Tipo | Status |
|---|---|---|---|
| `services/nexus-core/main.py` | `socket_app` | code | PASS |
| `services/nexus-core/chat_service.py` | `process_chat_request` | code | PASS |
| `services/nexus-core/chat_service.py` | `_execute_function_calls` | code | PASS |
| `services/nexus-core/api_routes.py` | `register_api_routes` | code | PASS |
| `services/nexus-core/runtime.py` | `tick_loop` | code | PASS |
| `services/nexus-core/layout_ops.py` | `apply_layout_operation` | code | PASS |
| `apps/desktop/src/App.tsx` | `App` | code | PASS |
| `apps/device/src/App.tsx` | `App` | code | PASS |

## Chamado por / chama

Os Apps chamam API e Socket.IO; handlers chamam serviços; `process_chat_request` chama LLM, risco, plugins e layout; `_apply_layout` chama `save_layout` e Socket.IO; o lifespan chama `tick_loop`.

## Estado e efeitos colaterais

`NexusContext` concentra plugins, layout, perfis, locks e catálogos derivados. Disco, rede, ações do Windows e arquivos de telemetria são efeitos separados. O `working_layout` de chat é proposta; `ctx.current_layout` e `save_layout` representam aplicação.

## Erros e caminhos alternativos

As fronteiras convertem falhas previsíveis em `status:error`, warnings, SSE `error` ou `action_feedback`. Exceções de startup ainda podem impedir o serviço; erros isolados de tick não devem parar o ciclo inteiro.

## Fronteiras de confiança

Histórico, payloads HTTP/Socket.IO e saída do modelo são não confiáveis. Pydantic, autenticação opt-in, Command Registry, `validate_widget`, grid, lint, sandbox, plugins e Risk Engine formam fronteiras complementares.

## Como modificar com segurança

Altere produtor e consumidor do mesmo contrato, preserve locks e separação proposta/aplicação, derive catálogos dos plugins, e adicione prova focada antes de mudar eventos, schemas ou persistência.

## Como provar que funciona

Execute testes unitários dos serviços e clientes, testes de rotas/Socket.IO com payloads inválidos, build/lint, scanner do pacote e um ensaio real desktop → backend → device. O catálogo está **IMPLEMENTADO** no código; integrações externas citadas permanecem **NÃO VERIFICADO EM RUNTIME**.

## Limitações e partes não verificadas

Não há neste capítulo prova de Gemini, hardware Pi, touchscreen, rede instável, Windows/SMTC, webhooks ou comportamento prolongado. Esses itens são **NÃO VERIFICADO EM RUNTIME**.

## Perguntas de revisão

1. Onde uma proposta vira layout aplicado?
2. Qual camada impede o LLM de executar livremente?
3. Por que o tick usa snapshot, timeout e lock?
4. Quais fluxos produzem `config_update`?
