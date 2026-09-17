"""
Testes de _execute_function_calls — validação de fronteira também em EDIÇÕES
(update_widget via JSON Patch), não só na criação de widgets.
"""
import asyncio
import logging

from chat_service import _execute_function_calls, _is_geometry_only_request
from nexus_context import NexusContext
from command_registry import build_command_registry


class _FakePlugin:
    def __init__(self, ns, actions):
        self._ns = ns
        self._actions = actions

    @property
    def namespace(self):
        return self._ns

    def get_actions(self):
        return self._actions


class _FakeCreatePlugin:
    """Plugin fake que sempre cria 1 widget novo (simula media/system_stats/weather)."""
    def __init__(self, ns, widget_type, label):
        self._ns = ns
        self._widget_type = widget_type
        self._label = label

    @property
    def namespace(self):
        return self._ns

    def get_actions(self):
        return []

    async def execute(self, action, args):
        return {"status": "success", "widget": {
            "id": f"{self._ns}_1", "type": self._widget_type, "label": self._label,
        }}


class _FakeGlobalPlugin:
    """Plugin fake para ações que retornam mensagem, mas nenhum widget."""
    async def execute(self, action, args):
        return {'status': 'success', 'message': 'Ação global executada ✓'}


def _ctx():
    plugins = {'app': _FakePlugin('app', [{'action': 'open', 'label': 'Abrir', 'scope': 'global'}])}
    build_command_registry(plugins)
    return NexusContext(logger=logging.getLogger('test'), plugins=plugins)


def _deck_layout():
    return {
        'columns': 2,
        'widgets': [{
            'id': 'deck1', 'type': 'button_grid', 'label': 'Atalhos', 'size': 'large',
            'gridColumn': 0, 'gridRow': 0,
            'buttons': [{'label': 'Abrir X', 'action': {'command': 'app.open', 'args': {'app': 'X'}}}],
        }],
    }


def test_global_action_message_is_visible_in_chat():
    plugin = _FakeGlobalPlugin()
    ctx = NexusContext(logger=logging.getLogger('test'), plugins={'system': plugin})
    fc_list = [{'plugin': 'system', 'action': 'webhook', 'args': {'name': 'teste-nexus'}}]

    result = asyncio.run(_execute_function_calls(fc_list, ctx, {'columns': 2, 'widgets': []}))

    assert result.text_additions == ['Ação global executada ✓']


def test_update_widget_rejects_patch_with_button_missing_action_wrapper():
    ctx = _ctx()
    fc_list = [{
        'plugin': 'layout', 'action': 'update_widget',
        'args': {
            'widget_id': 'deck1',
            'patch': [{'op': 'replace', 'path': '/buttons', 'value': [
                # Bug real reproduzido: command/args soltos, sem o wrapper `action`.
                {'label': 'Abrir Y', 'command': 'app.open', 'args': 2},
            ]}],
        },
    }]
    result = asyncio.run(_execute_function_calls(fc_list, ctx, _deck_layout()))

    # O patch NÃO deve ter sido aplicado — o layout continua com o botão original.
    deck = result.working_layout['widgets'][0]
    assert deck['buttons'] == [{'label': 'Abrir X', 'action': {'command': 'app.open', 'args': {'app': 'X'}}}]
    assert result.ops_performed == []
    assert any(e['status'] == 'error' for e in result.ops_log)
    assert any('inválido' in t or 'ausente' in t for t in result.text_additions)


def test_update_widget_accepts_patch_with_valid_buttons():
    ctx = _ctx()
    fc_list = [{
        'plugin': 'layout', 'action': 'update_widget',
        'args': {
            'widget_id': 'deck1',
            'patch': [{'op': 'replace', 'path': '/buttons', 'value': [
                {'label': 'Abrir Y', 'action': {'command': 'app.open', 'args': {'app': 'Y'}}},
            ]}],
        },
    }]
    result = asyncio.run(_execute_function_calls(fc_list, ctx, _deck_layout()))

    deck = result.working_layout['widgets'][0]
    assert deck['buttons'][0]['action']['command'] == 'app.open'
    assert result.ops_performed == ['update_widget']


