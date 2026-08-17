import copy
import re
import time
import unicodedata
from dataclasses import dataclass, field

import json
from llm import get_action_from_history, stream_llm_response
from layout_ops import apply_layout_operation, change_weather_city, check_duplicate_in, auto_position_widget, GridFullError
from layout_grid import SIZE_DIMENSIONS, get_widget_size
from nexus_context import NexusContext
from metrics import log_event
from llm_trace import write_trace
from widget_models import validate_widget
from user_profile_store import get_active_profile
from risk import classify_risk, is_auto_approved
from command_registry import find_invalid_commands
from prompts.system_prompt import PROMPT_VERSION


# ---------------------------------------------------------------------------
# Helpers internos
# ---------------------------------------------------------------------------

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


def _record_llm_call(
    *,
    history: list[dict],
    layout_context_sent: str,
    function_calls: list[dict],
    text_response: str | None,
    ops_log: list[dict],
    auto_approve: bool | None,
    risk_level: str | None,
    operation: str | None,
    plugin_namespace: str | None,
    action: str | None,
    t_llm_ms: int,
    t_plugin_ms: int,
    tokens_in: int,
    tokens_out: int,
    user_profile_id: str | None,
    widget_count: int,
    model: str | None = None,
    tools_sent: list[str] | None = None,
) -> None:
    """
    Ponto ÚNICO de telemetria do pipeline LLM: trace legível (`llm_trace`) +
    evento `llm_call` de métricas. Usado pelos dois caminhos (stream e não-stream)
    para garantir que ambos produzam os mesmos dados — antes, o stream não gravava
    nada e a defesa do TCC ficava sem números no fluxo realmente usado.

    `t_total_ms = t_llm_ms + t_plugin_ms` (custo do pipeline, sem overhead de HTTP).
    `model`: qual modelo Gemini atendeu a chamada (pode diferir do configurado, se
    houve fallback automático) — grava no trace para depurar quirks específicos de modelo.
    """
    t_total_ms = t_llm_ms + t_plugin_ms
    write_trace(
        history=history,
        layout_context_sent=layout_context_sent,
        function_calls=function_calls,
        text_response=text_response,
        ops_log=ops_log,
        auto_approve=auto_approve,
        risk_level=risk_level,
        t_llm_ms=t_llm_ms,
        t_total_ms=t_total_ms,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        user_profile_id=user_profile_id,
        model=model,
        prompt_version=PROMPT_VERSION,
    )
    log_event(
        'llm_call',
        t_llm_ms=t_llm_ms,
        t_plugin_ms=t_plugin_ms,
        t_total_ms=t_total_ms,
        plugin=plugin_namespace,
        action=action,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        auto_approve=auto_approve,
        risk_level=risk_level,
        operation=operation,
        user_profile_id=user_profile_id,
        widget_count=widget_count,
        model=model,
        prompt_version=PROMPT_VERSION,
        tool_count=len(tools_sent or []),
        tools_sent=tools_sent or [],
    )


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
    normalized = unicodedata.normalize('NFKD', value.casefold())
    return ''.join(char for char in normalized if not unicodedata.combining(char))


def _is_geometry_only_request(user_prompt: str | None) -> bool:
    """Reconhece pedidos conservadores de tamanho/ocupação, sem mudança semântica."""
    text = _fold_text((user_prompt or '').strip())
    return bool(
        text
        and _RESIZE_SIGNAL_RE.search(text)
        and not _NON_GEOMETRY_CHANGE_RE.search(text)
    )


def _has_semantic_change_request(user_prompt: str | None) -> bool:
    """Sinais explícitos de que o usuário quer mudar mais que a geometria."""
    return bool(_SEMANTIC_RESIZE_REQUEST_RE.search(_fold_text((user_prompt or '').strip())))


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


