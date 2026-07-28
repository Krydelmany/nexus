# 30 — Perfis, Métricas, Testes e Diagnóstico

## Em uma frase

Perfis adaptam prompt/tema de modo determinístico, métricas e trace deixam evidência observável, e testes/diagnóstico distinguem comportamento coberto de execução real.

## Conceitos básicos necessários

Persistência atômica escreve temporário e troca arquivo; JSON Lines permite eventos incrementais; p95 mostra cauda de latência; golden set mede regressão de prompt, não substitui teste unitário determinístico.

## Por que isso existe

O TCC precisa explicar adaptação ao usuário e garantir que afirmações sobre LLM, layout e ações possam ser investigadas com evidência em vez de suposição.

## Onde aparece no Nexus

`user_profile_store.py` mantém estado; `profile_theme.py` deriva tokens; `profile_events.py` propaga mudança; `metrics.py` agrega eventos; `llm_trace.py` registra requisições; `scripts/analyze_metrics.py` e `scripts/eval_prompt.py` são CLIs de análise/avaliação.

## Entrada → processamento → saída

O CRUD altera state de perfis; `set_active` troca o id ativo; `derive_theme_tokens` calcula CSS a partir do perfil; `broadcast_profile_state` salva, emite `user_profile_changed` e reemite `config_update` com `with_profile_theme`. `log_event` enfileira JSONL; `write_trace` formata/enfileira trace legível. A avaliação lê `golden_set.json`, chama o LLM real e compara tools esperadas.

## Arquivos e símbolos responsáveis

| Arquivo | Símbolo | Responsabilidade |
| --- | --- | --- |
| `services/nexus-core/user_profile_store.py` | `load_profile_state`, `set_active` | seeds, migração, CRUD e persistência |
| `services/nexus-core/profile_theme.py` | `derive_theme_tokens` | tema determinístico de acessibilidade |
| `services/nexus-core/profile_events.py` | `broadcast_profile_state` | salvar e broadcasts coordenados |
| `services/nexus-core/metrics.py` | `log_event`, `read_metrics` | fila JSONL e agregação |
| `services/nexus-core/llm_trace.py` | `write_trace` | trace de decisão LLM |
| `services/nexus-core/scripts/analyze_metrics.py` | CLI | leitura/análise operacional |
| `services/nexus-core/scripts/eval_prompt.py` | CLI | regressão com golden set |

## Chamado por / chama

Rotas e `SystemActionsPlugin` mudam perfil e chamam `broadcast_profile_state`. O chat registra `llm_call` e trace; socket registra `user_action`; runtime/API monitor podem registrar `tick_cycle` e `api_health`; layout produz `layout_change`/`layout_applied`. O lifespan inicia writers; `read_metrics` atende a API/painel.

## Estado e efeitos colaterais

O state tem versão, `seed_version`, `active_profile_id` e perfis. Migração acrescenta apenas seeds inéditos quando a versão avança, respeitando deleção posterior. Escrita mantém backup e usa `.tmp` + `os.replace`. Troca ativa persiste, notifica e reaplica tema no layout corrente. Métricas e traces são fire-and-forget: falhas de observabilidade são engolidas para não quebrar o fluxo principal, portanto ausência de registro não prova ausência de evento.

## Erros e caminhos alternativos

Arquivo de perfil corrompido tenta backup; ativo inexistente cai para default/primeiro disponível no load; não se remove `default` nem perfil ativo. `read_metrics` ignora linhas JSON inválidas. Golden set pode falhar por modelo/rede/variabilidade e não é equivalente a teste unitário; testes cobrem áreas como grid/layout, stores, AST sandbox, risco, trace, prompts e lógica de mídia.

## Fronteiras de confiança

Perfil e trace podem conter dados pessoais/comandos: arquivos locais não entram no pacote de estudo. Tokens de tema são transformação determinística, não autorização. Métrica agregada não confirma que o usuário viu ou que uma ação externa teve êxito.

## Como modificar com segurança

Ao acrescentar atributo de perfil, normalize/migre/teste backup e preserve perfil neutro sem inflar prompt. Ao criar evento, documente tipo e campos em `metrics.py` antes do painel. Não altere `golden_set.json` para esconder regressão: separe falha de prompt, indisponibilidade do LLM e mudança intencional de contrato.

## Como provar que funciona

Rode `python -m pytest tests/test_stores.py tests/test_profile_theme.py tests/test_risk.py tests/test_llm_trace.py -v`, gere evento sintético e confira `read_metrics`, e execute `analyze_metrics.py`. Execute `eval_prompt.py` apenas com chave/modelo disponíveis e registre que é chamada real. **IMPLEMENTADO**: stores, tema, broadcasts, métricas e trace existem no snapshot. **NÃO VERIFICADO EM RUNTIME**: esta tarefa não escreveu dados locais, chamou Gemini nem validou broadcast em clientes conectados.

## Limitações e partes não verificadas

O p95 só representa a janela registrada; fila cheia/perdas silenciosas podem ocultar telemetria. Golden set não prova segurança, UX ou correção de um pedido não incluído. Diagnóstico ainda exige reproduzir o caso com ambiente identificado.

Checklist de diagnóstico, nesta ordem: **evidência observável → reprodutor mínimo → fronteira provável → comando/teste → antes/depois**. Primeiro capture evento, payload, log ou estado visível; reduza-o a um caso repetível; localize a fronteira (frontend, socket, API, plugin, persistência ou externo); execute o comando/teste focal; por fim compare o resultado antes/depois. Só então amplie para a suíte ou runtime externo.

## Perguntas de revisão

1. Qual é a diferença entre golden-set e teste unitário?
2. Por que a troca de perfil reemite `config_update`?
3. Como distinguir ausência de métrica de ausência de comportamento?