def test_update_widget_unrelated_field_still_validated_but_unaffected():
    # Patch que não mexe em buttons continua passando normal (não regride o caso comum).
    ctx = _ctx()
    fc_list = [{
        'plugin': 'layout', 'action': 'update_widget',
        'args': {
            'widget_id': 'deck1',
            'patch': [{'op': 'replace', 'path': '/label', 'value': 'Novo nome'}],
        },
    }]
    result = asyncio.run(_execute_function_calls(fc_list, ctx, _deck_layout()))
    assert result.working_layout['widgets'][0]['label'] == 'Novo nome'
    assert result.ops_performed == ['update_widget']


def test_compound_turn_reports_all_created_widgets_not_just_the_last():
    # Bug real: "adicione um widget de mídia, um de monitorar o sistema e outro da
    # temperatura de birigui" criava os 3 no layout, mas extra_payload/last_summary
    # só carregavam o ÚLTIMO (sobrescritos a cada iteração) — o chat mostrava/duplicava
    # só o widget de clima.
    plugins = {
        'media': _FakeCreatePlugin('media', 'media_player', 'Media Player'),
        'system_stats': _FakeCreatePlugin('system_stats', 'system_monitor', 'System Monitor'),
        'weather': _FakeCreatePlugin('weather', 'weather', 'Temp Birigui, Brasil'),
    }
    ctx = NexusContext(logger=logging.getLogger('test'), plugins=plugins)
    fc_list = [
        {'plugin': 'media', 'action': 'create', 'args': {}},
        {'plugin': 'system_stats', 'action': 'get', 'args': {}},
        {'plugin': 'weather', 'action': 'get', 'args': {'city': 'Birigui'}},
    ]
    # 4 colunas: três 'large' (2×2) só cabem juntos na grade fixa de 4 linhas
    # com 4 colunas — em 2 colunas o terceiro seria rejeitado (GridFullError).
    result = asyncio.run(_execute_function_calls(fc_list, ctx, {'columns': 4, 'widgets': []}))

    assert len(result.working_layout['widgets']) == 3
    assert len(result.all_new_widgets) == 3
    assert 'generated_widget' not in result.extra_payload
    generated = result.extra_payload['generated_widgets']
    assert [w['label'] for w in generated] == ['Media Player', 'System Monitor', 'Temp Birigui, Brasil']
    assert result.last_summary == (
        "Adicionando 3 widgets: Media Player, System Monitor, Temp Birigui, Brasil"
    )


def test_compound_add_on_full_grid_is_rejected_atomically():
    # Grade fixa de 4 linhas (800×480, sem scroll): em 2 colunas só cabem dois
    # 'large' (2×2). O preflight rejeita o lote inteiro antes de executar plugins
    # caros, em vez de deixar um pedido composto pela metade.
    plugins = {
        'media': _FakeCreatePlugin('media', 'media_player', 'Media Player'),
        'system_stats': _FakeCreatePlugin('system_stats', 'system_monitor', 'System Monitor'),
        'weather': _FakeCreatePlugin('weather', 'weather', 'Temp Birigui, Brasil'),
    }
    ctx = NexusContext(logger=logging.getLogger('test'), plugins=plugins)
    fc_list = [
        {'plugin': 'media', 'action': 'create', 'args': {}},
        {'plugin': 'system_stats', 'action': 'get', 'args': {}},
        {'plugin': 'weather', 'action': 'get', 'args': {'city': 'Birigui'}},
    ]
    result = asyncio.run(_execute_function_calls(fc_list, ctx, {'columns': 2, 'widgets': []}))

    assert result.working_layout['widgets'] == []
    assert result.all_new_widgets == []
    assert any(
        'não cabe no espaço livre do painel' in text
        and 'Remova ou troque um cartão existente' in text
        for text in result.text_additions
    )
    assert result.ops_log[-1]['action'] == 'geometry_preflight'


