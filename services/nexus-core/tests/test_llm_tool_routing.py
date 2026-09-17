import asyncio
from types import SimpleNamespace

import llm
import pytest


def _schema(name: str) -> dict:
    return {
        'name': name,
        'description': name,
        'parameters': {'type': 'OBJECT', 'properties': {}},
    }


def _tool_names(config) -> list[str]:
    if not config.tools:
        return []
    return [
        declaration.name
        for tool in config.tools
        for declaration in tool.function_declarations
    ]


@pytest.mark.parametrize('streaming', [False, True])
@pytest.mark.parametrize('with_valid_call', [False, True])
def test_unoffered_tool_rejects_the_entire_batch(monkeypatch, streaming, with_valid_call):
    schemas = [_schema('timer_create'), _schema('pomodoro_create')]
    calls = []
    if with_valid_call:
        calls.append(SimpleNamespace(name='timer_create', args={'duration': 300}))
    calls.append(SimpleNamespace(name='pomodoro_create', args={}))

    async def fake_generate_content(**kwargs):
        assert _tool_names(kwargs['config']) == (['timer_create'] if with_valid_call else [])
        return SimpleNamespace(
            usage_metadata=SimpleNamespace(prompt_token_count=10, candidates_token_count=3),
            text=None, function_calls=calls,
        )

    async def fake_generate_content_stream(**kwargs):
        assert _tool_names(kwargs['config']) == (['timer_create'] if with_valid_call else [])

        async def chunks():
            for call in calls:
                yield SimpleNamespace(candidates=[SimpleNamespace(
                    content=SimpleNamespace(parts=[SimpleNamespace(text=None, function_call=call)]),
                )])
        return chunks()

    monkeypatch.setattr(llm, 'GEMINI_API_KEY', 'test-key')
    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: (
        schemas, {'timer_create': ('timer', 'create'), 'pomodoro_create': ('pomodoro', 'create')},
    ))
    monkeypatch.setattr(llm.client.aio.models, 'generate_content', fake_generate_content)
    monkeypatch.setattr(llm.client.aio.models, 'generate_content_stream', fake_generate_content_stream)
    history = [{'role': 'user', 'content': 'cria um timer de 5 minutos' if with_valid_call else 'oi'}]

    if streaming:
        async def collect():
            return [chunk async for chunk in llm.stream_llm_response(history)]
        chunks = asyncio.run(collect())
        assert chunks[-1]['type'] == 'error'
        assert chunks[-1]['error_reason'] == 'UNSELECTED_TOOL'
        assert not any(chunk['type'] == 'complete' for chunk in chunks)
    else:
        result = asyncio.run(llm.get_action_from_history(history))
        assert result['status'] == 'error'
        assert result['error_reason'] == 'UNSELECTED_TOOL'
        assert result['function_calls'] == []


def test_non_streaming_request_sends_only_selected_tools(monkeypatch):
    schemas = [_schema('timer_create'), _schema('weather_get')]
    captured = {}

    async def fake_generate_content(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace(
            usage_metadata=SimpleNamespace(
                prompt_token_count=120,
                candidates_token_count=8,
            ),
            text='Qual duração você prefere?',
            function_calls=[],
        )

    monkeypatch.setattr(llm, 'GEMINI_API_KEY', 'test-key')
    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: (
        schemas,
        {
            'timer_create': ('timer', 'create'),
            'weather_get': ('weather', 'get'),
        },
    ))
    monkeypatch.setattr(llm.client.aio.models, 'generate_content', fake_generate_content)

    result = asyncio.run(llm.get_action_from_history([
        {'role': 'user', 'content': 'cria um timer'},
    ]))

    assert _tool_names(captured['config']) == ['timer_create']
    assert result['tools_sent'] == ['timer_create']


