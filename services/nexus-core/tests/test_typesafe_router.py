import asyncio

import pytest

import llm
import typesafe_router
from llm_providers import LLMResponse
from tool_selection import select_tool_schemas
from typesafe_router import TurnSignals


HISTORY_UNKNOWN = [{'role': 'user', 'content': 'me conta uma curiosidade sobre o espaço'}]
HISTORY_CREATE = [{'role': 'user', 'content': 'me mostra o consumo do servidor'}]
HISTORY_REGEX_KNOWN = [{'role': 'user', 'content': 'cria um timer de 5 minutos'}]
HISTORY_HTTP_MONITOR = [{'role': 'user', 'content': 'entao coloca o monitor de servico'}]
LAYOUT = {
    'columns': 2,
    'widgets': [{'id': 'timer_1', 'type': 'timer', 'label': 'Foco', 'size': 'small'}],
}


def _schemas(*names: str) -> list[dict]:
    return [
        {
            'name': name,
            'description': f'Schema de teste para {name}',
            'parameters': {'type': 'OBJECT', 'properties': {}},
        }
        for name in names
    ]


def _selected_names(schemas: list[dict], history: list[dict], layout=None, signals=None) -> set[str]:
    return {
        schema['name']
        for schema in select_tool_schemas(schemas, history, layout, typesafe=signals)
    }


class _Answer:
    def __init__(self, **fields):
        for key, value in fields.items():
            setattr(self, key, value)


class _Response:
    def __init__(self, answers):
        self.answers = answers


class FakeTypeSafeClient:
    """Cliente fake no formato do SDK: uma chamada em lote devolve todas as respostas."""

    def __init__(
        self,
        conversation: float = 0.0,
        action: str = 'none',
        action_confidence: float = 0.9,
        domain: str = 'none',
        domain_confidence: float = 0.9,
        error: Exception | None = None,
        delay: float = 0.0,
    ):
        self.answers = {
            'conversational': _Answer(noul=conversation),
            'primary_action': _Answer(choice=action, confidence=action_confidence),
            'creation_domain': _Answer(choice=domain, confidence=domain_confidence),
        }
        self.error = error
        self.delay = delay
        self.calls: list[dict] = []

    async def system_one(self, *, state, questions, model=None, **kwargs):
        self.calls.append({'state': state, 'questions': questions, 'model': model})
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.error is not None:
            raise self.error
        return _Response(self.answers)


def _judge(client: FakeTypeSafeClient, history: list[dict] | None = None, layout=None):
    typesafe_router.set_typesafe_client(client)
    return asyncio.run(typesafe_router.judge_turn(history or HISTORY_UNKNOWN, layout))


@pytest.fixture(autouse=True)
def _isolated_typesafe(monkeypatch):
    for var in (
        'TYPESAFE_API_KEY',
        'NEXUS_TYPESAFE_ENABLED',
        'NEXUS_TYPESAFE_TIMEOUT',
        'NEXUS_TYPESAFE_CONVERSATIONAL_MIN',
        'NEXUS_TYPESAFE_CONFIDENCE_MIN',
    ):
        monkeypatch.delenv(var, raising=False)
    typesafe_router.reset_typesafe_client()
    yield
    typesafe_router.reset_typesafe_client()


def test_disabled_without_key_or_client():
    assert typesafe_router.is_enabled() is False
    assert asyncio.run(typesafe_router.judge_turn(HISTORY_UNKNOWN, LAYOUT)) is None


def test_conversational_turn_forces_text_only():
    client = FakeTypeSafeClient(conversation=0.97)
    signals = _judge(client)

    assert signals.conversational is True
    assert signals.primary_action is None
    assert len(client.calls) == 1
    assert set(client.calls[0]['questions']) == {
        'conversational',
        'primary_action',
        'creation_domain',
    }

    schemas = _schemas('timer_create', 'weather_get', 'layout_reorder_widget')
    assert select_tool_schemas(
        schemas, HISTORY_UNKNOWN, LAYOUT, typesafe=signals,
    ) == []


def test_unrecognized_creation_domain_narrows_the_fallback():
    client = FakeTypeSafeClient(action='create', domain='system_monitor')
    signals = _judge(client, HISTORY_CREATE)

    assert signals.creation_domain == 'system_monitor'

    schemas = _schemas('system_stats_get', 'timer_create', 'weather_get')
    selected = _selected_names(schemas, HISTORY_CREATE, LAYOUT, signals)

    assert selected == {'system_stats_get'}


def test_typesafe_is_additive_on_recognized_intents():
    client = FakeTypeSafeClient(conversation=0.99, action='remove')
    signals = _judge(client, HISTORY_REGEX_KNOWN)

    schemas = _schemas('timer_create', 'layout_remove_widget', 'weather_get')
    selected = _selected_names(schemas, HISTORY_REGEX_KNOWN, LAYOUT, signals)

    assert selected == {'timer_create', 'layout_remove_widget'}


def test_removal_verb_tira_selects_remove_tool_without_typesafe():
    layout = {
        'columns': 4,
        'widgets': [{
            'id': 'sys_monitor', 'type': 'system_monitor', 'label': 'System Monitor',
        }],
    }
    schemas = _schemas('system_stats_get', 'layout_remove_widget')

    selected = _selected_names(
        schemas,
        [{'role': 'user', 'content': 'tira o system monitor'}],
        layout,
    )

    assert selected == {'layout_remove_widget'}


