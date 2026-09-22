"""Testes do SystemActionsPlugin (webhook / set_profile / macro) + system_actions_store."""
import asyncio
import logging
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from unittest.mock import patch, MagicMock

from nexus_context import NexusContext
from plugins.system_actions import AppControlPlugin, SystemActionsPlugin
import system_actions_store


async def _inline_to_thread(func, /, *args, **kwargs):
    # Python 3.14 neste ambiente não encerra o executor padrão após asyncio.run.
    # A unidade valida o plugin/webhook; o comportamento do ThreadPoolExecutor é stdlib.
    return func(*args, **kwargs)


def _run(coro):
    with patch('plugins.system_actions.asyncio.to_thread', new=_inline_to_thread):
        return asyncio.run(coro)


class _FakeSio:
    """Captura emits sem rede."""
    def __init__(self):
        self.emitted: list[tuple[str, dict]] = []

    async def emit(self, event, data, **kwargs):
        self.emitted.append((event, data))


class _FakePlugin:
    """Plugin de mentira para macros — grava as chamadas."""
    def __init__(self, result=None):
        self.calls: list[tuple[str, dict]] = []
        self._result = result or {'status': 'success', 'message': 'ok'}

    async def execute(self, action, args):
        self.calls.append((action, args))
        return self._result


def _make_plugin(plugins=None, profiles=None, active='default'):
    plugin = SystemActionsPlugin()
    ctx = NexusContext(logger=logging.getLogger('test'), plugins=plugins or {})
    ctx.user_profile_state = {
        'version': 1,
        'active_profile_id': active,
        'profiles': profiles or [
            {'id': 'default', 'name': 'Padrão'},
            {'id': 'maria-75', 'name': 'Maria, 75 anos'},
            {'id': 'ana-pro', 'name': 'Ana, profissional'},
        ],
    }
    sio = _FakeSio()
    plugin.attach_runtime(ctx, sio)
    return plugin, ctx, sio


# ---------------------------------------------------------------------------
# webhook
# ---------------------------------------------------------------------------

def test_webhook_unknown_name_lists_available():
    plugin, _, _ = _make_plugin()
    with patch.object(system_actions_store, 'get_webhooks', return_value={
        'luz-sala': {'label': 'Luz da sala', 'url': 'http://x/api'},
    }):
        with patch('plugins.system_actions.get_webhooks', return_value={
            'luz-sala': {'label': 'Luz da sala', 'url': 'http://x/api'},
        }):
            r = _run(plugin.execute('webhook', {'name': 'inexistente'}))
    assert r['status'] == 'error'
    assert 'luz-sala' in r['message']


def test_webhook_success_calls_whitelisted_url_only():
    plugin, _, _ = _make_plugin()
    fake_response = MagicMock(status_code=200)
    fake_response.raise_for_status = MagicMock()
    with patch('plugins.system_actions.get_webhooks', return_value={
        'luz-sala': {'label': 'Luz da sala', 'url': 'http://192.168.0.50/api', 'method': 'POST',
                     'payload': {'device': 'sala'}},
    }):
        with patch('plugins.system_actions.requests.request', return_value=fake_response) as req:
            r = _run(plugin.execute('webhook', {'name': 'luz-sala'}))
    assert r['status'] == 'success'
    assert 'Luz da sala' in r['message']
    # A URL vem da whitelist, nunca dos args
    args, kwargs = req.call_args
    assert args == ('POST', 'http://192.168.0.50/api')
    assert kwargs['json'] == {'device': 'sala'}


def test_webhook_http_failure_returns_error():
    import requests as requests_lib
    plugin, _, _ = _make_plugin()
    with patch('plugins.system_actions.get_webhooks', return_value={
        'x': {'label': 'X', 'url': 'http://x/api'},
    }):
        with patch('plugins.system_actions.requests.request',
                   side_effect=requests_lib.exceptions.ConnectionError('down')):
            r = _run(plugin.execute('webhook', {'name': 'x'}))
    assert r['status'] == 'error'


# ---------------------------------------------------------------------------
# set_profile
# ---------------------------------------------------------------------------

def test_set_profile_resolves_by_partial_name_and_broadcasts():
    plugin, ctx, sio = _make_plugin()
    with patch('plugins.system_actions.broadcast_profile_state') as bc:
        r = _run(plugin.execute('set_profile', {'profile': 'maria'}))
    assert r['status'] == 'success'
    assert ctx.user_profile_state['active_profile_id'] == 'maria-75'
    bc.assert_called_once()


def test_set_profile_already_active_is_noop():
    plugin, ctx, _ = _make_plugin(active='ana-pro')
    with patch('plugins.system_actions.broadcast_profile_state') as bc:
        r = _run(plugin.execute('set_profile', {'profile': 'ana-pro'}))
    assert r['status'] == 'success'
    bc.assert_not_called()


