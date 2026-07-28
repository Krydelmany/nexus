# 99 — Glossário, Lacunas e Solução de Problemas

## Em uma frase

Este capítulo traduz os termos do Nexus para conceitos verificáveis, aponta lacunas entre código e prova de runtime e oferece diagnóstico por evidência, fronteira e comando.

## Conceitos básicos necessários

Leia cada definição como contrato de trabalho: o termo indica onde procurar no código e não autoriza inferir comportamento externo que não foi executado.

## Por que isso existe

Um vocabulário comum evita confundir LLM, plugin, widget, transporte e política de segurança. O diagnóstico começa pela evidência observável, não por uma hipótese sobre a causa.

## Onde aparece no Nexus

Os capítulos de fundamentos e arquitetura explicam a mesma cadeia em níveis diferentes; os links abaixo apontam para o capítulo cujo contexto deve ser lido antes de modificar o código.

## Entrada → processamento → saída

Termos de entrada (props, REST, Socket.IO) descrevem dados recebidos; termos de processamento (hook, async/await, plugin, Function Calling) descrevem transformação; termos de saída (widget, layout, persistência, métrica) descrevem estado e evidência.

## Arquivos e símbolos responsáveis

| Arquivo | Símbolo | Tipo | Status |
| --- | --- | --- | --- |
|  `packages/shared-types/src/index.ts` | `Widget` | code | PASS |
|  `services/nexus-core/widget_models.py` | `validate_widget` | code | PASS |
|  `services/nexus-core/chat_service.py` | `process_chat_request` | code | PASS |
|  `services/nexus-core/command_registry.py` | `build_command_registry` | code | PASS |
|  `services/nexus-core/risk.py` | `classify_risk` | code | PASS |
|  `services/nexus-core/ast_sandbox.py` | `execute_generate_isolated` | code | PASS |

## Chamado por / chama

Desktop e device chamam API/socket; backend chama LLM e plugins; plugins retornam widgets; layout é persistido e publicado; o renderer transforma tipos conhecidos em componentes. O glossário preserva essas relações sem substituir os capítulos técnicos.

## Estado e efeitos colaterais

State React existe no cliente; layout, perfil e skins são estado persistível no backend; métricas/traces são observabilidade. Uma definição não é prova de que cada efeito ocorreu num hardware ou provedor externo.

## Erros e caminhos alternativos

Use o troubleshooting deste capítulo quando um sintoma cruza fronteiras. Falha do LLM, rede, Socket.IO, persistência e host Windows pode produzir sintomas parecidos, mas exige evidência diferente.

## Fronteiras de confiança

Token/CORS controlam entrada de rede configurada; Risk Engine controla aprovação; sandbox e iframe restringem conteúdo dinâmico; Command Registry limita comandos. Nenhuma dessas camadas equivale a confiança ilimitada.

## Como modificar com segurança

Siga o termo até seu capítulo, mude contrato e consumidor juntos, escreva teste determinístico para a fronteira afetada e só então experimente runtime externo. Não trate log ausente como prova de ausência de execução.

## Como provar que funciona

Rode os comandos focais listados no troubleshooting e depois a suíte relevante. Registre versão, comando, ambiente e resultado; testes unitários cobrem contratos locais, enquanto Pi, Gemini e integrações externas demandam demonstração separada.

## Limitações e partes não verificadas

As definições descrevem o snapshot do repositório. Elas não certificam disponibilidade de API, dispositivo, rede, permissões Windows, credenciais ou resultado de estudo com pessoas. Termos de segurança resumem barreiras do projeto, não uma garantia universal. **Autonomia de bateria medida do Raspberry Pi: não consta nas fontes.**

## Perguntas de revisão

1. Qual termo aponta para uma fronteira de execução e qual para uma fronteira de rede?
2. Qual evidência separa um widget inválido de uma falha de Socket.IO?
3. Por que teste unitário não comprova o hardware físico?

## Glossário