def test_four_native_widgets_fit_an_empty_four_column_grid():
    plugins = {
        'system_stats': _FakeCreatePlugin('system_stats', 'system_monitor', 'Monitor'),
        'weather': _FakeCreatePlugin('weather', 'weather', 'Clima'),
        'pomodoro': _FakeCreatePlugin('pomodoro', 'pomodoro', 'Pomodoro'),
        'timer': _FakeCreatePlugin('timer', 'timer', 'Timer'),
    }
    ctx = NexusContext(logger=logging.getLogger('test'), plugins=plugins)
    calls = [
        {'plugin': 'system_stats', 'action': 'get', 'args': {}},
        {'plugin': 'weather', 'action': 'get', 'args': {'city': 'Birigui'}},
        {'plugin': 'pomodoro', 'action': 'create', 'args': {}},
        {'plugin': 'timer', 'action': 'create', 'args': {'duration': 300}},
    ]
    result = asyncio.run(_execute_function_calls(calls, ctx, {'columns': 4, 'rows': 4, 'widgets': []}))

    assert len(result.all_new_widgets) == 4
    assert len(result.extra_payload['generated_widgets']) == 4
    assert {(w['gridColumn'], w['gridRow']) for w in result.all_new_widgets} == {
        (0, 0), (2, 0), (0, 2), (2, 2),
    }
    assert not any(entry['status'] == 'error' for entry in result.ops_log)


def test_single_add_still_uses_singular_generated_widget():
    # Não regride o caso comum (1 widget só) — extra_payload continua usando o
    # campo singular, não a lista.
    plugins = {'weather': _FakeCreatePlugin('weather', 'weather', 'Temp Birigui, Brasil')}
    ctx = NexusContext(logger=logging.getLogger('test'), plugins=plugins)
    fc_list = [{'plugin': 'weather', 'action': 'get', 'args': {'city': 'Birigui'}}]
    result = asyncio.run(_execute_function_calls(fc_list, ctx, {'columns': 2, 'widgets': []}))

    assert len(result.all_new_widgets) == 1
    assert result.extra_payload['generated_widget']['label'] == 'Temp Birigui, Brasil'
    assert 'generated_widgets' not in result.extra_payload or result.extra_payload.get('generated_widgets') is None
    assert result.last_summary == "Adicionando 'Temp Birigui, Brasil'"


def test_generated_widget_payload_uses_final_size_after_same_turn_resize():
    plugins = {'weather': _FakeCreatePlugin('weather', 'weather', 'Temp Birigui, Brasil')}
    ctx = NexusContext(logger=logging.getLogger('test'), plugins=plugins)
    fc_list = [
        {'plugin': 'weather', 'action': 'get', 'args': {'city': 'Birigui'}},
        {'plugin': 'layout', 'action': 'reorder_widget', 'args': {
            'widget_id': '__last_added__', 'size': 'screen',
            'gridColumn': 0, 'gridRow': 0,
        }},
    ]

    result = asyncio.run(_execute_function_calls(
        fc_list, ctx, {'columns': 4, 'widgets': []},
        user_prompt='crie o clima em tela cheia',
    ))

    assert result.working_layout['widgets'][0]['size'] == 'screen'
    assert result.all_new_widgets[0]['size'] == 'screen'
    assert result.extra_payload['generated_widget']['size'] == 'screen'


def test_geometry_only_classifier_is_conservative():
    assert _is_geometry_only_request('mas que ocupe toda a tela') is True
    assert _is_geometry_only_request('aumenta ela para ocupar todo o espaço') is True
    assert _is_geometry_only_request('deixe em 2×2') is True
    assert _is_geometry_only_request('deixe em tela cheia e no modo claro') is False
    assert _is_geometry_only_request('aumenta a fonte do título') is False
    assert _is_geometry_only_request(
        'crie uma versão maior que ocupe toda a tela e me dê exemplos, tudo'
    ) is False
