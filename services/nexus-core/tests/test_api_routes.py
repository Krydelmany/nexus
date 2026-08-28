import asyncio
import logging
from collections.abc import Callable

import api_routes
from layout_grid import layout_structure_signature
from nexus_context import NexusContext


class _Socket:
    def __init__(self):
        self.events: list[tuple[str, dict]] = []

    async def emit(self, event: str, payload: dict) -> None:
        self.events.append((event, payload))


class _App:
    def __init__(self):
        self.routes: dict[str, Callable] = {}

    def _route(self, path: str):
        def register(handler):
            self.routes[path] = handler
            return handler
        return register

    get = _route
    post = _route
    delete = _route


def _layout(widget_id: str) -> dict:
    return {
        'columns': 2,
        'widgets': [{
            'id': widget_id,
            'type': 'timer',
            'size': 'large',
            'gridColumn': 0,
            'gridRow': 0,
        }],
    }


def test_apply_layout_rejects_stale_chat_proposal(monkeypatch):
    current = _layout('current')
    proposed = _layout('proposed')
    saved: list[dict] = []
    socket = _Socket()
    ctx = NexusContext(
        logger=logging.getLogger('test'),
        plugins={},
        current_layout=current,
    )
    monkeypatch.setattr(
        api_routes,
        'save_layout',
        lambda layout, **_kwargs: saved.append(layout),
    )

    applied = asyncio.run(api_routes._apply_layout(
        ctx,
        socket,
        proposed,
        expected_layout_signature=layout_structure_signature(_layout('old-base')),
    ))

    assert applied is False
    assert ctx.current_layout == current
    assert saved == []
    assert socket.events == []


def test_apply_layout_accepts_matching_structure_signature(monkeypatch):
    current = _layout('current')
    proposed = _layout('proposed')
    saved: list[dict] = []
    socket = _Socket()
    ctx = NexusContext(
        logger=logging.getLogger('test'),
        plugins={},
        current_layout=current,
    )
    monkeypatch.setattr(
        api_routes,
        'save_layout',
        lambda layout, **_kwargs: saved.append(layout),
    )

    applied = asyncio.run(api_routes._apply_layout(
        ctx,
        socket,
        proposed,
        expected_layout_signature=layout_structure_signature(current),
    ))

    assert applied is True
    assert ctx.current_layout == proposed
    assert saved == [proposed]
    assert socket.events[0][0] == 'config_update'


def test_apply_layout_does_not_restore_stale_timer_tick(monkeypatch):
    current = _layout('timer-1')
    current['widgets'][0].update(duration=60, remaining=5, running=True)
    proposed = _layout('timer-1')
    proposed['columns'] = 4
    proposed['widgets'][0].update(duration=60, remaining=10, running=True)
    socket = _Socket()
    ctx = NexusContext(
        logger=logging.getLogger('test'),
        plugins={},
        current_layout=current,
    )
    monkeypatch.setattr(api_routes, 'save_layout', lambda *_args, **_kwargs: True)

    applied = asyncio.run(api_routes._apply_layout(
        ctx,
        socket,
        proposed,
        expected_layout_signature=layout_structure_signature(current),
    ))

    assert applied is True
    assert ctx.current_layout['columns'] == 4
    assert ctx.current_layout['widgets'][0]['remaining'] == 5


def test_apply_layout_rejects_concurrent_timer_configuration_change(monkeypatch):
    proposal_base = _layout('timer-1')
    proposal_base['widgets'][0].update(duration=60, remaining=50, running=True)
    expected_signature = layout_structure_signature(proposal_base)

    current = _layout('timer-1')
    current['widgets'][0].update(duration=120, remaining=110, running=True)
    stale_proposal = _layout('timer-1')
    stale_proposal['columns'] = 4
    stale_proposal['widgets'][0].update(duration=60, remaining=50, running=True)
    socket = _Socket()
    ctx = NexusContext(
        logger=logging.getLogger('test'),
        plugins={},
        current_layout=current,
    )
    saved: list[bool] = []
    monkeypatch.setattr(
        api_routes,
        'save_layout',
        lambda *_args, **_kwargs: saved.append(True),
    )

    applied = asyncio.run(api_routes._apply_layout(
        ctx,
        socket,
        stale_proposal,
        expected_layout_signature=expected_signature,
    ))

    assert applied is False
    assert ctx.current_layout['widgets'][0]['duration'] == 120
    assert ctx.current_layout['widgets'][0]['remaining'] == 110
    assert saved == []
    assert socket.events == []


def test_move_widget_route_uses_canonical_reorder_operation(monkeypatch):
    app = _App()
    socket = _Socket()
    ctx = NexusContext(
        logger=logging.getLogger('test'),
        plugins={},
        current_layout={
            'columns': 2,
            'widgets': [
                {'id': 'w1', 'type': 'timer', 'size': 'small', 'gridColumn': 0, 'gridRow': 0},
                {'id': 'w2', 'type': 'timer', 'size': 'small', 'gridColumn': 1, 'gridRow': 0},
            ],
        },
    )
    monkeypatch.setattr(api_routes, 'save_layout', lambda *_args, **_kwargs: None)
    api_routes.register_api_routes(app, socket, ctx)

    response = asyncio.run(app.routes['/api/widget/move'](
        api_routes.MoveWidgetRequest(widget_id='w1', grid_column=0, grid_row=1),
    ))

    assert response['status'] == 'ok'
    moved = next(w for w in response['layout']['widgets'] if w['id'] == 'w1')
    assert (moved['gridColumn'], moved['gridRow']) == (0, 1)
    assert next(w for w in response['layout']['widgets'] if w['id'] == 'w2')['gridRow'] == 0


def test_widget_config_route_updates_only_the_target_instance(monkeypatch):
    app = _App()
    socket = _Socket()
    ctx = NexusContext(
        logger=logging.getLogger('test'),
        plugins={},
        current_layout=_layout('w1'),
    )
    monkeypatch.setattr(api_routes, 'save_layout', lambda *_args, **_kwargs: None)
    api_routes.register_api_routes(app, socket, ctx)

    response = asyncio.run(app.routes['/api/widget/config'](
        api_routes.UpdateWidgetConfigRequest(widget_id='w1', config={'title': 'Foco'}),
    ))

    assert response['status'] == 'ok'
    assert response['layout']['widgets'][0]['_config'] == {'title': 'Foco'}
