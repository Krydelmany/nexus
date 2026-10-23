"""
Testes de _execute_function_calls (conversation/executor.py) — validação de
fronteira também em EDIÇÕES (update_widget via JSON Patch), não só na criação.
"""
import asyncio
import logging

from conversation.executor import _execute_function_calls, _is_geometry_only_request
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


def _full_two_column_layout():
    return {
        'columns': 2,
        'widgets': [
            {'id': 'timer_1', 'type': 'timer', 'label': '5 min', 'size': 'large',
             'gridColumn': 0, 'gridRow': 0},
            {'id': 'sys_1', 'type': 'system_monitor', 'label': 'System Monitor',
             'size': 'large', 'gridColumn': 0, 'gridRow': 2},
        ],
    }


def _full_grid_ctx():
    plugins = {
        'media': _FakeCreatePlugin('media', 'media_player', 'Media Player'),
        'system_stats': _FakeCreatePlugin('system_stats', 'system_monitor', 'System Monitor'),
    }
    return NexusContext(logger=logging.getLogger('test'), plugins=plugins)


def test_geometry_failure_is_a_fact_for_the_loop_and_never_executes_tools():
    # A falha de espaço não chama mais o LLM dentro do executor: vira uma entrada
    # do ops_log que o laço devolve ao modelo, e nada é criado.
    result = asyncio.run(_execute_function_calls(
        [{'plugin': 'media', 'action': 'create', 'args': {}, '_origin': 0}],
        _full_grid_ctx(),
        _full_two_column_layout(),
    ))

    assert result.geometry_blocked is True
    assert result.ops_performed == []
    assert len(result.working_layout['widgets']) == 2
    assert any('não cabe no espaço livre do painel' in text for text in result.text_additions)
    preflight = result.ops_log[-1]
    assert preflight['action'] == 'geometry_preflight' and preflight['status'] == 'error'
    assert preflight['error']


def _incident_layout():
    # Reprodução do log 2026-09-25: cronômetro + relógio 2×2 nas linhas 1–2.
    return {
        'columns': 4,
        'rows': 4,
        'widgets': [
            {'id': 'sw1', 'type': 'stopwatch', 'label': 'Cronômetro', 'size': 'large',
             'gridColumn': 0, 'gridRow': 1},
            {'id': 'cl1', 'type': 'clock', 'label': 'Relógio', 'size': 'large',
             'gridColumn': 2, 'gridRow': 1},
        ],
    }


def _incident_ctx():
    plugins = {
        'stopwatch': _FakeCreatePlugin('stopwatch', 'stopwatch', 'Cronômetro'),
        'media': _FakeCreatePlugin('media', 'media_player', 'Media Player'),
    }
    return NexusContext(logger=logging.getLogger('test'), plugins=plugins)


def _incident_calls():
    return [
        {'plugin': 'layout', 'action': 'remove_widget', 'args': {'widget_id': 'sw1'}},
        {'plugin': 'media', 'action': 'create', 'args': {}},
        {'plugin': 'stopwatch', 'action': 'create', 'args': {}},
    ]


def test_remove_recreate_same_turn_keeps_removal_and_skips_recreation():
    # Bug real: "remove o widget de cronometro" removeu, criou a mídia pedida
    # antes E recriou o cronômetro. A remoção é executada; só a recriação é
    # barrada, com explicação em warnings.
    result = asyncio.run(_execute_function_calls(
        _incident_calls(), _incident_ctx(), _incident_layout(),
        user_prompt='remove o widget de cronometro',
    ))

    types = {w['type'] for w in result.working_layout['widgets']}
    assert types == {'clock', 'media_player'}
    skipped = [e for e in result.ops_log if e['status'] == 'skipped']
    assert [e['action'] for e in skipped] == ['stopwatch_create']
    assert any('mesmo turno' in text for text in result.text_additions)


def test_remove_recreate_guard_ignores_different_types():
    # Troca legítima (remove timer, cria cronômetro) não é recriação: passa.
    plugins = {
        'stopwatch': _FakeCreatePlugin('stopwatch', 'stopwatch', 'Cronômetro'),
    }
    ctx = NexusContext(logger=logging.getLogger('test'), plugins=plugins)
    layout = {
        'columns': 4,
        'rows': 4,
        'widgets': [
            {'id': 't1', 'type': 'timer', 'label': 'Timer', 'size': 'large',
             'gridColumn': 0, 'gridRow': 0},
        ],
    }
    result = asyncio.run(_execute_function_calls(
        [
            {'plugin': 'layout', 'action': 'remove_widget', 'args': {'widget_id': 't1'}},
            {'plugin': 'stopwatch', 'action': 'create', 'args': {}},
        ],
        ctx, layout,
        user_prompt='troque o timer por um cronometro',
    ))

    assert {w['type'] for w in result.working_layout['widgets']} == {'stopwatch'}
    assert not any(e['status'] == 'skipped' for e in result.ops_log)


def test_ops_log_entries_point_to_the_model_call_that_made_them():
    plugins = {'weather': _FakeCreatePlugin('weather', 'weather', 'Clima')}
    ctx = NexusContext(logger=logging.getLogger('test'), plugins=plugins)
    result = asyncio.run(_execute_function_calls(
        [
            {'plugin': 'weather', 'action': 'get', 'args': {'city': 'Birigui'}, '_origin': 0},
            {'plugin': 'layout', 'action': 'reorder_widget', 'args': {
                'widget_id': '__last_added__', 'size': 'medium'}, '_origin': 1},
        ],
        ctx, {'columns': 4, 'widgets': []},
    ))

    assert [(e['origin'], e['status']) for e in result.ops_log] == [(0, 'ok'), (1, 'ok')]


def test_generator_receives_the_whole_request_not_only_the_last_message(monkeypatch):
    import llm

    seen = []

    async def fake_generate(request, **kwargs):
        seen.append(request)
        return '<div>skin</div>', {'duration_ms': 1, 'tokens': {}, 'model': 'fake'}

    monkeypatch.setattr(llm, 'generate_widget_html', fake_generate)
    layout = {'columns': 4, 'widgets': [
        {'id': 'm1', 'type': 'media_player', 'label': 'Media Player', 'size': 'large',
         'gridColumn': 0, 'gridRow': 0},
    ]}
    result = asyncio.run(_execute_function_calls(
        [{'plugin': 'layout', 'action': 'apply_skin',
          'args': {'widget_id': 'm1', 'skin_brief': 'argila e âmbar'}}],
        NexusContext(logger=logging.getLogger('test'), plugins={}),
        layout,
        user_prompt='adiciona no widget do media player',
        request_context=(
            'adiciona no widget do media player\n\n'
            '(Falas anteriores: cria uma skin com o tema do cara de barro)'
        ),
    ))

    assert result.ops_performed == ['apply_skin']
    assert 'cara de barro' in seen[0]
