# 21 — Contratos de widgets e layout

## Em uma frase

O Nexus troca `Widget` e `DeviceLayout` entre TypeScript e Python, valida a fronteira em runtime e posiciona widgets numa grade finita.

## Conceitos básicos necessários

`ActionPayload` descreve `command` e `args`; `Widget` é a união de tipos visuais; `PluginResult` é o retorno padronizado de plugins. `GRID_GEOMETRY` fixa a tela 800×480, e tamanho define spans de células.

## Por que isso existe

O contrato impede formatos divergentes. Tipagem estática ajuda o editor, mas **TypedDict não valida dados em runtime**: a fronteira HTTP/LLM ainda precisa de `validate_widget`.

## Onde aparece no Nexus

`packages/shared-types/src/index.ts` exporta `Widget`, `DeviceLayout`, `ActionPayload`, `GRID_GEOMETRY` e tamanhos. `widget_models.py` os espelha em Python; `layout_grid.py` e `layout_ops.py` aplicam geometria e operações.

## Entrada → processamento → saída

Um plugin retorna `PluginResult` com `widget`/`widgets` ou `status`. O backend chama `validate_widget`, usa `build_occupied_grid` e `find_free_slot` para buscar espaço, `check_collision` para rejeitar sobreposição e `normalize_widget_positions` antes de operar. `apply_layout_operation` devolve um novo layout. O frontend recebe `ConfigUpdatePayload` e renderiza a união `Widget`.

## Arquivos e símbolos responsáveis

| Arquivo | Símbolo | Evidência |
|---|---|---|
| `packages/shared-types/src/index.ts` | `Widget`, `DeviceLayout`, `ActionPayload`, `GRID_GEOMETRY` | contrato frontend |
| `services/nexus-core/widget_models.py` | `PluginResult`, `validate_widget` | espelho e validação runtime |
| `services/nexus-core/layout_grid.py` | `SIZE_DIMENSIONS`, `build_occupied_grid`, `find_free_slot`, `check_collision`, `normalize_widget_positions`, `compact_layout` | regras puras |
| `services/nexus-core/layout_ops.py` | `apply_layout_operation` | dispatcher |

## Chamado por / chama

Plugins produzem widgets; chat e quick actions chamam validação/layout; `apply_layout_operation` chama handlers e `compact_layout` quando uma operação abre lacunas. Device/Desktop consomem o layout depois de `config_update`.

## Estado e efeitos colaterais

Widgets levam posição, `size`, `_source_plugin` e `_style`. `apply_layout_operation` usa cópia profunda e retorna `resulting_layout`; persistência não acontece ali. Tema é parte opcional de `DeviceLayout` e é mesclado antes do broadcast.

## Erros e caminhos alternativos

`validate_widget` rejeita tipo/campos inválidos. Grade sem espaço, colisão, coordenadas fora do limite, target ausente, patch inválido e operação desconhecida retornam `status: error`; o original não deve ser mutado pela falha.

## Fronteiras de confiança

LLM, HTTP e Socket.IO podem enviar dicionários arbitrários. `TypedDict` só documenta; `validate_widget`, limites da grade, Registry de comandos e handlers são verificações executáveis. HTML e ações de host exigem outras fronteiras.

## Como modificar com segurança

Ao criar campo/tipo, altere TypeScript, espelho Python, `validate_widget`, renderizadores e testes. Mantenha `WIDGET_SIZE_DIMENSIONS` coerente com `SIZE_DIMENSIONS` e não transforme `apply_layout_operation` em persistência implícita.

## Como provar que funciona

Execute testes de `widget_models`, `layout_grid` e `layout_ops` com widget válido, inválido, colisão, overflow, compactação e rollback. O contrato está **IMPLEMENTADO**; device físico e fluxo ponta a ponta são **NÃO VERIFICADO EM RUNTIME**.

## Limitações e partes não verificadas

Os espelhos TS/Python são manuais e podem divergir. `TypedDict` não protege produção sozinho; `GRID_GEOMETRY` não prova a aparência em telas reais: **NÃO VERIFICADO EM RUNTIME**.

## Perguntas de revisão

1. Por que `TypedDict` não basta na fronteira do backend?
2. Onde `Widget` vira pixels no device?
3. Que operação compacta lacunas sem persistir?
4. O que deve mudar junto com um novo `WidgetType`?
