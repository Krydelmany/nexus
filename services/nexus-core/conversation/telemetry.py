"""Telemetria do turno do chat: trace legível, evento ``llm_call`` e diário de atividade."""

import activity_log
from llm_trace import write_trace
from metrics import log_event
from prompts.system_prompt import PROMPT_VERSION


def latest_user_prompt(history: list[dict]) -> str | None:
    """Última mensagem do usuário no histórico."""
    for msg in reversed(history or []):
        if msg.get('role') == 'user':
            content = msg.get('content')
            if isinstance(content, str) and content.strip():
                return content.strip()
    return None


def record_llm_call(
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
    agent_rounds: int = 1,
    llm_calls: int = 1,
) -> None:
    """
    Ponto ÚNICO de telemetria do turno: trace legível (`llm_trace`) + evento
    `llm_call` + diário de atividade. Tokens e tempo somam todas as chamadas do
    laço (`llm_calls`), não só a primeira.

    `t_total_ms = t_llm_ms + t_generation_ms + t_plugin_ms` (custo do pipeline,
    sem overhead de HTTP).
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
        agent_rounds=agent_rounds,
        llm_calls=llm_calls,
    )
    # Diário de atividade: o pedido, o que foi feito e se precisou de aprovação.
    activity_log.record_assistant_turn(
        prompt=latest_user_prompt(history),
        changes=[op['summary'] for op in ops_log if op.get('summary') and op.get('status') == 'ok'],
        auto_approve=auto_approve,
        risk_level=risk_level,
        duration_ms=t_total_ms,
        provider=provider,
        model=model,
        fallback_used=fallback_used or fallback_provider_used,
    )


def record_llm_failure(error: dict, *, user_profile_id: str | None, history: list[dict]) -> None:
    """A falha do LLM também entra nas métricas — senão a taxa de erro some."""
    log_event(
        'llm_call',
        t_llm_ms=int(error.get('t_llm_ms') or 0),
        t_total_ms=int(error.get('t_llm_ms') or 0),
        error=error.get('content') or error.get('message'),
        error_reason=error.get('error_reason'),
        initial_model=error.get('initial_model'),
        model=error.get('model'),
        provider=error.get('provider'),
        initial_provider=error.get('initial_provider'),
        fallback_provider_used=bool(error.get('fallback_provider_used')),
        fallback_used=bool(error.get('fallback_used')),
        retry_count=int(error.get('retry_count') or 0),
        user_profile_id=user_profile_id,
        prompt_version=PROMPT_VERSION,
        tool_count=len(error.get('tools_sent') or []),
        tools_sent=error.get('tools_sent') or [],
    )
    activity_log.record_assistant_failure(
        prompt=latest_user_prompt(history),
        message=error.get('content') or error.get('message') or 'erro',
    )
