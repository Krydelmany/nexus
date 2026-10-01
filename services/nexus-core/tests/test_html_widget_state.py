import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

import layout_store
import socket_handlers
from html_widget_state import (
    MAX_HTML_WIDGET_STATE_BYTES,
    preserve_html_widget_states,
    preserve_server_widget_states,
    validate_html_widget_state,
)
from nexus_context import NexusContext


class _Logger:
    def info(self, _message, *args): pass
    def warning(self, _message, *args): pass
    def error(self, _message, *args): pass
    def exception(self, _message, *args): pass
    def debug(self, _message, *args): pass


class _Session:
    def __init__(self, role):
        self.role = role

    async def __aenter__(self):
        return {'role': self.role}

    async def __aexit__(self, _exc_type, _exc_value, _traceback):
        return None


class _SocketIO:
    def __init__(self, role='device'):
        self.role = role
        self.handlers = {}
        self.emitted = []

    def event(self, handler):
        self.handlers[handler.__name__] = handler
        return handler

    def session(self, _sid):
        return _Session(self.role)

    async def emit(self, event, data, **kwargs):
        self.emitted.append((event, data, kwargs))


@pytest.fixture
def layout_files(tmp_path, monkeypatch):
    layout_file = tmp_path / 'layout.json'
    monkeypatch.setattr(layout_store, 'LAYOUT_FILE', str(layout_file))
    monkeypatch.setattr(layout_store, 'LAYOUT_BACKUP', str(layout_file) + '.bak')
    monkeypatch.setattr(layout_store, 'LAYOUT_HISTORY_FILE', str(tmp_path / 'layout_history.json'))
    monkeypatch.setattr(layout_store, 'LAYOUT_REDO_FILE', str(tmp_path / 'layout_redo.json'))
    return layout_file


def _layout(state=None):
    widget = {
        'id': 'html-1',
        'type': 'html',
        'label': 'Checklist',
        'html': '<button>Item</button>',
    }
    if state is not None:
        widget['_state'] = state
    return {
        'columns': 2,
        'widgets': [
            widget,
            {'id': 'text-1', 'type': 'text', 'content': 'Olá'},
        ],
    }


def _registered_handler(layout, *, role='device'):
    ctx = NexusContext(logger=_Logger(), plugins={}, current_layout=layout)
    sio = _SocketIO(role=role)
    socket_handlers.register_socket_handlers(sio, ctx)
    return ctx, sio, sio.handlers['html_widget_state_save']


def test_validator_accepts_vector_state_and_returns_detached_json():
    source = {
        'version': 1,
        'strokes': [{'color': '#fff', 'points': [[0.1, 0.2], [0.3, 0.4]]}],
    }

    normalized, size_bytes = validate_html_widget_state(source)
    source['strokes'][0]['points'][0][0] = 9

    assert normalized['strokes'][0]['points'][0][0] == 0.1
    assert 0 < size_bytes < MAX_HTML_WIDGET_STATE_BYTES


@pytest.mark.parametrize('state', [
    [],
    {'bad': float('nan')},
    {'bad': object()},
    {'too_large': 'x' * MAX_HTML_WIDGET_STATE_BYTES},
])
def test_validator_rejects_invalid_or_oversized_state(state):
    with pytest.raises(ValueError):
        validate_html_widget_state(state)


def test_validator_rejects_excessive_depth():
    state = {}
    for _index in range(14):
        state = {'child': state}
    with pytest.raises(ValueError):
        validate_html_widget_state(state)


def test_structural_layout_update_preserves_only_server_owned_html_state():
    current = _layout({'version': 1, 'checked': [True]})
    incoming = _layout({'version': 1, 'checked': [False]})
    incoming['widgets'].append({
        'id': 'html-new',
        'type': 'html',
        'html': '<div>novo</div>',
        '_state': {'injected': True},
    })
    incoming['widgets'][1]['_state'] = {'invalid_for_text': True}

    merged = preserve_html_widget_states(current, incoming)

    assert merged['widgets'][0]['_state'] == {'version': 1, 'checked': [True]}
    assert '_state' not in merged['widgets'][1]
    assert '_state' not in merged['widgets'][2]