def test_streaming_conversation_sends_no_tools(monkeypatch):
    schemas = [_schema('timer_create'), _schema('weather_get')]
    captured = {}

    async def fake_generate_content_stream(**kwargs):
        captured.update(kwargs)

        async def chunks():
            yield SimpleNamespace(
                usage_metadata=SimpleNamespace(
                    prompt_token_count=80,
                    candidates_token_count=3,
                ),
                candidates=[SimpleNamespace(
                    content=SimpleNamespace(parts=[SimpleNamespace(
                        text='Bom dia!',
                        function_call=None,
                    )]),
                )],
            )

        return chunks()

    monkeypatch.setattr(llm, 'GEMINI_API_KEY', 'test-key')
    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: (
        schemas,
        {
            'timer_create': ('timer', 'create'),
            'weather_get': ('weather', 'get'),
        },
    ))
    monkeypatch.setattr(
        llm.client.aio.models,
        'generate_content_stream',
        fake_generate_content_stream,
    )

    async def collect():
        return [item async for item in llm.stream_llm_response([
            {'role': 'user', 'content': 'bom dia! tudo bem por aí?'},
        ])]

    chunks = asyncio.run(collect())
    complete = chunks[-1]['result']

    assert captured['config'].tools is None
    assert complete['tools_sent'] == []
    assert complete['text_response'] == 'Bom dia!'


def test_non_streaming_fallback_reports_full_latency_and_retry_metadata(monkeypatch):
    attempted_models: list[str] = []
    events: list[tuple[str, dict]] = []

    async def fake_generate_content(**kwargs):
        attempted_models.append(kwargs['model'])
        if len(attempted_models) == 1:
            raise RuntimeError('primary unavailable')
        return SimpleNamespace(
            usage_metadata=SimpleNamespace(
                prompt_token_count=40,
                candidates_token_count=4,
            ),
            text='Fallback concluído.',
            function_calls=[],
        )

    async def no_retry_delay(_seconds):
        return None

    times = iter([100.0, 102.5])
    monkeypatch.setattr(llm, 'GEMINI_API_KEY', 'test-key')
    monkeypatch.setattr(llm, '_current_model', 'primary-model')
    monkeypatch.setattr(llm, '_FALLBACK_MODEL', 'fallback-model')
    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: ([], {}))
    monkeypatch.setattr(llm.client.aio.models, 'generate_content', fake_generate_content)
    monkeypatch.setattr(llm.asyncio, 'sleep', no_retry_delay)
    monkeypatch.setattr(llm.time, 'perf_counter', lambda: next(times))
    monkeypatch.setattr(
        llm,
        'log_event',
        lambda event, **payload: events.append((event, payload)),
    )

    result = asyncio.run(llm.get_action_from_history([
        {'role': 'user', 'content': 'bom dia'},
    ]))

    assert attempted_models == ['primary-model', 'fallback-model']
    assert result['t_llm_ms'] == 2500
    assert result['initial_model'] == 'primary-model'
    assert result['model'] == 'fallback-model'
    assert result['fallback_used'] is True
    assert result['retry_count'] == 1
    assert events == [(
        'llm_retry',
        {
            'attempt': 1,
            'retry_count': 1,
            'reason': 'RuntimeError',
            'initial_model': 'primary-model',
            'model': 'fallback-model',
            'fallback_used': True,
            'delay_s': 1,
        },
    )]


def test_streaming_fallback_reports_model_transition(monkeypatch):
    attempted_models: list[str] = []
    events: list[tuple[str, dict]] = []

    async def fake_generate_content_stream(**kwargs):
        attempted_models.append(kwargs['model'])
        if len(attempted_models) == 1:
            raise RuntimeError('stream unavailable')

        async def chunks():
            yield SimpleNamespace(
                usage_metadata=SimpleNamespace(
                    prompt_token_count=30,
                    candidates_token_count=3,
                ),
                candidates=[SimpleNamespace(
                    content=SimpleNamespace(parts=[SimpleNamespace(
                        text='Resposta recuperada.',
                        function_call=None,
                    )]),
                )],
            )

        return chunks()

    times = iter([200.0, 201.75])
    monkeypatch.setattr(llm, 'GEMINI_API_KEY', 'test-key')
    monkeypatch.setattr(llm, '_current_model', 'primary-model')
    monkeypatch.setattr(llm, '_FALLBACK_MODEL', 'fallback-model')
    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: ([], {}))
    monkeypatch.setattr(
        llm.client.aio.models,
        'generate_content_stream',
        fake_generate_content_stream,
    )
    monkeypatch.setattr(llm.time, 'perf_counter', lambda: next(times))
    monkeypatch.setattr(
        llm,
        'log_event',
        lambda event, **payload: events.append((event, payload)),
    )

    async def collect():
        return [item async for item in llm.stream_llm_response([
            {'role': 'user', 'content': 'bom dia'},
        ])]

    chunks = asyncio.run(collect())
    complete = chunks[-1]['result']

    assert attempted_models == ['primary-model', 'fallback-model']
    assert complete['t_llm_ms'] == 1750
    assert complete['initial_model'] == 'primary-model'
    assert complete['model'] == 'fallback-model'
    assert complete['fallback_used'] is True
    assert complete['retry_count'] == 1
    assert events[0] == (
        'llm_retry',
        {
            'attempt': 1,
            'retry_count': 1,
            'reason': 'RuntimeError',
            'initial_model': 'primary-model',
            'model': 'fallback-model',
            'fallback_used': True,
            'delay_s': 0,
        },
    )


