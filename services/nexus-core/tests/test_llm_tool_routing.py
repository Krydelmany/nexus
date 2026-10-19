import asyncio
from types import SimpleNamespace

import llm
import pytest
from llm_providers import LLMResponse, ToolCall


@pytest.fixture(autouse=True)
def _default_provider(monkeypatch):
    # O fallback de modelo depende do provider; fixa o padrão (Gemini) para os testes
    # não mudarem conforme o .env local. Quem precisa de outro provider sobrescreve.
    monkeypatch.setattr(llm, '_PROVIDER_NAME', 'gemini')


class FakeProvider:
    """Provider fake: exercita a orquestração do llm.py sem SDK/rede."""

    name = "fake"

    def __init__(self, generate_fn=None, stream_fn=None):
        self._generate = generate_fn
        self._stream = stream_fn

    def model_label(self) -> str:
        return "fake"

    async def generate(self, **kwargs):
        return await self._generate(**kwargs)

    async def stream(self, **kwargs):
        async for event in self._stream(**kwargs):
            yield event


def _schema(name: str) -> dict:
    return {
        'name': name,
        'description': name,
        'parameters': {'type': 'OBJECT', 'properties': {}},
    }


def _fake_response(**overrides) -> LLMResponse:
    base = dict(text=None, model='fake', provider='fake')
    base.update(overrides)
    return LLMResponse(**base)


@pytest.mark.parametrize('streaming', [False, True])
def test_every_turn_sends_the_whole_catalogue(monkeypatch, streaming):
    """Sem filtro por palavras: conversa ou pedido, o modelo vê todas as tools."""
    schemas = [_schema('timer_create'), _schema('weather_get'), _schema('layout_edit_widget')]
    captured = {}

    async def fake_generate(**kwargs):
        captured.update(kwargs)
        return _fake_response(text='Bom dia!')

    async def fake_stream(**kwargs):
        captured.update(kwargs)
        yield {'type': 'complete', 'response': _fake_response(text='Bom dia!')}

    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: (
        schemas, {'timer_create': ('timer', 'create'), 'weather_get': ('weather', 'get'),
                  'layout_edit_widget': ('layout', 'edit_widget')},
    ))
    monkeypatch.setattr(llm, '_provider', FakeProvider(generate_fn=fake_generate, stream_fn=fake_stream))
    history = [{'role': 'user', 'content': 'bom dia! tudo bem por aí?'}]

    if streaming:
        async def collect():
            return [chunk async for chunk in llm.stream_llm_response(history)]
        result = asyncio.run(collect())[-1]['result']
    else:
        result = asyncio.run(llm.get_action_from_history(history))

    assert [tool.name for tool in captured['tools']] == ['timer_create', 'weather_get', 'layout_edit_widget']
    assert captured['tool_choice'] == 'auto'
    assert result['tools_sent'] == ['timer_create', 'weather_get', 'layout_edit_widget']


@pytest.mark.parametrize('streaming', [False, True])
def test_tool_outside_the_catalogue_rejects_the_batch(monkeypatch, streaming):
    schemas = [_schema('timer_create')]
    response = _fake_response(tool_calls=[
        ToolCall(name='timer_create', args={'duration': 60}), ToolCall(name='git_sync', args={}),
    ])

    async def generate_fn(**_kwargs):
        return response

    async def stream_fn(**_kwargs):
        yield {'type': 'complete', 'response': response}

    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: (schemas, {'timer_create': ('timer', 'create')}))
    monkeypatch.setattr(llm, '_provider', FakeProvider(generate_fn=generate_fn, stream_fn=stream_fn))
    history = [{'role': 'user', 'content': 'cria um timer e faz um git sync'}]

    if streaming:
        async def collect():
            return [chunk async for chunk in llm.stream_llm_response(history)]
        chunks = asyncio.run(collect())
        assert chunks[-1]['type'] == 'error'
        assert chunks[-1]['error_reason'] == 'UNKNOWN_TOOL'
        assert not any(chunk['type'] == 'complete' for chunk in chunks)
    else:
        result = asyncio.run(llm.get_action_from_history(history))
        assert result['status'] == 'error'
        assert result['error_reason'] == 'UNKNOWN_TOOL'
        assert result['function_calls'] == []


