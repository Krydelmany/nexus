"""Um turno do chat, do pedido ao payload — o mesmo fluxo para /api/chat e o stream.

Antes havia dois fluxos quase iguais (normal e streaming) com regras por palavra
na frente e atrás do modelo. Agora:

1. o modelo recebe a conversa, o painel e TODAS as tools;
2. o laço (``conversation.agent``) executa num rascunho e devolve os resultados
   ao modelo até ele terminar (no máximo 3 rodadas);
3. o risco das operações decide: aplica direto ou espera aprovação humana;
4. o payload leva a resposta final e um registro do que foi feito
   (``history_entry``), que volta ao modelo no próximo turno.
"""

from __future__ import annotations

import asyncio
import contextlib
import copy
import json
import re
from typing import AsyncIterator

from layout_grid import layout_structure_signature
from llm import HTML_PROGRESS, get_action_from_history, stream_llm_response
from nexus_context import NexusContext
from risk import classify_risk, is_auto_approved
from user_profile_store import get_active_profile

from .agent import (
    MEMORY_APPROVED,
    MEMORY_DONE,
    MEMORY_PENDING,
    MEMORY_REJECTED,
    AgentOutcome,
    memory_note,
    run_agent,
)
from .executor import (
    _HTML_BRIEF_KEYS,
    HTML_TURN_STATE,
    _attach_pending_widget_decision,
    _execute_function_calls,
    _risk_plugin_namespace,
    announced_calls,
    merge_results,
    resolve_last_added,
)
from .telemetry import latest_user_prompt, record_llm_call, record_llm_failure

# Quantas falas recentes da pessoa o gerador de HTML/skin recebe como contexto.
_REQUEST_CONTEXT_MESSAGES = 3

_THINKING_HINTS: list[tuple[set[str], str]] = [
    ({'clima', 'tempo', 'temperatura', 'previsao', 'previsão'}, 'Consultando o clima...'),
    ({'timer', 'pomodoro'}, 'Preparando seu timer...'),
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
    'app': 'Preparando o atalho',
    'system': 'Preparando a ação',
    'layout': 'Reorganizando o painel',
}


def thinking_message(user_msg: str | None) -> str:
    tokens = set(re.findall(r'\w+', (user_msg or '').lower()))
    for keywords, msg in _THINKING_HINTS:
        if tokens & keywords:
            return msg
    return 'Pensando...'


def request_context(history: list[dict]) -> str:
    """As falas recentes da pessoa, para o gerador que não vê a conversa.

    "Cria uma skin do Cara de Barro" → "no media player": o tema está na fala
    anterior. Sem regra de palavra: as últimas falas vão juntas, a última por fim.
    """
    users = [
        str(m.get('content')).strip()
        for m in history or []
        if m.get('role') == 'user' and str(m.get('content') or '').strip()
    ][-_REQUEST_CONTEXT_MESSAGES:]
    if len(users) <= 1:
        return users[0] if users else ''
    earlier = '\n'.join(f'- {text}' for text in users[:-1])
    return f"{users[-1]}\n\n(Falas anteriores da pessoa, mais antigas primeiro:\n{earlier})"


_APPROVAL_NOTE = (
    'Estas mudanças só valem depois que a pessoa aprovar no Desktop. '
    'Diga que preparou e que falta a aprovação — não diga que já aplicou.'
)


def _needs_approval(result) -> bool:
    if not result.ops_performed:
        return False
    risk = classify_risk(result.ops_performed, plugin_namespace=_risk_plugin_namespace(result))
    return not is_auto_approved(risk)


def _history_entry(text: str | None, memory: str | None) -> str | None:
    parts = [part for part in (text, memory) if part]
    return '\n\n'.join(parts) or None


