import copy
import re
import time
import uuid
from dataclasses import dataclass, field

import json
import activity_log
from llm import get_action_from_history, get_available_tool_names, stream_llm_response
from layout_ops import apply_layout_operation, change_weather_city, check_duplicate_in, auto_position_widget, GridFullError
from layout_grid import (
    DEFAULT_WIDGET_SIZES,
    SIZE_DIMENSIONS,
    get_widget_size,
    layout_structure_signature,
    validate_fixed_layout,
)
from nexus_context import NexusContext
from metrics import current_correlation_id, log_event
from llm_trace import write_trace
from widget_models import validate_widget
from user_profile_store import get_active_profile
from risk import classify_risk, is_auto_approved
from command_registry import find_invalid_commands
from html_telemetry import emit_html_widget_generated, html_validations
from widget_decisions import store_pending_widget_decision
from prompts.system_prompt import PROMPT_VERSION
from intent_signals import (
    analyze_intent,
    contains_fullscreen,
    contains_regeneration,
    is_short_affirmative,
    is_short_negative,
    normalize_text,
    text_tokens,
)
from tool_selection import (
    is_actionable_creation_request,
    is_choice_followup,
    is_skin_request,
    is_skin_suggestion_question,
    recommendation_is_authorized,
    requested_creation_tools,
    request_messages,
    requires_text_response,
    routing_text,
)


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


@dataclass(frozen=True)
class _CoverageExpectation:
    required: set[str]
    unavailable: set[str]
    # Criações permitidas pelo texto do usuário neste turno. ``None`` mantém o
    # comportamento livre para conversas/operações que não são criação.
    allowed_creation: frozenset[str] | None = None
    # Chamadas cuja intenção e argumentos já são inequívocos no servidor.
    deterministic_calls: tuple[dict, ...] = ()
    unsupported_warnings: tuple[str, ...] = ()
    text_only: bool = False


_UNAVAILABLE_CAPABILITY_MESSAGES = {
    'media_create': (
        'O controle de mídia não está disponível neste backend: o plugin usa '
        'WinRT/SMTC no Windows e MPRIS (playerctl) no Linux, e não carregou '
        'nesta execução.'
    ),
}

_CREATION_TOOL_LABELS = {
    'ai_dynamic_create': 'widget de cálculo',
    'ai_dynamic_html_create': 'widget visual personalizado',
    'battery_get': 'bateria',
    'clock_create': 'relógio',
    'controls_deck_create': 'deck de botões',
    'http_monitor_create': 'monitor de API/cotação',
    'media_create': 'controle de mídia',
    'pomodoro_create': 'Pomodoro',
    'reminder_create': 'lembrete',
    'stopwatch_create': 'cronômetro',
    'system_stats_get': 'monitor de CPU/RAM',
    'timer_create': 'timer',
    'weather_get': 'clima',
}

_SAFE_DEFAULT_CALLS: dict[str, dict] = {
    'system_stats_get': {'plugin': 'system_stats', 'action': 'get', 'args': {}},
    'pomodoro_create': {'plugin': 'pomodoro', 'action': 'create', 'args': {}},
    'media_create': {'plugin': 'media', 'action': 'create', 'args': {}},
}

_CREATION_TOOL_TO_WIDGET_TYPE = {
    'controls_deck_create': 'button_grid',
    'media_create': 'media_player',
    'system_stats_get': 'system_monitor',
}
_SKIN_SUPPORTED_WIDGET_TYPES = frozenset(_CREATION_TOOL_TO_WIDGET_TYPE.values())
_CREATION_TOOL_NAMES = frozenset(_CREATION_TOOL_LABELS)


def _skin_target_for_turn(
    text: str,
    current_layout: dict | None,
    requested_creation: set[str],
) -> tuple[str | None, str | None]:
    """Resolve um alvo de skin somente quando não há ambiguidade.

    Retorna ``(widget_id, widget_type)``. Um ``__last_added__`` só é usado
    quando há exatamente uma criação compatível neste mesmo turno.
    """
    widgets = [
        widget for widget in (current_layout or {}).get('widgets', [])
        if isinstance(widget, dict) and widget.get('type') in _SKIN_SUPPORTED_WIDGET_TYPES
    ]
    normalized = normalize_text(text)
    words = text_tokens(normalized)
    mentioned_types: set[str] = set()
    if words & {'sistema', 'system', 'cpu', 'ram', 'monitor'}:
        mentioned_types.add('system_monitor')
    if words & {'midia', 'musica', 'player', 'spotify', 'volume'}:
        mentioned_types.add('media_player')
    if words & {'deck', 'atalho', 'atalhos', 'botao', 'botoes'}:
        mentioned_types.add('button_grid')

    compatible_creation = [
        tool_name for tool_name in requested_creation
        if tool_name in _CREATION_TOOL_TO_WIDGET_TYPE
    ]
    if len(compatible_creation) == 1:
        target_type = _CREATION_TOOL_TO_WIDGET_TYPE[compatible_creation[0]]
        existing = [widget for widget in widgets if widget.get('type') == target_type]
        if len(existing) == 1:
            return str(existing[0].get('id')), target_type
        return '__last_added__', target_type

    candidates = widgets
    if mentioned_types:
        candidates = [widget for widget in candidates if widget.get('type') in mentioned_types]
    if len(candidates) == 1 and candidates[0].get('id'):
        return str(candidates[0]['id']), str(candidates[0].get('type'))
    return None, None


def _tool_name_for_call(fc: dict) -> str:
    return f"{fc.get('plugin', '')}_{fc.get('action', '')}"


def _calls_allowed_by_turn_contract(
    calls: list[dict],
    expectation: _CoverageExpectation,
    *,
    defer_deterministic_calls: bool = False,
    record_telemetry: bool = True,
) -> list[dict]:
    """Aplica mediação completa antes de qualquer plugin receber a chamada.

    Gemini escolhe argumentos, mas não ganha autorização para criar widgets que
    o usuário não pediu. Antes do reparo, uma ação sintética (como skin no
    widget recém-criado) pode ser diferida para que o completador a coloque após
    a criação. Depois do reparo, a versão canônica é aceita normalmente.
    """
    if expectation.text_only:
        if calls and record_telemetry:
            log_event('tool_execution_failed', error='conversation_requires_text',
                      prompt_version=PROMPT_VERSION)
        return []
    if expectation.allowed_creation is None and not expectation.deterministic_calls:
        return calls

    deterministic_by_tool = {
        _tool_name_for_call(call): call for call in expectation.deterministic_calls
    }
    allowed: list[dict] = []
    for call in calls:
        tool_name = _tool_name_for_call(call)
        if (
            expectation.allowed_creation is not None
            and tool_name in _CREATION_TOOL_NAMES
            and tool_name not in expectation.allowed_creation
        ):
            if record_telemetry:
                log_event(
                    'tool_execution_failed',
                    stage='turn_contract',
                    tool=tool_name,
                    error='unrequested_creation',
                )
            continue
        if tool_name in deterministic_by_tool:
            if record_telemetry and call != deterministic_by_tool[tool_name]:
                log_event(
                    'tool_coverage_default_applied',
                    tool=tool_name,
                    reason='deterministic_turn_contract',
                )
            if call != deterministic_by_tool[tool_name] or defer_deterministic_calls:
                continue
        allowed.append(call)

    # O contrato só sintetiza __last_added__ quando há uma criação compatível.
    # Preserve seu escopo: outra criação (até um timer) troca o significado do
    # token. Mantenha os ajustes intermediários de tamanho antes de gerar a skin.
    dependent_skins = [
        call for call in allowed
        if call in expectation.deterministic_calls
        and _tool_name_for_call(call) == 'layout_apply_skin'
        and call.get('args', {}).get('widget_id') == '__last_added__'
    ]
    compatible_creations = [
        call for call in allowed
        if _tool_name_for_call(call) in _CREATION_TOOL_TO_WIDGET_TYPE
    ]
    if len(compatible_creations) == 1 and dependent_skins:
        allowed = [call for call in allowed if call not in dependent_skins]
        target_index = allowed.index(compatible_creations[0])
        next_creation = next(
            (index for index in range(target_index + 1, len(allowed))
             if _tool_name_for_call(allowed[index]) in _CREATION_TOOL_NAMES),
            len(allowed),
        )
        allowed[next_creation:next_creation] = dependent_skins
    return allowed