async def _generate_html_from_brief(
    *, request: str, brief_for_examples: str, kind: str, label: str | None,
    profile: dict | None, working_layout: dict, columns_override: int | None,
) -> str | None:
    """
    ESTÁGIO 2: chama o gerador de HTML dedicado e loga a telemetria. Retorna o HTML
    gerado ou None em falha.

    Roda de DENTRO do loop de execução (não numa pré-passa): por isso recebe o
    `working_layout` já mutado pelo turno — o widget-alvo de um skin/update JÁ foi
    criado e teve o `__last_added__` resolvido, então seu tipo/size/dados reais
    estão disponíveis. Isso corrige o bug em que um skin de `__last_added__` era
    gerado achando que o alvo era sempre media_player.
    """
    from llm import generate_widget_html  # lazy: evita custo/ciclo no import do módulo
    html, tele = await generate_widget_html(
        request, current_layout=working_layout, user_profile=profile,
        columns_override=columns_override, brief_for_examples=brief_for_examples,
    )
    log_event('html_generation', kind=kind, success=bool(html), label=label, **tele)
    return html or None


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
    return (
        f"PEDIDO ORIGINAL DO USUÁRIO:\n{user_msg}\n\n"
        f"Crie um SKIN (tema visual) para um widget {wtype} — siga a seção SKINS do "
        f"guia: receba os dados reais via postMessage '{channel}' e monte o visual "
        "sobre eles.\n\n"
        f"BRIEFING DO TEMA:\n{brief}\n\n"
        f"size do widget: {target.get('size') or 'large'}\n"
        "Responda SOMENTE com o HTML completo do skin."
    )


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
    changed_widget_ids: list[str] = field(default_factory=list)  # widgets afetados por ops de layout (dedup, ordem preservada)
    all_new_widgets: list = field(default_factory=list)  # TODOS os widgets criados no turno (não só o último — turno composto)