async def chat_turn(history: list[dict], ctx: NexusContext, *, stream: bool, route: str) -> AsyncIterator[dict]:
    """Eventos: ``thinking``, ``text``, ``tool_call``, ``complete`` (payload) ou ``error``."""
    active_profile = get_active_profile(ctx.user_profile_state)
    user_profile_id = active_profile.get('id') if active_profile else None
    latest = latest_user_prompt(history)
    context = request_context(history)
    yield {'type': 'thinking', 'content': thinking_message(latest)}

    original_layout = copy.deepcopy(ctx.current_layout) if ctx.current_layout else {'columns': 2, 'widgets': []}
    expected_layout_signature = layout_structure_signature(original_layout)

    async def model_stream(messages: list[dict], tool_choice: str):
        if stream:
            async for event in stream_llm_response(
                messages, current_layout=ctx.current_layout, user_profile=active_profile,
                tool_choice=tool_choice,
            ):
                yield event
            return
        result = await get_action_from_history(
            messages, current_layout=ctx.current_layout, user_profile=active_profile,
            tool_choice=tool_choice,
        )
        if result.get('status') == 'success':
            yield {'type': 'complete', 'result': result}
        else:
            yield {'type': 'error', 'content': result.get('message') or 'Erro na resposta do LLM', **result}

    last_added: dict[str, str | None] = {'id': None}

    async def execute(internal_calls: list[dict], working_layout: dict):
        result = await _execute_function_calls(
            resolve_last_added(internal_calls, last_added['id']), ctx, working_layout, user_profile_id,
            user_prompt=latest, request_context=context,
        )
        if result.all_new_widgets:
            last_added['id'] = result.all_new_widgets[-1].get('id')
        return result

    # O laço roda numa tarefa à parte para que o andamento da geração de HTML
    # ("Pensando no visual... 40 s") chegue à pessoa enquanto a tool ainda executa.
    events: asyncio.Queue = asyncio.Queue()
    finished = object()

    async def run_loop() -> None:
        # ContextVars valem só dentro desta tarefa: um estado por pedido.
        HTML_PROGRESS.set(lambda message: events.put_nowait({'type': 'thinking', 'content': message}))
        HTML_TURN_STATE.set({'html_failed': False})
        try:
            async for agent_event in run_agent(
                history, current_layout=ctx.current_layout,
                model_stream=model_stream, execute=execute, merge=merge_results,
                approval_note=lambda result: _APPROVAL_NOTE if _needs_approval(result) else None,
            ):
                events.put_nowait(agent_event)
        except Exception as exc:  # a falha volta para quem consome a fila
            events.put_nowait({'type': '__raise__', 'error': exc})
        finally:
            events.put_nowait(finished)

    async def agent_events():
        task = asyncio.create_task(run_loop())
        try:
            while (item := await events.get()) is not finished:
                if item['type'] == '__raise__':
                    raise item['error']
                yield item
        finally:
            if not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task

    outcome: AgentOutcome | None = None
    announced_drawing = False
    rounds_announced = 0
    async for event in agent_events():
        if event['type'] in ('text', 'thinking'):
            yield event
        elif event['type'] == 'tool_calls':
            rounds_announced += 1
            if rounds_announced > 1:
                yield {'type': 'thinking', 'content': 'Continuando o pedido...'}
            effective = announced_calls(event['internal'], event['layout'], latest)
            for fc in effective:
                yield {
                    'type': 'tool_call', 'plugin': fc['plugin'], 'action': fc['action'],
                    'label': _PLUGIN_LABELS.get(fc['plugin'], 'Trabalhando nisso'),
                }
            if not announced_drawing and any((fc['plugin'], fc['action']) in _HTML_BRIEF_KEYS for fc in effective):
                # A geração leva segundos: a pessoa não deve achar que travou.
                announced_drawing = True
                yield {'type': 'thinking', 'content': 'Desenhando o widget...'}
        elif event['type'] == 'done':
            outcome = event['outcome']

    result = outcome.result if outcome else None
    if outcome is None or (outcome.error and not (result and result.ops_performed)):
        error = (outcome.error if outcome else None) or {'content': 'Sem resposta'}
        record_llm_failure(error, user_profile_id=user_profile_id, history=history)
        yield {'type': 'error', 'content': error.get('content') or error.get('message') or 'Erro na resposta do LLM'}
        return

    warnings = list(outcome.warnings)
    if outcome.error:
        warnings.append(outcome.error.get('content') or 'A resposta foi interrompida.')
    payload: dict = {'status': 'success', 'text_response': outcome.text}

    auto_approve: bool | None = None
    risk_level: str | None = None
    operation: str | None = None
    if result is not None and result.ops_performed:
        operation = result.ops_performed[-1] if len(result.ops_performed) == 1 else 'compound'
        risk = classify_risk(result.ops_performed, plugin_namespace=_risk_plugin_namespace(result))
        auto_approve = is_auto_approved(risk)
        risk_level = risk.value
        payload.update(result.extra_payload)
        payload.update({
            'operation': operation,
            'operation_summary': result.last_summary,
            'resulting_layout': {
                'version': '1.0',
                'layout': result.working_layout,
                'expected_layout_signature': expected_layout_signature,
            },
            'auto_approve': auto_approve,
            'risk_level': risk_level,
        })
        await _attach_pending_widget_decision(
            payload, ctx=ctx, exec_result=result,
            expected_layout_signature=expected_layout_signature,
            auto_approve=auto_approve, risk_level=risk_level, route=route,
        )
    if warnings:
        payload['warnings'] = warnings
    # O que volta ao modelo no próximo turno: a resposta e o registro do que foi
    # feito. Com aprovação pendente, o Desktop troca pela versão aprovada/recusada.
    if auto_approve is False:
        entry = _history_entry(outcome.text, memory_note(outcome.internal_calls, result, MEMORY_PENDING))
        payload['history_entry_approved'] = _history_entry(
            outcome.text, memory_note(outcome.internal_calls, result, MEMORY_APPROVED))
        payload['history_entry_rejected'] = _history_entry(
            outcome.text, memory_note(outcome.internal_calls, result, MEMORY_REJECTED))
    else:
        entry = _history_entry(outcome.text, memory_note(outcome.internal_calls, result, MEMORY_DONE))
    if entry:
        payload['history_entry'] = entry

    usage = outcome.usage
    last = usage.last or {}
    record_llm_call(
        history=history,
        layout_context_sent=last.get('layout_context_sent', ''),
        function_calls=[
            {'plugin': call.get('plugin'), 'action': call.get('action'), 'args': call.get('args')}
            for call in outcome.calls
        ],
        text_response=outcome.text,
        ops_log=result.ops_log if result else [],
        auto_approve=auto_approve,
        risk_level=risk_level,
        operation=operation,
        plugin_namespace=result.extra_payload.get('plugin_namespace') if result else None,
        action=result.extra_payload.get('action') if result else None,
        t_llm_ms=usage.t_llm_ms,
        t_plugin_ms=result.t_plugin_ms if result else 0,
        t_generation_ms=result.t_generation_ms if result else 0,
        tokens_in=usage.tokens_in,
        tokens_out=usage.tokens_out,
        user_profile_id=user_profile_id,
        widget_count=len((result.working_layout if result else original_layout).get('widgets', [])),
        model=last.get('model'),
        initial_model=last.get('initial_model'),
        provider=last.get('provider'),
        initial_provider=last.get('initial_provider'),
        fallback_provider_used=bool(last.get('fallback_provider_used')),
        fallback_used=bool(last.get('fallback_used')),
        retry_count=usage.retry_count,
        generation_models=sorted(result.generation_models) if result else [],
        tools_sent=last.get('tools_sent'),
        agent_rounds=outcome.rounds,
        llm_calls=usage.calls,
    )
    yield {'type': 'complete', 'payload': payload}