def _distinct_requested_creation_tools(
    text: str,
    *,
    allow_recommendation_default: bool = True,
) -> set[str]:
    """Capacidades pedidas, colapsando implementações alternativas do mesmo widget."""
    requested = requested_creation_tools(
        text,
        allow_recommendation_default=allow_recommendation_default,
    )
    if {'ai_dynamic_create', 'ai_dynamic_html_create'} <= requested:
        requested.remove('ai_dynamic_create')
    return requested


def _coverage_expectation(
    history: list[dict],
    available_tool_names: set[str],
    current_layout: dict | None = None,
) -> _CoverageExpectation:
    """Itens de um pedido composto que não podem sumir silenciosamente."""
    if requires_text_response(history):
        return _CoverageExpectation(set(), set(), text_only=True)
    if is_choice_followup(history):
        # A descrição escolhida está na oferta anterior. Deixe o modelo resolver
        # a referência, sem substituir seu briefing pela frase curta do usuário.
        return _CoverageExpectation(set(), set())
    text = routing_text(history)
    signals = analyze_intent(text)
    # Pergunta de sugestão de skin ("qual skin sugere?"): só texto com opções.
    # Sem este gate, o contrato exigia o Pomodoro default e gerava skin com o
    # briefing eco da frase do usuário.
    if is_skin_suggestion_question(text):
        return _CoverageExpectation(set(), set())
    requested = _distinct_requested_creation_tools(
        text,
        allow_recommendation_default=recommendation_is_authorized(history),
    )
    if signals.regenerate or not is_actionable_creation_request(text):
        return _CoverageExpectation(set(), set())
    # `requested` colapsa implementações alternativas do mesmo widget (contador em
    # Python × contador HTML) para não EXIGIR as duas; `allowed_creation` mantém as
    # duas válidas, senão o modelo é punido por escolher a variante "errada" e o
    # turno termina sem nada (bug real: contador de dias sumia na orquestração).
    allowed_creation = frozenset(
        requested_creation_tools(
            text,
            allow_recommendation_default=recommendation_is_authorized(history),
        ) & available_tool_names
    )
    unavailable = requested - available_tool_names
    skin_requested = is_skin_request(text)
    required: set[str] = set()
    deterministic_calls: list[dict] = []
    unsupported_warnings: list[str] = []

    if len(requested) >= 2:
        required.update(allowed_creation)

    if skin_requested:
        target_id, target_type = _skin_target_for_turn(
            text,
            current_layout,
            set(allowed_creation),
        )
        if target_id and 'layout_apply_skin' in available_tool_names:
            if target_id != '__last_added__':
                # Um singleton que já existe não deve gerar uma chamada de criação
                # duplicada só porque a frase também dizia "adicione".
                allowed_creation = frozenset(
                    tool_name for tool_name in allowed_creation
                    if _CREATION_TOOL_TO_WIDGET_TYPE.get(tool_name) != target_type
                )
                required.difference_update({
                    tool_name for tool_name, widget_type in _CREATION_TOOL_TO_WIDGET_TYPE.items()
                    if widget_type == target_type
                })
            else:
                required.update({
                    tool_name for tool_name in allowed_creation
                    if _CREATION_TOOL_TO_WIDGET_TYPE.get(tool_name) == target_type
                })
            required.add('layout_apply_skin')
            deterministic_calls.append({
                'plugin': 'layout',
                'action': 'apply_skin',
                'args': {
                    'widget_id': target_id,
                    # O tema pode estar numa fala anterior ("skin do Cara de Barro"
                    # → "no media player"); o gerador não vê a conversa.
                    'skin_brief': '\n'.join(request_messages(history)) or text,
                },
            })
        elif requested:
            unsupported_types = {
                _CREATION_TOOL_LABELS.get(tool_name, tool_name)
                for tool_name in requested
                if tool_name not in _CREATION_TOOL_TO_WIDGET_TYPE
            }
            if unsupported_types:
                labels = ', '.join(sorted(unsupported_types))
                unsupported_warnings.append(
                    f"Não apliquei a skin: {labels} não aceita skins. "
                    'Skins são suportadas apenas em monitor de sistema, controle de mídia e deck de botões.'
                )
                # Ainda preservamos a criação explícita (por exemplo, timer de 10
                # minutos), mas ela passa a ser obrigatória neste pedido composto.
                required.update(allowed_creation)

    # A validação automática é conservadora: pedidos simples ainda podem precisar
    # de uma pergunta (timer sem duração, clima sem cidade). O problema observado
    # foi perder itens em uma solicitação explicitamente composta.
    return _CoverageExpectation(
        required=required,
        unavailable=unavailable,
        allowed_creation=allowed_creation,
        deterministic_calls=tuple(deterministic_calls),
        unsupported_warnings=tuple(unsupported_warnings),
    )


def _fullscreen_creation_conflict(
    history: list[dict],
    available_tool_names: set[str],
) -> list[str]:
    """Criações distintas não podem ocupar simultaneamente uma única tela cheia."""
    text = routing_text(history)
    if not contains_fullscreen(text) or not is_actionable_creation_request(text):
        return []
    requested = _distinct_requested_creation_tools(text) & available_tool_names
    return sorted(requested) if len(requested) > 1 else []


def _fullscreen_creation_conflict_text(tool_names: list[str]) -> str:
    labels = [_CREATION_TOOL_LABELS.get(name, name) for name in tool_names]
    return (
        'Você pediu mais de um widget para uma única tela cheia '
        f"({', '.join(labels)}). Qual deles deve ocupar a tela? "
        'Depois posso organizar os demais em tamanhos menores.'
    )


def _capability_warnings(expectation: _CoverageExpectation) -> list[str]:
    warnings = []
    for tool_name in sorted(expectation.unavailable):
        warnings.append(_UNAVAILABLE_CAPABILITY_MESSAGES.get(
            tool_name,
            f"A capacidade '{tool_name}' não está disponível nesta execução do Nexus.",
        ))
    return warnings + list(expectation.unsupported_warnings)


def _resolve_referenced_widget(
    text: str,
    layout: dict | None,
    *,
    html_only: bool = False,
) -> dict | None:
    widgets = [
        widget for widget in (layout or {}).get('widgets', [])
        if not html_only or widget.get('type') == 'html'
    ]
    if not widgets:
        return None

    words = text_tokens(text)
    ignored = {'cartao', 'de', 'do', 'da', 'html', 'painel', 'tela', 'widget'}
    scored: list[tuple[int, dict]] = []
    for widget in widgets:
        label_words = text_tokens(widget.get('label')) - ignored
        score = len(label_words & (words - ignored))
        if score:
            scored.append((score, widget))
    if scored:
        scored.sort(key=lambda pair: pair[0], reverse=True)
        if len(scored) == 1 or scored[0][0] > scored[1][0]:
            return scored[0][1]
    if len(widgets) == 1 and (contains_regeneration(text) or not html_only):
        return widgets[0]
    return None


