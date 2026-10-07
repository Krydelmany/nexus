"""Regra de toast do device (button_press): erro sempre, sucesso só em ação global.

Bug de UX real: tocar play no widget de mídia mostrava "play_pause ok" subindo do
rodapé — informação que o próprio widget já dá (o botão muda de estado).
"""
import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

import socket_handlers
from nexus_context import NexusContext


class _Session:
    async def __aenter__(self):
        return {'role': 'device'}

    async def __aexit__(self, *exc):
        return False


class _Sio:
    def __init__(self):
        self.emitted: list[tuple] = []
        self.handlers: dict = {}

    def event(self, fn=None):
        def deco(func):
            self.handlers[func.__name__] = func
            return func
        return deco if fn is None else deco(fn)

    def session(self, sid):
        return _Session()

    async def emit(self, event, data, to=None, **kwargs):
        self.emitted.append((event, data, to))


class _Logger:
    def info(self, *a): pass
    def warning(self, *a): pass
    def error(self, *a): pass
    def exception(self, *a): pass
    def debug(self, *a): pass


class _Plugin:
    def __init__(self, result):
        self.result = result
        self.calls: list[tuple] = []

    async def execute(self, action, args):
        self.calls.append((action, args))
        return self.result


@pytest.fixture(autouse=True)
def _silent_metrics(monkeypatch):
    monkeypatch.setattr(socket_handlers, 'log_event', lambda *a, **k: None)


def _press(plugin_result: dict, namespace: str = 'media') -> list[tuple]:
    plugin = _Plugin(plugin_result)
    ctx = NexusContext(logger=_Logger(), plugins={namespace: plugin}, current_layout={'widgets': []})
    sio = _Sio()
    socket_handlers.register_socket_handlers(sio, ctx)
    asyncio.run(sio.handlers['button_press']('sid-1', {
        'command': f'{namespace}.play_pause',
        'args': {},
    }))
    return [e for e in sio.emitted if e[0] == 'action_feedback']


def test_sucesso_de_widget_nao_gera_toast():
    assert _press({'status': 'success', 'message': 'play_pause ok'}) == []


def test_erro_de_widget_gera_toast():
    feedback = _press({'status': 'error', 'message': 'nenhum player de mídia ativo'})
    assert len(feedback) == 1
    assert feedback[0][1]['status'] == 'error'


def test_sucesso_em_acao_global_gera_toast():
    feedback = _press({'status': 'success', 'message': 'Abrindo Spotify'}, namespace='app')
    assert len(feedback) == 1
    assert feedback[0][1]['status'] == 'success'
    assert feedback[0][1]['message'] == 'Abrindo Spotify'