async def process_chat_request(
    history: list[dict],
    ctx: NexusContext,
    pending_intent_id: str | None = None,
) -> dict:
    """Payload final do turno (rota /api/chat). Nunca lança exceções de negócio.

    ``pending_intent_id`` fica por compatibilidade com o Desktop: confirmações agora
    são conversa normal (o modelo vê o que perguntou) e a aprovação de risco alto
    continua no fluxo de propostas.
    """
    async for event in chat_turn(history, ctx, stream=False, route='chat'):
        if event['type'] == 'complete':
            return event['payload']
        if event['type'] == 'error':
            return {'error': event['content']}
    return {'error': 'Sem resposta'}


def _sse(event_type: str, data: dict) -> str:
    return f"data: {json.dumps({'type': event_type, **data})}\n\n"


async def stream_chat_request(
    history: list[dict],
    ctx: NexusContext,
    pending_intent_id: str | None = None,
):
    """SSE para /api/chat/stream: thinking, text, tool_call, complete ou error."""
    async for event in chat_turn(history, ctx, stream=True, route='chat_stream'):
        kind = event['type']
        if kind == 'complete':
            yield _sse('complete', {'result': event['payload']})
            return
        data = {key: value for key, value in event.items() if key != 'type'}
        yield _sse(kind, data)
        if kind == 'error':
            return