def test_set_profile_unknown_lists_available():
    plugin, _, _ = _make_plugin()
    r = _run(plugin.execute('set_profile', {'profile': 'zeus'}))
    assert r['status'] == 'error'
    assert 'Maria' in r['message']


# ---------------------------------------------------------------------------
# macro
# ---------------------------------------------------------------------------

def test_macro_runs_steps_in_order():
    media = _FakePlugin()
    plugin, _, _ = _make_plugin(plugins={'media': media})
    with patch('plugins.system_actions.get_macros', return_value={
        'foco': {'label': 'Modo foco', 'steps': [
            {'command': 'media.play_pause'},
            {'command': 'media.set_volume', 'args': {'value': 20}},
        ]},
    }):
        r = _run(plugin.execute('macro', {'name': 'foco'}))
    assert r['status'] == 'success'
    assert media.calls == [('play_pause', {}), ('set_volume', {'value': 20})]


def test_macro_blocks_recursion_and_reports():
    plugin, _, _ = _make_plugin()
    with patch('plugins.system_actions.get_macros', return_value={
        'loop': {'label': 'Loop', 'steps': [{'command': 'system.macro', 'args': {'name': 'loop'}}]},
    }):
        r = _run(plugin.execute('macro', {'name': 'loop'}))
    assert r['status'] == 'error'
    assert 'bloqueado' in r['message']


def test_macro_missing_plugin_reports_failure():
    plugin, _, _ = _make_plugin(plugins={})
    with patch('plugins.system_actions.get_macros', return_value={
        'm': {'label': 'M', 'steps': [{'command': 'fantasma.acao'}]},
    }):
        r = _run(plugin.execute('macro', {'name': 'm'}))
    assert r['status'] == 'error'


def test_macro_unknown_name_lists_available():
    plugin, _, _ = _make_plugin()
    with patch('plugins.system_actions.get_macros', return_value={
        'foco': {'label': 'Modo foco', 'steps': [{'command': 'media.play_pause'}]},
    }):
        r = _run(plugin.execute('macro', {'name': 'nope'}))
    assert r['status'] == 'error'
    assert 'foco' in r['message']


# ---------------------------------------------------------------------------
# AppControlPlugin (open_app) — catálogo + launch (cross-platform)
# ---------------------------------------------------------------------------

def test_app_control_open_launches_catalog_entry(monkeypatch):
    import plugins.system_actions as module

    plugin = AppControlPlugin()
    record = {'name': 'Spotify', 'target': '/usr/share/applications/spotify.desktop',
              'argv': ['/usr/bin/spotify']}
    launched = []
    monkeypatch.setattr(module.app_discovery, 'resolve', lambda q: record)
    monkeypatch.setattr(module.app_discovery, 'launch', lambda app: launched.append(app))
    r = _run(plugin.execute('open', {'app': 'spotify'}))
    assert r['status'] == 'success'
    assert launched == [record]


def test_app_control_open_unknown_app_is_structured_error(monkeypatch):
    import plugins.system_actions as module

    plugin = AppControlPlugin()
    monkeypatch.setattr(module.app_discovery, 'resolve', lambda q: None)
    r = _run(plugin.execute('open', {'app': 'inexistente'}))
    assert r['status'] == 'error'
    assert 'inexistente' in r['message']


def test_app_control_open_launch_failure_is_structured_error(monkeypatch):
    import plugins.system_actions as module

    plugin = AppControlPlugin()
    record = {'name': 'Spotify', 'target': '/x', 'argv': ['/x']}
    monkeypatch.setattr(module.app_discovery, 'resolve', lambda q: record)

    def _boom(app):
        raise OSError('sem display')

    monkeypatch.setattr(module.app_discovery, 'launch', _boom)
    r = _run(plugin.execute('open', {'app': 'spotify'}))
    assert r['status'] == 'error'
    assert 'Spotify' in r['message']


# ---------------------------------------------------------------------------
# store — normalização defensiva
# ---------------------------------------------------------------------------

def test_store_drops_entries_without_required_fields():
    with patch.object(system_actions_store, '_load_config', return_value={
        'webhooks': {
            'ok': {'url': 'http://x'},
            'sem-url': {'label': 'quebrado'},
            'lixo': 'string',
        },
        'macros': {
            'ok': {'steps': [{'command': 'a.b'}]},
            'sem-steps': {'label': 'x'},
            'steps-invalidos': {'steps': [{'sem_command': True}]},
        },
    }):
        hooks = system_actions_store.get_webhooks()
        macros = system_actions_store.get_macros()
    assert set(hooks) == {'ok'}
    assert hooks['ok']['label'] == 'ok'  # label default = nome
    assert set(macros) == {'ok'}


def test_store_missing_file_returns_empty():
    with patch.object(system_actions_store, '_CONFIG_FILE', '/caminho/que/nao/existe.json'):
        assert system_actions_store.get_webhooks() == {}
        assert system_actions_store.get_macros() == {}
