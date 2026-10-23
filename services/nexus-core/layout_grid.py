"""
Nexus Core — Algoritmos de grid.

Utilitários de posicionamento, ocupação e colisão do grid de widgets.
Isolados de layout_ops.py para manter responsabilidades separadas:
  - layout_grid.py  → COMO posicionar widgets no grid (algoritmos puros)
  - layout_ops.py   → O QUÊ fazer com o layout (operações de negócio)
"""
import copy
import hashlib
import json

from html_widget_state import server_runtime_contract

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

# Tamanho padrão por tipo de widget.
# DEVE espelhar DEFAULT_WIDGET_SIZE em packages/shared-types/src/index.ts —
# se divergir, widgets sem 'size' explícito (ex: system_monitor/html do plugin)
# caem no fallback 'small', renderizam apertados e quebram a matemática do grid.
DEFAULT_WIDGET_SIZES: dict[str, str] = {
    'button':         'small',
    'button_grid':    'large',
    'stat':           'small',
    'timer':          'large',
    'text':           'small',
    'slider':         'medium',
    'media_player':   'large',
    'html':           'medium',
    'system_monitor': 'large',
    'pomodoro':       'large',
    'reminder':       'large',
    'weather':        'large',
    'clock':          'medium',
    'stopwatch':      'large',
    'battery':        'small',
    'action_panel':   'large',
}

# Dimensões de cada tamanho (cols, rows).
# DEVE espelhar WIDGET_SIZE_DIMENSIONS em packages/shared-types/src/index.ts.
SIZE_DIMENSIONS: dict[str, tuple[int, int]] = {
    'small':    (1, 1),
    'medium':   (2, 1),
    'wide':     (3, 1),
    'full':     (4, 1),
    'tall':     (1, 2),
    'large':    (2, 2),
    'big':      (3, 2),
    'banner':   (4, 2),
    'column':   (1, 3),
    'portrait': (2, 3),
    'hero':     (4, 3),
    'screen':   (4, 4),
}

# Geometria canônica do device (espelha GRID_GEOMETRY em shared-types).
GRID_ROW_HEIGHT = 100
GRID_GAP = 10

# Altura real em px de cada preset: N linhas + os gaps intermediários.
# Espelha SIZE_HEIGHT em packages/shared-types/src/index.ts.
SIZE_HEIGHT_PX: dict[str, int] = {
    size: rows * GRID_ROW_HEIGHT + (rows - 1) * GRID_GAP
    for size, (_cols, rows) in SIZE_DIMENSIONS.items()
}

# Limites padrão do Raspberry Pi (800x480 com grid 2 colunas)
DEFAULT_COLUMNS = 2
DEFAULT_ROWS = 4


class GridFullError(Exception):
    """
    Grade cheia: não há slot livre para o widget. A grade é FIXA em 4 linhas
    (tela física 800×480, sem scroll) — adds novos não expandem linhas; quem
    chama deve devolver um erro honesto para o LLM/usuário propor remover ou
    diminuir um widget.
    """


