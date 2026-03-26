import copy
import jsonpatch


# Namespaces que admitem apenas uma instância no layout (singletons)
SINGLETON_NAMESPACES = {'media', 'system_stats', 'timer'}

# Maps widget types to the plugin namespace that handles their on_tick
WIDGET_TYPE_TO_PLUGIN = {
  'timer': 'timer',
  'stat': 'http_monitor',  # Stats podem ser de http_monitor OU weather
  'media_player': 'media',
  'text': 'system_stats',
}

# Tamanho padrão por tipo de widget (colunas × rows)
DEFAULT_WIDGET_SIZES = {
  'button': 'small',
  'stat': 'small',
  'timer': 'small',
  'text': 'small',
  'slider': 'medium',
  'media_player': 'medium',
}

# Dimensões de cada tamanho (cols, rows)
SIZE_DIMENSIONS = {
  'small':  (1, 1),
  'medium': (2, 1),
  'tall':   (1, 2),
  'large':  (2, 2),
}

# Limites padrão do Raspberry Pi (800x480 com grid 2 colunas)
DEFAULT_COLUMNS = 2
DEFAULT_ROWS = 4


def _find_widget_by_id(widgets: list, widget_id: str) -> tuple:
  """Retorna (índice, widget) para o widget_id fornecido, ou (-1, None) se não encontrado."""
  for i, w in enumerate(widgets):
    if w.get('id') == widget_id:
      return i, w
  return -1, None


def get_widget_size(widget: dict) -> str:
  """Retorna o tamanho do widget (small/medium/large), inferindo do type se não especificado."""
  if 'size' in widget:
    return widget['size']
  widget_type = widget.get('type', 'button')
  return DEFAULT_WIDGET_SIZES.get(widget_type, 'small')


def get_size_dimensions(size: str) -> tuple[int, int]:
  """Retorna (cols, rows) para o tamanho especificado."""
  return SIZE_DIMENSIONS.get(size, (1, 1))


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


