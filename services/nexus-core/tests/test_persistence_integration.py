import asyncio
import json
import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from nexus_context import NexusContext
from plugins.reminder import ReminderPlugin
from plugins.timer import TimerPlugin
from layout_store import load_layout, save_layout, clear_layout, LAYOUT_FILE
import socket_handlers
import runtime

# Mocks para SocketIO
class MockSession:
    def __init__(self, role='device'):
        self.role = role
    async def __aenter__(self):
        return {'role': self.role}
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass

class MockSocketIO:
    def __init__(self):
        self.emitted = []

    def session(self, sid):
        return MockSession()

    async def emit(self, event, data, to=None):
        self.emitted.append((event, data, to))

class MockLogger:
    def info(self, msg, *args): pass
    def warning(self, msg, *args): pass
    def error(self, msg, *args): pass
    def exception(self, msg, *args): pass
    def debug(self, msg, *args): pass

@pytest.fixture
def layout_file_fixture(tmp_path, monkeypatch):
    import layout_store
    lf = tmp_path / "layout.json"
    monkeypatch.setattr(layout_store, "LAYOUT_FILE", str(lf))
    monkeypatch.setattr(layout_store, "LAYOUT_BACKUP", str(lf) + ".bak")
    monkeypatch.setattr(layout_store, "LAYOUT_HISTORY_FILE", str(tmp_path / "layout_history.json"))
    monkeypatch.setattr(layout_store, "LAYOUT_REDO_FILE", str(tmp_path / "layout_redo.json"))
    return lf

def test_button_press_persists_reminder_state(layout_file_fixture):
    async def run_test():
        # Setup context
        ctx = NexusContext(logger=MockLogger(), plugins={'reminder': ReminderPlugin()}, current_layout=None)
        ctx.widget_type_to_plugin = {'reminder': 'reminder'}
        sio = MockSocketIO()

        # Cria um widget reminder e salva
        initial_layout = {
            'columns': 2,
            'widgets': [
                {'type': 'reminder', 'id': 'r1', 'title': 'Test', 'time': '08:00', 'done': False, 'due': False}
            ]
        }
        save_layout(initial_layout)
        ctx.current_layout = load_layout()

        # Chama button_press
        data = {
            'command': 'reminder.mark_done',
            'args': {'widget_state': ctx.current_layout['widgets'][0]}
        }

        plugin_result = await asyncio.wait_for(ctx.plugins['reminder'].execute('mark_done', data['args']), timeout=1.0)

        # Executa a parte do button_press do socket_handlers
        updated_widget = plugin_result.get('widget')
        async with ctx.layout_lock:
            for i, w in enumerate(ctx.current_layout['widgets']):
                if w['id'] == updated_widget['id']:
                    ctx.current_layout['widgets'][i] = updated_widget
                    save_layout(ctx.current_layout)
                    break

        # Agora simula reinicio (novo context, carrega layout)
        reloaded_layout = load_layout()
        assert reloaded_layout is not None
        assert reloaded_layout['widgets'][0]['done'] is True, "Estado 'done' deve persistir após button_press e reload"
    asyncio.run(run_test())


def test_tick_loop_persists_reminder_due_state(layout_file_fixture, monkeypatch):
    async def run_test():
        p = ReminderPlugin()
        p._now_hhmm = lambda: '09:00'
        p._today = lambda: '2026-01-01'

        ctx = NexusContext(logger=MockLogger(), plugins={'reminder': p}, current_layout=None)
        ctx.widget_type_to_plugin = {'reminder': 'reminder'}
        sio = MockSocketIO()

        initial_layout = {
            'columns': 2,
            'widgets': [
                {'type': 'reminder', 'id': 'r1', 'title': 'Test', 'time': '08:00', 'done': False, 'due': False, '_last_reset': '2026-01-01'}
            ]
        }
        save_layout(initial_layout)
        ctx.current_layout = load_layout()

        # Executa o caminho real do runtime e força a janela de persistência a
        # estar vencida. O broadcast continua imediato; o disco usa debounce.
        clock = [20.0]
        monkeypatch.setattr(runtime.time, 'monotonic', lambda: clock[0])
        state = runtime._TickLoopState(last_persist_at=0.0, metric_started_at=20.0)
        result = await runtime._run_tick_cycle(ctx, sio, state)
        assert result['updated_widgets'] == 1
        assert len(sio.emitted) == 1

        # Verifica se persistiu a mudança feita pelo tick (due virou True)
        reloaded_layout = load_layout()
        assert reloaded_layout['widgets'][0]['due'] is True, "O estado 'due' alterado pelo tick deve persistir"

    asyncio.run(run_test())
