import asyncio
import logging

from pathlib import Path
from types import SimpleNamespace

import action_routes
import api_routes
from action_packages.candidates import ActionCandidateStore
from action_packages.generation import GenerationRunner
from fastapi import FastAPI
from nexus_context import NexusContext


HUMAN = Path(__file__).resolve().parents[1] / 'reference_packages' / 'focus_light_human'


class _Socket:
    def __init__(self):
        self.events: list[tuple[str, dict]] = []

    async def emit(self, event: str, payload: dict) -> None:
        self.events.append((event, payload))


def _app(monkeypatch, current_layout=None, tmp_path=None, provider=None):
    monkeypatch.setattr(api_routes, 'save_layout', lambda *_args, **_kwargs: True)
    socket = _Socket()
    ctx = NexusContext(logger=logging.getLogger('test'), plugins={}, current_layout=current_layout)
    store = ActionCandidateStore(tmp_path) if tmp_path else None
    registry = action_routes.create_action_registry(socket, store)
    chosen = []

    def factory(provider_id, model):
        chosen.append((provider_id, model))
        return provider

    runner = GenerationRunner(store, socket_broadcast(socket), factory,
                              proposal_broadcast=socket_broadcast(socket, 'action_proposal_state')) if store else None
    app = FastAPI()
    action_routes.register_action_routes(app, registry, socket, ctx, store=store, runner=runner)
    endpoints = {(route.path, next(iter(route.methods))): route.endpoint for route in app.routes}
    endpoints.update({route.path: route.endpoint for route in app.routes})
    if runner is not None:
        endpoints['runner'] = runner
        endpoints['chosen'] = chosen
    return endpoints, socket, ctx


def socket_broadcast(socket, event='action_candidate_state'):
    async def broadcast(summary):
        await socket.emit(event, summary)
    return broadcast


class _FakeProvider:
    """Stands in for the LLM: answers with the human reference code."""

    name = 'fake'

    def __init__(self):
        self.calls = 0
        self.closed = False

    def model_label(self):
        return 'fake-model'

    async def generate(self, *, system, messages, temperature):
        self.calls += 1
        code = (HUMAN / 'plugin' / 'backend.py').read_text(encoding='utf-8')
        return SimpleNamespace(text=f'```python\n{code}```', model='fake-model',
                               tokens_in=10, tokens_out=20, finish_reason='stop')

    async def aclose(self):
        self.closed = True


def test_press_runs_the_plugin_and_pushes_the_led_state(monkeypatch):
    endpoints, socket, _ = _app(monkeypatch)
    press = endpoints['/api/actions/{plugin_id}/press/{action_id}']

    result = asyncio.run(press('focus-light', 'start_focus', action_routes.ActionPressRequest(params={'minutes': 1})))

    assert result['circuit']['led_on'] is True
    assert [step['step'] for step in result['trace']] == [
        'trigger', 'host-check', 'sandbox', 'request', 'broker', 'gpio', 'result',
    ]
    pushed = [payload for event, payload in socket.events if event == 'action_package_state']
    assert pushed[-1]['circuit']['led_on'] is True


def test_unknown_plugin_is_404(monkeypatch):
    endpoints, _, _ = _app(monkeypatch)

    response = asyncio.run(endpoints['/api/actions/{plugin_id}']('relay-bomb'))

    assert response.status_code == 404


def test_widget_is_placed_once(monkeypatch):
    endpoints, socket, ctx = _app(monkeypatch, {'columns': 2, 'rows': 4, 'widgets': []})
    place = endpoints['/api/actions/{plugin_id}/widget']

    first = asyncio.run(place('focus-light'))
    second = asyncio.run(place('focus-light'))

    assert first['status'] == 'success'
    assert second['status'] == 'duplicate'
    widgets = ctx.current_layout['widgets']
    assert [(w['type'], w['plugin_id']) for w in widgets] == [('action_panel', 'focus-light')]
    assert any(event == 'config_update' for event, _ in socket.events)


