import asyncio
import logging

import api_routes
from fastapi import FastAPI
from layout_grid import layout_structure_signature
from nexus_context import NexusContext
from widget_decisions import store_pending_widget_decision


class _Socket:
    def __init__(self):
        self.events: list[tuple[str, dict]] = []

    async def emit(self, event: str, payload: dict) -> None:
        self.events.append((event, payload))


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


def test_human_decision_is_recorded_once_and_applies_server_stored_layout(monkeypatch):
    current = _layout('current')
    proposed = _layout('proposed')
    socket = _Socket()
    ctx = NexusContext(logger=logging.getLogger('test'), plugins={}, current_layout=current)
    events: list[tuple[str, dict]] = []
    monkeypatch.setattr(api_routes, 'save_layout', lambda *_args, **_kwargs: True)
    monkeypatch.setattr(api_routes, 'log_event', lambda event, **data: events.append((event, data)))

    app = FastAPI()
    api_routes.register_api_routes(app, socket, ctx)
    endpoint = next(route.endpoint for route in app.routes if route.path == '/api/widget-decisions/{proposal_id}')

    async def run():
        proposal_id = await store_pending_widget_decision(
            ctx,
            layout=proposed,
            expected_layout_signature=layout_structure_signature(current),
            route='chat',
            widget_types=['timer'],
            plugin_namespaces=['ai_dynamic'],
            requested_operations=['add_widget'],
            risk_level='high',
            candidate_ids=[],
            correlation_id='00000000-0000-4000-8000-000000000001',
        )
        request = api_routes.WidgetDecisionRequest(decision='approved')
        return proposal_id, await endpoint(proposal_id, request), await endpoint(proposal_id, request)

    proposal_id, response, replay = asyncio.run(run())

    assert response['proposal_id'] == proposal_id
    assert replay.status_code == 200
    assert ctx.current_layout == proposed
    assert [event for event, _ in events] == ['widget_approved', 'layout_applied']
    assert events[1][1]['causation_id'] == events[0][1]['telemetry_event_id']


def test_stale_human_approval_is_not_reclassified_as_rejection(monkeypatch):
    current = _layout('current')
    proposed = _layout('proposed')
    socket = _Socket()
    ctx = NexusContext(logger=logging.getLogger('test'), plugins={}, current_layout=current)
    events: list[tuple[str, dict]] = []
    monkeypatch.setattr(api_routes, 'save_layout', lambda *_args, **_kwargs: True)
    monkeypatch.setattr(api_routes, 'log_event', lambda event, **data: events.append((event, data)))

    app = FastAPI()
    api_routes.register_api_routes(app, socket, ctx)
    endpoint = next(route.endpoint for route in app.routes if route.path == '/api/widget-decisions/{proposal_id}')

    async def run():
        proposal_id = await store_pending_widget_decision(
            ctx,
            layout=proposed,
            expected_layout_signature=layout_structure_signature(current),
            route='chat',
            widget_types=['timer'],
            plugin_namespaces=['ai_dynamic'],
            requested_operations=['add_widget'],
            risk_level='high',
            candidate_ids=[],
            correlation_id='00000000-0000-4000-8000-000000000001',
        )
        ctx.current_layout = _layout('changed-after-proposal')
        response = await endpoint(proposal_id, api_routes.WidgetDecisionRequest(decision='approved'))
        return response

    response = asyncio.run(run())

    assert response.status_code == 409
    assert ctx.current_layout['widgets'][0]['id'] == 'changed-after-proposal'
    assert [event for event, _ in events] == ['widget_approved', 'layout_apply_conflict']
    assert not any(event == 'widget_rejected' for event, _ in events)


def test_health_endpoint_is_registered_as_get():
    app = FastAPI()
    api_routes.register_api_routes(app, None, None)
    route = next(route for route in app.routes if route.path == '/health')

    assert 'GET' in route.methods
    assert asyncio.run(route.endpoint()) == {'status': 'ok'}