def test_additive_signal_covers_a_different_creation_domain():
    client = FakeTypeSafeClient(action='create', domain='http_monitor')
    signals = _judge(client, HISTORY_HTTP_MONITOR)

    schemas = _schemas('system_stats_get', 'http_monitor_create', 'timer_create')
    selected = _selected_names(schemas, HISTORY_HTTP_MONITOR, LAYOUT, signals)

    assert selected == {'system_stats_get', 'http_monitor_create'}


def test_update_action_narrows_by_widget_type():
    client = FakeTypeSafeClient(action='update')
    signals = _judge(client, HISTORY_CREATE)

    schemas = _schemas(
        'layout_update_widget', 'layout_update_html_widget', 'timer_create',
    )
    html_layout = {
        'columns': 2,
        'widgets': [{'id': 'html_1', 'type': 'html', 'label': 'Painel'}],
    }
    selected = _selected_names(schemas, HISTORY_CREATE, html_layout, signals)

    assert selected == {'layout_update_html_widget'}


def test_low_confidence_choice_is_ignored():
    client = FakeTypeSafeClient(action='create', action_confidence=0.2, domain='timer')
    signals = _judge(client, HISTORY_CREATE)

    assert signals.primary_action is None
    assert signals.creation_domain == 'timer'

    schemas = _schemas('timer_create', 'weather_get')
    assert select_tool_schemas(schemas, HISTORY_CREATE, LAYOUT, typesafe=signals) == schemas


def test_conversational_does_not_suppress_a_confident_action():
    client = FakeTypeSafeClient(conversation=0.9, action='create', domain='timer')
    signals = _judge(client, HISTORY_CREATE)

    schemas = _schemas('timer_create', 'weather_get')
    selected = _selected_names(schemas, HISTORY_CREATE, LAYOUT, signals)

    assert selected == {'timer_create'}


def test_service_failure_keeps_the_regex_fallback():
    client = FakeTypeSafeClient(error=RuntimeError('boom'))
    signals = _judge(client, HISTORY_CREATE)

    assert signals is None

    schemas = _schemas('timer_create', 'weather_get')
    assert select_tool_schemas(schemas, HISTORY_CREATE, LAYOUT, typesafe=signals) == schemas


def test_timeout_returns_none(monkeypatch):
    monkeypatch.setenv('NEXUS_TYPESAFE_TIMEOUT', '0.01')
    client = FakeTypeSafeClient(delay=0.2)

    assert _judge(client, HISTORY_CREATE) is None


def test_turn_context_is_sent_as_named_state():
    client = FakeTypeSafeClient()
    history = [
        {'role': 'user', 'content': 'quero um painel'},
        {'role': 'model', 'content': 'Qual formato você prefere?'},
        {'role': 'user', 'content': HISTORY_UNKNOWN[0]['content']},
    ]
    _judge(client, history, LAYOUT)

    state = client.calls[0]['state']
    assert state['latest_user_message'] == HISTORY_UNKNOWN[0]['content']
    assert state['previous_assistant_message'] == 'Qual formato você prefere?'
    assert state['layout']['widgets'] == [
        {'id': 'timer_1', 'type': 'timer', 'label': 'Foco', 'size': 'small'},
    ]


class _FakeProvider:
    name = 'fake'

    def __init__(self, generate_fn):
        self._generate = generate_fn

    def model_label(self) -> str:
        return 'fake'

    async def generate(self, **kwargs):
        return await self._generate(**kwargs)


def test_orchestration_consumes_typesafe_signals(monkeypatch):
    schemas = _schemas('timer_create', 'weather_get', 'system_stats_get')
    captured = {}

    async def fake_generate(**kwargs):
        captured.update(kwargs)
        return LLMResponse(text='ok', model='fake', provider='fake')

    async def fake_judge(history, current_layout=None):
        return TurnSignals(
            conversational=False,
            primary_action='create',
            creation_domain='system_monitor',
        )

    monkeypatch.setattr(llm, 'judge_turn', fake_judge)
    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: (
        schemas,
        {schema['name']: ('ns', 'action') for schema in schemas},
    ))
    monkeypatch.setattr(llm, '_provider', _FakeProvider(fake_generate))

    asyncio.run(llm.get_action_from_history(HISTORY_CREATE, LAYOUT))

    assert [tool.name for tool in captured['tools']] == ['system_stats_get']


def test_judgment_is_computed_once_across_provider_fallback(monkeypatch):
    judgments: list[str] = []

    async def primary_fail(**_kwargs):
        raise RuntimeError('provider down')

    async def fallback_ok(**_kwargs):
        return LLMResponse(text='Fallback respondeu.', model='fake', provider='gemini')

    async def fake_judge(history, current_layout=None):
        judgments.append('called')
        return None

    async def no_retry_delay(_seconds):
        return None

    fallback_provider = _FakeProvider(fallback_ok)
    fallback_provider.name = 'gemini'

    monkeypatch.setattr(llm, 'judge_turn', fake_judge)
    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: ([], {}))
    monkeypatch.setattr(llm, '_provider', _FakeProvider(primary_fail))
    monkeypatch.setattr(llm, 'get_fallback_provider', lambda: fallback_provider)
    monkeypatch.setattr(llm.asyncio, 'sleep', no_retry_delay)
    monkeypatch.setattr(llm, 'log_event', lambda *_args, **_kwargs: None)

    result = asyncio.run(llm.get_action_from_history(HISTORY_CREATE, LAYOUT))

    assert result['status'] == 'success'
    assert judgments == ['called']
