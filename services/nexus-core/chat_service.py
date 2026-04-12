import copy
import time
import uuid
from dataclasses import dataclass, field

from llm import get_action_from_history
from layout_ops import apply_layout_operation, change_weather_city, check_duplicate_in, auto_position_widget
from layout_grid import (
    DEFAULT_COLUMNS,
    DEFAULT_ROWS,
    build_occupied_grid,
    find_free_slot,
    get_size_dimensions,
    get_widget_size,
)
from nexus_context import NexusContext
from metrics import log_event
from llm_trace import write_trace
from widget_models import validate_widget


# ---------------------------------------------------------------------------
# Helpers internos
# ---------------------------------------------------------------------------

def _log_layout_state(op_summary: str, operation: str, layout: dict) -> None:
    """Registra o estado do layout nas métricas após cada operação."""
    widgets = layout.get('widgets', [])
    log_event(
        'layout_change',
        operation=operation,
        summary=op_summary,
        columns=layout.get('columns', 2),
        widget_count=len(widgets),
        widgets=[
            {
                'id': w.get('id'),
                'type': w.get('type'),
                'label': w.get('label'),
                'gridColumn': w.get('gridColumn'),
                'gridRow': w.get('gridRow'),
                'size': w.get('size'),
            }
            for w in widgets
        ],
    )


def _determine_approval(ops_performed: list[str]) -> bool:
    """
    Decide se o conjunto de operações pode ser auto-aprovado.

    Regra: auto-aprova ADD, UPDATE, REORDER, SWAP, CHANGE_COLUMNS e operações compostas.
    Pede confirmação manual apenas para REMOVE isolado (sem ADD compensatório).
    """
    has_remove = 'remove_widget' in ops_performed
    has_add = 'add_widget' in ops_performed
    has_compound_replace = 'change_weather_city' in ops_performed
    return not has_remove or (has_remove and has_add) or has_compound_replace


def _find_free_slot_for_widget(layout: dict, widget: dict, columns: int | None = None, widgets: list | None = None):
    """Calcula slot disponível para um widget no grid atual, sem mutar o layout."""
    layout_columns = columns if columns is not None else layout.get('columns', DEFAULT_COLUMNS)
    layout_rows = layout.get('rows', DEFAULT_ROWS)
    current_widgets = widgets if widgets is not None else layout.get('widgets', [])

    size = get_widget_size(widget)
    cols_needed, rows_needed = get_size_dimensions(size)
    cols_needed = min(cols_needed, layout_columns)
    rows_needed = min(rows_needed, layout_rows)

    grid = build_occupied_grid(current_widgets, layout_columns, layout_rows)
    return find_free_slot(grid, cols_needed, rows_needed, layout_columns, layout_rows)


def _build_layout_full_options(layout: dict, widget: dict) -> list[dict]:
    """
    Gera opções para destravar o layout quando não há slot livre para um novo widget.

    Estratégias:
      - aumentar colunas (até 4)
      - remover 1 widget existente e adicionar o novo
    """
    options: list[dict] = []
    widgets = layout.get('widgets', [])
    current_columns = layout.get('columns', DEFAULT_COLUMNS)

    # 1) Sugestão de aumento de colunas (prioriza primeiro valor válido)
    for candidate_columns in range(current_columns + 1, 5):
        slot = _find_free_slot_for_widget(layout, widget, columns=candidate_columns, widgets=widgets)
        if slot is None:
            continue

        layout_candidate = copy.deepcopy(layout)
        layout_candidate['columns'] = candidate_columns
        widget_candidate = copy.deepcopy(widget)
        auto_position_widget(widget_candidate, layout_candidate)
        layout_candidate['widgets'] = layout_candidate.get('widgets', []) + [widget_candidate]

        options.append({
            'id': f'expand_{candidate_columns}',
            'strategy': 'increase_columns',
            'title': f'Aumentar para {candidate_columns} colunas e adicionar widget',
            'target_columns': candidate_columns,
            'layout_update': {'version': '1.0', 'layout': layout_candidate},
        })
        break

    # 2) Sugestão de remoção (ordem visual do grid)
    ordered_widgets = sorted(
        widgets,
        key=lambda w: (
            w.get('gridRow', 10_000),
            w.get('gridColumn', 10_000),
            w.get('label') or w.get('id') or '',
        ),
    )

    for candidate in ordered_widgets:
        candidate_id = candidate.get('id')
        if not candidate_id:
            continue

        remaining = [w for w in widgets if w.get('id') != candidate_id]
        slot = _find_free_slot_for_widget(layout, widget, widgets=remaining)
        if slot is None:
            continue

        layout_candidate = copy.deepcopy(layout)
        layout_candidate['widgets'] = [w for w in layout_candidate.get('widgets', []) if w.get('id') != candidate_id]

        widget_candidate = copy.deepcopy(widget)
        auto_position_widget(widget_candidate, layout_candidate)
        layout_candidate['widgets'] = layout_candidate.get('widgets', []) + [widget_candidate]

        options.append({
            'id': f'remove_{candidate_id}',
            'strategy': 'remove_widget',
            'title': f"Remover '{candidate.get('label') or candidate_id}' e adicionar widget",
            'remove_widget_id': candidate_id,
            'remove_widget_label': candidate.get('label') or candidate_id,
            'layout_update': {'version': '1.0', 'layout': layout_candidate},
        })

    return options