@pytest.mark.parametrize('streaming', [False, True])
def test_reply_round_sends_no_tools(monkeypatch, streaming):
    """tool_choice='none' = só a resposta final, sem tools na requisição."""
    captured = {}

    async def fake_generate(**kwargs):
        captured.update(kwargs)
        return _fake_response(text='Pronto.')

    async def fake_stream(**kwargs):
        captured.update(kwargs)
        yield {'type': 'complete', 'response': _fake_response(text='Pronto.')}

    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: ([_schema('timer_create')], {'timer_create': ('timer', 'create')}))
    monkeypatch.setattr(llm, '_provider', FakeProvider(generate_fn=fake_generate, stream_fn=fake_stream))
    history = [{'role': 'user', 'content': 'cria um timer'}]

    if streaming:
        async def collect():
            return [chunk async for chunk in llm.stream_llm_response(history, tool_choice='none')]
        asyncio.run(collect())
    else:
        asyncio.run(llm.get_action_from_history(history, tool_choice='none'))

    assert captured['tools'] is None


def test_tool_calls_keep_the_provider_id(monkeypatch):
    response = _fake_response(tool_calls=[ToolCall(name='timer_create', args={'duration': 60}, id='abc')])

    async def generate_fn(**_kwargs):
        return response

    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: ([_schema('timer_create')], {'timer_create': ('timer', 'create')}))
    monkeypatch.setattr(llm, '_provider', FakeProvider(generate_fn=generate_fn))

    result = asyncio.run(llm.get_action_from_history([{'role': 'user', 'content': 'timer de 1 min'}]))

    assert result['function_calls'] == [
        {'plugin': 'timer', 'action': 'create', 'args': {'duration': 60}, 'id': 'abc', 'name': 'timer_create'},
    ]


def test_non_streaming_fallback_reports_full_latency_and_retry_metadata(monkeypatch):
    attempted_models: list[str] = []
    events: list[tuple[str, dict]] = []

    async def fake_generate(**kwargs):
        attempted_models.append(kwargs['model'])
        if len(attempted_models) == 1:
            raise RuntimeError('primary unavailable')
        return _fake_response(text='Fallback concluído.', tokens_in=40, tokens_out=4)

    async def no_retry_delay(_seconds):
        return None

    times = iter([100.0, 102.5])
    monkeypatch.setattr(llm, '_current_model', 'primary-model')
    monkeypatch.setattr(llm, '_FALLBACK_MODEL', 'fallback-model')
    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: ([], {}))
    monkeypatch.setattr(llm, '_provider', FakeProvider(generate_fn=fake_generate))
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

    async def fake_stream(**kwargs):
        attempted_models.append(kwargs['model'])
        if len(attempted_models) == 1:
            raise RuntimeError('stream unavailable')
        yield {'type': 'text', 'content': 'Resposta recuperada.'}
        yield {'type': 'complete', 'response': _fake_response(
            text='Resposta recuperada.', tokens_in=30, tokens_out=3,
        )}

    times = iter([200.0, 201.75])
    monkeypatch.setattr(llm, '_current_model', 'primary-model')
    monkeypatch.setattr(llm, '_FALLBACK_MODEL', 'fallback-model')
    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: ([], {}))
    monkeypatch.setattr(llm, '_provider', FakeProvider(stream_fn=fake_stream))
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
    async def fake_stream(**_kwargs):
        yield {'type': 'text', 'content': 'Começando a operação com segurança e mais detalhes.'}
        raise RuntimeError('connection dropped')

    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: ([], {}))
    monkeypatch.setattr(llm, '_provider', FakeProvider(stream_fn=fake_stream))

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
    monkeypatch.setattr(llm, '_current_model', 'primary-model')
    monkeypatch.setattr(llm, '_FALLBACK_MODEL', 'fallback-model')
    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: ([], {}))
    monkeypatch.setattr(llm, '_provider', FakeProvider(generate_fn=always_fail))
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
        yield  # pragma: no cover

    times = iter([20.0, 22.0])
    monkeypatch.setattr(llm, '_current_model', 'primary-model')
    monkeypatch.setattr(llm, '_FALLBACK_MODEL', 'fallback-model')
    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: ([], {}))
    monkeypatch.setattr(llm, '_provider', FakeProvider(stream_fn=always_fail))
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


BILLING_ERROR = (
    "Gemini stream falhou: ClientError: 402 Payment Required. "
    "Your prepayment credits are depleted."
)