async def _execute_function_calls(
    fc_list: list[dict],
    ctx: NexusContext,
    working_layout: dict,
    user_profile_id: str | None = None,
    user_prompt: str | None = None,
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
    result = _FunctionCallResult(working_layout=working_layout)
    last_new_widgets: list = []
    failed_adaptive_updates: set[str] = set()

    profile = get_active_profile(ctx.user_profile_state)
    user_msg = (user_prompt or '').strip()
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
                html = await _generate_html_from_brief(
                    request=_build_update_request(user_msg, brief, target, size),
                    brief_for_examples=f"{user_msg} {brief} {target.get('_dynamic_description') or ''}",
                    kind='update', label=target.get('label'),
                    profile=profile, working_layout=result.working_layout,
                    columns_override=columns_override,
                )
                if not html:
                    result.text_additions.append('Não consegui regenerar o widget agora. Tente de novo em instantes.')
                    result.ops_log.append(_ops_log_entry(action, args, 'error', error='geração de HTML falhou'))
                    if args.get('widget_id') in adaptive_resize_targets:
                        failed_adaptive_updates.add(args['widget_id'])
                    continue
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
                    html = await _generate_html_from_brief(
                        request=_build_skin_request(user_msg, brief, target),
                        brief_for_examples=f"{user_msg} {brief}",
                        kind='skin', label=target.get('label'),
                        profile=profile, working_layout=result.working_layout,
                        columns_override=columns_override,
                    )
                    if not html:
                        result.text_additions.append('Não consegui desenhar o tema agora. Tente de novo em instantes.')
                        result.ops_log.append(_ops_log_entry(action, args, 'error', error='geração de skin falhou'))
                        continue
                    args = {**args, 'skin_html': html}

            # Carimba a última prompt do usuário em apply_skin (vira description
            # se a skin for salva depois). Server-side: independe do LLM.
            if action == 'apply_skin' and args.get('skin_html') and user_prompt and 'source_prompt' not in args:
                args = {**args, 'source_prompt': user_prompt}

            # change_weather_city é assíncrono (chama o plugin internamente)
            if action == 'change_weather_city':
                op_result = await change_weather_city(args, layout=result.working_layout, plugins=ctx.plugins)
            else:
                op_result = apply_layout_operation(action, args, layout=result.working_layout)

            if op_result['status'] == 'error':
                result.text_additions.append(f"{op_result['message']}")
                result.ops_log.append(_ops_log_entry(action, args, 'error', error=op_result.get('message')))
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
                    result.ops_performed.append(action)
                    result.last_summary = op_result['summary']
                    _log_layout_state(op_result['summary'], action, result.working_layout, user_profile_id)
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
            ctx.logger.warning(f'Plugin {namespace} not found — skipping.')
            result.ops_log.append(_ops_log_entry(
                f'{namespace}.{action}', args, 'skipped',
                summary=f'plugin {namespace!r} não encontrado',
            ))
            continue

        # Estágio 2 (ai_dynamic): gera o HTML do briefing antes de executar o plugin,
        # que espera args['html']. Falha de geração = tool descartada + aviso honesto.
        if namespace == 'ai_dynamic' and action == 'html_create' and not args.get('html'):
            brief = (args.get('brief') or '').strip()
            if not brief:
                result.text_additions.append('Não recebi a descrição do widget — pode pedir de novo?')
                result.ops_log.append(_ops_log_entry(f'{namespace}.{action}', args, 'skipped', summary='brief vazio'))
                continue
            html = await _generate_html_from_brief(
                request=_build_create_request(user_msg, args),
                brief_for_examples=f"{user_msg} {brief}",
                kind='create', label=args.get('label'),
                profile=profile, working_layout=result.working_layout,
                columns_override=columns_override,
            )
            if not html:
                result.text_additions.append('Não consegui desenhar o widget agora. Tente de novo em instantes.')
                result.ops_log.append(_ops_log_entry(f'{namespace}.{action}', args, 'error', error='geração de HTML falhou'))
                continue
            args = {**args, 'html': html}

        _t0 = time.perf_counter()
        plugin_result = await ctx.plugins[namespace].execute(action, args)
        result.t_plugin_ms += int((time.perf_counter() - _t0) * 1000)

        if plugin_result.get('status') == 'error':
            error_msg = plugin_result.get('message', 'Plugin execution failed.')
            ctx.logger.warning(f'Plugin {namespace} returned error: {error_msg}')
            result.text_additions.append(f'{error_msg}')
            result.ops_log.append(_ops_log_entry(f'{namespace}.{action}', args, 'error', error=error_msg))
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
                except ValueError as exc:
                    ctx.logger.error(f'validate_widget falhou: {exc}')
                    result.text_additions.append(f'Plugin {namespace} retornou widget inválido.')
                    continue
                # Validação de fronteira: botões não podem apontar para comandos inexistentes
                # (defesa em profundidade — o plugin controls já valida, mas qualquer
                # caminho que produza widgets com ação passa por aqui).
                bad_cmds = find_invalid_commands(w)
                if bad_cmds:
                    ctx.logger.warning(f'Widget com comandos inexistentes {bad_cmds} — descartado ({namespace}.{action})')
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
                    ctx.logger.warning(f'Grade cheia — widget descartado ({namespace}.{action}): {exc}')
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
            last_new_widgets = new_widgets
            first = new_widgets[0]
            result.last_summary = f"Adicionando '{first.get('label') or first.get('type', 'widget')}'"
            _log_layout_state(result.last_summary, 'add_widget', result.working_layout, user_profile_id)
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
    # 1. Chamada ao LLM (com perfil ativo, se houver)
    active_profile = get_active_profile(ctx.user_profile_state)
    user_profile_id = active_profile.get('id') if active_profile else None

    t_llm_start = time.perf_counter()
    action_data = await get_action_from_history(
        history,
        current_layout=ctx.current_layout,
        user_profile=active_profile,
    )
    t_llm_ms = action_data.get('t_llm_ms') or int((time.perf_counter() - t_llm_start) * 1000)

    if action_data.get('status') != 'success':
        error_msg = action_data.get('message', 'Unknown error')
        log_event('llm_call', t_llm_ms=t_llm_ms, t_total_ms=t_llm_ms,
                  error=error_msg, user_profile_id=user_profile_id)
        return {'error': error_msg}

    text_response = action_data.get('text_response')
    fc_list = action_data.get('function_calls') or []
    layout_context_sent = action_data.get('layout_context_sent', '')

    # Retorno antecipado: LLM respondeu apenas com texto, sem tool calls
    if not fc_list:
        _record_llm_call(
            history=history,
            layout_context_sent=layout_context_sent,
            function_calls=[],
            text_response=text_response,
            ops_log=[],
            auto_approve=None,
            risk_level=None,
            operation=None,
            plugin_namespace=None,
            action=None,
            t_llm_ms=t_llm_ms,
            t_plugin_ms=0,
            tokens_in=action_data.get('tokens_in', 0),
            tokens_out=action_data.get('tokens_out', 0),
            user_profile_id=user_profile_id,
            widget_count=len((ctx.current_layout or {}).get('widgets', [])),
            model=action_data.get('model'),
            tools_sent=action_data.get('tools_sent'),
        )
        return {'status': 'success', 'text_response': text_response}

    latest_user_prompt = _latest_user_prompt(history)
    fc_list = _ensure_adaptive_html_resize_calls(
        fc_list,
        ctx.current_layout,
        latest_user_prompt,
    )

    # 2. Executa todos os function calls (o estágio 2 — geração de HTML/skin dos
    # briefings — roda DENTRO do loop, com __last_added__ já resolvido)
    working_layout = copy.deepcopy(ctx.current_layout) if ctx.current_layout else {'columns': 2, 'widgets': []}
    exec_result = await _execute_function_calls(
        fc_list,
        ctx,
        working_layout,
        user_profile_id,
        user_prompt=latest_user_prompt,
    )

    # 3. Voz do assistente e avisos de sistema seguem SEPARADOS: text_response é só
    # o texto do LLM; warnings vão em campo próprio — o desktop renderiza como nota
    # discreta fora da bolha do assistente (não misturar as duas vozes).
    warnings = exec_result.text_additions

    # 4. Monta o payload de resposta
    result_payload: dict = {
        'status': 'success',
        'text_response': (text_response or '').strip() or None,
        **exec_result.extra_payload,
    }
    if warnings:
        result_payload['warnings'] = warnings

    # 5. Adiciona layout resultante e decisão de aprovação (apenas se houve operações)
    auto_approve: bool | None = None
    risk_level_str: str | None = None
    operation: str | None = None
    if exec_result.ops_performed:
        operation = exec_result.ops_performed[-1] if len(exec_result.ops_performed) == 1 else 'compound'
        risk_level = classify_risk(
            exec_result.ops_performed,
            plugin_namespace=exec_result.extra_payload.get('plugin_namespace'),
        )
        auto_approve = is_auto_approved(risk_level)
        risk_level_str = risk_level.value
        result_payload.update({
            'operation': operation,
            'operation_summary': exec_result.last_summary,
            'resulting_layout': {'version': '1.0', 'layout': exec_result.working_layout},
            'auto_approve': auto_approve,
            'risk_level': risk_level_str,
        })

    # 6. Telemetria unificada (trace legível + evento llm_call)
    _record_llm_call(
        history=history,
        layout_context_sent=layout_context_sent,
        function_calls=fc_list,
        text_response=text_response,
        ops_log=exec_result.ops_log,
        auto_approve=auto_approve,
        risk_level=risk_level_str,
        operation=operation,
        plugin_namespace=exec_result.extra_payload.get('plugin_namespace'),
        action=exec_result.extra_payload.get('action'),
        t_llm_ms=t_llm_ms,
        t_plugin_ms=exec_result.t_plugin_ms,
        tokens_in=action_data.get('tokens_in', 0),
        tokens_out=action_data.get('tokens_out', 0),
        user_profile_id=user_profile_id,
        widget_count=len(exec_result.working_layout.get('widgets', [])),
        model=action_data.get('model'),
        tools_sent=action_data.get('tools_sent'),
    )

    return result_payload


def _sse(event_type: str, data: dict) -> str:
    return f"data: {json.dumps({'type': event_type, **data})}\n\n"


# ---------------------------------------------------------------------------
# Voz do sistema no streaming — em vez do fixo "Analisando solicitação...", o
# estado de espera reflete o que o usuário pediu (sem custo de LLM).
# ---------------------------------------------------------------------------

_THINKING_HINTS: list[tuple[set[str], str]] = [
    ({'clima', 'tempo', 'temperatura', 'previsao', 'previsão'}, 'Consultando o clima...'),
    ({'timer', 'cronometro', 'cronômetro', 'pomodoro'}, 'Preparando seu timer...'),
    ({'lembrete', 'lembra', 'lembrar', 'remedio', 'remédio'}, 'Configurando o lembrete...'),
    ({'deck', 'botao', 'botão', 'botoes', 'botões', 'atalho', 'atalhos'}, 'Montando seu deck...'),
    ({'musica', 'música', 'midia', 'mídia', 'spotify', 'player', 'volume', 'som'}, 'Cuidando da sua mídia...'),
    ({'cpu', 'ram', 'memoria', 'memória', 'sistema', 'monitor'}, 'Lendo o sistema...'),
    ({'bitcoin', 'cotacao', 'cotação', 'dolar', 'dólar', 'euro', 'preco', 'preço', 'moeda'}, 'Buscando a cotação...'),
    ({'move', 'mover', 'troca', 'trocar', 'remove', 'remover', 'organiza', 'reorganiza',
      'colunas', 'desfaz', 'desfazer', 'tamanho'}, 'Reorganizando o painel...'),
    ({'widget', 'html', 'relogio', 'relógio', 'calendario', 'calendário', 'jogo',
      'desenha', 'bonito', 'bonita', 'tema', 'skin'}, 'Desenhando o widget...'),
]

_PLUGIN_LABELS = {
    'timer': 'Criando o timer',
    'pomodoro': 'Montando o pomodoro',
    'reminder': 'Configurando o lembrete',
    'weather': 'Consultando o clima',
    'http_monitor': 'Ligando o monitoramento',
    'media': 'Conectando sua mídia',
    'system_stats': 'Lendo o sistema',
    'controls': 'Montando o deck',
    'ai_dynamic': 'Desenhando o widget',
    'layout': 'Reorganizando o painel',
    'app': 'Preparando o atalho',
    'system': 'Preparando a ação',
}


def _thinking_message(user_msg: str | None) -> str:
    tokens = set(re.findall(r'\w+', (user_msg or '').lower()))
    for keywords, msg in _THINKING_HINTS:
        if tokens & keywords:
            return msg
    return 'Pensando no seu painel...'


async def stream_chat_request(history: list[dict], ctx: NexusContext):
    """
    Async generator que produz eventos SSE para o endpoint /api/chat/stream.

    Eventos emitidos:
      thinking  — estado inicial
      text      — chunk de texto do LLM (resposta conversacional)
      tool_call — plugin sendo executado
      complete  — payload final (mesmo formato do /api/chat)
      error     — mensagem de erro
    """
    yield _sse("thinking", {"content": _thinking_message(_latest_user_prompt(history))})

    accumulated_text = ""
    action_data: dict | None = None
    active_profile = get_active_profile(ctx.user_profile_state)
    user_profile_id = active_profile.get('id') if active_profile else None
    t_start = time.perf_counter()

    # 1. Consome o stream do LLM (com perfil ativo, se houver)
    async for chunk in stream_llm_response(
        history,
        current_layout=ctx.current_layout,
        user_profile=active_profile,
    ):
        if chunk["type"] == "text":
            accumulated_text += chunk["content"]
            yield _sse("text", {"content": chunk["content"]})
        elif chunk["type"] == "complete":
            action_data = chunk["result"]
        elif chunk["type"] == "error":
            # Erro do LLM (timeout/503) também precisa de telemetria — senão a taxa
            # de falha do caminho principal fica invisível nas métricas.
            log_event('llm_call', t_total_ms=int((time.perf_counter() - t_start) * 1000),
                      error=chunk["content"], user_profile_id=user_profile_id)
            yield _sse("error", {"content": chunk["content"]})
            return

    if not action_data or action_data.get("status") != "success":
        error_msg = action_data.get("message", "Erro na resposta do LLM") if action_data else "Sem resposta"
        log_event('llm_call', t_total_ms=int((time.perf_counter() - t_start) * 1000),
                  error=error_msg, user_profile_id=user_profile_id)
        yield _sse("error", {"content": error_msg})
        return

    # Telemetria do LLM agora disponível no chunk 'complete' (ver llm.stream_llm_response)
    t_llm_ms = action_data.get("t_llm_ms", 0)
    tokens_in = action_data.get("tokens_in", 0)
    tokens_out = action_data.get("tokens_out", 0)
    layout_context_sent = action_data.get("layout_context_sent", "")
    text_response = accumulated_text or action_data.get("text_response")

    fc_list = action_data.get("function_calls") or []

    # Apenas texto — retorna imediatamente
    if not fc_list:
        _record_llm_call(
            history=history,
            layout_context_sent=layout_context_sent,
            function_calls=[],
            text_response=text_response,
            ops_log=[],
            auto_approve=None,
            risk_level=None,
            operation=None,
            plugin_namespace=None,
            action=None,
            t_llm_ms=t_llm_ms,
            t_plugin_ms=0,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            user_profile_id=user_profile_id,
            widget_count=len((ctx.current_layout or {}).get("widgets", [])),
            model=action_data.get("model"),
            tools_sent=action_data.get("tools_sent"),
        )
        yield _sse("complete", {"result": {"status": "success", "text_response": text_response}})
        return

    latest_user_prompt = _latest_user_prompt(history)
    fc_list = _ensure_adaptive_html_resize_calls(
        fc_list,
        ctx.current_layout,
        latest_user_prompt,
    )
    geometry_only_request = _is_geometry_only_request(latest_user_prompt)
    semantic_change_request = _has_semantic_change_request(latest_user_prompt)
    planned_resize_sizes = _planned_resize_sizes(fc_list)
    adaptive_resize_targets = _adaptive_resize_targets(
        fc_list,
        ctx.current_layout,
        latest_user_prompt,
    )
    effective_fc_list = [
        fc for fc in fc_list
        if not _is_redundant_resize_html_call(
            fc,
            geometry_only_request=geometry_only_request,
            semantic_change_request=semantic_change_request,
            planned_resize_sizes=planned_resize_sizes,
            adaptive_resize_targets=adaptive_resize_targets,
        )
    ]

    # 2. Sinaliza apenas os plugins que realmente serão executados
    # (label = frase humana p/ a UI).
    for fc in effective_fc_list:
        yield _sse("tool_call", {
            "plugin": fc["plugin"],
            "action": fc["action"],
            "label": _PLUGIN_LABELS.get(fc["plugin"], 'Trabalhando nisso'),
        })

    # 2b. Se o turno gera HTML/skin, avisa a UI antes (a geração pode levar segundos
    # e roda dentro do loop de execução — o usuário não deve achar que travou).
    if any((fc['plugin'], fc['action']) in _HTML_BRIEF_KEYS for fc in effective_fc_list):
        yield _sse("thinking", {"content": "Desenhando o widget..."})

    # 3. Executa os function calls (mesma lógica do process_chat_request)
    working_layout = copy.deepcopy(ctx.current_layout) if ctx.current_layout else {"columns": 2, "widgets": []}
    exec_result = await _execute_function_calls(
        fc_list,
        ctx,
        working_layout,
        user_profile_id,
        user_prompt=latest_user_prompt,
    )

    # 4. Monta o payload final — voz do LLM e avisos de sistema em campos separados
    # (o desktop renderiza warnings como nota discreta, fora da bolha do assistente)
    warnings = exec_result.text_additions

    result_payload: dict = {
        "status": "success",
        "text_response": (text_response or "").strip() or None,
        **exec_result.extra_payload,
    }
    if warnings:
        result_payload["warnings"] = warnings

    auto_approve: bool | None = None
    risk_level_str: str | None = None
    operation: str | None = None
    if exec_result.ops_performed:
        operation = exec_result.ops_performed[-1] if len(exec_result.ops_performed) == 1 else "compound"
        risk_level = classify_risk(
            exec_result.ops_performed,
            plugin_namespace=exec_result.extra_payload.get("plugin_namespace"),
        )
        auto_approve = is_auto_approved(risk_level)
        risk_level_str = risk_level.value
        result_payload.update({
            "operation": operation,
            "operation_summary": exec_result.last_summary,
            "resulting_layout": {"version": "1.0", "layout": exec_result.working_layout},
            "auto_approve": auto_approve,
            "risk_level": risk_level_str,
        })

    # 5. Telemetria unificada (mesmo helper do caminho não-stream)
    _record_llm_call(
        history=history,
        layout_context_sent=layout_context_sent,
        function_calls=fc_list,
        text_response=text_response,
        ops_log=exec_result.ops_log,
        auto_approve=auto_approve,
        risk_level=risk_level_str,
        operation=operation,
        plugin_namespace=exec_result.extra_payload.get("plugin_namespace"),
        action=exec_result.extra_payload.get("action"),
        t_llm_ms=t_llm_ms,
        t_plugin_ms=exec_result.t_plugin_ms,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        user_profile_id=user_profile_id,
        widget_count=len(exec_result.working_layout.get("widgets", [])),
        model=action_data.get("model"),
        tools_sent=action_data.get("tools_sent"),
    )

    yield _sse("complete", {"result": result_payload})