@dataclass
class _FunctionCallResult:
    """Resultado acumulado da execução do loop de function calls."""
    working_layout: dict
    ops_performed: list[str] = field(default_factory=list)
    last_summary: str | None = None
    ops_log: list[dict] = field(default_factory=list)
    t_plugin_ms: int = 0
    text_additions: list[str] = field(default_factory=list)  # warnings/erros do loop
    extra_payload: dict = field(default_factory=dict)        # plugin_namespace, generated_widget, etc.
    requires_layout_decision: bool = False
    layout_full_decision: dict | None = None


async def _execute_function_calls(
    fc_list: list[dict],
    ctx: NexusContext,
    working_layout: dict,
) -> _FunctionCallResult:
    """
    Itera sobre todos os function calls retornados pelo LLM e executa cada um.

    Suporta três branches:
      A) Meta-tools de layout (layout_*) — incluindo resolução do token __last_added__
      B) Verificação de duplicata para namespaces singleton
      C) Execução de plugin (ADD novo widget)

    Retorna _FunctionCallResult com o estado acumulado de todas as operações.
    """
    result = _FunctionCallResult(working_layout=working_layout)
    last_new_widgets: list = []

    def _ops_log_entry(action, args, status, summary=None, error=None):
        return {
            'action': action,
            'args': args,
            'status': status,
            'summary': summary,
            'error': error,
            'widget_count_after': len(result.working_layout.get('widgets', [])),
            'columns_after': result.working_layout.get('columns', 2),
        }

    for fc_data in fc_list:
        namespace = fc_data['plugin']
        action = fc_data['action']
        args = fc_data['args']

        # --- Branch A: meta-tools de layout ---
        if namespace == 'layout':
            # Resolve token especial __last_added__ para o ID do widget recém-criado.
            # Suportado em reorder_widget e swap_widgets.
            if action in ('reorder_widget', 'swap_widgets'):
                needs_last = (
                    (action == 'reorder_widget' and args.get('widget_id') == '__last_added__')
                    or (action == 'swap_widgets' and args.get('widget_id_a') == '__last_added__')
                    or (action == 'swap_widgets' and args.get('widget_id_b') == '__last_added__')
                )
                if needs_last:
                    if last_new_widgets:
                        last_id = last_new_widgets[-1]['id']
                        if action == 'reorder_widget':
                            args = {**args, 'widget_id': last_id}
                        else:
                            args = {
                                **args,
                                'widget_id_a': last_id if args.get('widget_id_a') == '__last_added__' else args['widget_id_a'],
                                'widget_id_b': last_id if args.get('widget_id_b') == '__last_added__' else args['widget_id_b'],
                            }
                    else:
                        result.text_additions.append('⚠️ Nenhum widget foi adicionado para reposicionar.')
                        result.ops_log.append(_ops_log_entry(
                            action, args, 'skipped',
                            summary='__last_added__ sem widget anterior',
                        ))
                        continue

            # change_weather_city é assíncrono (chama o plugin internamente)
            if action == 'change_weather_city':
                op_result = await change_weather_city(args, layout=result.working_layout, plugins=ctx.plugins)
            else:
                op_result = apply_layout_operation(action, args, layout=result.working_layout)

            if op_result['status'] == 'error':
                result.text_additions.append(f"⚠️ {op_result['message']}")
                result.ops_log.append(_ops_log_entry(action, args, 'error', error=op_result.get('message')))
            else:
                result.working_layout = op_result['resulting_layout']['layout']
                result.ops_performed.append(action)
                result.last_summary = op_result['summary']
                _log_layout_state(op_result['summary'], action, result.working_layout)
                result.ops_log.append(_ops_log_entry(action, args, 'ok', summary=op_result.get('summary')))
            continue

        # --- Branch B: verificação de duplicata para ADD ---
        if check_duplicate_in(namespace, result.working_layout):
            label_map = {
                'media': 'mídia',
                'system_stats': 'monitoramento de sistema',
                'timer': 'timer',
            }
            label = label_map.get(namespace, namespace)
            result.text_additions.append(
                f'Já existe um widget de {label} no layout. '
                'Para modificá-lo, peça para atualizar o widget existente.'
            )
            result.ops_log.append(_ops_log_entry(
                f'{namespace}.{action}', args, 'skipped',
                summary=f'duplicate: widget {namespace} já existe no layout',
            ))
            continue

        # --- Branch C: plugin (ADD novo widget) ---
        if namespace not in ctx.plugins:
            ctx.logger.warning(f'Plugin {namespace} not found — skipping.')
            result.ops_log.append(_ops_log_entry(
                f'{namespace}.{action}', args, 'skipped',
                summary=f'plugin {namespace!r} não encontrado',
            ))
            continue

        _t0 = time.perf_counter()
        plugin_result = await ctx.plugins[namespace].execute(action, args)
        result.t_plugin_ms += int((time.perf_counter() - _t0) * 1000)

        if plugin_result.get('status') == 'error':
            error_msg = plugin_result.get('message', 'Plugin execution failed.')
            ctx.logger.warning(f'Plugin {namespace} returned error: {error_msg}')
            result.text_additions.append(f'⚠️ {error_msg}')
            result.ops_log.append(_ops_log_entry(f'{namespace}.{action}', args, 'error', error=error_msg))
            continue

        new_widgets = plugin_result.get('widgets') or (
            [plugin_result['widget']] if plugin_result.get('widget') else []
        )
        if new_widgets:
            # Valida estrutura mínima antes de adicionar ao layout.
            # Captura erros de plugin (ex: 'id' ou 'type' ausentes) com contexto claro
            # em vez de um KeyError genérico em algum ponto distante do código.
            valid_widgets = []
            for w in new_widgets:
                try:
                    validate_widget(w, origin=f'{namespace}.{action}')
                    valid_widgets.append(w)
                except ValueError as exc:
                    ctx.logger.error(f'validate_widget falhou: {exc}')
                    result.text_additions.append(f'⚠️ Plugin {namespace} retornou widget inválido.')
            new_widgets = valid_widgets

        if new_widgets:
            # Antes de adicionar, garante que existe espaço no grid.
            # Se não houver, devolve opções para o usuário decidir (remover ou expandir colunas).
            first_widget = new_widgets[0]
            slot = _find_free_slot_for_widget(result.working_layout, first_widget)
            if slot is None:
                decision_id = f'layout_full_{uuid.uuid4().hex[:10]}'
                options = _build_layout_full_options(result.working_layout, first_widget)

                result.requires_layout_decision = True
                result.layout_full_decision = {
                    'decision_id': decision_id,
                    'reason': 'layout_full',
                    'requested_widget': {
                        'id': first_widget.get('id'),
                        'type': first_widget.get('type'),
                        'label': first_widget.get('label'),
                        'size': get_widget_size(first_widget),
                    },
                    'current': {
                        'columns': result.working_layout.get('columns', DEFAULT_COLUMNS),
                        'rows': result.working_layout.get('rows', DEFAULT_ROWS),
                        'widget_count': len(result.working_layout.get('widgets', [])),
                    },
                    'options': options,
                }

                log_event(
                    'layout_full_decision',
                    phase='required',
                    decision_id=decision_id,
                    plugin=namespace,
                    action=action,
                    widget_type=first_widget.get('type'),
                    widget_label=first_widget.get('label'),
                    columns=result.working_layout.get('columns', DEFAULT_COLUMNS),
                    rows=result.working_layout.get('rows', DEFAULT_ROWS),
                    widget_count=len(result.working_layout.get('widgets', [])),
                    options_count=len(options),
                )

                result.text_additions.append(
                    '⚠️ A tela está cheia para este widget. Escolha uma opção: remover um widget atual ou aumentar colunas.'
                )
                result.ops_log.append(_ops_log_entry(
                    f'{namespace}.{action}',
                    args,
                    'decision_required',
                    summary='layout cheio: decisão do usuário necessária',
                ))
                return result

            for w in new_widgets:
                auto_position_widget(w, result.working_layout)
                result.working_layout['widgets'] = result.working_layout.get('widgets', []) + [w]

            result.ops_performed.append('add_widget')
            last_new_widgets = new_widgets
            first = new_widgets[0]
            result.last_summary = f"Adicionando '{first.get('label') or first.get('type', 'widget')}'"
            _log_layout_state(result.last_summary, 'add_widget', result.working_layout)
            result.ops_log.append(_ops_log_entry(
                f'{namespace}.{action}', args, 'ok', summary=result.last_summary,
            ))
            result.extra_payload.update({
                'plugin_namespace': namespace,
                'action': action,
                'generated_widgets': plugin_result.get('widgets'),
                'generated_widget': plugin_result.get('widget'),
            })

    return result


