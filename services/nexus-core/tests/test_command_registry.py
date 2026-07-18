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
    missing_required_args,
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
            {'action': 'set_volume', 'label': 'V',  'scope': 'global', 'args_schema': {'value': 'volume 0-100'}},
        ]),
        'timer': _FakePlugin('timer', [
            {'action': 'toggle', 'label': 'T', 'scope': 'instance'},
        ]),
        'app': _FakePlugin('app', [
            {'action': 'open', 'label': 'Abrir', 'scope': 'global', 'args_schema': {'app': 'nome do app'}},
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
    assert {c['command'] for c in list_commands('global')} == {
        'media.play_pause', 'media.next', 'media.set_volume', 'app.open',
    }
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


def test_find_invalid_commands_flags_button_without_action_wrapper():
    # Bug real: patch via layout_update_widget inseriu botões com command/args soltos,
    # sem o wrapper `action` — antes passava como "válido" por omissão.
    _build()
    deck = {'type': 'button_grid', 'buttons': [
        {'label': 'X', 'command': 'app.open', 'args': 2},  # sem 'action' nenhum
    ]}
    bad = find_invalid_commands(deck)
    assert bad == ['(sem action.command)']


def test_find_invalid_commands_flags_action_not_dict():
    _build()
    deck = {'type': 'button_grid', 'buttons': [{'action': 'app.open'}]}
    assert find_invalid_commands(deck) == ['(sem action.command)']


def test_find_invalid_commands_flags_malformed_button_entry():
    _build()
    deck = {'type': 'button_grid', 'buttons': ['not-a-dict']}
    assert find_invalid_commands(deck) == ['(botão malformado)']


def test_find_invalid_commands_button_type_missing_action():
    _build()
    # type 'button' tem a chave 'action' ausente de vez — também inválido
    assert find_invalid_commands({'type': 'button', 'label': 'X'}) == []
    # (sem 'action' key nenhuma, não dá pra distinguir de um widget sem ação —
    #  só fica estrito quando a chave 'action' EXISTE mas está quebrada)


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


def test_missing_required_args():
    _build()
    # app.open precisa de args.app — ausente, presente-mas-vazio e presente contam
    # diferente. 0/False não podem ser tratados como "faltando" (ex: value=0 = mudo).
    assert missing_required_args('app.open', None) == ['app']
    assert missing_required_args('app.open', {}) == ['app']
    assert missing_required_args('app.open', {'app': ''}) == ['app']
    assert missing_required_args('app.open', {'app': 'Steam'}) == []
    assert missing_required_args('media.set_volume', {'value': 0}) == []
    # Comando sem args_schema (ex: media.play_pause) nunca exige nada.
    assert missing_required_args('media.play_pause', None) == []
    # Comando não registrado: sem schema pra checar, não há o que faltar.
    assert missing_required_args('git.sync', None) == []


def test_find_invalid_commands_flags_registered_command_missing_required_args():
    # Bug real: deck "Atalhos de Jogo" com botões Discord/Steam usando app.open SEM
    # args.app — o comando existe (passava como "válido"), mas o botão não fazia nada
    # no device (catálogo procurava app=''). Mutar/Volume Máximo (media.set_volume,
    # args completos) continuavam funcionando — só os sem args quebravam.
    _build()
    deck = {'type': 'button_grid', 'buttons': [
        {'label': 'Discord', 'action': {'command': 'app.open'}},
        {'label': 'Steam', 'action': {'command': 'app.open'}},
        {'label': 'Mutar', 'action': {'command': 'media.set_volume', 'args': {'value': 0}}},
        {'label': 'Volume Máximo', 'action': {'command': 'media.set_volume', 'args': {'value': 100}}},
    ]}
    bad = find_invalid_commands(deck)
    assert bad == ['app.open (falta args: app)', 'app.open (falta args: app)']


def test_controls_deck_create_rejects_missing_required_args():
    _build()
    plugin = ControlsPlugin()
    res = asyncio.run(plugin.execute('deck_create', {
        'label': 'Atalhos de Jogo',
        'buttons': [
            {'label': 'Discord', 'command': 'app.open', 'icon': '💬'},
            {'label': 'Steam', 'command': 'app.open', 'icon': '🎮'},
            {'label': 'Mutar', 'command': 'media.set_volume', 'args': {'value': 0}},
        ],
    }))
    assert res['status'] == 'error'
    assert 'app.open' in res['message']
    assert 'Discord' in res['message']
    assert 'Steam' in res['message']