def _build_fullscreen_pending_plan(
    history: list[dict],
    layout: dict | None,
    text_response: str | None,
    available_tool_names: set[str] | None = None,
) -> dict | None:
    """Constrói o envelope persistido quando o assistente pede para liberar a tela."""
    text = routing_text(history)
    signals = analyze_intent(text)
    widgets = list((layout or {}).get('widgets', []))
    response = normalize_text(text_response)
    if not signals.fullscreen or not widgets:
        return None
    if '?' not in (text_response or '') and 'posso' not in response and 'prefere' not in response:
        return None

    target = _resolve_referenced_widget(
        text,
        layout,
        html_only=signals.regenerate,
    ) if not signals.creation_request or signals.regenerate else None
    if signals.regenerate and target is None:
        return None
    if target:
        blockers = [widget['id'] for widget in widgets if widget.get('id') != target.get('id')]
        required = {'layout_reorder_widget'}
        if signals.regenerate:
            required.add('layout_update_html_widget')
        kind = 'regenerate_existing_fullscreen' if signals.regenerate else 'resize_existing_fullscreen'
    else:
        blockers = [widget['id'] for widget in widgets if widget.get('id')]
        creation = _distinct_requested_creation_tools(text)
        if not signals.creation_request and not creation:
            return None
        if available_tool_names is not None:
            available_creation = creation & available_tool_names
            if creation and not available_creation:
                return None
        else:
            available_creation = creation
        if len(available_creation) > 1:
            return None
        create_tool = next(iter(sorted(available_creation)), None)
        if not create_tool and (
            available_tool_names is None
            or 'ai_dynamic_html_create' in available_tool_names
        ):
            create_tool = 'ai_dynamic_html_create'
        if not create_tool:
            return None
        required = {create_tool, 'layout_reorder_widget'}
        kind = 'create_fullscreen'

    if not blockers:
        return None
    required.add('layout_remove_widget')
    if (layout or {}).get('columns', 2) != 4:
        required.add('layout_change_columns')

    return {
        'kind': kind,
        'original_prompt': _latest_user_prompt(history) or text,
        'required_tools': sorted(required),
        'remove_widget_ids': blockers,
        'target_widget_id': target.get('id') if target else None,
        'layout_signature': layout_structure_signature(layout),
        'created_at': time.monotonic(),
    }


async def _store_pending_intent(ctx: NexusContext, plan: dict) -> str:
    intent_id = uuid.uuid4().hex
    async with ctx.pending_chat_intent_lock:
        now = time.monotonic()
        ctx.pending_chat_intents = {
            key: value for key, value in ctx.pending_chat_intents.items()
            if now - float(value.get('created_at', now)) <= 600
        }
        ctx.pending_chat_intents[intent_id] = plan
    log_event('chat_intent_pending', intent_id=intent_id, kind=plan.get('kind'))
    return intent_id


_CONFIRMATION_SCOPE_REVISION_RE = re.compile(
    r'\b(?:mas|porem|exceto|menos|mantenh\w*|preserv\w*|'
    r'sem\s+remov\w*|nao\s+remov\w*)\b'
)


def _confirmation_revises_scope(value: str | None) -> bool:
    """Uma ressalva exige reconstruir o plano; não vale como aceite destrutivo."""
    return bool(_CONFIRMATION_SCOPE_REVISION_RE.search(normalize_text(value)))


async def _consume_pending_intent(
    ctx: NexusContext,
    intent_id: str | None,
    user_prompt: str | None,
) -> tuple[str, dict | None]:
    """Classifica a resposta e só consome o token em decisões conclusivas."""
    if not intent_id:
        return 'none', None
    async with ctx.pending_chat_intent_lock:
        plan = ctx.pending_chat_intents.get(intent_id)
        if not plan:
            return 'invalid', None
        if time.monotonic() - float(plan.get('created_at', 0)) > 600:
            ctx.pending_chat_intents.pop(intent_id, None)
            return 'invalid', None

        if _confirmation_revises_scope(user_prompt):
            ctx.pending_chat_intents.pop(intent_id, None)
            status = 'revised'
        elif is_short_affirmative(user_prompt):
            ctx.pending_chat_intents.pop(intent_id, None)
            status = 'confirmed'
        elif is_short_negative(user_prompt):
            ctx.pending_chat_intents.pop(intent_id, None)
            status = 'cancelled'
        else:
            status = 'pending'

    log_event(f'chat_intent_{status}', intent_id=intent_id, kind=plan.get('kind'))
    return status, plan


def _pending_orchestration_context(plan: dict, current_layout: dict | None) -> str:
    changed = plan.get('layout_signature') != layout_structure_signature(current_layout)
    return (
        f"O usuário acabou de {_CONFIRMED_PLAN_MARKER}. Não pergunte novamente. "
        f"Tipo do plano: {plan.get('kind')}. "
        f"Ferramentas obrigatórias: {', '.join(plan.get('required_tools', []))}. "
        f"Widgets cuja remoção foi autorizada: {', '.join(plan.get('remove_widget_ids', []))}. "
        f"Widget alvo preservado: {plan.get('target_widget_id') or 'nenhum; é uma criação nova'}. "
        + (
            "O layout mudou desde a pergunta; confira os IDs no CURRENT LAYOUT e adapte o plano sem remover itens não autorizados."
            if changed else
            "O layout permanece igual ao da pergunta. Execute remoção, atualização/criação e fullscreen no mesmo turno."
        )
    )


def _required_tools_orchestration_context(required_tool_names: set[str]) -> str:
    """Instrução comum para um lote de tools que não pode ser parcial."""
    if not required_tool_names:
        return ''
    return (
        'Este é um pedido composto. Execute no mesmo turno todas as ferramentas '
        f"obrigatórias disponíveis: {', '.join(sorted(required_tool_names))}."
    )


