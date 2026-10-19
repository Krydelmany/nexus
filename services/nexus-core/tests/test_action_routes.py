import asyncio
import logging

import action_routes
import api_routes
from fastapi import FastAPI
from nexus_context import NexusContext


class _Socket:
    def __init__(self):
        self.events: list[tuple[str, dict]] = []

    async def emit(self, event: str, payload: dict) -> None:
        self.events.append((event, payload))


def _app(monkeypatch, current_layout=None):
    monkeypatch.setattr(api_routes, 'save_layout', lambda *_args, **_kwargs: True)
    socket = _Socket()
    ctx = NexusContext(logger=logging.getLogger('test'), plugins={}, current_layout=current_layout)
    registry = action_routes.create_action_registry(socket)
    app = FastAPI()
    action_routes.register_action_routes(app, registry, socket, ctx)
    endpoints = {route.path: route.endpoint for route in app.routes}
    return endpoints, socket, ctx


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
