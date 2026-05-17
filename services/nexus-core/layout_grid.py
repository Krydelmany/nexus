"""
Nexus Core — Algoritmos de grid.

Utilitários de posicionamento, ocupação e colisão do grid de widgets.
Isolados de layout_ops.py para manter responsabilidades separadas:
  - layout_grid.py  → COMO posicionar widgets no grid (algoritmos puros)
  - layout_ops.py   → O QUÊ fazer com o layout (operações de negócio)
"""
import copy

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

# Tamanho padrão por tipo de widget
DEFAULT_WIDGET_SIZES: dict[str, str] = {
    'button': 'small',
    'stat': 'small',
    'timer': 'small',
    'text': 'small',
    'slider': 'medium',
    'media_player': 'medium',
}

# Dimensões de cada tamanho (cols, rows)
SIZE_DIMENSIONS: dict[str, tuple[int, int]] = {
    'small':  (1, 1),
    'medium': (2, 1),
    'tall':   (1, 2),
    'large':  (2, 2),
    'full':   (4, 1),
    'screen': (4, 4),
}

# Limites padrão do Raspberry Pi (800x480 com grid 2 colunas)
DEFAULT_COLUMNS = 2
DEFAULT_ROWS = 4


# ---------------------------------------------------------------------------
# Lookups básicos
# ---------------------------------------------------------------------------

def _find_widget_by_id(widgets: list, widget_id: str) -> tuple:
    """Retorna (índice, widget) para o widget_id fornecido, ou (-1, None) se não encontrado."""
    for i, w in enumerate(widgets):
        if w.get('id') == widget_id:
            return i, w
    return -1, None


def get_widget_size(widget: dict) -> str:
    """Retorna o tamanho do widget, inferindo do type se não especificado."""
    if 'size' in widget:
        return widget['size']
    widget_type = widget.get('type', 'button')
    return DEFAULT_WIDGET_SIZES.get(widget_type, 'small')


def get_size_dimensions(size: str) -> tuple[int, int]:
    """Retorna (cols, rows) para o tamanho especificado."""
    return SIZE_DIMENSIONS.get(size, (1, 1))


# ---------------------------------------------------------------------------
# Algoritmos de grid
# ---------------------------------------------------------------------------

def build_occupied_grid(widgets: list, columns: int, rows: int) -> list[list[bool]]:
    """
    Constrói uma matriz 2D indicando quais células estão ocupadas.
    Retorna grid[row][col] = True se ocupada.
    """
    grid = [[False for _ in range(columns)] for _ in range(rows)]
    for w in widgets:
        col = w.get('gridColumn')
        row = w.get('gridRow')
        if col is None or row is None:
            continue
        size = get_widget_size(w)
        cols_span, rows_span = get_size_dimensions(size)
        for r in range(row, min(row + rows_span, rows)):
            for c in range(col, min(col + cols_span, columns)):
                grid[r][c] = True
    return grid


def find_free_slot(
    grid: list[list[bool]],
    cols_needed: int,
    rows_needed: int,
    columns: int,
    rows: int,
) -> tuple[int, int] | None:
    """
    Encontra o primeiro slot livre que caiba um widget de tamanho cols_needed × rows_needed.
    Retorna (col, row) ou None se não houver espaço.
    """
    for row in range(rows - rows_needed + 1):
        for col in range(columns - cols_needed + 1):
            fits = True
            for r in range(row, row + rows_needed):
                for c in range(col, col + cols_needed):
                    if grid[r][c]:
                        fits = False
                        break
                if not fits:
                    break
            if fits:
                return (col, row)
    return None


def auto_position_widget(widget: dict, layout: dict) -> dict:
    """
    Atribui posição automática ao widget se ele não tiver gridColumn/gridRow.
    Modifica o widget in-place e retorna-o.
    """
    if widget.get('gridColumn') is not None and widget.get('gridRow') is not None:
        return widget  # já posicionado

    columns = layout.get('columns', DEFAULT_COLUMNS)
    rows = layout.get('rows', DEFAULT_ROWS)
    widgets = layout.get('widgets', [])

    if 'size' not in widget:
        widget['size'] = get_widget_size(widget)

    cols_needed, rows_needed = get_size_dimensions(widget['size'])
    cols_needed = min(cols_needed, columns)
    rows_needed = min(rows_needed, rows)

    grid = build_occupied_grid(widgets, columns, rows)
    slot = find_free_slot(grid, cols_needed, rows_needed, columns, rows)

    if slot:
        widget['gridColumn'] = slot[0]
        widget['gridRow'] = slot[1]
    else:
        # Sem espaço no grid atual: expande adicionando linhas abaixo em vez de sobrepor
        occupied_rows = [
            w.get('gridRow', 0) + get_size_dimensions(get_widget_size(w))[1]
            for w in widgets
            if w.get('gridRow') is not None
        ]
        next_row = max(occupied_rows) if occupied_rows else 0
        widget['gridColumn'] = 0
        widget['gridRow'] = next_row
        layout['rows'] = max(rows, next_row + rows_needed)

    return widget


def check_collision(widget: dict, layout: dict, exclude_id: str | None = None) -> bool:
    """
    Verifica se o widget colide com algum outro no layout.
    exclude_id permite ignorar um widget específico (usado em reorder).
    Retorna True se há colisão.
    """
    columns = layout.get('columns', DEFAULT_COLUMNS)
    rows = layout.get('rows', DEFAULT_ROWS)
    col = widget.get('gridColumn', 0)
    row = widget.get('gridRow', 0)
    size = get_widget_size(widget)
    cols_span, rows_span = get_size_dimensions(size)

    widgets = [w for w in layout.get('widgets', []) if w.get('id') != exclude_id]
    grid = build_occupied_grid(widgets, columns, rows)

    for r in range(row, min(row + rows_span, rows)):
        for c in range(col, min(col + cols_span, columns)):
            if grid[r][c]:
                return True
    return False


def normalize_widget_positions(layout: dict) -> dict:
    """
    Garante que todos os widgets tenham posições explícitas.
    Usado na migração de layouts antigos sem coordenadas.
    """
    layout = copy.deepcopy(layout)
    widgets = layout.get('widgets', [])

    positioned = [w for w in widgets if w.get('gridColumn') is not None and w.get('gridRow') is not None]
    unpositioned = [w for w in widgets if w.get('gridColumn') is None or w.get('gridRow') is None]

    temp_layout = {**layout, 'widgets': positioned}
    for widget in unpositioned:
        auto_position_widget(widget, temp_layout)
        temp_layout['widgets'].append(widget)

    layout['widgets'] = temp_layout['widgets']
    return layout


def _resolve_position(position: str, widget_count: int) -> int:
    """
    Converte nome de posição ou índice numérico para índice inteiro do array.
    Posições nomeadas assumem grid de 2 colunas.
    """
    named_positions = {'top-left': 0, 'top-right': 1, 'bottom-left': 2, 'bottom-right': 3}
    if position in named_positions:
        return named_positions[position]
    try:
        idx = int(position)
        return max(0, min(idx, widget_count - 1))
    except ValueError:
        return 0
