import asyncio
import logging

import api_routes
import pytest
import skins_store
from device_activity import device_activity
from fastapi import FastAPI
from nexus_context import NexusContext


class _Socket:
    def __init__(self, fail: bool = False):
        self.events: list[tuple[str, dict]] = []
        self.fail = fail

    async def emit(self, event: str, payload: dict) -> None:
        if self.fail:
            raise RuntimeError('socket caiu')
        self.events.append((event, payload))


def _activity_events(socket: _Socket) -> list[dict]:
    return [payload for event, payload in socket.events if event == 'device_activity']


def test_emits_start_then_end_with_the_same_id():
    socket = _Socket()

    async def run():
        async with device_activity(socket, 'chat') as activity_id:
            return activity_id

    activity_id = asyncio.run(run())

    start, end = _activity_events(socket)
    assert (start['phase'], end['phase']) == ('start', 'end')
    assert start['id'] == end['id'] == activity_id
    assert start['kind'] == 'chat'
    assert start['target_widget_id'] is None


def test_carries_the_target_widget_and_never_any_content():
    socket = _Socket()

    async def run():
        async with device_activity(socket, 'skin', 'media-1'):
            pass

    asyncio.run(run())

    for payload in _activity_events(socket):
        assert set(payload) == {'id', 'phase', 'kind', 'target_widget_id'}
        assert payload['target_widget_id'] == 'media-1'


def test_failures_emit_error_and_still_propagate():
    socket = _Socket()

    async def run():
        async with device_activity(socket, 'layout'):
            raise ValueError('quebrou')

    with pytest.raises(ValueError):
        asyncio.run(run())

    assert [p['phase'] for p in _activity_events(socket)] == ['start', 'error']


def test_cancellation_ends_the_activity_so_the_aura_does_not_hang():
    socket = _Socket()

    async def run():
        async with device_activity(socket, 'chat'):
            raise asyncio.CancelledError()

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(run())

    assert [p['phase'] for p in _activity_events(socket)] == ['start', 'end']


def test_a_broken_socket_never_breaks_the_operation():
    async def run():
        async with device_activity(_Socket(fail=True), 'chat'):
            return 'resultado'

    assert asyncio.run(run()) == 'resultado'


def test_apply_skin_ends_the_activity_after_the_layout_reaches_the_device(monkeypatch, tmp_path):
    monkeypatch.setattr(skins_store, '_SKINS_FILE', str(tmp_path / 'skins.json'))
    saved, _ = skins_store.upsert_skin('Teste', 'media_player', '<p>skin</p>')
    monkeypatch.setattr(api_routes, 'save_layout', lambda *_args, **_kwargs: True)
    socket = _Socket()
    ctx = NexusContext(
        logger=logging.getLogger('test'),
        plugins={},
        current_layout={
            'columns': 2,
            'widgets': [{'id': 'media-1', 'type': 'media_player', 'size': 'large', 'gridColumn': 0, 'gridRow': 0}],
        },
    )
    app = FastAPI()
    api_routes.register_api_routes(app, socket, ctx)
    endpoint = next(route.endpoint for route in app.routes if route.path == '/api/skins/{skin_id}/apply')

    response = asyncio.run(endpoint(saved['id'], api_routes.ApplySkinRequest(widget_id='media-1')))

    assert response['status'] == 'ok'
    names = [
        payload['phase'] if event == 'device_activity' else event
        for event, payload in socket.events
    ]
    assert names == ['start', 'config_update', 'end']
    assert _activity_events(socket)[0]['kind'] == 'skin'
    assert _activity_events(socket)[0]['target_widget_id'] == 'media-1'


def test_a_skin_request_that_fails_validation_does_not_light_the_aura(monkeypatch, tmp_path):
    monkeypatch.setattr(skins_store, '_SKINS_FILE', str(tmp_path / 'skins.json'))
    socket = _Socket()
    ctx = NexusContext(logger=logging.getLogger('test'), plugins={}, current_layout={'columns': 2, 'widgets': []})
    app = FastAPI()
    api_routes.register_api_routes(app, socket, ctx)
    endpoint = next(route.endpoint for route in app.routes if route.path == '/api/skins/{skin_id}/apply')

    response = asyncio.run(endpoint('skin_inexistente', api_routes.ApplySkinRequest(widget_id='media-1')))

    assert response['status'] == 'error'
    assert socket.events == []