def test_structural_layout_update_preserves_current_timer_tick_state():
    current = {
        'columns': 2,
        'widgets': [{
            'id': 'timer-1', 'type': 'timer', 'duration': 60,
            'remaining': 5, 'running': True,
        }],
    }
    stale_proposal = {
        'columns': 4,
        'widgets': [{
            'id': 'timer-1', 'type': 'timer', 'duration': 60,
            'remaining': 10, 'running': True,
        }],
    }

    merged = preserve_server_widget_states(current, stale_proposal)

    assert merged['columns'] == 4
    assert merged['widgets'][0]['remaining'] == 5
    assert merged['widgets'][0]['running'] is True


def test_timer_configuration_change_keeps_proposed_reset_state():
    current = {
        'columns': 2,
        'widgets': [{
            'id': 'timer-1', 'type': 'timer', 'duration': 60,
            'remaining': 5, 'running': True,
        }],
    }
    duration_update = {
        'columns': 2,
        'widgets': [{
            'id': 'timer-1', 'type': 'timer', 'duration': 120,
            'remaining': 120, 'running': True,
        }],
    }

    merged = preserve_server_widget_states(current, duration_update)

    assert merged['widgets'][0]['duration'] == 120
    assert merged['widgets'][0]['remaining'] == 120


def test_socket_event_persists_html_state_without_undo_entry(layout_files):
    async def scenario():
        initial = _layout()
        assert layout_store.save_layout(initial)
        ctx, sio, handler = _registered_handler(layout_store.load_layout())

        result = await handler('device-1', {
            'widget_id': 'html-1',
            'state': {'version': 1, 'checked': [True, False]},
        })

        assert result['status'] == 'ok'
        assert ctx.current_layout['widgets'][0]['_state']['checked'] == [True, False]
        assert layout_store.load_layout()['widgets'][0]['_state']['checked'] == [True, False]
        assert layout_store.load_history() == []
        assert sio.emitted[-1][0] == 'html_widget_state_update'
        assert sio.emitted[-1][1]['layout']['widgets'][0]['_state']['checked'] == [True, False]
        assert sio.emitted[-1][2]['skip_sid'] == 'device-1'

    asyncio.run(scenario())


def test_socket_event_rejects_non_device_and_non_html_target(layout_files):
    async def scenario():
        initial = _layout()
        assert layout_store.save_layout(initial)

        _, _, desktop_handler = _registered_handler(layout_store.load_layout(), role='desktop')
        denied = await desktop_handler('desktop-1', {
            'widget_id': 'html-1',
            'state': {'version': 1},
        })
        assert denied['status'] == 'error'

        _, _, device_handler = _registered_handler(layout_store.load_layout())
        wrong_type = await device_handler('device-1', {
            'widget_id': 'text-1',
            'state': {'version': 1},
        })
        assert wrong_type['status'] == 'error'

    asyncio.run(scenario())


def test_socket_event_does_not_write_or_broadcast_unchanged_state(layout_files, monkeypatch):
    async def scenario():
        state = {'version': 1, 'checked': [True]}
        assert layout_store.save_layout(_layout(state))
        _, sio, handler = _registered_handler(layout_store.load_layout())
        monkeypatch.setattr(
            socket_handlers,
            'save_layout',
            lambda *_args, **_kwargs: pytest.fail('estado idêntico não deve tocar no disco'),
        )

        result = await handler('device-1', {'widget_id': 'html-1', 'state': state})

        assert result['status'] == 'ok'
        assert result['unchanged'] is True
        assert sio.emitted == []

    asyncio.run(scenario())


def test_socket_event_restores_memory_when_disk_write_fails(layout_files, monkeypatch):
    async def scenario():
        initial = _layout({'version': 1, 'checked': [False]})
        assert layout_store.save_layout(initial)
        ctx, sio, handler = _registered_handler(layout_store.load_layout())
        monkeypatch.setattr(socket_handlers, 'save_layout', lambda *_args, **_kwargs: False)

        result = await handler('device-1', {
            'widget_id': 'html-1',
            'state': {'version': 1, 'checked': [True]},
        })

        assert result['status'] == 'error'
        assert ctx.current_layout['widgets'][0]['_state']['checked'] == [False]
        assert sio.emitted == []

    asyncio.run(scenario())
