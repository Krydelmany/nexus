# 28 — Widgets Dinâmicos HTML e Skins

## Em uma frase

O fluxo `ai_dynamic` cria widgets HTML, expande um briefing em dois estágios e permite configurar, refinar, salvar e reaplicar a aparência sem transformar HTML em código Python arbitrário no device.

## Conceitos básicos necessários

Um briefing descreve intenção; `srcDoc` fornece HTML ao iframe; `postMessage` passa dados entre host e iframe; uma skin é HTML visual salvo para widget compatível.

## Por que isso existe

O Nexus precisa de UI adaptável, mas preserva widgets nativos para funções estáveis e limita a superfície dinâmica ao contrato de HTML/configuração.

## Onde aparece no Nexus

`plugins/ai_dynamic.py` expõe `ai_dynamic_create`/criação dinâmica; `chat_service.py` expande briefings; `llm.py` gera HTML; `example_widgets.py` oferece exemplos few-shot; `HtmlWidget.tsx` executa no device; `skins_store.py` conserva skins versionadas localmente.

## Entrada → processamento → saída

O orquestrador recebe uma tool com briefing. `_expand_html_briefs` chama `generate_widget_html` no segundo estágio e injeta HTML nos argumentos antes de executar o plugin. O plugin monta widget `type: html`, pode conservar `_dynamic_html` e descrição/configuração. O device entrega `html` ao iframe e envia `nexus_config` por `postMessage`; o desktop usa preview separado e `HtmlConfigModal` para editar `_config` segundo `_config_schema`.

## Arquivos e símbolos responsáveis

| Arquivo | Símbolo | Responsabilidade |
| --- | --- | --- |
| `services/nexus-core/plugins/ai_dynamic.py` | `AiDynamicPlugin` | criação/refinamento do widget dinâmico |
| `services/nexus-core/chat_service.py` | `_expand_html_briefs` | ponte entre estágio 1 e HTML |
| `services/nexus-core/llm.py` | `generate_widget_html` | estágio gerador dedicado |
| `services/nexus-core/example_widgets.py` | exemplos | few-shot selecionado para geração |
| `services/nexus-core/html_lint.py` | linter | validação estática de HTML |
| `apps/device/src/components/widgets/HtmlWidget.tsx` | `HtmlWidget` | iframe e contrato de configuração |
| `services/nexus-core/skins_store.py` | store de skins | salvar/listar/aplicar/remover |

## Chamado por / chama

`process_chat_request`/stream processa tools; `_expand_html_briefs` chama o LLM de HTML; o plugin retorna widget; operações de layout persistem. `HtmlConfigModal` envia atualização via desktop; `HtmlWidget` repassa estado para iframe. As rotas de skins chamam a store e depois o layout é publicado por `config_update`.

## Estado e efeitos colaterais

`_dynamic_html` identifica HTML de conteúdo dinâmico, enquanto `_skin_html` é aparência alternativa de widgets suportados. `_config_schema` descreve campos editáveis e `_config` é o valor enviado ao iframe. Salvar skin grava estado local; aplicar/limpar altera o widget/layout e o socket propaga a versão atual.

## Erros e caminhos alternativos

HTML inválido, vazio, com APIs bloqueadas, rolagem indevida ou controles mortos pode falhar no linter; refinamento pede nova geração em vez de executar uma correção local cega. O preview do desktop é uma simulação visual: sucesso nele não garante execução/layout no device.

## Fronteiras de confiança

Briefing, saída LLM, HTML e mensagens iframe são não confiáveis. O iframe recebe apenas a mensagem contratada e roda com `sandbox="allow-scripts"`; `postMessage` não é uma prova de identidade por si só. Lint e sandbox do iframe são camadas complementares, não uma garantia absoluta.

## Como modificar com segurança

Mude o esquema, o handler e o payload `postMessage` juntos. Preserve a distinção `_dynamic_html`/`_skin_html`; não faça uma skin virar comando executável. Inclua exemplo few-shot somente se ele reflete contrato real e acrescente caso de lint/refinamento.

## Como provar que funciona

Crie HTML por briefing, edite config, confirme recebimento no iframe e persista/reaplique uma skin; teste HTML bloqueado pelo linter. **IMPLEMENTADO**: criação HTML, expansão em dois estágios, store e componentes existem. **NÃO VERIFICADO EM RUNTIME**: não houve chamada Gemini, preview de navegador nem persistência local nesta tarefa.

## Limitações e partes não verificadas

O gerador pode produzir visual inadequado mesmo em HTML válido. A compatibilidade de mensagens e o comportamento do iframe dependem de navegador/device reais.

## Perguntas de revisão

1. Que camada transforma briefing em HTML?
2. Qual a diferença entre `_dynamic_html` e `_skin_html`?
3. Por que preview não é evidência de execução no device?