def find_free_slot(grid: list[list[bool]], cols_needed: int, rows_needed: int, columns: int, rows: int) -> tuple[int, int] | None:
  """
  Encontra o primeiro slot livre que caiba um widget de tamanho cols_needed × rows_needed.
  Retorna (col, row) ou None se não houver espaço.
  """
  for row in range(rows - rows_needed + 1):
    for col in range(columns - cols_needed + 1):
      # Verifica se todas as células necessárias estão livres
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
    return widget  # Já posicionado

  columns = layout.get('columns', DEFAULT_COLUMNS)
  rows = layout.get('rows', DEFAULT_ROWS)
  widgets = layout.get('widgets', [])

  # Infere tamanho se não especificado
  if 'size' not in widget:
    widget['size'] = get_widget_size(widget)

  cols_needed, rows_needed = get_size_dimensions(widget['size'])

  # Constrói grid de ocupação
  grid = build_occupied_grid(widgets, columns, rows)

  # Encontra slot livre
  slot = find_free_slot(grid, cols_needed, rows_needed, columns, rows)

  if slot:
    widget['gridColumn'] = slot[0]
    widget['gridRow'] = slot[1]
  else:
    # Sem espaço: coloca na posição 0,0 (vai sobrepor, mas não falha)
    widget['gridColumn'] = 0
    widget['gridRow'] = 0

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
  Usado na migração de layouts antigos.
  """
  layout = copy.deepcopy(layout)
  widgets = layout.get('widgets', [])

  # Processa widgets já posicionados primeiro
  positioned = [w for w in widgets if w.get('gridColumn') is not None and w.get('gridRow') is not None]
  unpositioned = [w for w in widgets if w.get('gridColumn') is None or w.get('gridRow') is None]

  # Layout temporário com apenas os posicionados para calcular ocupação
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
  named_positions = {
    'top-left': 0,
    'top-right': 1,
    'bottom-left': 2,
    'bottom-right': 3,
  }
  if position in named_positions:
    return named_positions[position]
  try:
    idx = int(position)
    return max(0, min(idx, widget_count - 1))  # clamp para limites válidos
  except ValueError:
    return 0


def check_duplicate_in(namespace: str, layout: dict) -> bool:
  """
  Verifica se já existe um widget desse namespace no layout fornecido.
  Apenas namespaces singleton são verificados.
  """
  if namespace not in SINGLETON_NAMESPACES:
    return False
  for w in layout.get('widgets', []):
    source = w.get('_source_plugin') or WIDGET_TYPE_TO_PLUGIN.get(w.get('type', ''))
    if source == namespace:
      return True
  return False


def apply_layout_operation(action: str, args: dict, layout: dict | None = None) -> dict:
  """
  Aplica uma operação de layout (update, remove, reorder) sobre o layout fornecido.
  Trabalha em deep copy.

  Retorna dict com:
    status: "success" | "error"
    operation: nome da operação
    resulting_layout: layout completo após a operação (apenas em success)
    summary: descrição legível para o card de aprovação
    message: mensagem de erro (apenas em error)
  """
  source = layout
  if not source:
    return {'status': 'error', 'message': 'Nenhum layout ativo para modificar.'}

  layout_copy = copy.deepcopy(source)
  widgets = layout_copy.get('widgets', [])

  if action == 'update_widget':
    widget_id = args.get('widget_id')
    patch = args.get('patch', [])
    idx, widget = _find_widget_by_id(widgets, widget_id)
    if widget is None:
      return {'status': 'error', 'message': f"Widget '{widget_id}' não encontrado no layout."}
    try:
      # Normaliza o patch: converte 'replace' para 'add' em paths que não existem no widget
      # Evita falha do RFC 6902 onde 'replace' exige que o campo já exista
      normalized_patch = []
      for op in patch:
        if op.get('op') == 'replace':
          path = op.get('path', '')
          # Verifica se o campo de nível superior existe no widget
          top_field = path.lstrip('/').split('/')[0]
          if top_field and top_field not in widget:
            op = dict(op, op='add')
        normalized_patch.append(op)

      patched = jsonpatch.apply_patch(widget, normalized_patch)
      # Garante que o id não foi removido/alterado pelo patch
      patched['id'] = widget_id
      # Sincroniza remaining com duration em widgets de timer quando duration muda
      # (evita estado inconsistente onde o timer conta a partir do valor antigo)
      if patched.get('type') == 'timer' and patched.get('duration') != widget.get('duration'):
        patched['remaining'] = patched['duration']
      widgets[idx] = patched
    except Exception as e:
      return {'status': 'error', 'message': f'Patch inválido: {str(e)}'}
    summary = f"Atualizando '{widget.get('label') or widget_id}'"

  elif action == 'remove_widget':
    widget_id = args.get('widget_id')
    idx, widget = _find_widget_by_id(widgets, widget_id)
    if widget is None:
      return {'status': 'error', 'message': f"Widget '{widget_id}' não encontrado."}
    widgets.pop(idx)
    summary = f"Removendo '{widget.get('label') or widget_id}'"

  elif action == 'reorder_widget':
    widget_id = args.get('widget_id')
    idx, widget = _find_widget_by_id(widgets, widget_id)
    if widget is None:
      return {'status': 'error', 'message': f"Widget '{widget_id}' não encontrado."}

    # Aplica mudança de tamanho se solicitada (antes de validar posição)
    new_size = args.get('size')
    size_note = ""
    if new_size and new_size in SIZE_DIMENSIONS:
      widget['size'] = new_size
      size_note = f", tamanho {new_size}"

    # Suporta tanto coordenadas de grid quanto posição nomeada/índice
    grid_col = args.get('gridColumn')
    grid_row = args.get('gridRow')

    if grid_col is not None and grid_row is not None:
      # Modo novo: coordenadas de grid explícitas
      columns = layout_copy.get('columns', DEFAULT_COLUMNS)
      rows = layout_copy.get('rows', DEFAULT_ROWS)

      # Valida limites do grid (usando tamanho potencialmente novo)
      size = get_widget_size(widget)
      cols_span, rows_span = get_size_dimensions(size)

      if grid_col < 0 or grid_col + cols_span > columns:
        return {'status': 'error', 'message': f"Coluna {grid_col} fora dos limites (0-{columns - cols_span})."}
      if grid_row < 0 or grid_row + rows_span > rows:
        return {'status': 'error', 'message': f"Linha {grid_row} fora dos limites (0-{rows - rows_span})."}

      # Verifica colisão com outros widgets
      test_widget = {**widget, 'gridColumn': grid_col, 'gridRow': grid_row}
      if check_collision(test_widget, layout_copy, exclude_id=widget_id):
        return {'status': 'error', 'message': f"Posição ({grid_col}, {grid_row}) já está ocupada."}

      widget['gridColumn'] = grid_col
      widget['gridRow'] = grid_row
      summary = f"Movendo '{widget.get('label') or widget_id}' para ({grid_col}, {grid_row}){size_note}"

    elif args.get('position') is not None:
      position = str(args.get('position'))
      columns = layout_copy.get('columns', DEFAULT_COLUMNS)

      # Mapeia posição nomeada para coordenadas de grid explícitas
      named_grid: dict[str, tuple[int, int]] = {
        'top-left':     (0, 0),
        'top-right':    (columns - 1, 0),
        'bottom-left':  (0, 1),
        'bottom-right': (columns - 1, 1),
      }
      if position in named_grid:
        new_col, new_row = named_grid[position]
        test_widget = {**widget, 'gridColumn': new_col, 'gridRow': new_row}
        if not check_collision(test_widget, layout_copy, exclude_id=widget_id):
          widget['gridColumn'] = new_col
          widget['gridRow'] = new_row
        # se colidir, mantém coordenadas atuais e apenas reordena o array
      else:
        # índice numérico: só reordena no array (sem coordenadas explícitas)
        target = _resolve_position(position, len(widgets))
        widgets.pop(idx)
        widgets.insert(target, widget)
      summary = f"Movendo '{widget.get('label') or widget_id}' para {position}{size_note}"

    elif new_size:
      # Só redimensionamento, sem mover
      summary = f"Redimensionando '{widget.get('label') or widget_id}' para {new_size}"

    else:
      return {'status': 'error', 'message': 'Nenhum destino ou tamanho fornecido.'}

  elif action == 'change_columns':
    new_columns = args.get('columns')
    if new_columns not in (2, 3, 4):
      return {'status': 'error', 'message': f"columns deve ser 2, 3 ou 4. Recebido: {new_columns}"}
    layout_copy['columns'] = new_columns
    summary = f"Grid reorganizado para {new_columns} colunas"

  elif action == 'swap_widgets':
    widget_id_a = args.get('widget_id_a')
    widget_id_b = args.get('widget_id_b')
    if not widget_id_a or not widget_id_b:
      return {'status': 'error', 'message': 'swap_widgets requer widget_id_a e widget_id_b.'}
    if widget_id_a == widget_id_b:
      return {'status': 'error', 'message': 'Os dois widget_id são iguais — nada a trocar.'}

    idx_a, widget_a = _find_widget_by_id(widgets, widget_id_a)
    idx_b, widget_b = _find_widget_by_id(widgets, widget_id_b)
    if widget_a is None:
      return {'status': 'error', 'message': f"Widget '{widget_id_a}' não encontrado."}
    if widget_b is None:
      return {'status': 'error', 'message': f"Widget '{widget_id_b}' não encontrado."}

    # Troca posições (e tamanho, se diferentes — para manter coerência no slot)
    a_col, a_row, a_size = widget_a.get('gridColumn'), widget_a.get('gridRow'), widget_a.get('size')
    b_col, b_row, b_size = widget_b.get('gridColumn'), widget_b.get('gridRow'), widget_b.get('size')

    widget_a = {**widget_a, 'gridColumn': b_col, 'gridRow': b_row}
    widget_b = {**widget_b, 'gridColumn': a_col, 'gridRow': a_row}

    # Se os tamanhos diferem, cada widget assume o tamanho do slot que está ocupando
    if a_size != b_size:
      widget_a = {**widget_a, 'size': b_size} if b_size else widget_a
      widget_b = {**widget_b, 'size': a_size} if a_size else widget_b

    widgets[idx_a] = widget_a
    widgets[idx_b] = widget_b

    label_a = widget_a.get('label') or widget_id_a
    label_b = widget_b.get('label') or widget_id_b
    summary = f"Trocando posição de '{label_a}' com '{label_b}'"

  else:
    return {'status': 'error', 'message': f'Operação desconhecida: {action}'}

  layout_copy['widgets'] = widgets
  return {
    'status': 'success',
    'operation': action,
    'resulting_layout': {
      'version': '1.0',
      'layout': layout_copy
    },
    'summary': summary
  }


async def change_weather_city(args: dict, layout: dict | None, plugins: dict) -> dict:
  """
  Substitui um widget de clima existente por um novo com outra cidade.
  Remove o widget antigo e cria um novo via WeatherPlugin atomicamente.

  # TODO: tornar esta operação invisível ao usuário (sem card de aprovação)
  #    quando o sistema de operações confiáveis estiver maduro.
  #    Por enquanto aparece como auto_approve=True (sem confirmação manual).
  """
  source = layout
  widget_id = args.get('widget_id')
  new_city = args.get('new_city')
  label = args.get('label')

  if not widget_id or not new_city:
    return {'status': 'error', 'message': 'widget_id e new_city são obrigatórios.'}

  if not source:
    return {'status': 'error', 'message': 'Nenhum layout ativo.'}

  layout_copy = copy.deepcopy(source)
  widgets = layout_copy.get('widgets', [])

  idx, old_widget = _find_widget_by_id(widgets, widget_id)
  if old_widget is None:
    return {'status': 'error', 'message': f"Widget '{widget_id}' não encontrado."}

  # Remove widget antigo mantendo a posição para inserir o novo no mesmo lugar
  widgets.pop(idx)

  # Cria novo widget de clima via plugin
  weather_plugin = plugins.get('weather')
  if not weather_plugin:
    return {'status': 'error', 'message': 'Plugin weather não está disponível.'}

  plugin_result = await weather_plugin.execute('get', {'city': new_city, 'label': label})
  if plugin_result.get('status') == 'error':
    return {'status': 'error', 'message': plugin_result.get('message', 'Erro ao buscar clima.')}

  new_widget = plugin_result.get('widget')
  if not new_widget:
    return {'status': 'error', 'message': 'Plugin weather não retornou widget.'}

  # Insere novo widget na mesma posição do antigo
  widgets.insert(idx, new_widget)
  layout_copy['widgets'] = widgets

  return {
    'status': 'success',
    'operation': 'change_weather_city',
    'resulting_layout': {'version': '1.0', 'layout': layout_copy},
    'summary': f'Atualizando clima para {new_city}'
  }