def layout_structure_signature(layout: dict | None) -> str:
    """Hash da estrutura e configuração estável de uma proposta de layout.

    Estado volátil de plugins (por exemplo, segundos restantes de um timer) fica
    fora de propósito: ticks não devem invalidar uma aprovação humana. Estrutura,
    conteúdo e configuração estável entram no hash para impedir que uma proposta
    antiga sobrescreva uma edição concorrente sem mudança geométrica.
    """
    widgets = []
    for widget in (layout or {}).get('widgets', []):
        if not isinstance(widget, dict):
            continue
        runtime_fields, _config_fields = server_runtime_contract(widget)
        widgets.append({
            key: value
            for key, value in widget.items()
            if key not in runtime_fields and key != '_state'
        })
    snapshot = {
        'columns': (layout or {}).get('columns', DEFAULT_COLUMNS),
        'rows': (layout or {}).get('rows', DEFAULT_ROWS),
        'widgets': widgets,
    }
    canonical = json.dumps(
        snapshot,
        ensure_ascii=False,
        separators=(',', ':'),
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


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


def auto_position_widget(widget: dict, layout: dict, *, expand_rows: bool = False) -> dict:
    """
    Atribui posição automática ao widget se ele não tiver gridColumn/gridRow.
    Modifica o widget in-place e retorna-o.

    Sem slot livre: levanta GridFullError — a grade de 4 linhas é fixa (tela
    800×480, sem scroll). expand_rows=True restaura o comportamento antigo de
    crescer linhas abaixo, reservado à migração de layouts legados
    (normalize_widget_positions), onde falhar não é opção.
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
    elif expand_rows:
        # Migração de layout legado: expande adicionando linhas abaixo em vez de sobrepor
        occupied_rows = [
            w.get('gridRow', 0) + get_size_dimensions(get_widget_size(w))[1]
            for w in widgets
            if w.get('gridRow') is not None
        ]
        next_row = max(occupied_rows) if occupied_rows else 0
        widget['gridColumn'] = 0
        widget['gridRow'] = next_row
        layout['rows'] = max(rows, next_row + rows_needed)
    else:
        raise GridFullError(
            f"Sem espaço livre para um widget '{widget['size']}' na grade de "
            f"{columns} colunas × {rows} linhas."
        )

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


def validate_fixed_layout(layout: dict) -> str | None:
    """Valida o invariante físico: todos os widgets cabem em 4 linhas sem colisão.

    Retorna uma mensagem de erro ou ``None``. Diferente de ``compact_layout``, esta
    função nunca expande a grade e pode ser usada em preflight/commit.
    """
    columns = int(layout.get('columns', DEFAULT_COLUMNS) or DEFAULT_COLUMNS)
    rows = DEFAULT_ROWS
    occupied: dict[tuple[int, int], str] = {}

    for index, widget in enumerate(layout.get('widgets', [])):
        widget_id = str(widget.get('id') or f'widget[{index}]')
        col = widget.get('gridColumn')
        row = widget.get('gridRow')
        if not isinstance(col, int) or not isinstance(row, int):
            return f"Widget '{widget_id}' está sem posição explícita."

        size = get_widget_size(widget)
        cspan, rspan = get_size_dimensions(size)
        if cspan > columns:
            return (
                f"Widget '{widget_id}' ({size}) exige {cspan} colunas, mas a grade "
                f"atual tem {columns}."
            )
        if col < 0 or row < 0 or col + cspan > columns or row + rspan > rows:
            return (
                f"Widget '{widget_id}' ({size}) não cabe na grade fixa de "
                f"{columns} colunas × {rows} linhas."
            )

        for current_row in range(row, row + rspan):
            for current_col in range(col, col + cspan):
                cell = (current_col, current_row)
                if cell in occupied:
                    return (
                        f"Widgets '{occupied[cell]}' e '{widget_id}' colidem na "
                        f"posição ({current_col}, {current_row})."
                    )
                occupied[cell] = widget_id

    return None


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
        # Migração não pode falhar: layouts legados podem exceder as 4 linhas
        auto_position_widget(widget, temp_layout, expand_rows=True)
        temp_layout['widgets'].append(widget)

    layout['widgets'] = temp_layout['widgets']
    return layout


def compact_layout(layout: dict) -> dict:
    """
    Aplica "gravidade" ao grid: reempacota os widgets para cima/esquerda,
    eliminando lacunas — igual à tela de apps do Android/Samsung. Ao diminuir
    ou remover um widget, os demais sobem/encostam para preencher o espaço livre.

    Mantém a ordem de leitura atual (linha → coluna) como ordem de empacotamento,
    apenas reescrevendo gridColumn/gridRow de cada widget para a primeira posição
    livre, varrendo de cima para baixo, da esquerda para a direita. O grid cresce
    em linhas conforme necessário. Widgets sem posição vão ao fim, preservando a
    ordem do array.

    Não muta o layout original — retorna uma cópia compactada.
    """
    layout = copy.deepcopy(layout)
    columns = layout.get('columns', DEFAULT_COLUMNS)
    widgets = layout.get('widgets', [])
    if not widgets:
        return layout

    # Ordem de empacotamento = ordem de leitura visual atual.
    # Posicionados primeiro (por linha, depois coluna); não-posicionados ao fim,
    # preservando a ordem do array (índice como desempate estável).
    def _pack_key(pair: tuple) -> tuple:
        idx, w = pair
        row, col = w.get('gridRow'), w.get('gridColumn')
        if row is None or col is None:
            return (1, idx, idx)
        return (0, row, col)

    pack_order = [w for _, w in sorted(enumerate(widgets), key=_pack_key)]

    occupied: list[list[bool]] = []

    def _fits(col: int, row: int, cspan: int, rspan: int) -> bool:
        while len(occupied) < row + rspan:
            occupied.append([False] * columns)
        return all(
            not occupied[r][c]
            for r in range(row, row + rspan)
            for c in range(col, col + cspan)
        )

    max_row = 0
    for w in pack_order:
        cspan, rspan = get_size_dimensions(get_widget_size(w))
        cspan = max(1, min(cspan, columns))
        rspan = max(1, rspan)

        row = 0
        while True:
            placed = False
            for col in range(columns - cspan + 1):
                if _fits(col, row, cspan, rspan):
                    for r in range(row, row + rspan):
                        for c in range(col, col + cspan):
                            occupied[r][c] = True
                    w['gridColumn'] = col
                    w['gridRow'] = row
                    max_row = max(max_row, row + rspan)
                    placed = True
                    break
            if placed:
                break
            row += 1

    layout['rows'] = max(max_row, DEFAULT_ROWS)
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
