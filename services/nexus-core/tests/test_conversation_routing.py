"""Regressões dos diálogos reais: conselho, corte e escolha contextual."""

import asyncio
import copy
import json
import logging

import pytest

import chat_service
from intent_signals import is_short_affirmative
from nexus_context import NexusContext
from tool_selection import select_tool_schemas


LAYOUT = {
    'columns': 2,
    'rows': 4,
    'widgets': [{
        'id': 'sys_monitor', 'type': 'system_monitor', 'label': 'Monitor de Sistema',
        'size': 'large', 'gridColumn': 0, 'gridRow': 0,
    }],
}
TOOLS = {
    'layout_apply_skin', 'system_stats_get', 'pomodoro_create',
    'ai_dynamic_html_create', 'layout_remove_widget', 'layout_reorder_widget',
    'layout_change_columns',
}
SCHEMAS = [{'name': name} for name in sorted(TOOLS)]
OFFER = (
    'Sugiro 1. Cyberpunk HUD; 2. Terminal Hacker; 3. Industrial Âmbar. '
    'Recomendo Terminal pela legibilidade. Qual você prefere?'
)


def _history(reply):
    return [
        {'role': 'user', 'content': 'quais skins vc sugere do monitor de sistemas'},
        {'role': 'model', 'content': OFFER},
        {'role': 'user', 'content': reply},
    ]


@pytest.mark.parametrize('prompt', [
    'então crie uma skin para o Monitor de Sistema, mas qual vc sugere',
    'crie uma skin para o monitor, qual vc sugere?',
    'crie um monitor e um pomodoro, mas antes me ajuda a escolher',
    'muda o monitor para tela cheia, mas qual tamanho você recomenda?',
    'qual skin vc sugere para monitor de sistema?',
    'como remover o monitor?',
    'me ajuda a entender a diferença entre CPU e RAM',
    'me recomenda um widget para produtividade',
    'sugira um tema para o monitor',
    'faz o',
    'aplica a...',
    'sim, remova o',
])
def test_conversation_never_enables_tools_repairs_or_fullscreen_plans(prompt):
    history = _history(prompt)
    expectation = chat_service._coverage_expectation(history, TOOLS, LAYOUT)

    assert select_tool_schemas(SCHEMAS, history, LAYOUT) == []
    assert expectation.required == set()
    assert expectation.unavailable == set()
    assert expectation.deterministic_calls == ()
    assert not chat_service._needs_fullscreen_confirmation(history, LAYOUT)
    assert not chat_service._fullscreen_creation_conflict(history, TOOLS)
    assert chat_service._thinking_message(prompt) == 'Pensando na sua resposta...'
    assert chat_service._calls_allowed_by_turn_contract(
        [{'plugin': 'layout', 'action': 'apply_skin', 'args': {}}],
        expectation, record_telemetry=False,
    ) == []


@pytest.mark.parametrize('reply', [
    'faz o 2', '2', 'a segunda', 'coloque qual vc sugere',
    'aplique a que você recomenda', 'Terminal Hacker',
])
def test_complete_choices_keep_skin_available_without_extra_widgets(reply):
    history = _history(reply)
    selected = {schema['name'] for schema in select_tool_schemas(SCHEMAS, history, LAYOUT)}
    expectation = chat_service._coverage_expectation(history, TOOLS, LAYOUT)

    assert selected == {'layout_apply_skin'}
    assert expectation.required == set()
    assert expectation.deterministic_calls == ()


@pytest.mark.parametrize('reply', ['faz o', 'sim, faça o', 'sim, remova o', 'aplica a'])
def test_incomplete_commands_do_not_confirm_pending_destructive_plans(reply):
    assert not is_short_affirmative(reply)


@pytest.mark.parametrize('streaming', [False, True])
def test_chat_does_not_execute_model_calls_for_advice(monkeypatch, streaming):
    ctx = NexusContext(logger=logging.getLogger('test'), plugins={})
    ctx.current_layout = copy.deepcopy(LAYOUT)
    monkeypatch.setattr(chat_service, 'get_available_tool_names', lambda: TOOLS)
    monkeypatch.setattr(chat_service, 'log_event', lambda *args, **kwargs: None)
    monkeypatch.setattr(chat_service, 'write_trace', lambda *args, **kwargs: None)
    answer = 'Sugiro Terminal pela legibilidade. Quer esse ou Cyberpunk?'
    result = {
        'status': 'success', 'text_response': answer,
        'function_calls': [{'plugin': 'layout', 'action': 'remove_widget',
                            'args': {'widget_id': 'sys_monitor'}}],
        't_llm_ms': 1, 'model': 'fake',
    }

    async def fake_llm(history, **kwargs):
        assert not kwargs.get('required_tool_names')
        assert not kwargs.get('forced_tool_names')
        return copy.deepcopy(result)

    async def fake_stream(history, **kwargs):
        assert not kwargs.get('required_tool_names')
        yield {'type': 'text', 'content': answer}
        yield {'type': 'complete', 'result': copy.deepcopy(result)}

    async def unexpected_execution(*args, **kwargs):
        pytest.fail('Um conselho não pode executar alterações no painel')

    monkeypatch.setattr(chat_service, 'get_action_from_history', fake_llm)
    monkeypatch.setattr(chat_service, 'stream_llm_response', fake_stream)
    monkeypatch.setattr(chat_service, '_execute_function_calls', unexpected_execution)
    history = _history('crie uma skin para o monitor, mas qual vc sugere')

    async def run():
        if streaming:
            events = [json.loads(chunk.removeprefix('data: ').strip())
                      async for chunk in chat_service.stream_chat_request(history, ctx)]
            assert not any(event.get('type') == 'tool_call' for event in events)
            return events[-1]['result']
        return await chat_service.process_chat_request(history, ctx)

    response = asyncio.run(run())
    assert response['text_response'] == answer
    assert ctx.current_layout == LAYOUT
