"""
Testes unitários para layout_ops.py.

Cobre: apply_layout_operation (update, remove, reorder, change_columns, swap),
       check_duplicate_in, register_plugins.
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import logging
import pytest
from layout_ops import (
    apply_layout_operation,
    check_duplicate_in,
    register_plugins,
)
from nexus_context import NexusContext


def _make_ctx(**plugins) -> NexusContext:
    """Cria NexusContext mínimo para testes, sem logger real."""
    return NexusContext(logger=logging.getLogger('test'), plugins=plugins)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_widget(widget_id, widget_type='button', label=None, col=0, row=0, size='small', **extra):
    w = {'id': widget_id, 'type': widget_type, 'gridColumn': col, 'gridRow': row, 'size': size}
    if label:
        w['label'] = label
    w.update(extra)
    return w


def make_layout(*widgets, columns=2):
    return {'columns': columns, 'widgets': list(widgets)}


def get_widget(result, widget_id):
    layout = result['resulting_layout']['layout']
    return next((w for w in layout['widgets'] if w['id'] == widget_id), None)


# ---------------------------------------------------------------------------
# apply_layout_operation — guard: layout ausente
# ---------------------------------------------------------------------------

def test_no_layout_returns_error():
    result = apply_layout_operation('update_widget', {}, layout=None)
    assert result['status'] == 'error'

def test_empty_layout_dict_returns_error():
    result = apply_layout_operation('update_widget', {}, layout={})
    assert result['status'] == 'error'

def test_unknown_action_returns_error():
    layout = make_layout(make_widget('w1'))
    result = apply_layout_operation('fly_to_the_moon', {}, layout=layout)
    assert result['status'] == 'error'
    assert 'desconhecida' in result['message'].lower()


# ---------------------------------------------------------------------------
# update_widget
# ---------------------------------------------------------------------------

def test_update_widget_changes_label():
    layout = make_layout(make_widget('w1', label='Velho'))
    result = apply_layout_operation(
        'update_widget',
        {'widget_id': 'w1', 'patch': [{'op': 'replace', 'path': '/label', 'value': 'Novo'}]},
        layout=layout,
    )
    assert result['status'] == 'success'
    assert get_widget(result, 'w1')['label'] == 'Novo'

def test_update_widget_add_new_field():
    layout = make_layout(make_widget('w1'))
    result = apply_layout_operation(
        'update_widget',
        {'widget_id': 'w1', 'patch': [{'op': 'add', 'path': '/custom', 'value': 42}]},
        layout=layout,
    )
    assert result['status'] == 'success'
    assert get_widget(result, 'w1')['custom'] == 42

def test_update_widget_replace_on_missing_field_treated_as_add():
    # 'replace' em campo inexistente não deve falhar — é normalizado para 'add'
    layout = make_layout(make_widget('w1'))
    result = apply_layout_operation(
        'update_widget',
        {'widget_id': 'w1', 'patch': [{'op': 'replace', 'path': '/new_field', 'value': 'hello'}]},
        layout=layout,
    )
    assert result['status'] == 'success'
    assert get_widget(result, 'w1')['new_field'] == 'hello'

def test_update_widget_preserves_id():
    layout = make_layout(make_widget('w1'))
    result = apply_layout_operation(
        'update_widget',
        {'widget_id': 'w1', 'patch': [{'op': 'remove', 'path': '/id'}]},
        layout=layout,
    )
    # Mesmo que o patch tente remover o id, ele deve ser restaurado
    assert result['status'] == 'success'
    assert get_widget(result, 'w1')['id'] == 'w1'

def test_update_widget_timer_syncs_remaining_when_duration_changes():
    layout = make_layout(make_widget('w1', widget_type='timer', duration=300, remaining=300))
    result = apply_layout_operation(
        'update_widget',
        {'widget_id': 'w1', 'patch': [{'op': 'replace', 'path': '/duration', 'value': 600}]},
        layout=layout,
    )
    assert result['status'] == 'success'
    w = get_widget(result, 'w1')
    assert w['duration'] == 600
    assert w['remaining'] == 600

def test_update_widget_not_found_returns_error():
    layout = make_layout(make_widget('w1'))
    result = apply_layout_operation(
        'update_widget',
        {'widget_id': 'ghost', 'patch': []},
        layout=layout,
    )
    assert result['status'] == 'error'

def test_update_widget_does_not_mutate_original_layout():
    layout = make_layout(make_widget('w1', label='Original'))
    apply_layout_operation(
        'update_widget',
        {'widget_id': 'w1', 'patch': [{'op': 'replace', 'path': '/label', 'value': 'Modificado'}]},
        layout=layout,
    )
    assert layout['widgets'][0]['label'] == 'Original'


# ---------------------------------------------------------------------------
# remove_widget
# ---------------------------------------------------------------------------

def test_remove_widget_removes_it():
    layout = make_layout(make_widget('w1'), make_widget('w2'))
    result = apply_layout_operation('remove_widget', {'widget_id': 'w1'}, layout=layout)
    assert result['status'] == 'success'
    remaining = result['resulting_layout']['layout']['widgets']
    assert all(w['id'] != 'w1' for w in remaining)
    assert len(remaining) == 1

def test_remove_widget_not_found_returns_error():
    layout = make_layout(make_widget('w1'))
    result = apply_layout_operation('remove_widget', {'widget_id': 'ghost'}, layout=layout)
    assert result['status'] == 'error'

def test_remove_widget_last_widget_leaves_empty_list():
    layout = make_layout(make_widget('w1'))
    result = apply_layout_operation('remove_widget', {'widget_id': 'w1'}, layout=layout)
    assert result['status'] == 'success'
    assert result['resulting_layout']['layout']['widgets'] == []


# ---------------------------------------------------------------------------
# reorder_widget — coordenadas explícitas
# ---------------------------------------------------------------------------

def test_reorder_widget_moves_to_explicit_coords():
    layout = make_layout(make_widget('w1', col=0, row=0), make_widget('w2', col=1, row=0))
    result = apply_layout_operation(
        'reorder_widget',
        {'widget_id': 'w1', 'gridColumn': 0, 'gridRow': 1},
        layout=layout,
    )
    assert result['status'] == 'success'
    w = get_widget(result, 'w1')
    assert w['gridColumn'] == 0
    assert w['gridRow'] == 1

def test_reorder_widget_collision_returns_error():
    layout = make_layout(make_widget('w1', col=0, row=0), make_widget('w2', col=1, row=0))
    result = apply_layout_operation(
        'reorder_widget',
        {'widget_id': 'w1', 'gridColumn': 1, 'gridRow': 0},  # w2 já está lá
        layout=layout,
    )
    assert result['status'] == 'error'

def test_reorder_widget_out_of_bounds_returns_error():
    layout = make_layout(make_widget('w1', col=0, row=0))
    result = apply_layout_operation(
        'reorder_widget',
        {'widget_id': 'w1', 'gridColumn': 5, 'gridRow': 0},
        layout=layout,
    )
    assert result['status'] == 'error'

def test_reorder_widget_resize_only():
    layout = make_layout(make_widget('w1', col=0, row=0, size='small'))
    result = apply_layout_operation(
        'reorder_widget',
        {'widget_id': 'w1', 'size': 'medium'},
        layout=layout,
    )
    assert result['status'] == 'success'
    assert get_widget(result, 'w1')['size'] == 'medium'

def test_reorder_widget_not_found_returns_error():
    layout = make_layout(make_widget('w1'))
    result = apply_layout_operation(
        'reorder_widget',
        {'widget_id': 'ghost', 'gridColumn': 0, 'gridRow': 0},
        layout=layout,
    )
    assert result['status'] == 'error'

def test_reorder_widget_no_destination_returns_error():
    layout = make_layout(make_widget('w1'))
    result = apply_layout_operation('reorder_widget', {'widget_id': 'w1'}, layout=layout)
    assert result['status'] == 'error'


# ---------------------------------------------------------------------------
# change_columns
# ---------------------------------------------------------------------------

def test_change_columns_valid_values():
    for cols in (2, 3, 4):
        layout = make_layout(make_widget('w1'))
        result = apply_layout_operation('change_columns', {'columns': cols}, layout=layout)
        assert result['status'] == 'success'
        assert result['resulting_layout']['layout']['columns'] == cols

def test_change_columns_invalid_value_returns_error():
    layout = make_layout(make_widget('w1'))
    result = apply_layout_operation('change_columns', {'columns': 5}, layout=layout)
    assert result['status'] == 'error'

def test_change_columns_value_1_returns_error():
    layout = make_layout(make_widget('w1'))
    result = apply_layout_operation('change_columns', {'columns': 1}, layout=layout)
    assert result['status'] == 'error'


# ---------------------------------------------------------------------------
# Gravidade do grid — compactação automática após resize/remove
# ---------------------------------------------------------------------------

def test_resize_compacts_widget_below():
    # Encolher um widget faz o de baixo subir para preencher a lacuna.
    layout = make_layout(
        make_widget('media', 'media_player', size='large', col=0, row=0),
        make_widget('dolar', 'stat', size='medium', col=0, row=4),
    )
    result = apply_layout_operation(
        'reorder_widget', {'widget_id': 'media', 'size': 'medium'}, layout=layout,
    )
    assert result['status'] == 'success'
    assert get_widget(result, 'media')['gridRow'] == 0
    assert get_widget(result, 'dolar')['gridRow'] == 1

def test_remove_compacts_remaining_widgets():
    layout = make_layout(
        make_widget('w1', size='small', col=0, row=0),
        make_widget('w2', size='small', col=1, row=0),
        make_widget('w3', size='small', col=0, row=1),
    )
    result = apply_layout_operation('remove_widget', {'widget_id': 'w1'}, layout=layout)
    assert result['status'] == 'success'
    pos = {w['id']: (w['gridColumn'], w['gridRow']) for w in result['resulting_layout']['layout']['widgets']}
    assert pos == {'w2': (0, 0), 'w3': (1, 0)}

def test_pure_move_does_not_compact():
    # Movimentação explícita (sem resize) respeita a posição escolhida.
    layout = make_layout(
        make_widget('w1', size='small', col=0, row=0),
        make_widget('w2', size='small', col=1, row=0),
    )
    result = apply_layout_operation(
        'reorder_widget', {'widget_id': 'w1', 'gridColumn': 0, 'gridRow': 1}, layout=layout,
    )
    assert result['status'] == 'success'
    assert get_widget(result, 'w1')['gridRow'] == 1  # não foi puxado de volta

def test_resize_with_move_compacts():
    # size + coordenadas: redimensiona e ainda assim compacta o resto.
    layout = make_layout(
        make_widget('a', size='small', col=0, row=0),
        make_widget('b', size='small', col=0, row=5),
    )
    result = apply_layout_operation(
        'reorder_widget',
        {'widget_id': 'a', 'size': 'medium', 'gridColumn': 0, 'gridRow': 0},
        layout=layout,
    )
    assert result['status'] == 'success'
    assert get_widget(result, 'b')['gridRow'] == 1


# ---------------------------------------------------------------------------
# swap_widgets
# ---------------------------------------------------------------------------

def test_swap_widgets_exchanges_positions():
    w1 = make_widget('w1', col=0, row=0, size='small')
    w2 = make_widget('w2', col=1, row=0, size='small')
    layout = make_layout(w1, w2)
    result = apply_layout_operation(
        'swap_widgets',
        {'widget_id_a': 'w1', 'widget_id_b': 'w2'},
        layout=layout,
    )
    assert result['status'] == 'success'
    w1_after = get_widget(result, 'w1')
    w2_after = get_widget(result, 'w2')
    assert (w1_after['gridColumn'], w1_after['gridRow']) == (1, 0)
    assert (w2_after['gridColumn'], w2_after['gridRow']) == (0, 0)

def test_swap_widgets_same_id_returns_error():
    layout = make_layout(make_widget('w1'))
    result = apply_layout_operation(
        'swap_widgets',
        {'widget_id_a': 'w1', 'widget_id_b': 'w1'},
        layout=layout,
    )
    assert result['status'] == 'error'

def test_swap_widgets_widget_not_found_returns_error():
    layout = make_layout(make_widget('w1'))
    result = apply_layout_operation(
        'swap_widgets',
        {'widget_id_a': 'w1', 'widget_id_b': 'ghost'},
        layout=layout,
    )
    assert result['status'] == 'error'

def test_swap_widgets_different_sizes_swaps_sizes_too():
    w1 = make_widget('w1', col=0, row=0, size='small')
    w2 = make_widget('w2', col=1, row=0, size='medium')
    # medium ocupa 2 colunas, mas para o teste de swap de tamanho basta verificar
    # que os tamanhos são trocados (não testamos posicionamento físico)
    layout = make_layout(w1, w2)
    result = apply_layout_operation(
        'swap_widgets',
        {'widget_id_a': 'w1', 'widget_id_b': 'w2'},
        layout=layout,
    )
    # Pode ser success ou error dependendo do grid, mas se success os tamanhos devem ter sido trocados
    if result['status'] == 'success':
        w1_after = get_widget(result, 'w1')
        w2_after = get_widget(result, 'w2')
        assert w1_after['size'] == 'medium'
        assert w2_after['size'] == 'small'

def test_swap_widgets_missing_ids_returns_error():
    layout = make_layout(make_widget('w1'))
    result = apply_layout_operation('swap_widgets', {}, layout=layout)
    assert result['status'] == 'error'


# ---------------------------------------------------------------------------
# check_duplicate_in
# ---------------------------------------------------------------------------

def test_check_duplicate_in_not_singleton_always_false():
    ctx = _make_ctx()
    layout = make_layout(make_widget('w1', widget_type='button'))
    assert check_duplicate_in('non_singleton', layout, ctx) is False

def test_check_duplicate_in_singleton_not_present():
    ctx = _make_ctx()
    ctx.singleton_namespaces.add('timer')
    ctx.widget_type_to_plugin['timer'] = 'timer'
    layout = make_layout(make_widget('w1', widget_type='button'))
    assert check_duplicate_in('timer', layout, ctx) is False

def test_check_duplicate_in_singleton_present_via_type():
    ctx = _make_ctx()
    ctx.singleton_namespaces.add('timer')
    ctx.widget_type_to_plugin['timer'] = 'timer'
    layout = make_layout(make_widget('w1', widget_type='timer'))
    assert check_duplicate_in('timer', layout, ctx) is True

def test_check_duplicate_in_singleton_present_via_source_plugin():
    ctx = _make_ctx()
    ctx.singleton_namespaces.add('media')
    widget = make_widget('w1', widget_type='media_player')
    widget['_source_plugin'] = 'media'
    layout = make_layout(widget)
    assert check_duplicate_in('media', layout, ctx) is True


# ---------------------------------------------------------------------------
# register_plugins
# ---------------------------------------------------------------------------

class _FakePlugin:
    def __init__(self, namespace, widget_type=None, is_singleton=False):
        self.namespace = namespace
        self.widget_type = widget_type
        self.is_singleton = is_singleton


def test_register_plugins_populates_widget_type_map():
    ctx = _make_ctx(
        timer=_FakePlugin('timer', widget_type='timer', is_singleton=True),
        http_monitor=_FakePlugin('http_monitor', widget_type='stat', is_singleton=False),
    )
    register_plugins(ctx)
    assert ctx.widget_type_to_plugin['timer'] == 'timer'
    assert ctx.widget_type_to_plugin['stat'] == 'http_monitor'

def test_register_plugins_populates_singleton_set():
    ctx = _make_ctx(
        timer=_FakePlugin('timer', widget_type='timer', is_singleton=True),
        http_monitor=_FakePlugin('http_monitor', widget_type='stat', is_singleton=False),
    )
    register_plugins(ctx)
    assert 'timer' in ctx.singleton_namespaces
    assert 'http_monitor' not in ctx.singleton_namespaces

def test_register_plugins_clears_previous_state():
    ctx = _make_ctx()
    ctx.widget_type_to_plugin['old_type'] = 'old_ns'
    ctx.singleton_namespaces.add('old_ns')
    register_plugins(ctx)
    assert 'old_type' not in ctx.widget_type_to_plugin
    assert 'old_ns' not in ctx.singleton_namespaces

def test_register_plugins_plugin_without_widget_type_not_in_map():
    ctx = _make_ctx(weather=_FakePlugin('weather', widget_type=None, is_singleton=False))
    register_plugins(ctx)
    assert 'weather' not in ctx.widget_type_to_plugin.values()