def test_generate_waits_for_a_person_then_approval_swaps_the_running_code(monkeypatch, tmp_path):
    provider = _FakeProvider()
    endpoints, socket, _ = _app(monkeypatch, tmp_path=tmp_path, provider=provider)

    async def flow():
        started = await endpoints['/api/actions/{plugin_id}/generate']('focus-light')
        await endpoints['runner'].wait()
        listed = await endpoints['/api/actions/candidates']()
        detail = await endpoints['/api/actions/candidates/{run_id}'](started['run_id'])
        # Nothing runs the AI code before a person approves it.
        before = await endpoints['/api/actions/{plugin_id}']('focus-light')
        approved = await endpoints['/api/actions/candidates/{run_id}/approve'](
            started['run_id'], action_routes.CandidateApproveRequest(sha256=detail['candidate']['candidate_sha256']))
        return started, listed, detail, before, approved

    started, listed, detail, before, approved = asyncio.run(flow())

    assert provider.calls == 1 and provider.closed
    assert listed['candidates'][0]['status'] == 'awaiting-human-review'
    assert listed['running'] is None
    assert 'def handle_event' in detail['candidate']['code']
    assert before['origin'] == {'author': 'human'}
    assert approved['snapshot']['origin']['author'] == 'llm'
    assert approved['snapshot']['origin']['run_id'] == started['run_id']
    assert approved['candidate']['active'] is True
    stages = [p['status'] for e, p in socket.events if e == 'action_candidate_state']
    assert stages[:3] == ['writing', 'checking', 'testing']
    assert stages[-2:] == ['awaiting-human-review', 'approved']


def test_approve_with_another_hash_is_refused_and_nothing_changes(monkeypatch, tmp_path):
    endpoints, _, _ = _app(monkeypatch, tmp_path=tmp_path, provider=_FakeProvider())

    async def flow():
        started = await endpoints['/api/actions/{plugin_id}/generate']('focus-light')
        await endpoints['runner'].wait()
        response = await endpoints['/api/actions/candidates/{run_id}/approve'](
            started['run_id'], action_routes.CandidateApproveRequest(sha256='a' * 64))
        return response, await endpoints['/api/actions/{plugin_id}']('focus-light')

    response, snapshot = asyncio.run(flow())

    assert response.status_code == 409
    assert snapshot['origin'] == {'author': 'human'}


def test_candidates_path_is_not_read_as_a_plugin_id(monkeypatch, tmp_path):
    endpoints, _, _ = _app(monkeypatch, tmp_path=tmp_path, provider=_FakeProvider())

    listed = asyncio.run(endpoints['/api/actions/candidates']())

    assert listed == {'status': 'ok', 'candidates': [], 'running': None}


OPTIONS = {
    'providers': [
        {'id': 'gemini', 'label': 'Gemini', 'available': True, 'default_model': 'g-1',
         'models': [{'id': 'g-1', 'label': 'G1'}]},
        {'id': 'opencode_go', 'label': 'OpenCode Go', 'available': True, 'default_model': 'd-1',
         'models': [{'id': 'd-1', 'label': 'D1'}, {'id': 'd-2', 'label': 'D2'}]},
        {'id': 'openai_compatible', 'label': 'OpenAI', 'available': False, 'default_model': '', 'models': []},
    ],
    'default': {'provider': 'gemini', 'model': 'g-1'},
}


def test_generation_uses_the_provider_and_model_chosen_on_screen(monkeypatch, tmp_path):
    monkeypatch.setattr(action_routes, 'llm_options', lambda: OPTIONS)
    provider = _FakeProvider()
    endpoints, _, _ = _app(monkeypatch, tmp_path=tmp_path, provider=provider)

    async def flow():
        started = await endpoints['/api/actions/{plugin_id}/generate'](
            'focus-light', action_routes.GenerateRequest(provider='opencode_go', model='d-2'))
        await endpoints['runner'].wait()
        return started, await endpoints['/api/actions/candidates']()

    started, listed = asyncio.run(flow())

    assert started['status'] == 'ok'
    assert endpoints['chosen'] == [('opencode_go', 'd-2')]
    assert listed['candidates'][0]['provider'] == 'opencode_go:fake-model'


def test_a_provider_without_key_or_a_foreign_model_is_refused_before_any_call(monkeypatch, tmp_path):
    monkeypatch.setattr(action_routes, 'llm_options', lambda: OPTIONS)
    provider = _FakeProvider()
    endpoints, _, _ = _app(monkeypatch, tmp_path=tmp_path, provider=provider)
    generate = endpoints['/api/actions/{plugin_id}/generate']

    no_key = asyncio.run(generate('focus-light', action_routes.GenerateRequest(provider='openai_compatible')))
    foreign = asyncio.run(generate('focus-light', action_routes.GenerateRequest(provider='gemini', model='d-1')))
    unknown = asyncio.run(generate('focus-light', action_routes.GenerateRequest(provider='anthropic')))

    assert [no_key.status_code, foreign.status_code, unknown.status_code] == [409, 400, 400]
    assert provider.calls == 0
    assert asyncio.run(endpoints['/api/actions/candidates']())['candidates'] == []