def test_streaming_billing_failure_stops_retrying_and_explains(monkeypatch):
    attempted_models: list[str] = []

    async def no_credits(**kwargs):
        attempted_models.append(kwargs['model'])
        raise RuntimeError(BILLING_ERROR)
        yield  # pragma: no cover

    monkeypatch.setattr(llm, '_current_model', 'primary-model')
    monkeypatch.setattr(llm, '_FALLBACK_MODEL', 'fallback-model')
    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: ([], {}))
    monkeypatch.setattr(llm, '_provider', FakeProvider(stream_fn=no_credits))
    monkeypatch.setattr(llm, 'get_fallback_provider', lambda: None)
    monkeypatch.setattr(llm, 'log_event', lambda *_args, **_kwargs: None)

    async def collect():
        return [item async for item in llm.stream_llm_response([
            {'role': 'user', 'content': 'oi'},
        ])]

    error = asyncio.run(collect())[-1]

    # Trocar de modelo no mesmo provider não devolve créditos: uma tentativa só.
    assert attempted_models == ['primary-model']
    assert error['type'] == 'error'
    assert error['error_reason'] == 'BILLING'
    assert 'créditos' in error['content']
    assert 'Configurações' in error['content']


def test_non_streaming_billing_failure_stops_retrying_and_explains(monkeypatch):
    attempted_models: list[str] = []

    async def no_credits(**kwargs):
        attempted_models.append(kwargs['model'])
        raise RuntimeError(BILLING_ERROR)

    monkeypatch.setattr(llm, '_current_model', 'primary-model')
    monkeypatch.setattr(llm, '_FALLBACK_MODEL', 'fallback-model')
    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: ([], {}))
    monkeypatch.setattr(llm, '_provider', FakeProvider(generate_fn=no_credits))
    monkeypatch.setattr(llm, 'get_fallback_provider', lambda: None)
    monkeypatch.setattr(llm, 'log_event', lambda *_args, **_kwargs: None)

    result = asyncio.run(llm.get_action_from_history([{'role': 'user', 'content': 'oi'}]))

    assert attempted_models == ['primary-model']
    assert result['status'] == 'error'
    assert result['error_reason'] == 'BILLING'
    assert 'créditos' in result['text_response']


@pytest.mark.parametrize(('message', 'reason'), [
    ('Error code: 401 - invalid api key', 'AUTH'),
    ('429 RESOURCE_EXHAUSTED: quota', 'RATE_LIMIT'),
    ('Your prepayment credits are depleted', 'BILLING'),
])
def test_provider_account_failures_are_classified(message, reason):
    failure = llm._provider_failure(RuntimeError(message))
    assert failure is not None and failure[0] == reason


def test_transient_failures_are_not_account_failures():
    assert llm._provider_failure(RuntimeError('503 UNAVAILABLE high demand')) is None
    assert llm._provider_failure(RuntimeError('connection reset')) is None


# ---------------------------------------------------------------------------
# Fallback de PROVIDER (ex: Go falha de vez -> Gemini responde)
# ---------------------------------------------------------------------------

def _fallback_provider(generate_fn=None, stream_fn=None) -> FakeProvider:
    provider = FakeProvider(generate_fn=generate_fn, stream_fn=stream_fn)
    provider.name = 'gemini'
    return provider


def test_non_streaming_uses_provider_fallback_when_primary_fails(monkeypatch):
    async def primary_fail(**_kwargs):
        raise RuntimeError('provider down')

    async def fallback_ok(**_kwargs):
        return _fake_response(text='Fallback respondeu.', tokens_in=11, tokens_out=2)

    async def no_retry_delay(_seconds):
        return None

    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: ([], {}))
    monkeypatch.setattr(llm, '_provider', FakeProvider(generate_fn=primary_fail))
    monkeypatch.setattr(llm, 'get_fallback_provider', lambda: _fallback_provider(generate_fn=fallback_ok))
    monkeypatch.setattr(llm.asyncio, 'sleep', no_retry_delay)
    monkeypatch.setattr(llm, 'log_event', lambda *_args, **_kwargs: None)

    result = asyncio.run(llm.get_action_from_history([
        {'role': 'user', 'content': 'bom dia'},
    ]))

    assert result['status'] == 'success'
    assert result['text_response'] == 'Fallback respondeu.'
    assert result['provider'] == 'gemini'
    assert result['fallback_provider_used'] is True
    assert result['fallback_used'] is True
    assert result['initial_provider'] == llm.get_active_provider_name()
    assert result['retry_count'] >= 1


def test_non_streaming_reports_error_when_provider_fallback_also_fails(monkeypatch):
    async def always_fail(**_kwargs):
        raise RuntimeError('down')

    async def no_retry_delay(_seconds):
        return None

    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: ([], {}))
    monkeypatch.setattr(llm, '_provider', FakeProvider(generate_fn=always_fail))
    monkeypatch.setattr(llm, 'get_fallback_provider', lambda: _fallback_provider(generate_fn=always_fail))
    monkeypatch.setattr(llm.asyncio, 'sleep', no_retry_delay)
    monkeypatch.setattr(llm, 'log_event', lambda *_args, **_kwargs: None)

    result = asyncio.run(llm.get_action_from_history([
        {'role': 'user', 'content': 'bom dia'},
    ]))

    assert result['status'] == 'error'
    assert result['error_reason'] == 'RuntimeError'
    assert result['fallback_provider_used'] is True