async def _complete_required_function_calls(
    action_data: dict,
    *,
    history: list[dict],
    current_layout: dict | None,
    user_profile: dict | None,
    required_tool_names: set[str],
    orchestration_context: str,
    deterministic_calls: tuple[dict, ...] = (),
    record_telemetry: bool = True,
) -> set[str]:
    """Faz no máximo uma chamada de reparo e completa defaults inequivocamente seguros."""
    def emit(event_type: str, **data) -> None:
        if record_telemetry:
            log_event(event_type, **data)

    calls = list(action_data.get('function_calls') or [])
    called_names = {_tool_name_for_call(call) for call in calls}
    initially_called = set(called_names)
    missing = required_tool_names - called_names
    if not missing:
        action_data['function_calls'] = calls
        return set()

    # Tools sem parâmetros obrigatórios têm uma chamada determinística mais
    # confiável e barata que uma segunda ida ao LLM.
    for tool_name in sorted(missing & _SAFE_DEFAULT_CALLS.keys()):
        calls.append(copy.deepcopy(_SAFE_DEFAULT_CALLS[tool_name]))
        emit('tool_coverage_default_applied', tool=tool_name)
    missing = required_tool_names - {_tool_name_for_call(call) for call in calls}

    deterministic_by_tool = {
        _tool_name_for_call(call): call for call in deterministic_calls
    }
    for tool_name in sorted(missing & deterministic_by_tool.keys()):
        calls.append(copy.deepcopy(deterministic_by_tool[tool_name]))
        emit(
            'tool_coverage_default_applied',
            tool=tool_name,
            reason='deterministic_turn_contract',
        )
    missing = required_tool_names - {_tool_name_for_call(call) for call in calls}
    if not missing:
        action_data['function_calls'] = calls
        emit(
            'tool_coverage_repair_completed',
            repaired_tools=sorted(required_tool_names - initially_called),
            missing_tools=[],
        )
        return set()

    emit('tool_coverage_repair_started', missing_tools=sorted(missing))
    repair_data: dict | None = None
    try:
        repair_data = await get_action_from_history(
            history,
            current_layout=current_layout,
            user_profile=user_profile,
            forced_tool_names=missing,
            orchestration_context=(
                orchestration_context
                + " A resposta anterior omitiu ferramentas obrigatórias. "
                + f"Retorne agora SOMENTE as chamadas que faltam: {', '.join(sorted(missing))}."
            ),
        )
    except Exception as exc:
        emit(
            'tool_coverage_repair_failed',
            missing_tools=sorted(missing),
            error=type(exc).__name__,
        )

    if repair_data and repair_data.get('status') == 'success':
        for call in repair_data.get('function_calls') or []:
            tool_name = _tool_name_for_call(call)
            if tool_name in missing and call not in calls:
                calls.append(call)
        action_data['t_llm_ms'] = (
            int(action_data.get('t_llm_ms') or 0)
            + int(repair_data.get('t_llm_ms') or 0)
        )
        action_data['tokens_in'] = (
            int(action_data.get('tokens_in') or 0)
            + int(repair_data.get('tokens_in') or 0)
        )
        action_data['tokens_out'] = (
            int(action_data.get('tokens_out') or 0)
            + int(repair_data.get('tokens_out') or 0)
        )
        action_data['tools_sent'] = sorted(set(action_data.get('tools_sent') or []) | set(
            repair_data.get('tools_sent') or []
        ))
        action_data['initial_model'] = (
            action_data.get('initial_model')
            or action_data.get('model')
            or repair_data.get('initial_model')
        )
        action_data['model'] = repair_data.get('model') or action_data.get('model')
        action_data['fallback_used'] = bool(
            action_data.get('fallback_used') or repair_data.get('fallback_used')
        )
        action_data['retry_count'] = (
            int(action_data.get('retry_count') or 0)
            + int(repair_data.get('retry_count') or 0)
        )

    action_data['function_calls'] = calls
    remaining = required_tool_names - {_tool_name_for_call(call) for call in calls}
    emit(
        'tool_coverage_repair_completed',
        repaired_tools=sorted((required_tool_names - remaining) - initially_called),
        missing_tools=sorted(remaining),
    )
    return remaining


def _canonicalize_confirmed_plan_calls(
    plan: dict,
    proposed_calls: list[dict],
    current_layout: dict | None,
) -> tuple[list[dict], str | None]:
    """Transforma a confirmação em um lote limitado ao plano autorizado.

    IDs de remoção e o alvo vêm do estado persistido no servidor, nunca de uma
    reconstrução textual do Gemini. Se aparecer um widget novo desde a pergunta,
    a execução para em vez de ampliar silenciosamente a autorização destrutiva.
    """
    widgets = list((current_layout or {}).get('widgets', []))
    current_ids = {str(widget.get('id')) for widget in widgets if widget.get('id')}
    target_id = plan.get('target_widget_id')
    authorized_removals = {
        str(widget_id) for widget_id in plan.get('remove_widget_ids', []) if widget_id
    }
    known_ids = authorized_removals | ({str(target_id)} if target_id else set())
    unexpected_ids = current_ids - known_ids
    if unexpected_ids:
        return [], (
            'O painel mudou depois da confirmação solicitada. Para não remover um '
            'widget novo sem autorização, nenhuma alteração foi aplicada.'
        )
    if target_id and str(target_id) not in current_ids:
        return [], 'O widget que seria atualizado não existe mais; nenhuma alteração foi aplicada.'

    by_tool: dict[str, list[dict]] = {}
    for call in proposed_calls:
        by_tool.setdefault(_tool_name_for_call(call), []).append(copy.deepcopy(call))

    calls: list[dict] = [
        {'plugin': 'layout', 'action': 'remove_widget', 'args': {'widget_id': widget_id}}
        for widget_id in plan.get('remove_widget_ids', [])
        if str(widget_id) in current_ids and str(widget_id) != str(target_id)
    ]
    if (current_layout or {}).get('columns', 2) != 4:
        calls.append({'plugin': 'layout', 'action': 'change_columns', 'args': {'columns': 4}})

    original_prompt = str(plan.get('original_prompt') or 'Widget solicitado pelo usuário')
    kind = str(plan.get('kind') or '')
    if target_id:
        if 'regenerate' in kind:
            candidates = by_tool.get('layout_update_html_widget') or []
            update_call = candidates[0] if candidates else {
                'plugin': 'layout',
                'action': 'update_html_widget',
                'args': {'change_brief': original_prompt},
            }
            update_call['args'] = {
                **(update_call.get('args') or {}),
                'widget_id': str(target_id),
                'size': 'screen',
            }
            update_call['args'].setdefault('change_brief', original_prompt)
            calls.append(update_call)
        calls.append({
            'plugin': 'layout',
            'action': 'reorder_widget',
            'args': {
                'widget_id': str(target_id),
                'gridColumn': 0,
                'gridRow': 0,
                'size': 'screen',
            },
        })
        return calls, None

    create_tools = [
        name for name in plan.get('required_tools', [])
        if not str(name).startswith('layout_')
    ]
    if not create_tools:
        return [], 'O plano confirmado não contém uma ferramenta de criação válida.'
    create_tool = str(create_tools[0])
    candidates = by_tool.get(create_tool) or []
    create_call = candidates[0] if candidates else copy.deepcopy(_SAFE_DEFAULT_CALLS.get(create_tool))
    if create_call is None and create_tool == 'ai_dynamic_html_create':
        create_call = {
            'plugin': 'ai_dynamic',
            'action': 'html_create',
            'args': {
                'brief': original_prompt,
                'label': 'Widget em tela cheia',
                'description': original_prompt,
                'intent': 'immersive',
                'intent_reason': 'Solicitação explícita de tela cheia',
                'size': 'screen',
            },
        }
    if create_call is None:
        return [], f"A ferramenta obrigatória '{create_tool}' não produziu uma chamada válida."

    create_call['args'] = copy.deepcopy(create_call.get('args') or {})
    create_call['args']['size'] = 'screen'
    if create_tool == 'ai_dynamic_html_create':
        create_call['args']['intent'] = 'immersive'
        create_call['args'].setdefault('brief', original_prompt)
        create_call['args'].setdefault('label', 'Widget em tela cheia')
        create_call['args'].setdefault('description', original_prompt)
        create_call['args'].setdefault(
            'intent_reason', 'Solicitação explícita de tela cheia',
        )
    calls.append(create_call)
    calls.append({
        'plugin': 'layout',
        'action': 'reorder_widget',
        'args': {
            'widget_id': '__last_added__',
            'gridColumn': 0,
            'gridRow': 0,
            'size': 'screen',
        },
    })
    return calls, None


_EXPLICIT_FULL_LAYOUT_REMOVAL_RE = re.compile(
    r'\b(?:apag\w*|exclu\w*|remov\w*|retir\w*)\b.{0,32}'
    r'\b(?:tudo|todos|todas|os outros|as outras|demais|restante)\b'
)


def _needs_fullscreen_confirmation(history: list[dict], layout: dict | None) -> bool:
    text = routing_text(history)
    return bool(
        not requires_text_response(history)
        and contains_fullscreen(text)
        and (layout or {}).get('widgets')
        and not _EXPLICIT_FULL_LAYOUT_REMOVAL_RE.search(text)
    )