def test_without_a_choice_it_follows_the_chat_provider_not_the_env_default(monkeypatch, tmp_path):
    options = {**OPTIONS, 'default': {'provider': 'opencode_go', 'model': 'd-1'}}
    monkeypatch.setattr(action_routes, 'llm_options', lambda: options)
    endpoints, _, _ = _app(monkeypatch, tmp_path=tmp_path, provider=_FakeProvider())

    async def flow():
        await endpoints['/api/actions/{plugin_id}/generate']('focus-light')
        await endpoints['runner'].wait()

    asyncio.run(flow())

    assert endpoints['chosen'] == [('opencode_go', 'd-1')]


MEDIA_LIGHT = '''
def handle_event(client, event, state):
    paused = event["status"] == "paused"
    response = client.call("actuator:led", "set", {"on": paused})
    if response.get("status") != "ok":
        return {"status": "error", "message": "led did not confirm"}
    return {"status": "ok", "state": {"paused": paused}, "wake_after_ms": None}


def create_plugin():
    return handle_event
'''


def test_pasted_code_waits_for_a_person_then_takes_the_led(monkeypatch, tmp_path):
    provider = _FakeProvider()
    endpoints, socket, _ = _app(monkeypatch, tmp_path=tmp_path, provider=provider)

    async def flow():
        listed_before = await endpoints['/api/actions']()
        started = await endpoints['/api/actions/{plugin_id}/paste'](
            'media-light', action_routes.PasteRequest(code=MEDIA_LIGHT))
        await endpoints['runner'].wait()
        detail = await endpoints['/api/actions/candidates/{run_id}'](started['run_id'])
        approved = await endpoints['/api/actions/candidates/{run_id}/approve'](
            started['run_id'], action_routes.CandidateApproveRequest(sha256=detail['candidate']['candidate_sha256']))
        listed_after = await endpoints['/api/actions']()
        return listed_before, detail, approved, listed_after

    before, detail, approved, after = asyncio.run(flow())

    assert provider.calls == 0  # no LLM involved
    assert [p['plugin_id'] for p in before['packages']] == ['focus-light']
    assert [(c['plugin_id'], c['title'], c['has_reference'], c['origin']) for c in before['contracts']] == [
        ('focus-light', 'Luz de foco', True, 'shipped'),
        ('media-light', 'Luz da mídia', False, 'shipped'),
    ]
    media = before['contracts'][1]
    assert media['scenario_titles']['pause-turns-led-on'] == 'Pausar acende o LED'
    assert media['spec']['listens_to'] == ['media']
    assert detail['candidate']['author'] == 'human'
    assert detail['candidate']['status'] == 'awaiting-human-review'
    assert approved['snapshot']['origin']['author'] == 'human'
    assert approved['snapshot']['owns_led'] is True
    assert {p['plugin_id']: p['owns_led'] for p in after['packages']} == {'focus-light': False, 'media-light': True}
    stages = [p['status'] for e, p in socket.events if e == 'action_candidate_state']
    assert stages == ['checking', 'testing', 'awaiting-human-review', 'approved']


def test_activate_hands_the_led_back_and_unknown_plugins_are_404(monkeypatch, tmp_path):
    endpoints, _, _ = _app(monkeypatch, tmp_path=tmp_path, provider=_FakeProvider())
    activate = endpoints['/api/actions/{plugin_id}/activate']

    async def flow():
        missing = await activate('media-light')  # nothing installed yet
        same = await activate('focus-light')
        return missing, same

    missing, same = asyncio.run(flow())

    assert missing.status_code == 404
    assert same['snapshot']['owns_led'] is True


def test_a_plugin_without_original_code_cannot_go_back_to_it(monkeypatch, tmp_path):
    endpoints, _, _ = _app(monkeypatch, tmp_path=tmp_path, provider=_FakeProvider())

    async def flow():
        started = await endpoints['/api/actions/{plugin_id}/paste'](
            'media-light', action_routes.PasteRequest(code=MEDIA_LIGHT))
        await endpoints['runner'].wait()
        detail = await endpoints['/api/actions/candidates/{run_id}'](started['run_id'])
        await endpoints['/api/actions/candidates/{run_id}/approve'](
            started['run_id'], action_routes.CandidateApproveRequest(sha256=detail['candidate']['candidate_sha256']))
        return await endpoints['/api/actions/{plugin_id}/use-reference']('media-light')

    response = asyncio.run(flow())

    assert response.status_code == 404
    assert (tmp_path / 'installed' / 'media-light' / 'approval.json').is_file()


