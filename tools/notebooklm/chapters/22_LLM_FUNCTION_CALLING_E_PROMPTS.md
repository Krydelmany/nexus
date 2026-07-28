# 22 — LLM, Function Calling e prompts

## Em uma frase

O modelo escolhe ferramentas por **Function Calling**; o Nexus valida e executa a proposta determinística depois.

## Conceitos básicos necessários

`GEMINI_MODELS` cataloga exatamente oito ids permitidos: `gemini-3.6-flash`, `gemini-3.5-flash`, `gemini-3.1-pro-preview`, `gemini-3.1-pro-preview-customtools`, `gemini-3.1-flash-lite-preview`, `gemini-3-flash-preview`, `gemini-2.5-pro` e `gemini-2.5-flash`. `_DEFAULT_MODEL` é `gemini-3.6-flash` e inicializa `_current_model`; portanto esse é o modelo ativo inicial, que pode ser trocado por `set_current_model` e lido por `get_current_model`. `_FALLBACK_MODEL` é `gemini-3.5-flash`, usado em falha, timeout ou tool call vazada sem alterar o ativo escolhido. As rotas `/api/model` expõem catálogo e ativo. Function Calling transporta nome/args de ferramenta; **não usa Structured Output rígido** como contrato de toda a resposta.

## Por que isso existe

Separar intenção gerada de execução impede que texto do modelo seja uma ação direta e permite registrar `PROMPT_VERSION`, modelo e latência.

## Onde aparece no Nexus

`llm.py` monta schemas e chama Gemini; `prompts/system_prompt.py` constrói contexto; `chat_service.py` converte as chamadas em layout/plugins.

## Entrada → processamento → saída

Histórico entra em `get_action_from_history`; o modelo retorna texto e Function Calls; `_execute_function_calls` executa cada uma. Para HTML, `generate_widget_html` é estágio dois. No SSE, `stream_llm_response` alimenta progresso.

## Arquivos e símbolos responsáveis

| Arquivo | Símbolo | Evidência |
|---|---|---|
| `llm.py` | `GEMINI_MODELS`, `_DEFAULT_MODEL`, `_FALLBACK_MODEL`, `_current_model`, `get_current_model`, `set_current_model` | catálogo, modelo inicial, fallback e ativo |
| `llm.py` | `get_action_from_history`, `stream_llm_response`, `_looks_like_leaked_tool_call` | orquestração, streaming e leak guard |
| `llm.py` | `generate_widget_html`, `refine_html_widget` | gerador HTML dedicado e refinamento após lint |
| `chat_service.py` | `_execute_function_calls` | aplicação controlada |
| `prompts/system_prompt.py` | builders de prompt | contexto versionado |

## Chamado por / chama

`process_chat_request` chama `get_action_from_history` e `_execute_function_calls`; streaming chama `stream_llm_response`; brief HTML chama `generate_widget_html` antes da operação de layout.

## Estado e efeitos colaterais

Trocar modelo altera seleção ativa; histórico e args ficam transitórios no turno. Métricas e trace registram `PROMPT_VERSION`; nenhum Function Call persiste layout por si só.

## Erros e caminhos alternativos

Modelo sem resposta, tool desconhecida, args incompletos ou HTML vazio retornam aviso/erro. O leak guard `_looks_like_leaked_tool_call` reconhece pseudo-código `tool_code`/`default_api.`, não o entrega como resposta válida e tenta o fallback. Para HTML, o linter pode produzir avisos e `refine_html_widget` pede correção pontual; se o refinamento falhar, retorna `None` e o caminho mantém o aviso/erro. Texto é preservado quando possível; uma tool inválida não deve virar execução livre.

## Fronteiras de confiança

Prompt e output do modelo são não confiáveis. Schema orienta, mas plugin, validação de widget, command registry, grid, lint e Risk Engine decidem a ação efetiva.

## Como modificar com segurança

Mude schema, consumidor, prompt e golden set juntos. Não alegue que Function Calling valida JSON de domínio; mantenha o gerador HTML separado do orquestrador.

## Como provar que funciona

Teste `get_action_from_history`, `_execute_function_calls`, geração de prompt e golden set com modelo configurado. O fluxo de código está **IMPLEMENTADO**; resposta Gemini real é **NÃO VERIFICADO EM RUNTIME**.

## Limitações e partes não verificadas

Disponibilidade, custo, latência e aderência do Gemini variam externamente e são **NÃO VERIFICADO EM RUNTIME**.

## Perguntas de revisão

1. Function Calling substitui validação de domínio?
2. Quando `generate_widget_html` roda?
3. Onde `PROMPT_VERSION` é evidência?