def _fullscreen_confirmation_text(plan: dict, layout: dict | None) -> str:
    labels_by_id = {
        str(widget.get('id')): str(widget.get('label') or widget.get('type') or widget.get('id'))
        for widget in (layout or {}).get('widgets', [])
        if widget.get('id')
    }
    labels = [
        labels_by_id.get(str(widget_id), str(widget_id))
        for widget_id in plan.get('remove_widget_ids', [])
    ]
    removed = ', '.join(labels) if labels else 'os outros widgets atuais'
    return (
        f'Para ocupar a tela toda, preciso remover: {removed}. '
        'Posso executar esse plano completo?'
    )


def _pending_intent_followup_payload(
    status: str,
    plan: dict | None,
    intent_id: str | None,
    layout: dict | None,
) -> dict | None:
    """Resposta determinística para tokens que ainda não autorizam execução."""
    if status == 'cancelled':
        return {'status': 'success', 'text_response': 'Tudo bem — mantive o painel como está.'}
    if status == 'invalid':
        return {
            'status': 'success',
            'text_response': (
                'Essa confirmação não existe mais ou expirou. Repita o pedido para '
                'eu montar um plano novo antes de alterar o painel.'
            ),
        }
    if status == 'revised':
        return {
            'status': 'success',
            'text_response': (
                'Sua resposta alterou o escopo, então descartei o plano anterior sem '
                'executá-lo. Diga qual widget deve ocupar a tela e quais devo preservar.'
            ),
        }
    if status == 'pending' and plan and intent_id:
        return {
            'status': 'success',
            'text_response': (
                'O plano continua pendente. '
                + _fullscreen_confirmation_text(plan, layout)
                + ' Responda sim ou não; se quiser mudar o escopo, descreva o novo plano.'
            ),
            'pending_intent_id': intent_id,
        }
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
    t_generation_ms: int,
    tokens_in: int,
    tokens_out: int,
    user_profile_id: str | None,
    widget_count: int,
    model: str | None = None,
    initial_model: str | None = None,
    provider: str | None = None,
    initial_provider: str | None = None,
    fallback_provider_used: bool = False,
    fallback_used: bool = False,
    retry_count: int = 0,
    generation_models: list[str] | None = None,
    tools_sent: list[str] | None = None,
) -> None:
    """
    Ponto ÚNICO de telemetria do pipeline LLM: trace legível (`llm_trace`) +
    evento `llm_call` de métricas. Usado pelos dois caminhos (stream e não-stream)
    para garantir que ambos produzam os mesmos dados — antes, o stream não gravava
    nada e a defesa do TCC ficava sem números no fluxo realmente usado.

    `t_total_ms = t_llm_ms + t_generation_ms + t_plugin_ms` (custo do pipeline,
    sem overhead de HTTP).
    `initial_model`/`model`, `fallback_used` e `retry_count` tornam uma troca
    automática de modelo correlacionável entre `llm_retry`, trace e `llm_call`.
    """
    t_total_ms = t_llm_ms + t_generation_ms + t_plugin_ms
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
        initial_model=initial_model,
        provider=provider,
        initial_provider=initial_provider,
        fallback_provider_used=fallback_provider_used,
        fallback_used=fallback_used,
        retry_count=retry_count,
        generation_models=generation_models or [],
        prompt_version=PROMPT_VERSION,
        t_generation_ms=t_generation_ms,
    )
    log_event(
        'llm_call',
        t_llm_ms=t_llm_ms,
        t_plugin_ms=t_plugin_ms,
        t_generation_ms=t_generation_ms,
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
        initial_model=initial_model,
        provider=provider,
        initial_provider=initial_provider,
        fallback_provider_used=fallback_provider_used,
        fallback_used=fallback_used,
        retry_count=retry_count,
        generation_models=generation_models or [],
        prompt_version=PROMPT_VERSION,
        tool_count=len(tools_sent or []),
        tools_sent=tools_sent or [],
    )
    # Diário de atividade: o pedido, o que foi feito e se precisou de aprovação.
    activity_log.record_assistant_turn(
        prompt=_latest_user_prompt(history),
        changes=[op['summary'] for op in ops_log if op.get('summary') and op.get('status') == 'ok'],
        auto_approve=auto_approve,
        risk_level=risk_level,
        duration_ms=t_total_ms,
        provider=provider,
        model=model,
        fallback_used=fallback_used or fallback_provider_used,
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
    html, tele = await generate_widget_html(
        request, current_layout=working_layout, user_profile=profile,
        columns_override=columns_override, brief_for_examples=brief_for_examples,
    )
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

# Marca o contexto de plano pendente CONFIRMADO (consentimento explícito para o
# lote remove+cria do servidor, ex.: fullscreen). Turnos com essa marca passam
# pela guarda remove+recria — sem ela, a recriação é barrada.
_CONFIRMED_PLAN_MARKER = 'CONFIRMAR o plano pendente'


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


_GEOMETRY_REPAIR_INSTRUCTION = (
    "A alteração pedida NÃO foi aplicada: {error} "
    "Responda SOMENTE com texto, sem tools: explique em uma frase e proponha a menor "
    "mudança concreta usando os labels do CURRENT LAYOUT — remover ou trocar um cartão "
    "específico pelo widget ideal, ou usar um tamanho menor — e pergunte se pode aplicar. "
    "Não repita a ferramenta que falhou."
)


async def _repair_geometry_failure(
    *,
    error: str,
    ctx: NexusContext,
    working_layout: dict,
    user_profile: dict | None,
    history: list | None,
    orchestration_context: str,
    action_data: dict | None,
) -> str | None:
    """Uma única tentativa de transformar a falha de geometria em explicação + proposta.

    Nunca executa as tools devolvidas: a proposta exige confirmação do usuário. Serve a
    qualquer conflito do tipo (sem espaço, substituição necessária, tipo inadequado).
    """
    if not history:
        return None
    log_event('chat_geometry_repair_started', error=error)
    try:
        repair_data = await get_action_from_history(
            history,
            current_layout=working_layout,
            user_profile=user_profile,
            orchestration_context=(
                f"{orchestration_context} "
                f"{_GEOMETRY_REPAIR_INSTRUCTION.format(error=error.strip().rstrip('.'))}"
            ).strip(),
        )
    except Exception as exc:
        log_event('chat_geometry_repair_failed', error=type(exc).__name__)
        return None

    if not repair_data or repair_data.get('status') != 'success':
        log_event('chat_geometry_repair_failed', error='llm_status')
        return None

    if action_data is not None:
        for key in ('t_llm_ms', 'tokens_in', 'tokens_out', 'retry_count'):
            action_data[key] = int(action_data.get(key) or 0) + int(repair_data.get(key) or 0)
        action_data['tools_sent'] = sorted(set(action_data.get('tools_sent') or []) | set(
            repair_data.get('tools_sent') or []
        ))
        action_data['initial_model'] = (
            action_data.get('initial_model')
            or action_data.get('model')
            or repair_data.get('initial_model')
        )
        action_data['model'] = repair_data.get('model') or action_data.get('model')
        action_data['fallback_used'] = bool(
            action_data.get('fallback_used') or repair_data.get('fallback_used')
        )
        action_data['geometry_repair_used'] = True

    proposal = (repair_data.get('text_response') or '').strip()
    log_event('chat_geometry_repair_completed', has_proposal=bool(proposal))
    return proposal or None


async def _execute_function_calls(
    fc_list: list[dict],
    ctx: NexusContext,
    working_layout: dict,
    user_profile_id: str | None = None,
    user_prompt: str | None = None,
    *,
    history: list | None = None,
    orchestration_context: str = "",
    action_data: dict | None = None,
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
    # só a recriação é barrada, com explicação. Planos pendentes CONFIRMADOS no
    # servidor têm consentimento explícito e passam pela guarda.
    if _CONFIRMED_PLAN_MARKER not in (orchestration_context or ''):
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
        # Uma ida extra ao LLM transforma a falha em explicação + proposta concreta,
        # pedindo confirmação. As tools devolvidas NÃO são executadas aqui.
        proposal = await _repair_geometry_failure(
            error=preflight_error,
            ctx=ctx,
            working_layout=result.working_layout,
            user_profile=profile,
            history=history,
            orchestration_context=orchestration_context,
            action_data=action_data,
        )
        result.text_additions.append(proposal or fallback)
        result.ops_log.append(_ops_log_entry(
            'geometry_preflight', {}, 'error', error=preflight_error,
        ))
        log_event(
            'tool_execution_failed',
            stage='geometry_preflight',
            error=preflight_error,
            tool_count=len(fc_list),
            repair_proposed=bool(proposal),
        )
        return result

    transactional = len(fc_list) > 1 and all(
        fc.get('plugin') in _PREFLIGHT_WIDGET_TYPES or fc.get('plugin') == 'layout'
        for fc in fc_list
    )

    for fc_data in fc_list:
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
                    request=_build_update_request(user_msg, brief, target, size),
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
                        request=_build_skin_request(user_msg, brief, target),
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
                request=_build_create_request(user_msg, args),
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
                except ValueError as exc:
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

async def process_chat_request(
    history: list[dict],
    ctx: NexusContext,
    pending_intent_id: str | None = None,
) -> dict:
    """
    Orquestra a requisição de chat: chama o LLM, executa function calls e retorna o payload final.

    Sempre retorna dict — nunca lança exceções de negócio.
    Não persiste no disco nem emite eventos Socket.IO (responsabilidade do handler).
    """
    active_profile = get_active_profile(ctx.user_profile_state)
    user_profile_id = active_profile.get('id') if active_profile else None
    latest_user_prompt = _latest_user_prompt(history)
    available_tool_names = get_available_tool_names()
    pending_status, pending_plan = await _consume_pending_intent(
        ctx,
        pending_intent_id,
        latest_user_prompt,
    )
    pending_payload = _pending_intent_followup_payload(
        pending_status,
        pending_plan,
        pending_intent_id,
        ctx.current_layout,
    )
    if pending_payload:
        return pending_payload

    expectation = _coverage_expectation(
        history,
        available_tool_names,
        ctx.current_layout,
    )
    capability_warnings = _capability_warnings(expectation)

    conflicting_fullscreen_tools = _fullscreen_creation_conflict(
        history,
        available_tool_names,
    )
    if pending_status != 'confirmed' and conflicting_fullscreen_tools:
        question = _fullscreen_creation_conflict_text(conflicting_fullscreen_tools)
        log_event(
            'chat_fullscreen_creation_conflict',
            tools=conflicting_fullscreen_tools,
        )
        payload: dict = {'status': 'success', 'text_response': question}
        if capability_warnings:
            payload['warnings'] = capability_warnings
        return payload

    # Fullscreen com widgets concorrentes é uma operação destrutiva. A pergunta e
    # o plano são determinísticos, portanto não dependem de o modelo repetir ou
    # reconstruir corretamente a autorização no turno seguinte.
    if pending_status != 'confirmed' and _needs_fullscreen_confirmation(history, ctx.current_layout):
        question = 'Posso liberar a tela para executar o plano completo?'
        plan = _build_fullscreen_pending_plan(
            history,
            ctx.current_layout,
            question,
            available_tool_names,
        )
        if plan:
            question = _fullscreen_confirmation_text(plan, ctx.current_layout)
            intent_id = await _store_pending_intent(ctx, plan)
            payload: dict = {
                'status': 'success',
                'text_response': question,
                'pending_intent_id': intent_id,
            }
            if capability_warnings:
                payload['warnings'] = capability_warnings
            return payload

    # Não desperdiça uma ida ao modelo quando a única criação pedida não existe
    # neste backend (caso observado: mídia + skin em Linux). A mensagem continua
    # em ``warnings`` para o desktop diferenciá-la da voz do assistente.
    if (
        pending_status != 'confirmed'
        and expectation.unavailable
        and expectation.allowed_creation == frozenset()
        and not expectation.required
        and not expectation.deterministic_calls
    ):
        return {
            'status': 'success',
            'text_response': None,
            'warnings': capability_warnings,
        }

    if pending_status == 'confirmed' and pending_plan:
        required_tool_names = set(pending_plan.get('required_tools', [])) & available_tool_names
        orchestration_context = _pending_orchestration_context(pending_plan, ctx.current_layout)
    else:
        required_tool_names = set(expectation.required)
        orchestration_context = _required_tools_orchestration_context(required_tool_names)

    # 1. Chamada ao LLM (com perfil ativo, se houver)
    t_llm_start = time.perf_counter()
    llm_kwargs: dict = {}
    if required_tool_names:
        llm_kwargs['required_tool_names'] = required_tool_names
    if orchestration_context:
        llm_kwargs['orchestration_context'] = orchestration_context
    action_data = await get_action_from_history(
        history,
        current_layout=ctx.current_layout,
        user_profile=active_profile,
        **llm_kwargs,
    )

    if action_data.get('status') != 'success':
        t_llm_ms = action_data.get('t_llm_ms') or int((time.perf_counter() - t_llm_start) * 1000)
        error_msg = action_data.get('message', 'Unknown error')
        log_event(
            'llm_call',
            t_llm_ms=t_llm_ms,
            t_total_ms=t_llm_ms,
            error=error_msg,
            error_reason=action_data.get('error_reason'),
            initial_model=action_data.get('initial_model'),
            model=action_data.get('model'),
            fallback_used=bool(action_data.get('fallback_used')),
            retry_count=int(action_data.get('retry_count') or 0),
            user_profile_id=user_profile_id,
            prompt_version=PROMPT_VERSION,
            tool_count=len(action_data.get('tools_sent') or []),
            tools_sent=action_data.get('tools_sent') or [],
        )
        activity_log.record_assistant_failure(prompt=latest_user_prompt, message=error_msg)
        return {'error': error_msg}

    remaining_required: set[str] = set()
    if required_tool_names and pending_status != 'confirmed':
        action_data['function_calls'] = _calls_allowed_by_turn_contract(
            list(action_data.get('function_calls') or []),
            expectation,
            defer_deterministic_calls=True,
        )
        remaining_required = await _complete_required_function_calls(
            action_data,
            history=history,
            current_layout=ctx.current_layout,
            user_profile=active_profile,
            required_tool_names=required_tool_names,
            orchestration_context=orchestration_context,
            deterministic_calls=expectation.deterministic_calls,
        )

    t_llm_ms = action_data.get('t_llm_ms') or int((time.perf_counter() - t_llm_start) * 1000)
    text_response = action_data.get('text_response')
    fc_list = action_data.get('function_calls') or []
    if pending_status != 'confirmed':
        fc_list = _calls_allowed_by_turn_contract(fc_list, expectation)
    layout_context_sent = action_data.get('layout_context_sent', '')

    if pending_status == 'confirmed' and pending_plan:
        fc_list, plan_error = _canonicalize_confirmed_plan_calls(
            pending_plan,
            fc_list,
            ctx.current_layout,
        )
        remaining_required = set() if not plan_error else required_tool_names
        if plan_error:
            capability_warnings.append(plan_error)

    if remaining_required:
        capability_warnings.append(
            'O plano não foi executado parcialmente porque ainda faltaram chamadas '
            f"obrigatórias: {', '.join(sorted(remaining_required))}."
        )
        fc_list = []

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
            t_generation_ms=0,
            tokens_in=action_data.get('tokens_in', 0),
            tokens_out=action_data.get('tokens_out', 0),
            user_profile_id=user_profile_id,
            widget_count=len((ctx.current_layout or {}).get('widgets', [])),
            model=action_data.get('model'),
            initial_model=action_data.get('initial_model'),
            fallback_used=bool(action_data.get('fallback_used')),
            retry_count=int(action_data.get('retry_count') or 0),
            generation_models=[],
            tools_sent=action_data.get('tools_sent'),
        )
        payload = {'status': 'success', 'text_response': text_response}
        if capability_warnings:
            payload['warnings'] = capability_warnings
        return payload

    fc_list = _ensure_adaptive_html_resize_calls(
        fc_list,
        ctx.current_layout,
        latest_user_prompt,
    )

    # 2. Executa todos os function calls (o estágio 2 — geração de HTML/skin dos
    # briefings — roda DENTRO do loop, com __last_added__ já resolvido)
    working_layout = copy.deepcopy(ctx.current_layout) if ctx.current_layout else {'columns': 2, 'widgets': []}
    expected_layout_signature = layout_structure_signature(working_layout)
    exec_result = await _execute_function_calls(
        fc_list,
        ctx,
        working_layout,
        user_profile_id,
        user_prompt=latest_user_prompt,
        history=history,
        orchestration_context=orchestration_context,
        action_data=action_data,
    )

    # 3. Voz do assistente e avisos de sistema seguem SEPARADOS: text_response é só
    # o texto do LLM; warnings vão em campo próprio — o desktop renderiza como nota
    # discreta fora da bolha do assistente (não misturar as duas vozes).
    warnings = capability_warnings + exec_result.text_additions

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
            plugin_namespace=_risk_plugin_namespace(exec_result),
        )
        auto_approve = is_auto_approved(risk_level)
        risk_level_str = risk_level.value
        result_payload.update({
            'operation': operation,
            'operation_summary': exec_result.last_summary,
            'resulting_layout': {
                'version': '1.0',
                'layout': exec_result.working_layout,
                'expected_layout_signature': expected_layout_signature,
            },
            'auto_approve': auto_approve,
            'risk_level': risk_level_str,
        })
        await _attach_pending_widget_decision(
            result_payload,
            ctx=ctx,
            exec_result=exec_result,
            expected_layout_signature=expected_layout_signature,
            auto_approve=auto_approve,
            risk_level=risk_level_str,
            route='chat',
        )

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
        t_generation_ms=exec_result.t_generation_ms,
        tokens_in=action_data.get('tokens_in', 0),
        tokens_out=action_data.get('tokens_out', 0),
        user_profile_id=user_profile_id,
        widget_count=len(exec_result.working_layout.get('widgets', [])),
        model=action_data.get('model'),
        initial_model=action_data.get('initial_model'),
        provider=action_data.get('provider'),
        initial_provider=action_data.get('initial_provider'),
        fallback_provider_used=bool(action_data.get('fallback_provider_used')),
        fallback_used=bool(action_data.get('fallback_used')),
        retry_count=int(action_data.get('retry_count') or 0),
        generation_models=sorted(exec_result.generation_models),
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
    ({'widget', 'html', 'calendario', 'calendário', 'jogo',
      'desenha', 'bonito', 'bonita', 'tema', 'skin'}, 'Desenhando o widget...'),
    ({'relogio', 'relógio', 'hora', 'horas'}, 'Ajustando o relógio...'),
    ({'cronometro', 'cronômetro'}, 'Preparando o cronômetro...'),
    ({'bateria', 'carga'}, 'Lendo a bateria...'),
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
    'clock': 'Ajustando o relógio',
    'stopwatch': 'Preparando o cronômetro',
    'battery': 'Lendo a bateria',
    'layout': 'Reorganizando o painel',
    'app': 'Preparando o atalho',
    'system': 'Preparando a ação',
}


