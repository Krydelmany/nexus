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
@pytest.mark.parametrize('with_valid_call', [False, True])
def test_unoffered_tool_triggers_full_selection_recovery(monkeypatch, streaming, with_valid_call):
    """Tool fora da seleção não derruba o turno: refaz com TODAS as tools do registry.

    'pomodoro_create' existe no registry mas o seletor liberou só 'timer_create'.
    A recuperação reenvia o registry completo e o lote passa a ser válido.
    """
    schemas = [_schema('timer_create'), _schema('pomodoro_create')]
    calls = [ToolCall(name='pomodoro_create', args={})]
    if with_valid_call:
        calls.insert(0, ToolCall(name='timer_create', args={'duration': 300}))
    response = _fake_response(tool_calls=calls, tokens_in=10, tokens_out=3)

    async def generate_fn(**_kwargs):
        return response

    async def stream_fn(**_kwargs):
        yield {'type': 'complete', 'response': response}

    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: (
        schemas, {'timer_create': ('timer', 'create'), 'pomodoro_create': ('pomodoro', 'create')},
    ))
    monkeypatch.setattr(llm, '_provider', FakeProvider(generate_fn=generate_fn, stream_fn=stream_fn))
    history = [{'role': 'user', 'content': 'cria um timer de 5 minutos' if with_valid_call else 'oi'}]

    if streaming:
        async def collect():
            return [chunk async for chunk in llm.stream_llm_response(history)]
        chunks = asyncio.run(collect())
        assert chunks[-1]['type'] == 'complete'
        assert chunks[-1]['result']['selection_recovered'] is True
    else:
        result = asyncio.run(llm.get_action_from_history(history))
        assert result['status'] == 'success'
        assert result['selection_recovered'] is True
        assert any(call['plugin'] == 'pomodoro' for call in result['function_calls'])


@pytest.mark.parametrize('streaming', [False, True])
def test_tool_outside_registry_errors_after_recovery(monkeypatch, streaming):
    """Tool que nem existe no registry continua rejeitada mesmo após a recuperação."""
    schemas = [_schema('timer_create')]
    response = _fake_response(tool_calls=[ToolCall(name='git_sync', args={})])

    async def generate_fn(**_kwargs):
        return response

    async def stream_fn(**_kwargs):
        yield {'type': 'complete', 'response': response}

    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: (
        schemas, {'timer_create': ('timer', 'create')},
    ))
    monkeypatch.setattr(llm, '_provider', FakeProvider(generate_fn=generate_fn, stream_fn=stream_fn))
    history = [{'role': 'user', 'content': 'faz um git sync'}]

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

    async def fake_generate(**kwargs):
        captured.update(kwargs)
        return _fake_response(text='Qual duração você prefere?')

    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: (
        schemas,
        {
            'timer_create': ('timer', 'create'),
            'weather_get': ('weather', 'get'),
        },
    ))
    monkeypatch.setattr(llm, '_provider', FakeProvider(generate_fn=fake_generate))

    result = asyncio.run(llm.get_action_from_history([
        {'role': 'user', 'content': 'cria um timer'},
    ]))

    assert [tool.name for tool in captured['tools']] == ['timer_create']
    assert captured['tool_choice'] == 'auto'
    assert result['tools_sent'] == ['timer_create']


def test_streaming_conversation_sends_no_tools(monkeypatch):
    schemas = [_schema('timer_create'), _schema('weather_get')]
    captured = {}

    async def fake_stream(**kwargs):
        captured.update(kwargs)
        yield {'type': 'text', 'content': 'Bom dia!'}
        yield {'type': 'complete', 'response': _fake_response(
            text='Bom dia!', tokens_in=80, tokens_out=3,
        )}

    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: (
        schemas,
        {
            'timer_create': ('timer', 'create'),
            'weather_get': ('weather', 'get'),
        },
    ))
    monkeypatch.setattr(llm, '_provider', FakeProvider(stream_fn=fake_stream))

    async def collect():
        return [item async for item in llm.stream_llm_response([
            {'role': 'user', 'content': 'bom dia! tudo bem por aí?'},
        ])]

    chunks = asyncio.run(collect())
    complete = chunks[-1]['result']

    assert captured['tools'] is None
    assert complete['tools_sent'] == []
    assert complete['text_response'] == 'Bom dia!'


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

    O Nexus registra 19 tools; o teto do Go é 16. Tools obrigatórias/forçadas
    têm prioridade e o excedente é omitido com aviso.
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


FULL_GRID_LAYOUT = {
    'columns': 4,
    'rows': 4,
    'widgets': [
        {'id': 'w1', 'type': 'timer', 'label': 'Timer', 'size': 'large', 'gridColumn': 0, 'gridRow': 0},
        {'id': 'w2', 'type': 'system_monitor', 'label': 'Sistema', 'size': 'large', 'gridColumn': 2, 'gridRow': 0},
        {'id': 'w3', 'type': 'button_grid', 'label': 'Mídia', 'size': 'large', 'gridColumn': 0, 'gridRow': 2},
        {'id': 'w4', 'type': 'button_grid', 'label': 'Atalhos', 'size': 'large', 'gridColumn': 2, 'gridRow': 2},
    ],
}


def test_full_grid_creation_gets_text_only_instruction(monkeypatch):
    """Sem tools por grade cheia, o prompt avisa explicitamente para propor remoção."""
    schemas = [_schema('media_create')]
    captured = {}

    async def fake_generate(**kwargs):
        captured.update(kwargs)
        return _fake_response(text='Posso remover o deck Mídia para colocar o player nativo?')

    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: (
        schemas, {'media_create': ('media', 'create')},
    ))
    monkeypatch.setattr(llm, '_provider', FakeProvider(generate_fn=fake_generate))

    result = asyncio.run(llm.get_action_from_history(
        [{'role': 'user', 'content': 'muda o controle de mídia para o widget de mídia pronto'}],
        current_layout=FULL_GRID_LAYOUT,
    ))

    assert captured['tools'] is None
    assert 'TURNO SEM FERRAMENTAS' in captured['system']
    assert result['status'] == 'success'
    assert result['function_calls'] == []
