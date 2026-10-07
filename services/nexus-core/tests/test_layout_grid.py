"""
Testes unitários para layout_grid.py.

Cobre: get_widget_size, get_size_dimensions, build_occupied_grid,
       find_free_slot, auto_position_widget, check_collision,
       normalize_widget_positions.
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import pytest
from layout_grid import (
    get_widget_size,
    get_size_dimensions,
    build_occupied_grid,
    find_free_slot,
    auto_position_widget,
    check_collision,
    compact_layout,
    normalize_widget_positions,
    DEFAULT_COLUMNS,
    DEFAULT_ROWS,
    GridFullError,
    layout_structure_signature,
    validate_fixed_layout,
    SIZE_DIMENSIONS,
    SIZE_HEIGHT_PX,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_widget(widget_id, widget_type='button', size=None, col=None, row=None):
    w = {'id': widget_id, 'type': widget_type}
    if size is not None:
        w['size'] = size
    if col is not None:
        w['gridColumn'] = col
    if row is not None:
        w['gridRow'] = row
    return w


def make_layout(widgets, columns=DEFAULT_COLUMNS, rows=DEFAULT_ROWS):
    return {'widgets': widgets, 'columns': columns, 'rows': rows}


def test_layout_structure_signature_ignores_volatile_plugin_state():
    before = make_layout([{
        **make_widget('timer-1', widget_type='timer', size='large', col=0, row=0),
        'remaining': 10,
        'running': True,
    }])
    after_tick = make_layout([{
        **before['widgets'][0],
        'remaining': 9,
    }])

    assert layout_structure_signature(before) == layout_structure_signature(after_tick)


@pytest.mark.parametrize('mutate', [
    lambda layout: layout.update(columns=4),
    lambda layout: layout['widgets'].append(make_widget('weather-1', 'weather')),
    lambda layout: layout['widgets'][0].update(size='small'),
    lambda layout: layout['widgets'][0].update(gridRow=1),
    lambda layout: layout['widgets'][0].update(duration=120),
])
def test_layout_structure_signature_changes_with_layout_structure(mutate):
    before = make_layout([
        make_widget('timer-1', widget_type='timer', size='large', col=0, row=0),
    ])
    after = {
        **before,
        'widgets': [dict(widget) for widget in before['widgets']],
    }
    mutate(after)

    assert layout_structure_signature(before) != layout_structure_signature(after)


# ---------------------------------------------------------------------------
# get_widget_size
# ---------------------------------------------------------------------------

def test_get_widget_size_explicit():
    assert get_widget_size({'type': 'button', 'size': 'large'}) == 'large'

def test_get_widget_size_inferred_button():
    assert get_widget_size({'type': 'button'}) == 'small'

def test_get_widget_size_inferred_media_player():
    assert get_widget_size({'type': 'media_player'}) == 'large'

def test_get_widget_size_inferred_slider():
    assert get_widget_size({'type': 'slider'}) == 'medium'

def test_get_widget_size_unknown_type_defaults_small():
    assert get_widget_size({'type': 'unknown_widget'}) == 'small'

def test_get_widget_size_empty_widget_defaults_small():
    assert get_widget_size({}) == 'small'


# ---------------------------------------------------------------------------
# get_size_dimensions
# ---------------------------------------------------------------------------

def test_get_size_dimensions_small():
    assert get_size_dimensions('small') == (1, 1)

def test_get_size_dimensions_medium():
    assert get_size_dimensions('medium') == (2, 1)

def test_get_size_dimensions_large():
    assert get_size_dimensions('large') == (2, 2)

def test_get_size_dimensions_tall():
    assert get_size_dimensions('tall') == (1, 2)

def test_get_size_dimensions_full():
    assert get_size_dimensions('full') == (4, 1)

def test_get_size_dimensions_wide():
    assert get_size_dimensions('wide') == (3, 1)

def test_get_size_dimensions_big():
    assert get_size_dimensions('big') == (3, 2)

def test_get_size_dimensions_banner():
    assert get_size_dimensions('banner') == (4, 2)

def test_get_size_dimensions_column():
    assert get_size_dimensions('column') == (1, 3)

def test_get_size_dimensions_portrait():
    assert get_size_dimensions('portrait') == (2, 3)

def test_get_size_dimensions_hero():
    assert get_size_dimensions('hero') == (4, 3)

def test_size_dimensions_covers_twelve_presets():
    assert len(SIZE_DIMENSIONS) == 12
    assert set(SIZE_DIMENSIONS) == {
        'small', 'medium', 'wide', 'full', 'tall', 'large',
        'big', 'banner', 'column', 'portrait', 'hero', 'screen',
    }

def test_size_heights_match_row_math():
    # Altura = N linhas de 100px + gaps intermediários de 10px.
    for size, (_cols, rows) in SIZE_DIMENSIONS.items():
        assert SIZE_HEIGHT_PX[size] == rows * 100 + (rows - 1) * 10
    assert SIZE_HEIGHT_PX['hero'] == 320
    assert SIZE_HEIGHT_PX['banner'] == 210
    assert SIZE_HEIGHT_PX['screen'] == 430

def test_get_size_dimensions_unknown_defaults_1x1():
    assert get_size_dimensions('nonexistent') == (1, 1)


def test_validate_fixed_layout_rejects_screen_without_four_columns():
    layout = make_layout([
        make_widget('screen-1', widget_type='html', size='screen', col=0, row=0),
    ], columns=2)

    error = validate_fixed_layout(layout)

    assert 'exige 4 colunas' in error


# ---------------------------------------------------------------------------
# build_occupied_grid
# ---------------------------------------------------------------------------

def test_build_occupied_grid_empty():
    grid = build_occupied_grid([], columns=2, rows=4)
    assert all(not cell for row in grid for cell in row)

def test_build_occupied_grid_single_small_widget():
    widgets = [make_widget('w1', col=0, row=0)]
    grid = build_occupied_grid(widgets, columns=2, rows=4)
    assert grid[0][0] is True
    assert grid[0][1] is False
    assert grid[1][0] is False

def test_build_occupied_grid_medium_widget_occupies_two_cols():
    widgets = [make_widget('w1', size='medium', col=0, row=0)]
    grid = build_occupied_grid(widgets, columns=2, rows=4)
    assert grid[0][0] is True
    assert grid[0][1] is True
    assert grid[1][0] is False

def test_build_occupied_grid_large_widget_occupies_2x2():
    widgets = [make_widget('w1', size='large', col=0, row=0)]
    grid = build_occupied_grid(widgets, columns=2, rows=4)
    assert grid[0][0] is True
    assert grid[0][1] is True
    assert grid[1][0] is True
    assert grid[1][1] is True
    assert grid[2][0] is False

def test_build_occupied_grid_widget_without_position_is_skipped():
    widgets = [{'id': 'w1', 'type': 'button'}]  # sem gridColumn/gridRow
    grid = build_occupied_grid(widgets, columns=2, rows=4)
    assert all(not cell for row in grid for cell in row)

def test_build_occupied_grid_multiple_widgets():
    widgets = [
        make_widget('w1', col=0, row=0),
        make_widget('w2', col=1, row=0),
    ]
    grid = build_occupied_grid(widgets, columns=2, rows=4)
    assert grid[0][0] is True
    assert grid[0][1] is True
    assert grid[1][0] is False


# ---------------------------------------------------------------------------
# find_free_slot
# ---------------------------------------------------------------------------

def test_find_free_slot_empty_grid():
    grid = [[False, False], [False, False], [False, False], [False, False]]
    assert find_free_slot(grid, 1, 1, columns=2, rows=4) == (0, 0)

def test_find_free_slot_first_col_occupied():
    grid = [[True, False], [False, False], [False, False], [False, False]]
    assert find_free_slot(grid, 1, 1, columns=2, rows=4) == (1, 0)

def test_find_free_slot_first_row_full():
    grid = [[True, True], [False, False], [False, False], [False, False]]
    assert find_free_slot(grid, 1, 1, columns=2, rows=4) == (0, 1)

def test_find_free_slot_no_space_returns_none():
    grid = [[True, True], [True, True], [True, True], [True, True]]
    assert find_free_slot(grid, 1, 1, columns=2, rows=4) is None

def test_find_free_slot_medium_widget_needs_two_cols():
    # Coluna 0 ocupada na linha 0 — medium (2 cols) precisa de 0+1 livres
    grid = [[True, False], [False, False], [False, False], [False, False]]
    # Não cabe na linha 0 (col 0 ocupada), deve ir para linha 1
    assert find_free_slot(grid, 2, 1, columns=2, rows=4) == (0, 1)

def test_find_free_slot_medium_widget_fits_when_gap_available():
    grid = [[False, False], [False, False], [False, False], [False, False]]
    assert find_free_slot(grid, 2, 1, columns=2, rows=4) == (0, 0)


# ---------------------------------------------------------------------------
# auto_position_widget
# ---------------------------------------------------------------------------

def test_auto_position_widget_already_positioned():
    widget = make_widget('w1', col=1, row=2)
    layout = make_layout([])
    result = auto_position_widget(widget, layout)
    assert result['gridColumn'] == 1
    assert result['gridRow'] == 2

def test_auto_position_widget_empty_layout_goes_to_0_0():
    widget = make_widget('w1')
    layout = make_layout([])
    result = auto_position_widget(widget, layout)
    assert result['gridColumn'] == 0
    assert result['gridRow'] == 0

def test_auto_position_widget_second_widget_goes_next():
    existing = make_widget('w1', col=0, row=0)
    layout = make_layout([existing])
    widget = make_widget('w2')
    result = auto_position_widget(widget, layout)
    assert result['gridColumn'] == 1
    assert result['gridRow'] == 0

def test_auto_position_widget_fills_next_row():
    existing = [
        make_widget('w1', col=0, row=0),
        make_widget('w2', col=1, row=0),
    ]
    layout = make_layout(existing)
    widget = make_widget('w3')
    result = auto_position_widget(widget, layout)
    assert result['gridColumn'] == 0
    assert result['gridRow'] == 1

def test_auto_position_widget_assigns_size_if_missing():
    widget = {'id': 'w1', 'type': 'media_player'}
    layout = make_layout([])
    auto_position_widget(widget, layout)
    assert widget['size'] == 'large'

def test_auto_position_widget_no_space_raises_grid_full():
    # Grade fixa (tela 800×480, sem scroll): sem slot livre, add novo NÃO
    # expande linhas — levanta GridFullError e não muta widget nem layout.
    existing = [
        make_widget('w1', col=0, row=0),
        make_widget('w2', col=1, row=0),
    ]
    layout = make_layout(existing, rows=1)
    widget = make_widget('w3')
    with pytest.raises(GridFullError):
        auto_position_widget(widget, layout)
    assert 'gridColumn' not in widget
    assert layout['rows'] == 1

def test_auto_position_widget_expand_rows_keeps_legacy_growth():
    # expand_rows=True (migração de layouts legados): comportamento antigo de
    # expandir para a próxima linha abaixo em vez de sobrepor em (0, 0).
    existing = [
        make_widget('w1', col=0, row=0),
        make_widget('w2', col=1, row=0),
    ]
    layout = make_layout(existing, rows=1)
    widget = make_widget('w3')
    result = auto_position_widget(widget, layout, expand_rows=True)
    assert result['gridColumn'] == 0
    assert result['gridRow'] == 1
    assert layout['rows'] == 2


# ---------------------------------------------------------------------------
# check_collision
# ---------------------------------------------------------------------------

def test_check_collision_empty_layout_no_collision():
    widget = make_widget('w1', col=0, row=0)
    layout = make_layout([])
    assert check_collision(widget, layout) is False

def test_check_collision_detects_overlap():
    existing = make_widget('w_existing', col=0, row=0)
    layout = make_layout([existing])
    new_widget = make_widget('w_new', col=0, row=0)
    assert check_collision(new_widget, layout) is True

def test_check_collision_no_overlap_different_position():
    existing = make_widget('w_existing', col=0, row=0)
    layout = make_layout([existing])
    new_widget = make_widget('w_new', col=1, row=0)
    assert check_collision(new_widget, layout) is False

def test_check_collision_exclude_id_ignores_self():
    widget = make_widget('w1', col=0, row=0)
    layout = make_layout([widget])
    # Testar o próprio widget na mesma posição com exclude_id — não deve colidir
    assert check_collision(widget, layout, exclude_id='w1') is False

def test_check_collision_medium_widget_overlaps_neighbor():
    existing = make_widget('w_existing', col=1, row=0)
    layout = make_layout([existing])
    # Widget medium ocupa colunas 0 e 1
    new_widget = make_widget('w_new', size='medium', col=0, row=0)
    assert check_collision(new_widget, layout) is True


# ---------------------------------------------------------------------------
# normalize_widget_positions
# ---------------------------------------------------------------------------

def test_normalize_widget_positions_all_positioned():
    widgets = [
        make_widget('w1', col=0, row=0),
        make_widget('w2', col=1, row=0),
    ]
    layout = make_layout(widgets)
    result = normalize_widget_positions(layout)
    # Já posicionados — devem manter as posições
    positions = {w['id']: (w['gridColumn'], w['gridRow']) for w in result['widgets']}
    assert positions['w1'] == (0, 0)
    assert positions['w2'] == (1, 0)

def test_normalize_widget_positions_unpositioned_gets_slot():
    widgets = [
        make_widget('w1', col=0, row=0),
        {'id': 'w2', 'type': 'button'},  # sem posição
    ]
    layout = make_layout(widgets)
    result = normalize_widget_positions(layout)
    w2 = next(w for w in result['widgets'] if w['id'] == 'w2')
    assert 'gridColumn' in w2
    assert 'gridRow' in w2

def test_normalize_widget_positions_does_not_mutate_original():
    widgets = [{'id': 'w1', 'type': 'button'}]
    layout = make_layout(widgets)
    original_widget = layout['widgets'][0]
    normalize_widget_positions(layout)
    # Original não deve ter sido modificado
    assert 'gridColumn' not in original_widget

def test_normalize_widget_positions_multiple_unpositioned():
    widgets = [
        {'id': 'w1', 'type': 'button'},
        {'id': 'w2', 'type': 'button'},
        {'id': 'w3', 'type': 'button'},
    ]
    layout = make_layout(widgets)
    result = normalize_widget_positions(layout)
    positions = [(w['gridColumn'], w['gridRow']) for w in result['widgets']]
    # Todas as posições devem ser únicas
    assert len(set(positions)) == len(positions)


# ---------------------------------------------------------------------------
# compact_layout — gravidade do grid (tela de apps do Android)
# ---------------------------------------------------------------------------

def _positions(result):
    return {w['id']: (w['gridColumn'], w['gridRow']) for w in result['widgets']}

def test_compact_layout_pulls_bottom_widget_up_after_shrink():
    # Bug reportado: media_player encolheu de 'large' para 'medium' mas o stat
    # continuou preso lá embaixo, deixando uma lacuna.
    widgets = [
        make_widget('media', 'media_player', size='medium', col=0, row=0),
        make_widget('dolar', 'stat',         size='medium', col=0, row=4),
    ]
    result = compact_layout(make_layout(widgets, rows=6))
    pos = _positions(result)
    assert pos['media'] == (0, 0)
    assert pos['dolar'] == (0, 1)  # subiu para logo abaixo do media

def test_compact_layout_fills_gap_left_by_removed_widget():
    # w1 foi removido; w2 e w3 devem subir/encostar.
    widgets = [
        make_widget('w2', size='small', col=1, row=0),
        make_widget('w3', size='small', col=0, row=1),
    ]
    result = compact_layout(make_layout(widgets))
    pos = _positions(result)
    assert pos == {'w2': (0, 0), 'w3': (1, 0)}

def test_compact_layout_preserves_reading_order():
    widgets = [
        make_widget('a', size='small', col=0, row=0),
        make_widget('b', size='small', col=1, row=0),
        make_widget('c', size='small', col=0, row=2),  # lacuna na linha 1
    ]
    result = compact_layout(make_layout(widgets))
    pos = _positions(result)
    assert pos['a'] == (0, 0)
    assert pos['b'] == (1, 0)
    assert pos['c'] == (0, 1)

def test_compact_layout_already_compact_is_noop():
    widgets = [
        make_widget('a', size='small', col=0, row=0),
        make_widget('b', size='small', col=1, row=0),
        make_widget('c', size='medium', col=0, row=1),
    ]
    before = _positions(make_layout(widgets))
    result = compact_layout(make_layout(widgets))
    assert _positions(result) == before

def test_compact_layout_large_widget_spans_and_others_flow_below():
    widgets = [
        make_widget('big', size='large', col=0, row=0),   # 2x2
        make_widget('s1',  size='small', col=0, row=3),
        make_widget('s2',  size='small', col=1, row=3),
    ]
    result = compact_layout(make_layout(widgets, rows=6))
    pos = _positions(result)
    assert pos['big'] == (0, 0)
    assert pos['s1'] == (0, 2)  # logo abaixo do bloco 2x2
    assert pos['s2'] == (1, 2)

def test_compact_layout_clamps_wide_widget_to_columns():
    widgets = [make_widget('full', size='full', col=0, row=0)]  # 4 cols num grid de 2
    result = compact_layout(make_layout(widgets, columns=2))
    pos = _positions(result)
    assert pos['full'] == (0, 0)

def test_compact_layout_does_not_mutate_original():
    widgets = [make_widget('a', size='small', col=1, row=3)]
    layout = make_layout(widgets)
    compact_layout(layout)
    assert layout['widgets'][0]['gridColumn'] == 1
    assert layout['widgets'][0]['gridRow'] == 3

def test_compact_layout_empty_widgets():
    result = compact_layout(make_layout([]))
    assert result['widgets'] == []

def test_compact_layout_unpositioned_go_last_in_array_order():
    widgets = [
        make_widget('positioned', size='small', col=0, row=0),
        {'id': 'free1', 'type': 'button'},
        {'id': 'free2', 'type': 'button'},
    ]
    result = compact_layout(make_layout(widgets))
    pos = _positions(result)
    assert pos['positioned'] == (0, 0)
    # não-posicionados preenchem na ordem do array
    assert pos['free1'] == (1, 0)
    assert pos['free2'] == (0, 1)