def test_streaming_uses_provider_fallback_before_first_output(monkeypatch):
    async def primary_fail(**_kwargs):
        raise RuntimeError('provider down')
        yield  # pragma: no cover

    async def fallback_ok(**_kwargs):
        yield {'type': 'text', 'content': 'Resposta do fallback.'}
        yield {'type': 'complete', 'response': _fake_response(
            text='Resposta do fallback.', tokens_in=5, tokens_out=2,
        )}

    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: ([], {}))
    monkeypatch.setattr(llm, '_provider', FakeProvider(stream_fn=primary_fail))
    monkeypatch.setattr(llm, 'get_fallback_provider', lambda: _fallback_provider(stream_fn=fallback_ok))
    monkeypatch.setattr(llm, 'log_event', lambda *_args, **_kwargs: None)

    async def collect():
        return [item async for item in llm.stream_llm_response([
            {'role': 'user', 'content': 'bom dia'},
        ])]

    chunks = asyncio.run(collect())
    complete = next(chunk for chunk in chunks if chunk['type'] == 'complete')['result']

    assert complete['text_response'] == 'Resposta do fallback.'
    assert complete['provider'] == 'gemini'
    assert complete['fallback_provider_used'] is True
    assert complete['fallback_used'] is True


def test_streaming_never_switches_provider_after_output_started(monkeypatch):
    async def primary_interrupt(**_kwargs):
        yield {'type': 'text', 'content': 'Começando a operação com segurança e mais detalhes.'}
        raise RuntimeError('connection dropped')

    fallback_calls: list[dict] = []

    async def fallback_ok(**kwargs):
        fallback_calls.append(kwargs)
        yield {'type': 'complete', 'response': _fake_response(text='não deveria ser usado')}

    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: ([], {}))
    monkeypatch.setattr(llm, '_provider', FakeProvider(stream_fn=primary_interrupt))
    monkeypatch.setattr(llm, 'get_fallback_provider', lambda: _fallback_provider(stream_fn=fallback_ok))
    monkeypatch.setattr(llm, 'log_event', lambda *_args, **_kwargs: None)

    async def collect():
        return [item async for item in llm.stream_llm_response([
            {'role': 'user', 'content': 'faça duas operações'},
        ])]

    chunks = asyncio.run(collect())

    assert fallback_calls == []
    assert chunks[-1]['type'] == 'error'
    assert all(chunk['type'] != 'complete' for chunk in chunks)


def test_tool_list_is_capped_for_opencode_go(monkeypatch):
    """O Go rejeita requisições com tools demais (issue anomalyco/opencode#43378).

    O catálogo do Nexus cabe no teto de 16; se um plugin novo estourar, o
    excedente é omitido com aviso em vez de derrubar a requisição.
    """
    schemas = [_schema(f'tool_{i:02d}') for i in range(20)]
    captured = {}

    async def fake_generate(**kwargs):
        captured.update(kwargs)
        return _fake_response(text='ok')

    monkeypatch.setattr(llm, '_PROVIDER_NAME', 'opencode_go')
    monkeypatch.setattr(llm, '_provider', FakeProvider(generate_fn=fake_generate))
    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: (
        schemas, {schema['name']: ('ns', 'action') for schema in schemas},
    ))
    monkeypatch.setattr(llm, 'log_event', lambda *_args, **_kwargs: None)

    asyncio.run(llm.get_action_from_history([{'role': 'user', 'content': 'faz tudo'}]))
    assert len(captured['tools']) == 16


def test_tool_list_is_not_capped_for_gemini(monkeypatch):
    schemas = [_schema(f'tool_{i:02d}') for i in range(20)]
    captured = {}

    async def fake_generate(**kwargs):
        captured.update(kwargs)
        return _fake_response(text='ok')

    monkeypatch.setattr(llm, '_PROVIDER_NAME', 'gemini')
    monkeypatch.setattr(llm, '_provider', FakeProvider(generate_fn=fake_generate))
    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: (
        schemas, {schema['name']: ('ns', 'action') for schema in schemas},
    ))
    monkeypatch.setattr(llm, 'log_event', lambda *_args, **_kwargs: None)

    asyncio.run(llm.get_action_from_history([{'role': 'user', 'content': 'faz tudo'}]))
    assert len(captured['tools']) == 20
