import asyncio
import functools
import socket

import pytest
import socketio
import uvicorn

import agent_link
import app_discovery
from agent_link import AgentHub, AgentProxyPlugin, merge_elided, register_agent_namespace
from nexus_agent.dispatch import Dispatcher


def run_async(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        return asyncio.run(fn(*args, **kwargs))
    return wrapper


class FakePlugin:
    def __init__(self, namespace, widget_type=None):
        self.namespace = namespace
        self.widget_type = widget_type
        self.is_singleton = True
        self.calls = []

    def get_actions(self):
        return [{'action': 'x', 'label': 'x', 'scope': 'global'}]

    async def execute(self, action, args):
        self.calls.append((action, args))
        return {'status': 'success', 'message': f'local {action}', 'widget': {'id': 'w', 'type': self.widget_type}}

    async def on_tick(self, widget):
        return {**widget, 'ticked_by': 'local'}


class FakeHub(AgentHub):
    def __init__(self, served=(), seen=False):
        super().__init__()
        self.seen = seen
        if served:
            self.sid = 'sid-1'
            self.info = {'namespaces': list(served)}
        self.commands = []

    async def command(self, namespace, action, args):
        self.commands.append((namespace, action, args))
        return {'status': 'success', 'message': 'remote'}

    async def tick(self, namespace, widget):
        return {**widget, 'ticked_by': 'agent'}


@pytest.fixture(autouse=True)
def _reset_remote_catalog():
    yield
    app_discovery.set_remote_catalog(None)


def test_token_check_uses_agent_token_then_api_token(monkeypatch):
    monkeypatch.delenv('NEXUS_AGENT_TOKEN', raising=False)
    monkeypatch.delenv('NEXUS_API_TOKEN', raising=False)
    assert agent_link.agent_token_ok(None)

    monkeypatch.setenv('NEXUS_API_TOKEN', 'api')
    assert agent_link.agent_token_ok('api')
    assert not agent_link.agent_token_ok('other')

    monkeypatch.setenv('NEXUS_AGENT_TOKEN', 'agent')
    assert agent_link.agent_token_ok('agent')
    assert not agent_link.agent_token_ok('api')
    assert not agent_link.agent_token_ok(None)


@run_async
async def test_proxy_uses_local_plugin_when_agent_never_seen():
    local = FakePlugin('media', 'media_player')
    proxy = AgentProxyPlugin(local, FakeHub())
    result = await proxy.execute('play_pause', {})
    assert result['message'] == 'local play_pause'
    assert (await proxy.on_tick({'id': 'm', 'type': 'media_player'}))['ticked_by'] == 'local'
    assert proxy.widget_type == 'media_player'
    assert proxy.get_actions()[0]['action'] == 'x'


@run_async
async def test_proxy_forwards_to_agent_when_connected():
    local = FakePlugin('media', 'media_player')
    hub = FakeHub(served=['media'], seen=True)
    proxy = AgentProxyPlugin(local, hub)
    assert (await proxy.execute('next', {'a': 1}))['message'] == 'remote'
    assert hub.commands == [('media', 'next', {'a': 1})]
    assert (await proxy.on_tick({'id': 'm', 'type': 'media_player'}))['ticked_by'] == 'agent'
    assert local.calls == []


@run_async
async def test_proxy_reports_pc_offline_after_agent_left():
    hub = FakeHub(seen=True)
    media = AgentProxyPlugin(FakePlugin('media', 'media_player'), hub)
    app = AgentProxyPlugin(FakePlugin('app'), hub)
    stats = AgentProxyPlugin(FakePlugin('system_stats', 'system_monitor'), hub)

    assert (await app.execute('open', {'app': 'Spotify'}))['message'] == agent_link.OFFLINE_MESSAGE
    ticked = await media.on_tick({'id': 'm', 'type': 'media_player', 'title': 'Song', 'thumbnail_b64': 'x'})
    assert ticked['title'] == agent_link.OFFLINE_MEDIA_TITLE
    assert ticked['thumbnail_b64'] is None and ticked['playing'] is False
    created = await media.execute('create', {})
    assert created['widget']['title'] == agent_link.OFFLINE_MEDIA_TITLE
    # O monitor volta a mostrar a própria máquina do Core.
    assert (await stats.on_tick({'id': 's', 'type': 'system_monitor'}))['ticked_by'] == 'local'


def test_merge_elided_keeps_current_thumbnail():
    current = {'id': 'm', 'thumbnail_b64': 'BIG', 'title': 'a'}
    merged = merge_elided(current, {'id': 'm', 'title': 'b', '_unchanged': ['thumbnail_b64']})
    assert merged == {'id': 'm', 'title': 'b', 'thumbnail_b64': 'BIG'}
    assert merge_elided(current, {'id': 'm', 'thumbnail_b64': None})['thumbnail_b64'] is None


def test_hello_catalog_keeps_only_names_and_slugs():
    hub = AgentHub()
    hub.attach('sid', {'namespaces': ['app', 'media', 'shell'], 'hostname': 'pc',
                       'apps': [{'slug': 'spotify', 'name': 'Spotify', 'target': r'C:\x.exe'}, 'junk', {'slug': ''}]})
    assert hub.info['namespaces'] == ['app', 'media']
    assert app_discovery.build_catalog() == {'spotify': {'name': 'Spotify'}}
    assert app_discovery.list_apps() == [{'name': 'Spotify'}]
    assert hub.detach('other') is False and hub.connected
    assert hub.detach('sid') is True and not hub.connected and hub.seen


# ── Dispatcher (lado do PC) ────────────────────────────────────────────────

def _dispatcher(**plugins):
    return Dispatcher(plugins, catalog=lambda: [('spotify', {'name': 'Spotify', 'target': 'x'})])


@run_async
async def test_dispatcher_rejects_actions_outside_allowlist():
    media = FakePlugin('media', 'media_player')
    d = _dispatcher(media=media, shell=FakePlugin('shell'))
    assert 'shell' not in d.plugins
    for data in ({'v': 1, 'namespace': 'shell', 'action': 'run', 'args': {}},
                 {'v': 1, 'namespace': 'media', 'action': 'delete_everything', 'args': {}},
                 {'v': 2, 'namespace': 'media', 'action': 'next', 'args': {}},
                 {'v': 1, 'namespace': 'media', 'action': 'next', 'args': 'rm -rf'},
                 'garbage'):
        assert (await d.command(data))['status'] == 'error'
    assert media.calls == []
    assert (await d.command({'v': 1, 'namespace': 'media', 'action': 'next'}))['status'] == 'success'
    assert media.calls == [('next', {})]


@run_async
async def test_dispatcher_tick_only_for_known_widget_types_and_elides_thumbnail():
    class Media(FakePlugin):
        async def on_tick(self, widget):
            return {**widget, 'thumbnail_b64': 'COVER', 'title': 'Song'}

    d = _dispatcher(media=Media('media', 'media_player'))
    assert await d.tick({'v': 1, 'namespace': 'media', 'widget': {'id': 'm', 'type': 'clock'}}) is None
    first = await d.tick({'v': 1, 'namespace': 'media', 'widget': {'id': 'm', 'type': 'media_player'}})
    assert first['thumbnail_b64'] == 'COVER' and '_unchanged' not in first
    second = await d.tick({'v': 1, 'namespace': 'media', 'widget': {'id': 'm', 'type': 'media_player'}})
    assert 'thumbnail_b64' not in second and second['_unchanged'] == ['thumbnail_b64']
    d.reset()
    third = await d.tick({'v': 1, 'namespace': 'media', 'widget': {'id': 'm', 'type': 'media_player'}})
    assert third['thumbnail_b64'] == 'COVER'


def test_dispatcher_hello_sends_names_not_paths():
    hello = _dispatcher(app=FakePlugin('app'), media=FakePlugin('media')).hello()
    assert hello['v'] == 1 and hello['namespaces'] == ['app', 'media']
    assert hello['apps'] == [{'slug': 'spotify', 'name': 'Spotify'}]


# ── Ponta a ponta: servidor Socket.IO real + agente real ───────────────────

def _free_port() -> int:
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


@run_async
async def test_end_to_end_command_tick_and_auth(monkeypatch):
    monkeypatch.setenv('NEXUS_AGENT_TOKEN', 'secret')
    sio = socketio.AsyncServer(async_mode='asgi')
    hub = AgentHub()
    register_agent_namespace(sio, hub)
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(socketio.ASGIApp(sio), host='127.0.0.1', port=port, log_level='error'))
    serve_task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.02)

    class Media(FakePlugin):
        async def on_tick(self, widget):
            return {**widget, 'title': 'From PC', 'thumbnail_b64': 'COVER'}

    media = Media('media', 'media_player')
    dispatcher = Dispatcher({'media': media})
    url = f'http://127.0.0.1:{port}'
    try:
        intruder = socketio.AsyncClient(reconnection=False)
        with pytest.raises(socketio.exceptions.ConnectionError):
            await intruder.connect(url, auth={'token': 'wrong'}, namespaces=['/agent'],
                                   transports=['websocket'], wait_timeout=5)
        assert not hub.connected

        client = socketio.AsyncClient(reconnection=False)
        client.on('command', dispatcher.command, namespace='/agent')
        client.on('tick', dispatcher.tick, namespace='/agent')
        await client.connect(url, auth={'token': 'secret'}, namespaces=['/agent'],
                             transports=['websocket'], wait_timeout=5)
        assert (await client.call('hello', dispatcher.hello(), namespace='/agent', timeout=5)) == {'ok': True}
        assert hub.serves('media')

        proxy = AgentProxyPlugin(FakePlugin('media', 'media_player'), hub)
        assert (await proxy.execute('play_pause', {}))['message'] == 'local play_pause'  # executado pelo plugin do PC
        assert media.calls == [('play_pause', {})]
        widget = {'id': 'media_player_main', 'type': 'media_player', 'title': 'old'}
        ticked = await proxy.on_tick(widget)
        assert ticked['title'] == 'From PC' and ticked['thumbnail_b64'] == 'COVER'
        again = await proxy.on_tick(ticked)
        assert again['thumbnail_b64'] == 'COVER'

        await client.disconnect()
        for _ in range(50):
            if not hub.connected:
                break
            await asyncio.sleep(0.02)
        assert not hub.connected and hub.seen
        assert (await proxy.execute('next', {}))['message'] == agent_link.OFFLINE_MESSAGE
    finally:
        server.should_exit = True
        await serve_task
