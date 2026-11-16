"""Execução das chamadas do modelo num layout de rascunho (Branch A/B/C).

Saiu do ``chat_service`` sem mudar as regras: preflight de geometria, guarda de
remover+recriar, geração do estágio 2 (HTML/skin) com o alvo já resolvido,
validação de widgets e comandos, e o lote transacional que reverte tudo se uma
parte falhar. O que mudou:

- cada entrada do ``ops_log`` leva ``origin`` (qual chamada do modelo a gerou),
  para o laço devolver o resultado certo a cada chamada;
- falha de geometria não chama mais o LLM aqui: vira um fato para o laço;
- o gerador recebe o pedido da conversa (``request_context``), não só a última
  frase — o tema pode ter sido dito uma mensagem antes.
"""

import copy
import re
import time
import uuid
from contextvars import ContextVar
from dataclasses import dataclass, field

from command_registry import find_invalid_commands
from html_telemetry import emit_html_widget_generated, html_validations
from intent_signals import contains_fullscreen, contains_regeneration, normalize_text
from layout_grid import DEFAULT_WIDGET_SIZES, SIZE_DIMENSIONS, get_widget_size, validate_fixed_layout
from layout_ops import GridFullError, apply_layout_operation, auto_position_widget, change_weather_city, check_duplicate_in
from metrics import current_correlation_id, log_event
from nexus_context import NexusContext
from user_profile_store import get_active_profile
from widget_decisions import store_pending_widget_decision
from widget_models import validate_widget


def _tool_name_for_call(fc: dict) -> str:
    return f"{fc.get('plugin', '')}_{fc.get('action', '')}"