| Termo | Definição no Nexus | Estude em |
| --- | --- | --- |
| `React component` | Função que produz parte da interface a partir de dados conhecidos. | [Capítulo 10](10_FUNDAMENTOS_REACT_E_TYPESCRIPT.md) |
| `props` | Dados recebidos por um componente; não devem ser mutados pelo filho. | [Capítulo 10](10_FUNDAMENTOS_REACT_E_TYPESCRIPT.md) |
| `state` | Estado local que provoca nova renderização quando atualizado. | [Capítulo 10](10_FUNDAMENTOS_REACT_E_TYPESCRIPT.md) |
| `hook` | Função React que encapsula estado, efeitos ou integração. | [Capítulo 10](10_FUNDAMENTOS_REACT_E_TYPESCRIPT.md) |
| `effect` | Efeito sincronizado com renderização, como abrir/limpar conexão. | [Capítulo 10](10_FUNDAMENTOS_REACT_E_TYPESCRIPT.md) |
| `ref` | Referência mutável que não exige renderização a cada alteração. | [Capítulo 10](10_FUNDAMENTOS_REACT_E_TYPESCRIPT.md) |
| `TypeScript union` | Tipo que aceita uma entre alternativas explícitas, como tipos de widget. | [Capítulo 10](10_FUNDAMENTOS_REACT_E_TYPESCRIPT.md) |
| `interface` | Contrato estrutural TypeScript para valores compartilhados. | [Capítulo 10](10_FUNDAMENTOS_REACT_E_TYPESCRIPT.md) |
| `TypedDict` | Contrato de dicionário Python usado para estruturar widgets/resultados. | [Capítulo 11](11_FUNDAMENTOS_PYTHON_FASTAPI_E_ASYNC.md) |
| `async/await` | Sintaxe para aguardar I/O sem bloquear o loop assíncrono. | [Capítulo 11](11_FUNDAMENTOS_PYTHON_FASTAPI_E_ASYNC.md) |
| `FastAPI` | Framework Python que registra rotas HTTP do backend. | [Capítulo 11](11_FUNDAMENTOS_PYTHON_FASTAPI_E_ASYNC.md) |
| `Pydantic` | Validação/modelagem de payloads de API quando aplicada nas rotas. | [Capítulo 11](11_FUNDAMENTOS_PYTHON_FASTAPI_E_ASYNC.md) |
| `REST` | Requisição/resposta HTTP para operações pontuais. | [Capítulo 12](12_COMUNICACAO_HTTP_SSE_E_SOCKETIO.md) |
| `SSE` | Fluxo HTTP unidirecional de eventos do servidor ao cliente. | [Capítulo 12](12_COMUNICACAO_HTTP_SSE_E_SOCKETIO.md) |
| `Socket.IO` | Canal de eventos bidirecionais para clientes conectados. | [Capítulo 12](12_COMUNICACAO_HTTP_SSE_E_SOCKETIO.md) |
| `Function Calling` | Decisão estruturada do modelo para selecionar ferramenta e argumentos. | [Capítulo 22](22_LLM_FUNCTION_CALLING_E_PROMPTS.md) |
| `plugin` | Módulo que implementa uma capacidade e retorna resultado definido. | [Capítulo 24](24_PLUGINS_E_COMMAND_REGISTRY.md) |
| `namespace` | Identificador único do plugin, prefixo dos comandos. | [Capítulo 24](24_PLUGINS_E_COMMAND_REGISTRY.md) |
| `widget` | Unidade tipada que o device sabe renderizar. | [Capítulo 21](21_CONTRATOS_WIDGETS_E_LAYOUT.md) |
| `layout` | Coleção ordenada/posicionada de widgets e configurações de grid. | [Capítulo 25](25_GRID_ESTADO_E_PERSISTENCIA.md) |
| `grid` | Geometria de linhas/colunas, colisão e compactação do layout. | [Capítulo 25](25_GRID_ESTADO_E_PERSISTENCIA.md) |
| `singleton` | Restrição que permite apenas uma instância de certo plugin/widget. | [Capítulo 21](21_CONTRATOS_WIDGETS_E_LAYOUT.md) |
| `Command Registry` | Catálogo central de comandos declarados e válidos para controles. | [Capítulo 24](24_PLUGINS_E_COMMAND_REGISTRY.md) |
| `Risk Engine` | Classificador que determina nível de risco e aprovação automática. | [Capítulo 29](29_SEGURANCA_RISK_ENGINE_E_ACOES_REAIS.md) |
| `AST` | Árvore sintática usada na inspeção estática de Python dinâmico. | [Capítulo 29](29_SEGURANCA_RISK_ENGINE_E_ACOES_REAIS.md) |
| `RestrictedPython` | Camada de execução restrita usada para código Python gerado. | [Capítulo 29](29_SEGURANCA_RISK_ENGINE_E_ACOES_REAIS.md) |
| `subprocess` | Processo filho isolado por tempo para executar geração dinâmica. | [Capítulo 29](29_SEGURANCA_RISK_ENGINE_E_ACOES_REAIS.md) |
| `timeout` | Limite que encerra/abandona operação que excede tempo permitido. | [Capítulo 29](29_SEGURANCA_RISK_ENGINE_E_ACOES_REAIS.md) |
| `iframe` | Documento embutido usado para renderizar HTML dinâmico separado. | [Capítulo 28](28_WIDGETS_DINAMICOS_HTML_E_SKINS.md) |
| `sandbox` | Restrições aplicadas ao código/HTML não confiável; não é isolamento total de SO. | [Capítulo 29](29_SEGURANCA_RISK_ENGINE_E_ACOES_REAIS.md) |
| `postMessage` | Canal explícito de mensagens entre iframe e página hospedeira. | [Capítulo 28](28_WIDGETS_DINAMICOS_HTML_E_SKINS.md) |
| `CORS` | Política de origens permitidas para chamadas de navegador. | [Capítulo 29](29_SEGURANCA_RISK_ENGINE_E_ACOES_REAIS.md) |
| `token` | Segredo opt-in enviado para autenticar chamadas e handshake. | [Capítulo 29](29_SEGURANCA_RISK_ENGINE_E_ACOES_REAIS.md) |
| `persistence` | Escrita de estado durável, como layout/perfil, entre reinicializações. | [Capítulo 25](25_GRID_ESTADO_E_PERSISTENCIA.md) |
| `rollback` | Retorno controlado a operações anteriores de layout. | [Capítulo 25](25_GRID_ESTADO_E_PERSISTENCIA.md) |
| `profile` | Dados do usuário que orientam prompt e tokens de tema. | [Capítulo 30](30_PERFIS_METRICAS_TESTES_E_DIAGNOSTICO.md) |
| `skin` | Tema HTML salvo e reaplicável em widget que o suporta. | [Capítulo 28](28_WIDGETS_DINAMICOS_HTML_E_SKINS.md) |
| `trace` | Registro legível de decisão/chamada LLM para diagnóstico. | [Capítulo 30](30_PERFIS_METRICAS_TESTES_E_DIAGNOSTICO.md) |
| `metric` | Evento/agregado observável que mede execução, não intenção do usuário. | [Capítulo 30](30_PERFIS_METRICAS_TESTES_E_DIAGNOSTICO.md) |
| `golden set` | Casos canônicos que comparam tools esperadas em avaliação de prompt. | [Capítulo 30](30_PERFIS_METRICAS_TESTES_E_DIAGNOSTICO.md) |
| `runtime` | Processo em execução que inicializa recursos e roda tick periódico. | [Capítulo 23](23_BACKEND_API_CHAT_E_RUNTIME.md) |
| `worktree` | Cópia de trabalho Git isolada que aponta para o mesmo repositório. | [Capítulo 03](03_ESTADO_DE_VERIFICACAO.md) |
| `commit` | Registro imutável de alterações versionadas no Git. | [Capítulo 03](03_ESTADO_DE_VERIFICACAO.md) |
| `hash` | Identificador de conteúdo/commit usado para rastrear versão. | [Capítulo 03](03_ESTADO_DE_VERIFICACAO.md) |
| `source of truth` | Arquivo/execução atual que vence resumo antigo ou suposição. | [Capítulo 00](00_MANIFESTO_E_POLITICA_DE_VERDADE.md) |