# ---------------------------------------------------------------------------
# Orquestrador principal
# ---------------------------------------------------------------------------

async def process_chat_request(history: list[dict], ctx: NexusContext) -> dict:
    """
    Orquestra a requisição de chat: chama o LLM, executa function calls e retorna o payload final.

    Sempre retorna dict — nunca lança exceções de negócio.
    Não persiste no disco nem emite eventos Socket.IO (responsabilidade do handler).
    """
    # 1. Chamada ao LLM
    t_llm_start = time.perf_counter()
    action_data = await get_action_from_history(history, current_layout=ctx.current_layout)
    t_llm_ms = action_data.get('t_llm_ms') or int((time.perf_counter() - t_llm_start) * 1000)

    if action_data.get('status') != 'success':
        return {'error': action_data.get('message', 'Unknown error')}

    text_response = action_data.get('text_response')
    fc_list = action_data.get('function_calls') or []
    layout_context_sent = action_data.get('layout_context_sent', '')

    # Retorno antecipado: LLM respondeu apenas com texto, sem tool calls
    if not fc_list:
        write_trace(
            history=history,
            layout_context_sent=layout_context_sent,
            function_calls=[],
            text_response=text_response,
            ops_log=[],
            auto_approve=None,
            t_llm_ms=t_llm_ms,
            t_total_ms=t_llm_ms,
            tokens_in=action_data.get('tokens_in', 0),
            tokens_out=action_data.get('tokens_out', 0),
        )
        return {'status': 'success', 'text_response': text_response}

    # 2. Executa todos os function calls
    working_layout = copy.deepcopy(ctx.current_layout) if ctx.current_layout else {'columns': 2, 'widgets': []}
    exec_result = await _execute_function_calls(fc_list, ctx, working_layout)

    # 3. Monta o texto final (resposta do LLM + warnings/erros acumulados no loop)
    all_text_parts = [text_response] + exec_result.text_additions
    full_text = '\n'.join(p for p in all_text_parts if p).strip() or None

    # 3.1 Se houve bloqueio por layout cheio, retorna payload de decisão e encerra.
    if exec_result.requires_layout_decision and exec_result.layout_full_decision:
        t_total_ms = t_llm_ms + exec_result.t_plugin_ms
        result_payload = {
            'status': 'success',
            'text_response': full_text,
            'decision_required': True,
            'decision_type': 'layout_full',
            'layout_full_decision': exec_result.layout_full_decision,
            'auto_approve': False,
            '_metrics': {
                't_llm_ms': t_llm_ms,
                't_plugin_ms': exec_result.t_plugin_ms,
                'tokens_in': action_data.get('tokens_in', 0),
                'tokens_out': action_data.get('tokens_out', 0),
            },
        }

        write_trace(
            history=history,
            layout_context_sent=layout_context_sent,
            function_calls=fc_list,
            text_response=text_response,
            ops_log=exec_result.ops_log,
            auto_approve=False,
            t_llm_ms=t_llm_ms,
            t_total_ms=t_total_ms,
            tokens_in=action_data.get('tokens_in', 0),
            tokens_out=action_data.get('tokens_out', 0),
        )

        return result_payload

    # 4. Monta o payload de resposta
    result_payload: dict = {
        'status': 'success',
        'text_response': full_text,
        **exec_result.extra_payload,
        '_metrics': {
            't_llm_ms': t_llm_ms,
            't_plugin_ms': exec_result.t_plugin_ms,
            'tokens_in': action_data.get('tokens_in', 0),
            'tokens_out': action_data.get('tokens_out', 0),
        },
    }

    # 5. Adiciona layout resultante e decisão de aprovação (apenas se houve operações)
    if exec_result.ops_performed:
        final_op = exec_result.ops_performed[-1] if len(exec_result.ops_performed) == 1 else 'compound'
        result_payload.update({
            'operation': final_op,
            'operation_summary': exec_result.last_summary,
            'resulting_layout': {'version': '1.0', 'layout': exec_result.working_layout},
            'auto_approve': _determine_approval(exec_result.ops_performed),
        })

    # 6. Registra trace do pipeline LLM
    write_trace(
        history=history,
        layout_context_sent=layout_context_sent,
        function_calls=fc_list,
        text_response=text_response,
        ops_log=exec_result.ops_log,
        auto_approve=result_payload.get('auto_approve'),
        t_llm_ms=t_llm_ms,
        t_total_ms=t_llm_ms + exec_result.t_plugin_ms,
        tokens_in=action_data.get('tokens_in', 0),
        tokens_out=action_data.get('tokens_out', 0),
    )

    return result_payload