def _log_layout_state(
    op_summary: str,
    operation: str,
    layout: dict,
    user_profile_id: str | None = None,
) -> None:
    """Registra o estado do layout nas métricas após cada operação."""
    widgets = layout.get('widgets', [])
    log_event(
        'layout_change',
        operation=operation,
        summary=op_summary,
        columns=layout.get('columns', 2),
        widget_count=len(widgets),
        user_profile_id=user_profile_id,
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


def _latest_user_prompt(history: list[dict]) -> str | None:
    """Última mensagem do usuário no histórico — usada como descrição em apply_skin."""
    for msg in reversed(history or []):
        if msg.get('role') == 'user':
            content = msg.get('content')
            if isinstance(content, str) and content.strip():
                return content.strip()
    return None




# Tool calls cujos args carregam um BRIEFING que o estágio 2 converte em HTML.
# Usado pelo streaming para avisar a UI ("Desenhando o widget...") antes de executar.
_HTML_BRIEF_KEYS = {
    ('ai_dynamic', 'html_create'),
    ('layout', 'update_html_widget'),
    ('layout', 'apply_skin'),
}

# Briefings de skin que significam "voltar ao tema nativo" (sem gerar nada).
_SKIN_REMOVE_WORDS = {'remover', 'remove', 'nativo', 'padrão', 'padrao'}

# Resize puramente geométrico para cima não deve disparar uma segunda chamada de LLM.
# Reduções sem variante e mudanças semânticas, porém, precisam de recomposição. A
# classificação é conservadora para preservar HTML/estado sempre que isso for seguro.
_RESIZE_SIGNAL_RE = re.compile(
    r'\b(?:tela cheia|fullscreen|todo o espaco|toda a tela|ocupe?\w*|preench\w*|'
    r'aument\w*|expand\w*|maior|maximiz\w*|reduz\w*|diminu\w*|menor|compact\w*|'
    r'[1-4]\s*[x×]\s*[1-4])\b'
)
_NON_GEOMETRY_CHANGE_RE = re.compile(
    r'\b(?:cor|cores|tema|claro|escuro|fonte|texto|conteudo|botao|botoes|campo|campos|'
    r'item|itens|modulo|modulos|secao|secoes|dado|dados|visual|estilo|interacao|'
    r'funcao|funcionalidade|adic\w*|remov\w*|reorganiz\w*|redistribu\w*|detalh\w*|'
    r'exempl\w*|complet\w*|simplific\w*|resum\w*|tutorial|passo a passo)\b'
)
# No texto cru, "remova" pode autorizar a retirada de OUTRO widget como pré-requisito
# de fullscreen. O briefing do update continua tratando remoções internas como semânticas.
_SEMANTIC_RESIZE_REQUEST_RE = re.compile(
    r'\b(?:cor|cores|tema|claro|escuro|fonte|texto|conteudo|botao|botoes|campo|campos|'
    r'item|itens|modulo|modulos|secao|secoes|dado|dados|visual|estilo|interacao|'
    r'funcao|funcionalidade|adic\w*|reorganiz\w*|redistribu\w*|detalh\w*|'
    r'exempl\w*|complet\w*|simplific\w*|resum\w*|tutorial|passo a passo)\b'
)
_EXACT_RESIZE_RE = re.compile(
    r'(?:\b(?:so|somente|apenas)\b.{0,48}\b(?:redimension\w*|tamanho|aument\w*|'
    r'diminu\w*|reduz\w*)\b|\bsem (?:mudar|alterar|mexer)\b.{0,36}\b(?:visual|'
    r'conteudo|design|html|widget)\b|\bmant(?:em|enha)\b.{0,24}\b(?:igual|exatamente|'
    r'o mesmo)\b)'
)


def _fold_text(value: str) -> str:
    return normalize_text(value)


def _is_geometry_only_request(user_prompt: str | None) -> bool:
    """Reconhece pedidos conservadores de tamanho/ocupação, sem mudança semântica."""
    text = _fold_text((user_prompt or '').strip())
    return bool(
        text
        and (contains_fullscreen(text) or _RESIZE_SIGNAL_RE.search(text))
        and not contains_regeneration(text)
        and not _NON_GEOMETRY_CHANGE_RE.search(text)
    )


def _has_semantic_change_request(user_prompt: str | None) -> bool:
    """Sinais explícitos de que o usuário quer mudar mais que a geometria."""
    text = _fold_text((user_prompt or '').strip())
    return bool(contains_regeneration(text) or _SEMANTIC_RESIZE_REQUEST_RE.search(text))


def _requests_exact_resize(user_prompt: str | None) -> bool:
    """Usuário pediu explicitamente para preservar o documento e só mudar a caixa."""
    return bool(_EXACT_RESIZE_RE.search(_fold_text((user_prompt or '').strip())))


def _planned_resize_sizes(fc_list: list[dict]) -> dict[str, str]:
    """Tamanho final planejado por widget no mesmo turno."""
    return {
        widget_id: size
        for fc in fc_list
        if fc.get('plugin') == 'layout'
        and fc.get('action') == 'reorder_widget'
        and (size := fc.get('args', {}).get('size')) in SIZE_DIMENSIONS
        and (widget_id := fc.get('args', {}).get('widget_id'))
    }


def _is_constrained_resize(current_size: str, target_size: str) -> bool:
    """Redução de área ou troca de proporção sem ganho de área exige recomposição."""
    current_dims = SIZE_DIMENSIONS.get(current_size)
    target_dims = SIZE_DIMENSIONS.get(target_size)
    if not current_dims or not target_dims or current_dims == target_dims:
        return False
    current_area = current_dims[0] * current_dims[1]
    target_area = target_dims[0] * target_dims[1]
    return target_area <= current_area


def _adaptive_resize_targets(
    fc_list: list[dict],
    layout: dict | None,
    user_prompt: str | None,
) -> set[str]:
    """HTMLs que precisam de uma variante nova para caber no tamanho final."""
    if _requests_exact_resize(user_prompt):
        return set()
    widgets_by_id = {
        widget.get('id'): widget
        for widget in (layout or {}).get('widgets', [])
        if isinstance(widget, dict) and widget.get('id')
    }
    semantic_resize = _has_semantic_change_request(user_prompt)
    targets: set[str] = set()
    for widget_id, target_size in _planned_resize_sizes(fc_list).items():
        widget = widgets_by_id.get(widget_id)
        if not widget or widget.get('type') != 'html':
            continue
        current_size = get_widget_size(widget)
        variants = widget.get('_html_variants')
        has_cached_target = (
            isinstance(variants, dict)
            and isinstance(variants.get(target_size), str)
            and bool(variants[target_size].strip())
        )
        if semantic_resize or (
            _is_constrained_resize(current_size, target_size) and not has_cached_target
        ):
            targets.add(widget_id)
    return targets


def _ensure_adaptive_html_resize_calls(
    fc_list: list[dict],
    layout: dict | None,
    user_prompt: str | None,
) -> list[dict]:
    """Garante que a adaptação rode antes do resize semântico ou restritivo."""
    adaptive_targets = _adaptive_resize_targets(fc_list, layout, user_prompt)
    if not adaptive_targets:
        return fc_list

    updates_by_target = {
        fc.get('args', {}).get('widget_id'): fc
        for fc in fc_list
        if fc.get('plugin') == 'layout' and fc.get('action') == 'update_html_widget'
        and fc.get('args', {}).get('widget_id') in adaptive_targets
    }

    expanded: list[dict] = []
    emitted_updates: set[str] = set()
    for fc in fc_list:
        args = fc.get('args', {})
        widget_id = args.get('widget_id')
        is_adaptive_update = (
            fc.get('plugin') == 'layout'
            and fc.get('action') == 'update_html_widget'
            and widget_id in adaptive_targets
        )
        if is_adaptive_update:
            if widget_id not in emitted_updates:
                expanded.append(fc)
                emitted_updates.add(widget_id)
            continue

        if (
            fc.get('plugin') == 'layout'
            and fc.get('action') == 'reorder_widget'
            and widget_id in adaptive_targets
            and widget_id not in emitted_updates
        ):
            target_size = args.get('size')
            update_call = updates_by_target.get(widget_id) or {
                'plugin': 'layout',
                'action': 'update_html_widget',
                'args': {
                    'widget_id': widget_id,
                    'size': target_size,
                    'change_brief': (
                        f'Adapte a composição para o tamanho {target_size}: reorganize e '
                        'simplifique conteúdo, controles e tipografia para caber sem corte, '
                        'scroll ou escala global ilegível. Preserve finalidade, dados, '
                        'interações e o contrato do estado persistente.'
                    ),
                },
            }
            expanded.append(update_call)
            emitted_updates.add(widget_id)
        expanded.append(fc)
    return expanded


def _is_redundant_resize_html_call(
    fc: dict,
    *,
    geometry_only_request: bool,
    semantic_change_request: bool,
    planned_resize_sizes: dict[str, str],
    adaptive_resize_targets: set[str],
) -> bool:
    """Indica update_html que apenas duplicaria um resize já planejado."""
    args = fc.get('args', {})
    if (
        fc.get('plugin') != 'layout'
        or fc.get('action') != 'update_html_widget'
        or args.get('html')
        or args.get('widget_id') not in planned_resize_sizes
        or args.get('widget_id') in adaptive_resize_targets
    ):
        return False

    geometry_only_brief = _is_geometry_only_request(args.get('change_brief'))
    brief = _fold_text(str(args.get('change_brief') or ''))
    if semantic_change_request or _NON_GEOMETRY_CHANGE_RE.search(brief):
        return False
    return bool(geometry_only_request or geometry_only_brief)


def _compute_columns_override(fc_list: list[dict]) -> int | None:
    """
    Se o MESMO turno muda as colunas, o HTML deve ser projetado para o grid FINAL —
    único 'olhar pra frente' que a geração precisa (o resto vem do widget já resolvido).
    """
    return next(
        (fc['args'].get('columns') for fc in fc_list
         if fc['plugin'] == 'layout' and fc['action'] == 'change_columns' and fc['args'].get('columns')),
        None,
    )


# Estado de UM pedido do chat (o pipeline cria um por turno). Depois que uma geração
# de HTML falha, as próximas do mesmo pedido nem começam: o modelo costuma pedir de
# novo, e cada tentativa fazia a pessoa esperar mais um prazo inteiro. O aviso que a
# pessoa vê continua sendo o da falha verdadeira.
HTML_TURN_STATE: ContextVar[dict | None] = ContextVar('nexus_html_turn_state', default=None)


async def _generate_html_from_brief(
    *, request: str, brief_for_examples: str, kind: str, label: str | None,
    profile: dict | None, working_layout: dict, columns_override: int | None,
) -> tuple[str | None, dict]:
    """
    ESTÁGIO 2: chama o gerador de HTML dedicado. Retorna o HTML gerado ou None
    em falha, junto da telemetria do modelo gerador. O evento acadêmico é
    emitido só depois das validações finais do HTML.

    Roda de DENTRO do loop de execução (não numa pré-passa): por isso recebe o
    `working_layout` já mutado pelo turno — o widget-alvo de um skin/update JÁ foi
    criado e teve o `__last_added__` resolvido, então seu tipo/size/dados reais
    estão disponíveis. Isso corrige o bug em que um skin de `__last_added__` era
    gerado achando que o alvo era sempre media_player.
    """
    from llm import generate_widget_html  # lazy: evita custo/ciclo no import do módulo
    turn = HTML_TURN_STATE.get()
    if turn is not None and turn.get('html_failed'):
        log_event('html_generation_skipped', reason='earlier_failure_in_turn', kind=kind)
        skipped: dict = {'model': None, 'skipped_after_failure': True}
        if turn.get('failure_message'):
            skipped['failure_message'] = turn['failure_message']
        return None, skipped
    html, tele = await generate_widget_html(
        request, current_layout=working_layout, user_profile=profile,
        columns_override=columns_override, brief_for_examples=brief_for_examples,
    )
    if not html and turn is not None:
        turn['html_failed'] = True
        turn['failure_message'] = tele.get('failure_message')
    return html or None, tele


def _build_create_request(user_msg: str, args: dict) -> str:
    return (
        f"PEDIDO ORIGINAL DO USUÁRIO:\n{user_msg}\n\n"
        f"BRIEFING DO WIDGET:\n{(args.get('brief') or '').strip()}\n\n"
        f"size: {args.get('size', 'large')} | intent: {args.get('intent', 'standard')}\n"
        "Responda SOMENTE com o HTML completo do widget."
    )


def _build_update_request(user_msg: str, brief: str, target: dict, size: str) -> str:
    current_html = target.get('_dynamic_html') or target.get('html') or ''
    description = target.get('_dynamic_description') or ''
    return (
        f"PEDIDO ORIGINAL DO USUÁRIO:\n{user_msg}\n\n"
        f"MUDANÇAS PEDIDAS:\n{brief or 'Regenere o widget aplicando o pedido do usuário.'}\n\n"
        f"DESCRIÇÃO ORIGINAL DO WIDGET:\n{description}\n\n"
        f"size: {size}\n\n"
        f"HTML ATUAL DO WIDGET:\n{current_html}\n\n"
        "Regenere o HTML COMPLETO aplicando as mudanças e preservando o que não foi "
        "pedido para mudar. Preserve também o contrato existente de configuração e "
        "estado persistente (chaves, versão e significados), para que o mesmo _config/"
        "_state continue válido entre versões de tamanho. Responda SOMENTE com o HTML."
    )


def _build_skin_request(user_msg: str, brief: str, target: dict) -> str:
    wtype = target.get('type') or 'media_player'
    channel = 'nexus_media' if wtype == 'media_player' else 'nexus_sysmon'
    current_html = str(target.get('_skin_html') or '')
    original_brief = str(target.get('_skin_source_prompt') or '')
    previous_skin_context = (
        f"\nSKIN ATUAL (edite de forma incremental; preserve o que não foi pedido):\n{current_html}\n\n"
        f"BRIEFING/ORIGEM ANTERIOR:\n{original_brief or 'não registrado'}\n"
        if current_html else ''
    )
    return (
        f"PEDIDO ORIGINAL DO USUÁRIO:\n{user_msg}\n\n"
        f"Crie um SKIN (tema visual) para um widget {wtype} — siga a seção SKINS do "
        f"guia: receba os dados reais via postMessage '{channel}' e monte o visual "
        "sobre eles.\n\n"
        f"BRIEFING DO TEMA:\n{brief}\n\n"
        f"size do widget: {target.get('size') or 'large'}\n"
        f"{previous_skin_context}"
        "Responda SOMENTE com o HTML completo do skin."
    )




_PREFLIGHT_WIDGET_TYPES = {
    'timer': 'timer',
    'pomodoro': 'pomodoro',
    'system_stats': 'system_monitor',
    'http_monitor': 'stat',
    'weather': 'weather',
    'controls': 'button_grid',
    'reminder': 'reminder',
    'media': 'media_player',
    'ai_dynamic': 'html',
    'clock': 'clock',
    'stopwatch': 'stopwatch',
    'battery': 'battery',
}

# Estas tools alteram estado fora do layout e não oferecem compensação confiável.
# Misturá-las a um lote "transacional" criaria uma falsa promessa de rollback.
_NON_REVERSIBLE_NAMESPACES = frozenset({'app', 'system'})

# Tipos nativos com identidade 1:1 — remover e recriar o mesmo tipo no turno é
# sempre o anti-padrão "remove + cria de novo" (mover usa reorder_widget).
# 'html' e 'stat' ficam de fora de propósito: são composições genéricas, e
# remover-uma-criar-outra no mesmo turno pode ser troca legítima de conteúdo.
_REMOVE_RECREATE_GUARDED_TYPES = frozenset({
    'timer', 'pomodoro', 'system_monitor', 'weather', 'button_grid',
    'reminder', 'media_player', 'clock', 'stopwatch', 'battery',
})

# Tool de criação → tipo de widget que ela produz (só tipos nativos guardados).
_CREATION_TOOL_TO_GUARDED_TYPE = {
    'timer_create': 'timer',
    'pomodoro_create': 'pomodoro',
    'stopwatch_create': 'stopwatch',
    'clock_create': 'clock',
    'reminder_create': 'reminder',
    'weather_get': 'weather',
    'system_stats_get': 'system_monitor',
    'battery_get': 'battery',
    'media_create': 'media_player',
    'controls_deck_create': 'button_grid',
}



def _split_remove_recreate_calls(
    fc_list: list[dict],
    working_layout: dict | None,
) -> tuple[list[dict], list[tuple[dict, str, dict]]]:
    """Separa criações que recriam um tipo removido no mesmo turno.

    A remoção pedida é mantida; só a recriação é barrada — remover e recriar
    perde posição e estado, e o prompt já proíbe ("mover usa reorder", "nunca
    recrie"). Retorna (mantidas, barradas) com (call, tipo, widget removido).
    """
    removed: dict[str, dict] = {}
    for fc in fc_list:
        if _tool_name_for_call(fc) != 'layout_remove_widget':
            continue
        widget_id = str((fc.get('args') or {}).get('widget_id') or '')
        for widget in (working_layout or {}).get('widgets', []) or []:
            if isinstance(widget, dict) and str(widget.get('id')) == widget_id:
                if widget.get('type') in _REMOVE_RECREATE_GUARDED_TYPES:
                    removed.setdefault(str(widget.get('type')), widget)
    if not removed:
        return list(fc_list), []
    kept: list[dict] = []
    skipped: list[tuple[dict, str, dict]] = []
    for fc in fc_list:
        created_type = _CREATION_TOOL_TO_GUARDED_TYPE.get(_tool_name_for_call(fc))
        if created_type and created_type in removed:
            skipped.append((fc, created_type, removed[created_type]))
        else:
            kept.append(fc)
    return kept, skipped


def _preflight_geometry(
    fc_list: list[dict],
    ctx: NexusContext,
    layout: dict,
) -> str | None:
    """Simula a geometria completa antes de plugins e geração HTML caros."""
    simulated = copy.deepcopy(layout)
    last_added_id: str | None = None
    create_index = 0
    geometry_touched = False

    for fc in fc_list:
        namespace = fc.get('plugin')
        action = fc.get('action')
        args = copy.deepcopy(fc.get('args') or {})

        if namespace == 'layout':
            if args.get('widget_id') == '__last_added__':
                if not last_added_id:
                    return 'O plano tenta reposicionar um widget antes de criá-lo.'
                args['widget_id'] = last_added_id
            for key in ('widget_id_a', 'widget_id_b'):
                if args.get(key) == '__last_added__':
                    if not last_added_id:
                        return 'O plano tenta trocar um widget antes de criá-lo.'
                    args[key] = last_added_id

            if action == 'update_html_widget' and args.get('size') in SIZE_DIMENSIONS:
                geometry_touched = True
                operation = apply_layout_operation(
                    'reorder_widget',
                    {'widget_id': args.get('widget_id'), 'size': args['size']},
                    layout=simulated,
                )
            elif action in {'remove_widget', 'reorder_widget', 'change_columns', 'swap_widgets'}:
                geometry_touched = True
                operation = apply_layout_operation(action, args, layout=simulated)
            else:
                continue
            if operation.get('status') == 'error':
                return str(operation.get('message') or 'Plano de layout inválido.')
            simulated = operation['resulting_layout']['layout']
            continue

        widget_type = _PREFLIGHT_WIDGET_TYPES.get(str(namespace))
        if not widget_type or action not in {'create', 'get', 'html_create'}:
            continue
        if check_duplicate_in(str(namespace), simulated, ctx):
            continue

        geometry_touched = True
        create_index += 1
        last_added_id = f'__preflight_{create_index}__'
        size = args.get('size')
        if args.get('intent') == 'immersive':
            size = 'screen'
        if size not in SIZE_DIMENSIONS:
            size = DEFAULT_WIDGET_SIZES.get(widget_type, 'small')
        placeholder = {
            'id': last_added_id,
            'type': widget_type,
            'label': str(args.get('label') or widget_type),
            'size': size,
            '_source_plugin': namespace,
        }
        try:
            auto_position_widget(placeholder, simulated)
        except GridFullError as exc:
            return str(exc)
        simulated['widgets'] = simulated.get('widgets', []) + [placeholder]

    return validate_fixed_layout(simulated) if geometry_touched else None


@dataclass
class _FunctionCallResult:
    """Resultado acumulado da execução do loop de function calls."""
    working_layout: dict
    ops_performed: list[str] = field(default_factory=list)
    last_summary: str | None = None
    ops_log: list[dict] = field(default_factory=list)
    t_plugin_ms: int = 0
    t_generation_ms: int = 0
    text_additions: list[str] = field(default_factory=list)  # warnings/erros do loop
    extra_payload: dict = field(default_factory=dict)        # plugin_namespace, generated_widget, etc.
    changed_widget_ids: list[str] = field(default_factory=list)  # widgets afetados por ops de layout (dedup, ordem preservada)
    all_new_widgets: list = field(default_factory=list)  # TODOS os widgets criados no turno (não só o último — turno composto)
    plugin_namespaces: set[str] = field(default_factory=set)  # todos os plugins que efetivamente adicionaram widgets
    generation_models: set[str] = field(default_factory=set)  # modelos usados no estágio 2 HTML/skin
    telemetry_candidate_ids: list[str] = field(default_factory=list)
    geometry_blocked: bool = False  # preflight de geometria rejeitou o lote (sem operações)


def _risk_plugin_namespace(result: _FunctionCallResult) -> str | None:
    """Preserva o maior risco do lote, independentemente da ordem das chamadas."""
    if 'ai_dynamic' in result.plugin_namespaces:
        return 'ai_dynamic'
    return result.extra_payload.get('plugin_namespace')


async def _attach_pending_widget_decision(
    result_payload: dict,
    *,
    ctx: NexusContext,
    exec_result: _FunctionCallResult,
    expected_layout_signature: str,
    auto_approve: bool | None,
    risk_level: str | None,
    route: str,
) -> None:
    """Emite ao desktop apenas o id opaco de uma proposta server-authoritative."""
    if auto_approve is not False or not risk_level:
        return

    widgets_by_id = {
        str(widget.get('id')): widget
        for widget in exec_result.working_layout.get('widgets', [])
        if widget.get('id')
    }
    target_ids = {
        str(widget.get('id'))
        for widget in exec_result.all_new_widgets
        if widget.get('id')
    } | set(exec_result.changed_widget_ids)
    widget_types = sorted({
        str(widgets_by_id[widget_id].get('type'))
        for widget_id in target_ids
        if widget_id in widgets_by_id and widgets_by_id[widget_id].get('type')
    })
    proposal_id = await store_pending_widget_decision(
        ctx,
        layout=exec_result.working_layout,
        expected_layout_signature=expected_layout_signature,
        route=route,
        widget_types=widget_types,
        plugin_namespaces=sorted(exec_result.plugin_namespaces),
        requested_operations=exec_result.ops_performed,
        risk_level=risk_level,
        candidate_ids=exec_result.telemetry_candidate_ids,
        correlation_id=str(current_correlation_id() or uuid.uuid4()),
    )
    result_payload['proposal_id'] = proposal_id




async def _execute_function_calls(
    fc_list: list[dict],
    ctx: NexusContext,
    working_layout: dict,
    user_profile_id: str | None = None,
    user_prompt: str | None = None,
    *,
    request_context: str | None = None,
) -> _FunctionCallResult:
    """
    Itera sobre todos os function calls retornados pelo LLM e executa cada um.

    Suporta três branches:
      A) Meta-tools de layout (layout_*) — incluindo resolução do token __last_added__
         e a geração de HTML/skin do estágio 2 (update_html_widget / apply_skin)
      B) Verificação de duplicata para namespaces singleton
      C) Execução de plugin (ADD novo widget) — incl. geração do HTML (ai_dynamic)

    A geração de HTML (estágio 2) roda AQUI, não numa pré-passa: assim o
    __last_added__ já está resolvido e o widget-alvo existe em working_layout,
    então tipo/size/dados corretos vão para o gerador.

    Retorna _FunctionCallResult com o estado acumulado de todas as operações.
    """
    original_layout = copy.deepcopy(working_layout)
    result = _FunctionCallResult(working_layout=working_layout)
    last_new_widgets: list = []
    failed_adaptive_updates: set[str] = set()
    pending_layout_events: list[tuple[str, str, dict]] = []

    profile = get_active_profile(ctx.user_profile_state)
    user_msg = (user_prompt or '').strip()
    # O gerador do estágio 2 não vê a conversa: recebe o pedido inteiro.
    request_msg = (request_context or '').strip() or user_msg
    fc_list = _ensure_adaptive_html_resize_calls(fc_list, result.working_layout, user_msg)
    columns_override = _compute_columns_override(fc_list)
    geometry_only_request = _is_geometry_only_request(user_msg)
    semantic_change_request = _has_semantic_change_request(user_msg)
    planned_resize_sizes = _planned_resize_sizes(fc_list)
    adaptive_resize_targets = _adaptive_resize_targets(
        fc_list,
        result.working_layout,
        user_msg,
    )

    def _find_in_working(widget_id: str | None) -> dict:
        """Widget pelo id no layout que reflete o estado do turno (inclui recém-criados)."""
        for w in result.working_layout.get('widgets', []):
            if w.get('id') == widget_id:
                return w
        return {}

    current_origin: int | None = None

    def _ops_log_entry(action, args, status, summary=None, error=None):
        return {
            'origin': current_origin,
            'action': action,
            'args': args,
            'status': status,
            'summary': summary,
            'error': error,
            'widget_count_after': len(result.working_layout.get('widgets', [])),
            'columns_after': result.working_layout.get('columns', 2),
        }

    non_reversible_tools = [
        _tool_name_for_call(fc)
        for fc in fc_list
        if fc.get('plugin') in _NON_REVERSIBLE_NAMESPACES
    ]
    has_layout_changes = any(
        fc.get('plugin') == 'layout' or fc.get('plugin') in _PREFLIGHT_WIDGET_TYPES
        for fc in fc_list
    )
    if len(fc_list) > 1 and non_reversible_tools and has_layout_changes:
        tools = ', '.join(non_reversible_tools)
        message = (
            'Plano não executado: ações externas sem rollback '
            f'({tools}) devem ser solicitadas em um turno separado das alterações do painel.'
        )
        result.text_additions.append(message)
        result.ops_log.append(_ops_log_entry(
            'transaction_preflight', {}, 'error', error=message,
        ))
        log_event(
            'tool_execution_failed',
            stage='transaction_preflight',
            error='non_reversible_tool_in_layout_transaction',
            tools=non_reversible_tools,
        )
        return result

    # Guarda remove+recria: o modelo às vezes remove um widget e cria outro do
    # MESMO tipo no turno (perde posição/estado). A remoção pedida é executada;
    # só a recriação é barrada, com explicação — o laço devolve isso ao modelo.
    fc_list, recreate_skipped = _split_remove_recreate_calls(fc_list, result.working_layout)
    if recreate_skipped:
        labels = sorted({
            str(removed_widget.get('label') or widget_type)
            for _, widget_type, removed_widget in recreate_skipped
        })
        listed = ', '.join(f"'{label}'" for label in labels)
        result.text_additions.append(
            f"Não criei outro {listed} igual no mesmo turno: remover e recriar "
            'perde a posição e o estado do cartão. Se a ideia era mover, peça '
            'para mover; se quiser o cartão de volta, é só pedir.'
        )
        for skipped_fc, widget_type, removed_widget in recreate_skipped:
            current_origin = skipped_fc.get('_origin')
            skipped_tool = _tool_name_for_call(skipped_fc)
            skip_entry = _ops_log_entry(
                skipped_tool, skipped_fc.get('args') or {}, 'skipped',
                summary=(
                    f"recriação de '{removed_widget.get('label') or widget_type}' "
                    'barrada após remoção do mesmo tipo no turno'
                ),
            )
            # Skip deliberado da guarda: a remoção pedida é a operação válida
            # do turno, então não pode reverter o lote transacional.
            skip_entry['benign_skip'] = True
            result.ops_log.append(skip_entry)
            log_event(
                'tool_execution_skipped',
                reason='remove_recreate_same_turn',
                tool=skipped_tool,
                widget_type=widget_type,
            )

    preflight_error = _preflight_geometry(fc_list, ctx, result.working_layout)
    if preflight_error:
        result.geometry_blocked = True
        fallback = (
            'Não consegui adicionar ou redimensionar esse cartão porque ele não cabe '
            'no espaço livre do painel. Remova ou troque um cartão existente e peça '
            'novamente — posso ajudar a escolher a menor mudança necessária.'
        )
        result.text_additions.append(fallback)
        result.ops_log.append(_ops_log_entry(
            'geometry_preflight', {}, 'error', error=preflight_error,
        ))
        log_event(
            'tool_execution_failed',
            stage='geometry_preflight',
            error=preflight_error,
            tool_count=len(fc_list),
        )
        return result

    transactional = len(fc_list) > 1 and all(
        fc.get('plugin') in _PREFLIGHT_WIDGET_TYPES or fc.get('plugin') == 'layout'
        for fc in fc_list
    )

    for fc_data in fc_list:
        current_origin = fc_data.get('_origin')
        namespace = fc_data['plugin']
        action = fc_data['action']
        args = fc_data['args']
        html_event: dict | None = None

        # --- Branch A: meta-tools de layout ---
        if namespace == 'layout':
            # Resolve token especial __last_added__ para o ID do widget recém-criado.
            # Suportado em reorder_widget, swap_widgets, update_widget e update_html_widget.
            if action in ('reorder_widget', 'swap_widgets', 'update_widget', 'update_html_widget', 'apply_skin'):
                needs_last = (
                    (action in ('reorder_widget', 'update_widget', 'update_html_widget', 'apply_skin') and args.get('widget_id') == '__last_added__')
                    or (action == 'swap_widgets' and args.get('widget_id_a') == '__last_added__')
                    or (action == 'swap_widgets' and args.get('widget_id_b') == '__last_added__')
                )
                if needs_last:
                    if last_new_widgets:
                        last_id = last_new_widgets[-1]['id']
                        if action in ('reorder_widget', 'update_widget', 'update_html_widget', 'apply_skin'):
                            args = {**args, 'widget_id': last_id}
                        else:
                            args = {
                                **args,
                                'widget_id_a': last_id if args.get('widget_id_a') == '__last_added__' else args['widget_id_a'],
                                'widget_id_b': last_id if args.get('widget_id_b') == '__last_added__' else args['widget_id_b'],
                            }
                    else:
                        result.text_additions.append('Nenhum widget foi adicionado para reposicionar.')
                        result.ops_log.append(_ops_log_entry(
                            action, args, 'skipped',
                            summary='__last_added__ sem widget anterior',
                        ))
                        continue

            if (
                action == 'reorder_widget'
                and args.get('widget_id') in failed_adaptive_updates
            ):
                result.ops_log.append(_ops_log_entry(
                    action,
                    args,
                    'skipped',
                    summary='resize cancelado porque a adaptação HTML falhou',
                ))
                continue

            # --- Estágio 2 (layout): gera HTML/skin do briefing com o widget-alvo
            # JÁ resolvido em working_layout — tipo/size/dados corretos vão ao gerador. ---
            if action == 'update_html_widget' and not args.get('html'):
                if _is_redundant_resize_html_call(
                    fc_data,
                    geometry_only_request=geometry_only_request,
                    semantic_change_request=semantic_change_request,
                    planned_resize_sizes=planned_resize_sizes,
                    adaptive_resize_targets=adaptive_resize_targets,
                ):
                    result.ops_log.append(_ops_log_entry(
                        action,
                        args,
                        'skipped',
                        summary='regeneração HTML redundante suprimida após resize puro',
                    ))
                    log_event(
                        'html_generation_skipped',
                        reason='geometry_only_resize',
                        widget_id=args.get('widget_id'),
                    )
                    continue
                brief = (args.get('change_brief') or '').strip()
                target = _find_in_working(args.get('widget_id'))
                planned_size = planned_resize_sizes.get(args.get('widget_id'))
                size = args.get('size') or planned_size or target.get('size') or 'large'
                _generation_start = time.perf_counter()
                html, generation_telemetry = await _generate_html_from_brief(
                    request=_build_update_request(request_msg, brief, target, size),
                    brief_for_examples=f"{user_msg} {brief} {target.get('_dynamic_description') or ''}",
                    kind='update', label=target.get('label'),
                    profile=profile, working_layout=result.working_layout,
                    columns_override=columns_override,
                )
                if generation_telemetry.get('model'):
                    result.generation_models.add(str(generation_telemetry['model']))
                result.t_generation_ms += int((time.perf_counter() - _generation_start) * 1000)
                if not html:
                    result.text_additions.append(generation_telemetry.get('failure_message') or 'Não consegui regenerar o widget agora. Tente de novo em instantes.')
                    result.ops_log.append(_ops_log_entry(action, args, 'error', error='geração de HTML falhou'))
                    if args.get('widget_id') in adaptive_resize_targets:
                        failed_adaptive_updates.add(args['widget_id'])
                    continue
                html_event = {
                    'candidate_id': uuid.uuid4(),
                    'route': 'update',
                    'widget_type': str(target.get('type') or 'html'),
                    'html': html,
                    'generation': generation_telemetry,
                }
                args = {k: v for k, v in args.items() if k != 'change_brief'}
                args = {**args, 'html': html}
                if planned_size:
                    # O HTML é projetado para a geometria FINAL mesmo quando o
                    # reorder vem depois (ou antes) na lista do modelo.
                    args = {
                        **args,
                        'size': planned_size,
                        '_preserve_variants': True,
                    }

            elif action == 'apply_skin' and 'skin_html' not in args:
                brief = (args.get('skin_brief') or '').strip()
                args = {k: v for k, v in args.items() if k != 'skin_brief'}
                if not brief or brief.lower() in _SKIN_REMOVE_WORDS:
                    args = {**args, 'skin_html': ''}  # string vazia = volta ao tema nativo
                else:
                    target = _find_in_working(args.get('widget_id'))
                    _generation_start = time.perf_counter()
                    html, generation_telemetry = await _generate_html_from_brief(
                        request=_build_skin_request(request_msg, brief, target),
                        brief_for_examples=f"{user_msg} {brief}",
                        kind='skin', label=target.get('label'),
                        profile=profile, working_layout=result.working_layout,
                        columns_override=columns_override,
                    )
                    if generation_telemetry.get('model'):
                        result.generation_models.add(str(generation_telemetry['model']))
                    result.t_generation_ms += int((time.perf_counter() - _generation_start) * 1000)
                    if not html:
                        result.text_additions.append(
                            generation_telemetry.get('failure_message')
                            or 'Não consegui desenhar o tema agora. Tente de novo em instantes.'
                        )
                        result.ops_log.append(_ops_log_entry(action, args, 'error', error='geração de skin falhou'))
                        continue
                    html_event = {
                        'candidate_id': uuid.uuid4(),
                        'route': 'skin',
                        'widget_type': str(target.get('type') or 'unknown'),
                        'html': html,
                        'generation': generation_telemetry,
                    }
                    args = {**args, 'skin_html': html}

            # Tool payload direto não vem do estágio 2, mas ainda é HTML efêmero
            # e precisa aparecer sem inventar modelo, tokens ou sandbox.
            if action == 'update_html_widget' and args.get('html') and html_event is None:
                target = _find_in_working(args.get('widget_id'))
                html_event = {
                    'candidate_id': uuid.uuid4(),
                    'route': 'update',
                    'widget_type': str(target.get('type') or 'html'),
                    'html': str(args['html']),
                    'generation': None,
                }
            if action == 'apply_skin' and args.get('skin_html') and html_event is None:
                target = _find_in_working(args.get('widget_id'))
                html_event = {
                    'candidate_id': uuid.uuid4(),
                    'route': 'skin',
                    'widget_type': str(target.get('type') or 'unknown'),
                    'html': str(args['skin_html']),
                    'generation': None,
                }

            # Carimba a última prompt do usuário em apply_skin (vira description
            # se a skin for salva depois). Server-side: independe do LLM.
            if action == 'apply_skin' and args.get('skin_html') and user_prompt and 'source_prompt' not in args:
                args = {**args, 'source_prompt': user_prompt}

            # change_weather_city é assíncrono (chama o plugin internamente)
            if action == 'change_weather_city':
                op_result = await change_weather_city(args, layout=result.working_layout, plugins=ctx.plugins)
            else:
                op_result = apply_layout_operation(action, args, layout=result.working_layout)

            emitted_html_candidate_id: str | None = None
            if html_event is not None:
                _, _, validations = html_validations(html_event['html'])
                emitted = emit_html_widget_generated(
                    html=html_event['html'],
                    route=html_event['route'],
                    widget_type=html_event['widget_type'],
                    generation=html_event['generation'],
                    validations=validations,
                    candidate_id=html_event['candidate_id'],
                )
                emitted_html_candidate_id = str(emitted)

            if op_result['status'] == 'error':
                result.text_additions.append(f"{op_result['message']}")
                result.ops_log.append(_ops_log_entry(action, args, 'error', error=op_result.get('message')))
                log_event(
                    'tool_execution_failed',
                    stage='layout_operation',
                    tool=f'layout_{action}',
                    error=op_result.get('message'),
                )
                if action == 'update_html_widget' and args.get('widget_id') in adaptive_resize_targets:
                    failed_adaptive_updates.add(args['widget_id'])
            else:
                new_layout = op_result['resulting_layout']['layout']

                # Validação de fronteira também nas EDIÇÕES, não só na criação.
                # update_widget é JSON Patch genérico — sem isto, um patch podia inserir
                # botões com command/args soltos (sem o wrapper `action`) num button_grid
                # já existente, sem passar por ControlsPlugin.execute() nenhuma vez. O
                # device então tentava apertar um botão sem action → payload vazio →
                # button_press crashava no servidor.
                bad_cmds: list[str] = []
                if action == 'update_widget':
                    target_id = args.get('widget_id')
                    target = next((w for w in new_layout.get('widgets', []) if w.get('id') == target_id), None)
                    if target:
                        bad_cmds = find_invalid_commands(target)

                if bad_cmds:
                    msg = f"Patch rejeitado — botão(ões) com comando inválido/ausente: {', '.join(bad_cmds)}."
                    result.text_additions.append(f"{msg}")
                    result.ops_log.append(_ops_log_entry(action, args, 'error', error=msg))
                else:
                    result.working_layout = new_layout
                    if emitted_html_candidate_id:
                        result.telemetry_candidate_ids.append(emitted_html_candidate_id)
                    result.ops_performed.append(action)
                    result.last_summary = op_result['summary']
                    pending_layout_events.append((
                        op_result['summary'], action, copy.deepcopy(result.working_layout),
                    ))
                    result.ops_log.append(_ops_log_entry(action, args, 'ok', summary=op_result.get('summary')))
                    for wid in op_result.get('changed_widget_ids') or []:
                        if wid not in result.changed_widget_ids:
                            result.changed_widget_ids.append(wid)
            continue

        # --- Branch B: verificação de duplicata para ADD ---
        if check_duplicate_in(namespace, result.working_layout, ctx):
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
            ctx.logger.warning('Plugin %s not found — skipping.', namespace)
            result.ops_log.append(_ops_log_entry(
                f'{namespace}.{action}', args, 'skipped',
                summary=f'plugin {namespace!r} não encontrado',
            ))
            log_event(
                'tool_execution_failed',
                stage='plugin_lookup',
                tool=f'{namespace}_{action}',
                error='plugin_not_loaded',
            )
            continue

        # Estágio 2 (ai_dynamic): gera o HTML do briefing antes de executar o plugin,
        # que espera args['html']. Falha de geração = tool descartada + aviso honesto.
        if namespace == 'ai_dynamic' and action == 'html_create' and not args.get('html'):
            brief = (args.get('brief') or '').strip()
            if not brief:
                result.text_additions.append('Não recebi a descrição do widget — pode pedir de novo?')
                result.ops_log.append(_ops_log_entry(f'{namespace}.{action}', args, 'skipped', summary='brief vazio'))
                continue
            _generation_start = time.perf_counter()
            html, generation_telemetry = await _generate_html_from_brief(
                request=_build_create_request(request_msg, args),
                brief_for_examples=f"{user_msg} {brief}",
                kind='create', label=args.get('label'),
                profile=profile, working_layout=result.working_layout,
                columns_override=columns_override,
            )
            if generation_telemetry.get('model'):
                result.generation_models.add(str(generation_telemetry['model']))
            result.t_generation_ms += int((time.perf_counter() - _generation_start) * 1000)
            if not html:
                result.text_additions.append(generation_telemetry.get('failure_message') or 'Não consegui desenhar o widget agora. Tente de novo em instantes.')
                result.ops_log.append(_ops_log_entry(f'{namespace}.{action}', args, 'error', error='geração de HTML falhou'))
                continue
            args = {
                **args,
                'html': html,
                '_telemetry_generation': generation_telemetry,
                '_telemetry_route': 'create',
                '_telemetry_candidate_id': str(uuid.uuid4()),
            }

        _t0 = time.perf_counter()
        plugin_result = await ctx.plugins[namespace].execute(action, args)
        result.t_plugin_ms += int((time.perf_counter() - _t0) * 1000)

        if plugin_result.get('status') == 'error':
            error_msg = plugin_result.get('message', 'Plugin execution failed.')
            ctx.logger.warning('Plugin %s returned error: %s', namespace, error_msg)
            result.text_additions.append(f'{error_msg}')
            result.ops_log.append(_ops_log_entry(f'{namespace}.{action}', args, 'error', error=error_msg))
            log_event(
                'tool_execution_failed',
                stage='plugin_execution',
                tool=f'{namespace}_{action}',
                error=error_msg,
            )
            continue

        # Aviso não-fatal do plugin (ex: HTML com comandos mortos) — surfaça ao usuário.
        if plugin_result.get('warning'):
            result.text_additions.append(f"{plugin_result['warning']}")

        new_widgets = plugin_result.get('widgets') or (
            [plugin_result['widget']] if plugin_result.get('widget') else []
        )
        # Ações globais (ex: system.webhook, system.macro, app.open) não criam
        # widget. Sem propagar a mensagem de sucesso, uma chamada de ferramenta
        # sem texto do LLM deixa o chat visualmente vazio.
        if plugin_result.get('message') and not new_widgets:
            result.text_additions.append(str(plugin_result['message']))
        if new_widgets:
            # Valida estrutura mínima antes de adicionar ao layout.
            # Captura erros de plugin (ex: 'id' ou 'type' ausentes) com contexto claro
            # em vez de um KeyError genérico em algum ponto distante do código.
            valid_widgets = []
            for w in new_widgets:
                try:
                    validate_widget(w, origin=f'{namespace}.{action}')
                except ValueError:
                    ctx.logger.exception('validate_widget falhou')
                    result.text_additions.append(f'Plugin {namespace} retornou widget inválido.')
                    continue
                # Validação de fronteira: botões não podem apontar para comandos inexistentes
                # (defesa em profundidade — o plugin controls já valida, mas qualquer
                # caminho que produza widgets com ação passa por aqui).
                bad_cmds = find_invalid_commands(w)
                if bad_cmds:
                    ctx.logger.warning(
                        'Widget com comandos inexistentes %s — descartado (%s.%s)',
                        bad_cmds, namespace, action,
                    )
                    result.text_additions.append(
                        f"Botões ignorados: comandos inexistentes {', '.join(bad_cmds)}."
                    )
                    continue
                valid_widgets.append(w)
            new_widgets = valid_widgets

        if new_widgets:
            # Grade fixa de 4 linhas (800×480, sem scroll): widget que não cabe é
            # descartado com aviso honesto — o LLM/usuário decide o que remover.
            placed_widgets = []
            for w in new_widgets:
                try:
                    auto_position_widget(w, result.working_layout)
                except GridFullError as exc:
                    ctx.logger.warning('Grade cheia — widget descartado (%s.%s): %s', namespace, action, exc)
                    result.ops_log.append(_ops_log_entry(
                        f'{namespace}.{action}', args, 'error', error=str(exc),
                    ))
                    log_event(
                        'tool_execution_failed',
                        stage='widget_placement',
                        tool=f'{namespace}_{action}',
                        error=str(exc),
                    )
                    if not any('grade está cheia' in t for t in result.text_additions):
                        cols = result.working_layout.get('columns', 2)
                        result.text_additions.append(
                            f'A grade está cheia ({cols} colunas × 4 linhas) e o novo widget '
                            'não coube. Remova ou diminua um widget para abrir espaço.'
                        )
                    continue
                result.working_layout['widgets'] = result.working_layout.get('widgets', []) + [w]
                placed_widgets.append(w)
            new_widgets = placed_widgets

        if new_widgets:
            result.ops_performed.append('add_widget')
            for candidate_id in plugin_result.get('telemetry_candidate_ids') or []:
                if candidate_id not in result.telemetry_candidate_ids:
                    result.telemetry_candidate_ids.append(candidate_id)
            result.plugin_namespaces.add(namespace)
            last_new_widgets = new_widgets
            first = new_widgets[0]
            result.last_summary = f"Adicionando '{first.get('label') or first.get('type', 'widget')}'"
            pending_layout_events.append((
                result.last_summary, 'add_widget', copy.deepcopy(result.working_layout),
            ))
            result.ops_log.append(_ops_log_entry(
                f'{namespace}.{action}', args, 'ok', summary=result.last_summary,
            ))
            result.all_new_widgets.extend(new_widgets)
            result.extra_payload.update({
                'plugin_namespace': namespace,
                'action': action,
                'generated_widgets': plugin_result.get('widgets'),
                'generated_widget': plugin_result.get('widget'),
            })

    benign_skips = {'regeneração HTML redundante suprimida após resize puro'}
    fatal_execution_issue = any(
        entry.get('status') == 'error'
        or (
            entry.get('status') == 'skipped'
            and not entry.get('benign_skip')
            and entry.get('summary') not in benign_skips
            and not str(entry.get('summary') or '').startswith('duplicate:')
        )
        for entry in result.ops_log
    )
    if transactional and fatal_execution_issue:
        result.working_layout = original_layout
        result.ops_performed.clear()
        result.last_summary = None
        result.extra_payload.clear()
        result.changed_widget_ids.clear()
        result.all_new_widgets.clear()
        result.plugin_namespaces.clear()
        result.telemetry_candidate_ids.clear()
        result.text_additions.append(
            'O lote de alterações de layout falhou e foi revertido por inteiro; '
            'o painel anterior foi preservado.'
        )
        result.ops_log.append(_ops_log_entry(
            'layout_transaction', {}, 'rolled_back',
            summary='todas as alterações do turno foram revertidas',
        ))
        pending_layout_events.clear()
        log_event(
            'layout_transaction_rollback',
            tool_count=len(fc_list),
            reason='compound_execution_failed',
        )
    else:
        for summary, operation_name, event_layout in pending_layout_events:
            _log_layout_state(
                summary,
                operation_name,
                event_layout,
                user_profile_id,
            )

    finalize_result(result)
    return result


def finalize_result(result: _FunctionCallResult) -> None:
    """Ajusta o payload ao estado FINAL do rascunho (depois de reorders e rodadas)."""
    # As operações seguintes podem ter redimensionado/movido um widget recém-criado.
    # O payload de feedback deve apontar para o estado FINAL, não para o objeto que o
    # plugin devolveu antes do reorder.
    had_new_widgets = bool(result.all_new_widgets)
    if had_new_widgets:
        final_by_id = {
            widget.get('id'): widget
            for widget in result.working_layout.get('widgets', [])
        }
        result.all_new_widgets = [
            copy.deepcopy(final_by_id[widget.get('id')])
            for widget in result.all_new_widgets
            if widget.get('id') in final_by_id
        ]

    # Turno composto (2+ widgets criados em chamadas separadas, ex: "adicione mídia,
    # monitor e clima"): sem isto, extra_payload/last_summary só carregavam o ÚLTIMO
    # widget criado (sobrescrito a cada iteração acima) — o layout salvo tinha todos,
    # mas o chat só mostrava/resumia o último, e ainda duplicava a bolha (ver
    # useChatService.processCompletePayload, que empurra uma mensagem pro
    # generated_widget/summary do último E outra pro operation_summary do último).
    if len(result.all_new_widgets) > 1:
        labels = [w.get('label') or w.get('type', 'widget') for w in result.all_new_widgets]
        result.last_summary = f"Adicionando {len(labels)} widgets: {', '.join(labels)}"
        result.extra_payload['generated_widgets'] = result.all_new_widgets
        result.extra_payload.pop('generated_widget', None)
    elif result.all_new_widgets:
        final_widget = result.all_new_widgets[0]
        if result.extra_payload.get('generated_widgets') is not None:
            result.extra_payload['generated_widgets'] = [final_widget]
        else:
            result.extra_payload['generated_widget'] = final_widget
    elif had_new_widgets:
        result.extra_payload.pop('generated_widget', None)
        result.extra_payload.pop('generated_widgets', None)

    if result.changed_widget_ids:
        result.extra_payload['changed_widget_ids'] = result.changed_widget_ids


def merge_results(acc: _FunctionCallResult | None, new: _FunctionCallResult) -> _FunctionCallResult:
    """Junta as rodadas do laço num resultado só (o rascunho é o da última)."""
    if acc is None:
        return new
    acc.working_layout = new.working_layout
    acc.ops_performed.extend(new.ops_performed)
    acc.last_summary = new.last_summary or acc.last_summary
    acc.ops_log.extend(new.ops_log)
    acc.t_plugin_ms += new.t_plugin_ms
    acc.t_generation_ms += new.t_generation_ms
    # Avisos de rodadas anteriores já foram vistos (e respondidos) pelo modelo.
    acc.text_additions = list(new.text_additions)
    for widget_id in new.changed_widget_ids:
        if widget_id not in acc.changed_widget_ids:
            acc.changed_widget_ids.append(widget_id)
    known = {widget.get('id') for widget in acc.all_new_widgets}
    acc.all_new_widgets.extend(w for w in new.all_new_widgets if w.get('id') not in known)
    acc.plugin_namespaces |= new.plugin_namespaces
    acc.generation_models |= new.generation_models
    acc.telemetry_candidate_ids.extend(
        cid for cid in new.telemetry_candidate_ids if cid not in acc.telemetry_candidate_ids
    )
    acc.geometry_blocked = new.geometry_blocked
    for key in ('plugin_namespace', 'action'):
        if new.extra_payload.get(key):
            acc.extra_payload[key] = new.extra_payload[key]
    finalize_result(acc)
    return acc


def announced_calls(fc_list: list[dict], layout: dict | None, user_prompt: str | None) -> list[dict]:
    """O que de fato vai rodar, para os rótulos de progresso da UI.

    Mesmo filtro do executor: a adaptação HTML entra, a regeneração redundante
    de um resize puro e a recriação barrada pela guarda saem.
    """
    fc_list = _ensure_adaptive_html_resize_calls(fc_list, layout, user_prompt)
    geometry_only_request = _is_geometry_only_request(user_prompt)
    semantic_change_request = _has_semantic_change_request(user_prompt)
    planned_resize_sizes = _planned_resize_sizes(fc_list)
    adaptive_resize_targets = _adaptive_resize_targets(fc_list, layout, user_prompt)
    effective = [
        fc for fc in fc_list
        if not _is_redundant_resize_html_call(
            fc,
            geometry_only_request=geometry_only_request,
            semantic_change_request=semantic_change_request,
            planned_resize_sizes=planned_resize_sizes,
            adaptive_resize_targets=adaptive_resize_targets,
        )
    ]
    effective, _ = _split_remove_recreate_calls(effective, layout)
    return effective


def resolve_last_added(fc_list: list[dict], previous_id: str | None) -> list[dict]:
    """``__last_added__`` vale no turno inteiro, não só dentro de um lote.

    No laço, o modelo pode criar um cartão numa rodada e editar "o recém-criado"
    na seguinte. Até a primeira criação do lote, o token aponta para a última
    criação de rodadas anteriores; depois dela, o executor resolve como sempre.
    """
    if not previous_id:
        return fc_list
    resolved: list[dict] = []
    created_in_batch = False
    for fc in fc_list:
        if fc.get('plugin') in _PREFLIGHT_WIDGET_TYPES and fc.get('action') in {'create', 'get', 'html_create'}:
            created_in_batch = True
        args = fc.get('args') or {}
        if not created_in_batch and '__last_added__' in (
            args.get('widget_id'), args.get('widget_id_a'), args.get('widget_id_b'),
        ):
            args = {
                key: previous_id if key in ('widget_id', 'widget_id_a', 'widget_id_b') and value == '__last_added__' else value
                for key, value in args.items()
            }
            fc = {**fc, 'args': args}
        resolved.append(fc)
    return resolved