def _thinking_message(user_msg: str | None) -> str:
    if requires_text_response([{'role': 'user', 'content': user_msg or ''}]):
        return 'Pensando na sua resposta...'
    tokens = set(re.findall(r'\w+', (user_msg or '').lower()))
    for keywords, msg in _THINKING_HINTS:
        if tokens & keywords:
            return msg
    return 'Pensando no seu painel...'


async def stream_chat_request(
    history: list[dict],
    ctx: NexusContext,
    pending_intent_id: str | None = None,
):
    """
    Async generator que produz eventos SSE para o endpoint /api/chat/stream.

    Eventos emitidos:
      thinking  — estado inicial
      text      — chunk de texto do LLM (resposta conversacional)
      tool_call — plugin sendo executado
      complete  — payload final (mesmo formato do /api/chat)
      error     — mensagem de erro
    """
    active_profile = get_active_profile(ctx.user_profile_state)
    user_profile_id = active_profile.get('id') if active_profile else None
    latest_user_prompt = _latest_user_prompt(history)
    available_tool_names = get_available_tool_names()
    pending_status, pending_plan = await _consume_pending_intent(
        ctx,
        pending_intent_id,
        latest_user_prompt,
    )

    yield _sse("thinking", {"content": _thinking_message(latest_user_prompt)})

    pending_payload = _pending_intent_followup_payload(
        pending_status,
        pending_plan,
        pending_intent_id,
        ctx.current_layout,
    )
    if pending_payload:
        message = str(pending_payload.get('text_response') or '')
        yield _sse('text', {'content': message})
        yield _sse('complete', {'result': pending_payload})
        return

    expectation = _coverage_expectation(
        history,
        available_tool_names,
        ctx.current_layout,
    )
    capability_warnings = _capability_warnings(expectation)
    conflicting_fullscreen_tools = _fullscreen_creation_conflict(
        history,
        available_tool_names,
    )
    if pending_status != 'confirmed' and conflicting_fullscreen_tools:
        question = _fullscreen_creation_conflict_text(conflicting_fullscreen_tools)
        log_event(
            'chat_fullscreen_creation_conflict',
            tools=conflicting_fullscreen_tools,
        )
        payload: dict = {'status': 'success', 'text_response': question}
        if capability_warnings:
            payload['warnings'] = capability_warnings
        yield _sse('text', {'content': question})
        yield _sse('complete', {'result': payload})
        return
    if pending_status != 'confirmed' and _needs_fullscreen_confirmation(history, ctx.current_layout):
        question = 'Posso liberar a tela para executar o plano completo?'
        plan = _build_fullscreen_pending_plan(
            history,
            ctx.current_layout,
            question,
            available_tool_names,
        )
        if plan:
            question = _fullscreen_confirmation_text(plan, ctx.current_layout)
            intent_id = await _store_pending_intent(ctx, plan)
            payload: dict = {
                'status': 'success',
                'text_response': question,
                'pending_intent_id': intent_id,
            }
            if capability_warnings:
                payload['warnings'] = capability_warnings
            yield _sse('text', {'content': question})
            yield _sse('complete', {'result': payload})
            return

    if (
        pending_status != 'confirmed'
        and expectation.unavailable
        and expectation.allowed_creation == frozenset()
        and not expectation.required
        and not expectation.deterministic_calls
    ):
        payload = {
            'status': 'success',
            'text_response': None,
            'warnings': capability_warnings,
        }
        yield _sse('complete', {'result': payload})
        return

    if pending_status == 'confirmed' and pending_plan:
        required_tool_names = set(pending_plan.get('required_tools', [])) & available_tool_names
        orchestration_context = _pending_orchestration_context(pending_plan, ctx.current_layout)
    else:
        required_tool_names = set(expectation.required)
        orchestration_context = _required_tools_orchestration_context(required_tool_names)

    accumulated_text = ""
    action_data: dict | None = None
    t_start = time.perf_counter()

    # 1. Consome o stream do LLM (com perfil ativo, se houver)
    stream_kwargs: dict = {}
    if required_tool_names:
        stream_kwargs['required_tool_names'] = required_tool_names
    if orchestration_context:
        stream_kwargs['orchestration_context'] = orchestration_context
    async for chunk in stream_llm_response(
        history,
        current_layout=ctx.current_layout,
        user_profile=active_profile,
        **stream_kwargs,
    ):
        if chunk["type"] == "text":
            accumulated_text += chunk["content"]
            yield _sse("text", {"content": chunk["content"]})
        elif chunk["type"] == "complete":
            action_data = chunk["result"]
        elif chunk["type"] == "error":
            # Erro do LLM (timeout/503) também precisa de telemetria — senão a taxa
            # de falha do caminho principal fica invisível nas métricas.
            t_llm_ms = int(chunk.get('t_llm_ms') or (
                (time.perf_counter() - t_start) * 1000
            ))
            log_event(
                'llm_call',
                t_llm_ms=t_llm_ms,
                t_total_ms=t_llm_ms,
                error=chunk["content"],
                error_reason=chunk.get('error_reason'),
                initial_model=chunk.get('initial_model'),
                model=chunk.get('model'),
                provider=chunk.get('provider'),
                initial_provider=chunk.get('initial_provider'),
                fallback_provider_used=bool(chunk.get('fallback_provider_used')),
                fallback_used=bool(chunk.get('fallback_used')),
                retry_count=int(chunk.get('retry_count') or 0),
                user_profile_id=user_profile_id,
                prompt_version=PROMPT_VERSION,
                tool_count=len(chunk.get('tools_sent') or []),
                tools_sent=chunk.get('tools_sent') or [],
            )
            yield _sse("error", {"content": chunk["content"]})
            return

    if not action_data or action_data.get("status") != "success":
        error_msg = action_data.get("message", "Erro na resposta do LLM") if action_data else "Sem resposta"
        log_event('llm_call', t_total_ms=int((time.perf_counter() - t_start) * 1000),
                  error=error_msg, user_profile_id=user_profile_id)
        activity_log.record_assistant_failure(prompt=_latest_user_prompt(history), message=error_msg)
        yield _sse("error", {"content": error_msg})
        return

    remaining_required: set[str] = set()
    if required_tool_names and pending_status != 'confirmed':
        action_data['function_calls'] = _calls_allowed_by_turn_contract(
            list(action_data.get('function_calls') or []),
            expectation,
            defer_deterministic_calls=True,
        )
        missing_before_repair = required_tool_names - {
            _tool_name_for_call(call) for call in action_data.get('function_calls') or []
        }
        if missing_before_repair:
            yield _sse('thinking', {'content': 'Concluindo todos os itens do pedido...'})
        remaining_required = await _complete_required_function_calls(
            action_data,
            history=history,
            current_layout=ctx.current_layout,
            user_profile=active_profile,
            required_tool_names=required_tool_names,
            orchestration_context=orchestration_context,
            deterministic_calls=expectation.deterministic_calls,
        )

    # Telemetria do LLM agora disponível no chunk 'complete' (ver llm.stream_llm_response)
    t_llm_ms = action_data.get("t_llm_ms", 0)
    tokens_in = action_data.get("tokens_in", 0)
    tokens_out = action_data.get("tokens_out", 0)
    layout_context_sent = action_data.get("layout_context_sent", "")
    text_response = accumulated_text or action_data.get("text_response")

    fc_list = action_data.get("function_calls") or []
    if pending_status != 'confirmed':
        fc_list = _calls_allowed_by_turn_contract(fc_list, expectation)

    if pending_status == 'confirmed' and pending_plan:
        fc_list, plan_error = _canonicalize_confirmed_plan_calls(
            pending_plan,
            fc_list,
            ctx.current_layout,
        )
        remaining_required = set() if not plan_error else required_tool_names
        if plan_error:
            capability_warnings.append(plan_error)

    if remaining_required:
        capability_warnings.append(
            'O plano não foi executado parcialmente porque ainda faltaram chamadas '
            f"obrigatórias: {', '.join(sorted(remaining_required))}."
        )
        fc_list = []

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
            t_generation_ms=0,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            user_profile_id=user_profile_id,
            widget_count=len((ctx.current_layout or {}).get("widgets", [])),
            model=action_data.get("model"),
            initial_model=action_data.get("initial_model"),
            fallback_used=bool(action_data.get("fallback_used")),
            retry_count=int(action_data.get("retry_count") or 0),
            generation_models=[],
            tools_sent=action_data.get("tools_sent"),
        )
        payload = {"status": "success", "text_response": text_response}
        if capability_warnings:
            payload['warnings'] = capability_warnings
        yield _sse("complete", {"result": payload})
        return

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
    # Os rótulos de progresso (SSE) devem refletir o que será executado: a
    # guarda remove+recria barra a recriação dentro do executor, então ela já
    # sai daqui (mesma isenção para plano confirmado).
    if _CONFIRMED_PLAN_MARKER not in (orchestration_context or ''):
        effective_fc_list, _ = _split_remove_recreate_calls(
            effective_fc_list, ctx.current_layout,
        )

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
    expected_layout_signature = layout_structure_signature(working_layout)
    exec_result = await _execute_function_calls(
        fc_list,
        ctx,
        working_layout,
        user_profile_id,
        user_prompt=latest_user_prompt,
        history=history,
        orchestration_context=orchestration_context,
        action_data=action_data,
    )

    # 4. Monta o payload final — voz do LLM e avisos de sistema em campos separados
    # (o desktop renderiza warnings como nota discreta, fora da bolha do assistente)
    warnings = capability_warnings + exec_result.text_additions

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
            plugin_namespace=_risk_plugin_namespace(exec_result),
        )
        auto_approve = is_auto_approved(risk_level)
        risk_level_str = risk_level.value
        result_payload.update({
            "operation": operation,
            "operation_summary": exec_result.last_summary,
            "resulting_layout": {
                "version": "1.0",
                "layout": exec_result.working_layout,
                "expected_layout_signature": expected_layout_signature,
            },
            "auto_approve": auto_approve,
            "risk_level": risk_level_str,
        })
        await _attach_pending_widget_decision(
            result_payload,
            ctx=ctx,
            exec_result=exec_result,
            expected_layout_signature=expected_layout_signature,
            auto_approve=auto_approve,
            risk_level=risk_level_str,
            route='chat_stream',
        )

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
        t_generation_ms=exec_result.t_generation_ms,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        user_profile_id=user_profile_id,
        widget_count=len(exec_result.working_layout.get("widgets", [])),
        model=action_data.get("model"),
        initial_model=action_data.get("initial_model"),
        provider=action_data.get("provider"),
        initial_provider=action_data.get("initial_provider"),
        fallback_provider_used=bool(action_data.get("fallback_provider_used")),
        fallback_used=bool(action_data.get("fallback_used")),
        retry_count=int(action_data.get("retry_count") or 0),
        generation_models=sorted(exec_result.generation_models),
        tools_sent=action_data.get("tools_sent"),
    )

    yield _sse("complete", {"result": result_payload})
