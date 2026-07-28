# 25 — Grid, estado e persistência

## Em uma frase

O Nexus calcula posições sem colisão, aplica mutações sobre cópia e só persiste o layout aprovado.

## Conceitos básicos necessários

`SIZE_DIMENSIONS` traduz size em spans. No código, `build_occupied_grid` é o equivalente a `get_occupied_cells`, `find_free_slot` ao conceito de `find_free_position`, `check_collision` a `has_collision` e `normalize_widget_positions` a `normalize_layout`.

## Por que isso existe

Uma grade limitada precisa impedir overlap e manter a gravidade previsível sem corromper o estado anterior.

## Onde aparece no Nexus

`layout_grid.py` contém geometria; `layout_ops.py` contém `apply_layout_operation`; `layout_store.py` contém `save_layout` e `rollback_layout`.

## Entrada → processamento → saída

Widget e layout entram; ocupação/posição/colisão são calculadas; `apply_layout_operation` usa cópia profunda e pode chamar `compact_layout`; `/api/update_config` chama `save_layout`; rollback restaura snapshot.

## Arquivos e símbolos responsáveis

| Arquivo | Símbolo | Evidência |
|---|---|---|
| `layout_grid.py` | `SIZE_DIMENSIONS`, `build_occupied_grid`, `find_free_slot`, `check_collision`, `normalize_widget_positions`, `compact_layout` | geometria pura |
| `layout_ops.py` | `apply_layout_operation` | mutação determinística |
| `layout_store.py` | `save_layout`, `rollback_layout`, `push_history` | disco e histórico |

## Chamado por / chama

Plugins/chat entregam proposta a `apply_layout_operation`; o chamador aprovado persiste com `save_layout`. O handler `rollback` chama `rollback_layout` e devolve layout restaurado.

## Estado e efeitos colaterais

Operações de grid devolvem estado novo e não salvam por si. `save_layout` grava `layout.json` atomicamente e registra histórico; rollback lê snapshots. Compactação muda coordenadas para cima/esquerda somente nas operações que podem abrir lacunas.

## Erros e caminhos alternativos

`GridFullError`, colisão, bounds, widget ausente, patch inválido, operação desconhecida e histórico insuficiente retornam erro. Falha de gravação não é prova de broadcast nem de durabilidade.

## Fronteiras de confiança

Posições e sizes do LLM/cliente são entrada não confiável. Grade e validação impõem limites; store é fronteira de disco e deve receber somente layout aplicado.

## Como modificar com segurança

Altere `SIZE_DIMENSIONS` junto com frontend/prompt, preserve cópia profunda e teste `compact_layout`. Não faça `apply_layout_operation` gravar automaticamente nem trate aliases documentais como símbolos públicos.

## Como provar que funciona

Teste ocupação, free slot, colisão, normalização, compactação, operações e `save_layout`/`rollback_layout` em diretório temporário. O código está **IMPLEMENTADO**; queda de energia e concorrência real são **NÃO VERIFICADO EM RUNTIME**.

## Limitações e partes não verificadas

As equivalências `get_occupied_cells`, `find_free_position`, `has_collision` e `normalize_layout` são nomes didáticos; os símbolos reais estão na tabela. Durabilidade física é **NÃO VERIFICADO EM RUNTIME**.

## Perguntas de revisão

1. Quando `compact_layout` roda?
2. Onde `save_layout` é chamado?
3. Por que rollback depende de histórico?