## Troubleshooting: sintoma → evidência → fronteira → comando de teste

| Sintoma | Evidência a capturar | Fronteira provável | Comando de teste |
| --- | --- | --- | --- |
| Widget não aparece após pedido | payload de resposta, `resulting_layout`, aviso/erro | chat → plugin → layout | `cd services/nexus-core; .\.venv\Scripts\python -m pytest tests/test_layout_ops.py -q` |
| Botão toca mas não faz nada | `command` emitido e `action_feedback` | device → Socket.IO → Command Registry | `cd services/nexus-core; .\.venv\Scripts\python -m pytest tests/test_command_registry.py -q` |
| Layout volta após reiniciar | `layout.json`/histórico e resposta de update | API → layout store → persistência | `cd services/nexus-core; .\.venv\Scripts\python -m pytest tests/test_stores.py -q` |
| Perfil mudou mas visual não mudou | perfil ativo, tokens e `config_update` | perfil → tema → broadcast | `cd services/nexus-core; .\.venv\Scripts\python -m pytest tests/test_profile_theme.py -q` |
| Widget HTML recebe warnings ou a geração Python falha | `warnings`, `_ast_analysis`, conteúdo submetido e erro/timeout | `html_lint` de design-time **não bloqueia**; Python dinâmico cruza AST/RestrictedPython/subprocesso; renderização HTML cruza iframe | `cd services/nexus-core; .\.venv\Scripts\python -m pytest tests/test_html_lint.py tests/test_ast_sandbox.py -q` |
| Stream de chat termina sem resposta final | status HTTP, `Content-Type: text/event-stream`, linhas `event:` recebidas e log do backend | rota `/api/chat/stream` → `stream_chat_request` → provedor LLM | **Lacuna de cobertura:** nenhum teste atual cobre a rota `/api/chat/stream`. Com backend e credencial disponíveis, salve `{"history":[{"role":"user","content":"crie um timer de 1 minuto"}]}` em `stream-request.json` e rode `curl.exe -N -H "Content-Type: application/json" --data-binary "@stream-request.json" http://localhost:8000/api/chat/stream`; observe `event: complete` ou `event: error`. |
| Estado do media progride aos saltos | posição recebida e âncora local de tempo | plugin media → componente React | `cd apps/device; npx --no-install vitest run src/__tests__/mediaProgressLogic.test.ts` |
| Métrica esperada não aparece | tipo/payload e arquivo JSONL configurado | produtor → writer de métricas | `cd services/nexus-core; .\.venv\Scripts\python -m pytest tests/test_llm_trace.py -q` |
