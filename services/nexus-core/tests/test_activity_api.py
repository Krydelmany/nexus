"""Endpoints do diário de atividade e os pontos de gravação ligados às rotas."""
import asyncio
import os
from types import SimpleNamespace

from fastapi import FastAPI

_missing = object()
_original_gemini_api_key = os.environ.get('GEMINI_API_KEY', _missing)
try:
    os.environ.setdefault('GEMINI_API_KEY', 'test-key')
    import api_routes
finally:
    if _original_gemini_api_key is _missing:
        os.environ.pop('GEMINI_API_KEY', None)
    else:
        os.environ['GEMINI_API_KEY'] = _original_gemini_api_key

import activity_log


class _Socket:
    def __init__(self):
        self.events = []

    async def emit(self, event, payload=None, **_kwargs):
        self.events.append((event, payload))


def _app(ctx=None, sio=None):
    app = FastAPI()
    ctx = ctx or SimpleNamespace(current_layout={'columns': 4, 'rows': 4, 'widgets': []},
                                 layout_lock=asyncio.Lock(), plugins={})
    api_routes.register_api_routes(app, sio or _Socket(), ctx)
    return app


def _endpoint(app, path, method='GET'):
    return next(
        route.endpoint for route in app.routes
        if getattr(route, 'path', None) == path and method in getattr(route, 'methods', {method})
    )


def test_activity_endpoints_exist():
    paths = {(getattr(r, 'path', None), tuple(sorted(getattr(r, 'methods', []) or []))) for r in _app().routes}

    assert ('/api/activity', ('GET',)) in paths
    assert ('/api/activity', ('DELETE',)) in paths


def test_get_activity_lists_newest_first_and_forwards_the_filters():
    activity_log.record('a', 'A', category='panel')
    activity_log.record('b', 'B', category='device', severity='warning')
    activity_log.record('c', 'C', category='panel')
    endpoint = _endpoint(_app(), '/api/activity', 'GET')

    everything = asyncio.run(endpoint(limit=100, before=None, category=None, problems=False))
    only_panel = asyncio.run(endpoint(limit=100, before=None, category='panel', problems=False))
    problems = asyncio.run(endpoint(limit=100, before=None, category=None, problems=True))

    assert [e['kind'] for e in everything['events']] == ['c', 'b', 'a']
    assert [e['kind'] for e in only_panel['events']] == ['c', 'a']
    assert [e['kind'] for e in problems['events']] == ['b']


def test_delete_activity_clears_the_journal():
    activity_log.record('a', 'A', category='panel')

    result = asyncio.run(_endpoint(_app(), '/api/activity', 'DELETE')())

    assert result == {'status': 'ok'}
    assert activity_log.list_events()['events'] == []


def test_quick_action_names_what_was_added_so_the_history_and_the_diary_can_say_it(monkeypatch):
    applied = []

    async def fake_apply(ctx, sio, layout, summary='', operation='', **_kwargs):
        applied.append((summary, operation))
        return True

    class _Plugin:
        async def execute(self, action, args):
            return {'status': 'success', 'widget': {'id': 'timer-1', 'type': 'timer', 'label': 'Foco 25',
                                                    'mode': 'countdown', 'duration': 1500, 'remaining': 1500,
                                                    'running': False}}

    monkeypatch.setattr(api_routes, '_apply_layout', fake_apply)
    monkeypatch.setattr(api_routes, 'check_duplicate_in', lambda *_a, **_k: False)
    ctx = SimpleNamespace(current_layout={'columns': 4, 'rows': 4, 'widgets': []},
                          layout_lock=asyncio.Lock(), plugins={'timer': _Plugin()})
    request = api_routes.QuickActionRequest(namespace='timer', action='create')

    result = asyncio.run(_endpoint(_app(ctx), '/api/quick_action', 'POST')(request))

    assert result['status'] == 'success'
    assert applied == [('Widget adicionado: Foco 25', 'add_widget')]


def test_device_settings_the_person_chose_are_recorded_but_the_desktop_mode_report_is_not(monkeypatch):
    monkeypatch.setattr(api_routes, 'update_device_settings', lambda patch: dict(patch))
    monkeypatch.setattr(api_routes, 'device_settings_payload', lambda settings=None: dict(settings or {}))
    endpoint = _endpoint(_app(), '/api/device/settings', 'PUT')

    asyncio.run(endpoint(api_routes.DeviceSettingsRequest(desktop_mode='dark')))
    assert activity_log.list_events()['events'] == []

    asyncio.run(endpoint(api_routes.DeviceSettingsRequest(background='aurora', aura=True)))
    event = activity_log.list_events()['events'][0]
    assert event['category'] == 'device'
    assert event['title'] == 'Aparência do dispositivo alterada'
    assert 'fundo' in event['detail'] and 'luz de atividade' in event['detail']


def test_the_assistant_turn_says_what_was_asked_what_changed_and_who_approved():
    waiting = activity_log.record_assistant_turn(
        prompt='coloca um timer de 25 minutos', changes=["Adicionando 'Timer'"], auto_approve=False,
        risk_level='medium', duration_ms=1200, provider='gemini', model='m', fallback_used=True,
    )
    done = activity_log.record_assistant_turn(
        prompt='oi', changes=[], auto_approve=None, risk_level=None, duration_ms=300,
    )

    assert waiting['title'] == 'Assistente propôs uma alteração'
    assert 'coloca um timer de 25 minutos' in waiting['detail'] and "Adicionando 'Timer'" in waiting['detail']
    assert waiting['meta']['auto_approve'] is False and waiting['meta']['fallback'] is True
    assert waiting['actor'] == 'assistant' and waiting['category'] == 'assistant'
    assert done['title'] == 'Assistente respondeu'

    applied = activity_log.record_assistant_turn(
        prompt='x', changes=['Removendo X'], auto_approve=True, risk_level='low', duration_ms=10,
    )
    assert applied['title'] == 'Assistente alterou o painel'


def test_an_assistant_failure_is_an_error_the_person_can_see():
    event = activity_log.record_assistant_failure(prompt='faz um relógio', message='API key ausente')

    assert event['severity'] == 'error'
    assert event['title'] == 'O assistente não conseguiu responder'
    assert 'API key ausente' in event['detail']
