"""
Testes do command_registry + validação do plugin controls.

Não dependem de plugins reais nem de API key: usam plugins fake para popular o
registro de forma determinística.
"""
import asyncio

from command_registry import (
    build_command_registry,
    is_registered,
    list_commands,
    find_invalid_commands,
    find_invalid_html_commands,
)
from plugins.controls import ControlsPlugin


class _FakePlugin:
    def __init__(self, ns, actions):
        self._ns = ns
        self._actions = actions

    @property
    def namespace(self):
        return self._ns

    def get_actions(self):
        return self._actions


def _build():
    plugins = {
        'media': _FakePlugin('media', [
            {'action': 'play_pause', 'label': 'PP', 'scope': 'global'},
            {'action': 'next',       'label': 'N',  'scope': 'global'},
        ]),
        'timer': _FakePlugin('timer', [
            {'action': 'toggle', 'label': 'T', 'scope': 'instance'},
        ]),
        'noactions': _FakePlugin('noactions', []),
    }
    return build_command_registry(plugins)


def test_build_and_is_registered():
    _build()
    assert is_registered('media.play_pause')
    assert is_registered('timer.toggle')
    assert not is_registered('git.sync')
    assert not is_registered('ns.action')
    assert not is_registered(None)
    assert not is_registered('')


def test_scope_filter():
    _build()
    assert {c['command'] for c in list_commands('global')} == {'media.play_pause', 'media.next'}
    assert {c['command'] for c in list_commands('instance')} == {'timer.toggle'}


def test_find_invalid_commands_widget():
    _build()
    deck = {'type': 'button_grid', 'buttons': [
        {'action': {'command': 'media.play_pause'}},
        {'action': {'command': 'git.sync'}},
    ]}
    assert find_invalid_commands(deck) == ['git.sync']

    btn_ok = {'type': 'button', 'action': {'command': 'media.next'}}
    assert find_invalid_commands(btn_ok) == []

    # media_player.actions (dict interno) NÃO é validado — sempre correto por construção
    mp = {'type': 'media_player', 'actions': {'play_pause': {'command': 'whatever'}}}
    assert find_invalid_commands(mp) == []


def test_find_invalid_html_commands():
    _build()
    html = (
        "<button onclick=\"window.parent.postMessage({command:'media.play_pause'},'*')\">x</button>"
        "<button onclick=\"window.parent.postMessage({command:'ns.action'},'*')\">y</button>"
        "<div onclick=\"parent.postMessage({command:'git.sync', args:{}})\">z</div>"
    )
    bad = find_invalid_html_commands(html)
    assert 'ns.action' in bad
    assert 'git.sync' in bad
    assert 'media.play_pause' not in bad


def test_controls_deck_create_accepts_valid():
    _build()
    plugin = ControlsPlugin()
    res = asyncio.run(plugin.execute('deck_create', {
        'label': 'Mídia',
        'buttons': [{'label': 'Play', 'command': 'media.play_pause', 'icon': '⏯️'}],
    }))
    assert res['status'] == 'success'
    w = res['widget']
    assert w['type'] == 'button_grid'
    assert w['buttons'][0]['action']['command'] == 'media.play_pause'


def test_controls_deck_create_rejects_invalid():
    _build()
    plugin = ControlsPlugin()
    res = asyncio.run(plugin.execute('deck_create', {
        'label': 'X',
        'buttons': [{'label': 'Git', 'command': 'git.sync'}],
    }))
    assert res['status'] == 'error'
    assert 'git.sync' in res['message']


def test_controls_deck_rejects_instance_scope():
    # timer.toggle existe mas é [instance] — não pode ir num deck genérico (sem widget-alvo).
    _build()
    plugin = ControlsPlugin()
    res = asyncio.run(plugin.execute('deck_create', {
        'label': 'X',
        'buttons': [{'label': 'Timer', 'command': 'timer.toggle'}],
    }))
    assert res['status'] == 'error'
    assert 'timer.toggle' in res['message']