def test_interrupted_stream_never_emits_complete_or_partial_tools(monkeypatch):
    async def fake_generate_content_stream(**_kwargs):
        async def chunks():
            yield SimpleNamespace(
                usage_metadata=None,
                candidates=[SimpleNamespace(
                    content=SimpleNamespace(parts=[SimpleNamespace(
                        text='Começando a operação com segurança e mais detalhes.',
                        function_call=None,
                    )]),
                )],
            )
            raise RuntimeError('connection dropped')

        return chunks()

    monkeypatch.setattr(llm, 'GEMINI_API_KEY', 'test-key')
    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: ([], {}))
    monkeypatch.setattr(
        llm.client.aio.models,
        'generate_content_stream',
        fake_generate_content_stream,
    )

    async def collect():
        return [item async for item in llm.stream_llm_response([
            {'role': 'user', 'content': 'faça duas operações'},
        ])]

    chunks = asyncio.run(collect())

    assert chunks[-1]['type'] == 'error'
    assert chunks[-1]['error_reason'] == 'RuntimeError'
    assert chunks[-1]['retry_count'] == 0
    assert all(chunk['type'] != 'complete' for chunk in chunks)


def test_non_streaming_terminal_failure_is_not_reported_as_success(monkeypatch):
    async def always_fail(**_kwargs):
        raise RuntimeError('unavailable')

    async def no_retry_delay(_seconds):
        return None

    times = iter([10.0, 14.0])
    monkeypatch.setattr(llm, 'GEMINI_API_KEY', 'test-key')
    monkeypatch.setattr(llm, '_current_model', 'primary-model')
    monkeypatch.setattr(llm, '_FALLBACK_MODEL', 'fallback-model')
    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: ([], {}))
    monkeypatch.setattr(llm.client.aio.models, 'generate_content', always_fail)
    monkeypatch.setattr(llm.asyncio, 'sleep', no_retry_delay)
    monkeypatch.setattr(llm.time, 'perf_counter', lambda: next(times))
    monkeypatch.setattr(llm, 'log_event', lambda *_args, **_kwargs: None)

    result = asyncio.run(llm.get_action_from_history([
        {'role': 'user', 'content': 'execute a ação'},
    ]))

    assert result['status'] == 'error'
    assert result['error_reason'] == 'RuntimeError'
    assert result['t_llm_ms'] == 4000
    assert result['initial_model'] == 'primary-model'
    assert result['model'] == 'fallback-model'
    assert result['fallback_used'] is True
    assert result['retry_count'] == 2


def test_streaming_terminal_failure_carries_fallback_telemetry(monkeypatch):
    async def always_fail(**_kwargs):
        raise RuntimeError('unavailable')

    times = iter([20.0, 22.0])
    monkeypatch.setattr(llm, 'GEMINI_API_KEY', 'test-key')
    monkeypatch.setattr(llm, '_current_model', 'primary-model')
    monkeypatch.setattr(llm, '_FALLBACK_MODEL', 'fallback-model')
    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: ([], {}))
    monkeypatch.setattr(llm.client.aio.models, 'generate_content_stream', always_fail)
    monkeypatch.setattr(llm.time, 'perf_counter', lambda: next(times))
    monkeypatch.setattr(llm, 'log_event', lambda *_args, **_kwargs: None)

    async def collect():
        return [item async for item in llm.stream_llm_response([
            {'role': 'user', 'content': 'execute a ação'},
        ])]

    chunks = asyncio.run(collect())
    error = chunks[-1]

    assert error['type'] == 'error'
    assert error['error_reason'] == 'RuntimeError'
    assert error['t_llm_ms'] == 2000
    assert error['initial_model'] == 'primary-model'
    assert error['model'] == 'fallback-model'
    assert error['fallback_used'] is True
    assert error['retry_count'] == 1