def test_paste_waits_its_turn_and_needs_a_contract(monkeypatch, tmp_path):
    endpoints, _, _ = _app(monkeypatch, tmp_path=tmp_path, provider=_FakeProvider())
    paste = endpoints['/api/actions/{plugin_id}/paste']

    async def flow():
        first = await paste('media-light', action_routes.PasteRequest(code=MEDIA_LIGHT))
        busy = await paste('media-light', action_routes.PasteRequest(code=MEDIA_LIGHT))
        await endpoints['runner'].wait()
        unknown = await paste('relay-bomb', action_routes.PasteRequest(code=MEDIA_LIGHT))
        return first, busy, unknown

    first, busy, unknown = asyncio.run(flow())

    assert first['status'] == 'ok'
    assert busy.status_code == 409
    assert unknown.status_code == 404


class _ScriptedProvider(_FakeProvider):
    """Stands in for the LLM: one proposal answer, then the code for it."""

    def __init__(self, *texts):
        super().__init__()
        self.texts = list(texts)

    async def generate(self, *, system, messages, temperature):
        self.calls += 1
        return SimpleNamespace(text=self.texts.pop(0), model='fake-model', tokens_in=10, tokens_out=20,
                               finish_reason='stop')


def test_a_request_becomes_a_plugin_only_after_the_person_approves_it(monkeypatch, tmp_path):
    from tests.test_action_proposal import TOGGLE, TOGGLE_CODE, answer

    provider = _ScriptedProvider(answer(TOGGLE), f'```python\n{TOGGLE_CODE}```')
    endpoints, socket, _ = _app(monkeypatch, tmp_path=tmp_path, provider=provider)
    monkeypatch.setattr(action_routes, 'llm_options', lambda: OPTIONS)

    async def flow():
        started = await endpoints[('/api/actions/proposals', 'POST')](
            action_routes.ProposalRequest(request='um botão que liga e desliga o LED'))
        await endpoints['runner'].wait()
        listed = await endpoints[('/api/actions/proposals', 'GET')]()
        detail = await endpoints['/api/actions/proposals/{proposal_id}'](started['proposal_id'])
        before = await endpoints['/api/actions']()
        approved = await endpoints['/api/actions/proposals/{proposal_id}/approve'](
            started['proposal_id'], action_routes.CandidateApproveRequest(sha256=detail['proposal']['proposal_sha256']))
        after = await endpoints['/api/actions']()
        generated = await endpoints['/api/actions/{plugin_id}/generate']('toggle-light')
        await endpoints['runner'].wait()
        candidate = await endpoints['/api/actions/candidates/{run_id}'](generated['run_id'])
        return listed, detail, before, approved, after, candidate

    listed, detail, before, approved, after, candidate = asyncio.run(flow())

    assert listed['proposals'][0]['status'] == 'awaiting-human-review'
    assert detail['proposal']['proposal']['scenario_titles']['toggle-turns-on'] == 'Um toque acende'
    assert 'toggle-light' not in [c['plugin_id'] for c in before['contracts']]
    assert approved['contract']['origin'] == 'proposal'
    assert approved['contract']['request'] == 'um botão que liga e desliga o LED'
    new = next(c for c in after['contracts'] if c['plugin_id'] == 'toggle-light')
    assert new['description'] == 'Um botão liga e desliga o LED.'
    assert candidate['candidate']['status'] == 'awaiting-human-review'
    stages = [p['status'] for e, p in socket.events if e == 'action_proposal_state']
    assert stages == ['writing', 'checking', 'awaiting-human-review', 'approved']


def test_a_request_too_short_never_reaches_the_llm(monkeypatch, tmp_path):
    provider = _ScriptedProvider()
    endpoints, _, _ = _app(monkeypatch, tmp_path=tmp_path, provider=provider)
    monkeypatch.setattr(action_routes, 'llm_options', lambda: OPTIONS)

    response = asyncio.run(endpoints[('/api/actions/proposals', 'POST')](action_routes.ProposalRequest(request='  led ')))

    assert response.status_code == 400
    assert provider.calls == 0
