import copy
import time

from llm import get_action_from_history
from layout_ops import apply_layout_operation, change_weather_city, check_duplicate_in, auto_position_widget
from nexus_context import NexusContext
from metrics import log_event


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


async def process_chat_request(history: list[dict], ctx: NexusContext) -> dict:
    """Orquestra a requisição de chat: chama o LLM, processa function calls e retorna o payload final.

    Sempre retorna dict — nunca lança exceções de negócio.
    Não persiste no disco nem emite eventos Socket.IO (responsabilidade do handler).
    """
    t_llm_start = time.perf_counter()
    action_data = await get_action_from_history(history, current_layout=ctx.current_layout)
    t_llm_ms = action_data.get('t_llm_ms') or int((time.perf_counter() - t_llm_start) * 1000)

    if action_data.get('status') != 'success':
        return {'error': action_data.get('message', 'Unknown error')}

    text_response = action_data.get('text_response')
    fc_list = action_data.get('function_calls') or []

    result_payload: dict = {
        'status': 'success',
        'text_response': text_response,
    }

    if not fc_list:
        return result_payload

    # Layout de trabalho: acumula mudanças de múltiplas operações em sequência
    working_layout = copy.deepcopy(ctx.current_layout) if ctx.current_layout else {'columns': 2, 'widgets': []}
    ops_performed = []   # rastreia tipos de operação para decidir auto_approve
    last_new_widgets: list = []
    last_summary = None
    t_plugin_ms = 0      # acumula tempo de execução de todos os plugins

    for fc_data in fc_list:
        namespace = fc_data['plugin']
        action = fc_data['action']
        args = fc_data['args']

        # --- Branch A: meta-tools de layout ---
        if namespace == 'layout':
            # Resolve token especial __last_added__ para o ID do widget recém-criado
            # Suportado em reorder_widget e swap_widgets (widget_id_a ou widget_id_b)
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
                        existing = result_payload.get('text_response', '') or ''
                        result_payload['text_response'] = f"{existing}\n⚠️ Nenhum widget foi adicionado para reposicionar.".strip()
                        continue

            # change_weather_city é assíncrono (chama o plugin internamente)
            if action == 'change_weather_city':
                op_result = await change_weather_city(args, layout=working_layout, plugins=ctx.plugins)
            else:
                op_result = apply_layout_operation(action, args, layout=working_layout)

            if op_result['status'] == 'error':
                existing = result_payload.get('text_response', '') or ''
                result_payload['text_response'] = f"{existing}\n⚠️ {op_result['message']}".strip()
            else:
                working_layout = op_result['resulting_layout']['layout']
                ops_performed.append(action)
                last_summary = op_result['summary']
                _log_layout_state(op_result['summary'], action, working_layout)
            continue

        # --- Branch B: verificação de duplicata para ADD ---
        if check_duplicate_in(namespace, working_layout):
            label_map = {
                'media': 'mídia',
                'system_stats': 'monitoramento de sistema',
                'timer': 'timer',
            }
            label = label_map.get(namespace, namespace)
            existing = result_payload.get('text_response', '') or ''
            result_payload['text_response'] = (
                f"{existing}\nJá existe um widget de {label} no layout. "
                'Para modificá-lo, peça para atualizar o widget existente.'
            ).strip()
            continue

        # --- Branch C: plugin (ADD novo widget) ---
        if namespace not in ctx.plugins:
            ctx.logger.warning(f'Plugin {namespace} not found — skipping.')
            continue

        _t0 = time.perf_counter()
        plugin_result = await ctx.plugins[namespace].execute(action, args)
        t_plugin_ms += int((time.perf_counter() - _t0) * 1000)

        if plugin_result.get('status') == 'error':
            error_msg = plugin_result.get('message', 'Plugin execution failed.')
            ctx.logger.warning(f'Plugin {namespace} returned error: {error_msg}')
            existing_text = result_payload.get('text_response', '') or ''
            result_payload['text_response'] = f"{existing_text}\n⚠️ {error_msg}".strip()
            continue

        new_widgets = plugin_result.get('widgets') or (
            [plugin_result['widget']] if plugin_result.get('widget') else []
        )
        if new_widgets:
            # Auto-posiciona widgets que não têm posição explícita
            for w in new_widgets:
                auto_position_widget(w, working_layout)
                working_layout['widgets'] = working_layout.get('widgets', []) + [w]

            ops_performed.append('add_widget')
            last_new_widgets = new_widgets
            first = new_widgets[0]
            last_summary = f"Adicionando '{first.get('label') or first.get('type', 'widget')}'"
            _log_layout_state(last_summary, 'add_widget', working_layout)
            result_payload.update({
                'plugin_namespace': namespace,
                'action': action,
                'generated_widgets': plugin_result.get('widgets'),
                'generated_widget': plugin_result.get('widget'),
            })

    result_payload['_metrics'] = {
        't_llm_ms': t_llm_ms,
        't_plugin_ms': t_plugin_ms,
        'tokens_in': action_data.get('tokens_in', 0),
        'tokens_out': action_data.get('tokens_out', 0),
    }

    # --- Monta resposta final se houve operações com sucesso ---
    if ops_performed:
        # Operação composta (ex: remove + add) → usa "compound" como label
        final_op = ops_performed[-1] if len(ops_performed) == 1 else 'compound'

        # Auto-aprova ADD, UPDATE e operações compostas de substituição
        # Pede confirmação apenas para REMOVE e REORDER isolados (destrutivos sem compensação)
        has_remove = 'remove_widget' in ops_performed
        has_add = 'add_widget' in ops_performed
        has_compound_replace = 'change_weather_city' in ops_performed
        # Reorder, swap, change_columns e update são não-destrutivos → auto_approve
        # Só pede confirmação para remoção isolada (sem add compensatório)
        auto_approve = (
            not has_remove
            or (has_remove and has_add)
            or has_compound_replace
        )

        result_payload.update({
            'operation': final_op,
            'operation_summary': last_summary,
            'resulting_layout': {'version': '1.0', 'layout': working_layout},
            'auto_approve': auto_approve,
        })

    return result_payload
