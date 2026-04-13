import copy
import jsonpatch
from layout_grid import (
    DEFAULT_WIDGET_SIZES,
    SIZE_DIMENSIONS,
    DEFAULT_COLUMNS,
    DEFAULT_ROWS,
    _find_widget_by_id,
    get_widget_size,
    get_size_dimensions,
    build_occupied_grid,
    find_free_slot,
    auto_position_widget,
    check_collision,
    normalize_widget_positions,
    _resolve_position,
)


# Populados em startup por register_plugins() — não editar manualmente.
# Cada plugin declara widget_type e is_singleton nas suas próprias propriedades.
SINGLETON_NAMESPACES: set[str] = set()
WIDGET_TYPE_TO_PLUGIN: dict[str, str] = {}


def register_plugins(plugins: dict) -> None:
  """
  Constrói WIDGET_TYPE_TO_PLUGIN e SINGLETON_NAMESPACES a partir das instâncias de plugin.

  Deve ser chamado em main.py após carregar todos os plugins.
  Modifica os dicts in-place para preservar referências existentes (ex: runtime.py).
  """
  WIDGET_TYPE_TO_PLUGIN.clear()
  SINGLETON_NAMESPACES.clear()
  for namespace, plugin in plugins.items():
    wt = getattr(plugin, 'widget_type', None)
    if wt:
      WIDGET_TYPE_TO_PLUGIN[wt] = namespace
    if getattr(plugin, 'is_singleton', False):
      SINGLETON_NAMESPACES.add(namespace)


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


# ---------------------------------------------------------------------------
# Handlers de operação — um por operação, responsabilidade única
#
# Assinatura padrão: (args: dict, layout: dict) -> dict
#   - `layout` é sempre um deep copy feito pelo dispatcher — pode ser modificado in-place
#   - Retorno de sucesso:  {'status': 'success', 'summary': str}
#   - Retorno de erro:     {'status': 'error',   'message': str}
#
# O dispatcher (apply_layout_operation) adiciona 'operation' e 'resulting_layout'
# ao resultado de sucesso antes de retornar ao chamador.
# ---------------------------------------------------------------------------

def _handle_update(args: dict, layout: dict) -> dict:
  """Atualiza campos de um widget existente via JSON Patch (RFC 6902)."""
  widgets = layout.get('widgets', [])
  widget_id = args.get('widget_id')
  patch = args.get('patch', [])

  idx, widget = _find_widget_by_id(widgets, widget_id)
  if widget is None:
    return {'status': 'error', 'message': f"Widget '{widget_id}' não encontrado no layout."}

  try:
    # Normaliza o patch: converte 'replace' para 'add' em paths que não existem no widget.
    # Evita falha do RFC 6902 onde 'replace' exige que o campo já exista.
    normalized_patch = []
    for op in patch:
      if op.get('op') == 'replace':
        path = op.get('path', '')
        top_field = path.lstrip('/').split('/')[0]
        if top_field and top_field not in widget:
          op = dict(op, op='add')
      normalized_patch.append(op)

    patched = jsonpatch.apply_patch(widget, normalized_patch)
    patched['id'] = widget_id  # garante que o id não foi removido/alterado
    # Sincroniza remaining com duration em timers para evitar estado inconsistente
    if patched.get('type') == 'timer' and patched.get('duration') != widget.get('duration'):
      patched['remaining'] = patched['duration']
    widgets[idx] = patched
  except Exception as e:
    return {'status': 'error', 'message': f'Patch inválido: {str(e)}'}

  layout['widgets'] = widgets
  return {'status': 'success', 'summary': f"Atualizando '{widget.get('label') or widget_id}'"}


def _handle_remove(args: dict, layout: dict) -> dict:
  """Remove um widget do layout."""
  widgets = layout.get('widgets', [])
  widget_id = args.get('widget_id')

  idx, widget = _find_widget_by_id(widgets, widget_id)
  if widget is None:
    return {'status': 'error', 'message': f"Widget '{widget_id}' não encontrado."}

  widgets.pop(idx)
  layout['widgets'] = widgets
  return {'status': 'success', 'summary': f"Removendo '{widget.get('label') or widget_id}'"}


def _handle_reorder(args: dict, layout: dict) -> dict:
  """Move e/ou redimensiona um widget no grid."""
  widgets = layout.get('widgets', [])
  widget_id = args.get('widget_id')

  idx, widget = _find_widget_by_id(widgets, widget_id)
  if widget is None:
    return {'status': 'error', 'message': f"Widget '{widget_id}' não encontrado."}

  # Aplica mudança de tamanho antes de validar posição
  new_size = args.get('size')
  size_note = ""
  if new_size and new_size in SIZE_DIMENSIONS:
    widget['size'] = new_size
    size_note = f", tamanho {new_size}"

  grid_col = args.get('gridColumn')
  grid_row = args.get('gridRow')

  if grid_col is not None and grid_row is not None:
    # Modo coordenadas explícitas
    columns = layout.get('columns', DEFAULT_COLUMNS)
    rows = layout.get('rows', DEFAULT_ROWS)
    size = get_widget_size(widget)
    cols_span, rows_span = get_size_dimensions(size)
    cols_span = min(cols_span, columns)
    rows_span = min(rows_span, rows)

    if grid_col < 0 or grid_col + cols_span > columns:
      return {'status': 'error', 'message': f"Coluna {grid_col} fora dos limites (0-{columns - cols_span})."}
    if grid_row < 0 or grid_row + rows_span > rows:
      return {'status': 'error', 'message': f"Linha {grid_row} fora dos limites (0-{rows - rows_span})."}

    test_widget = {**widget, 'gridColumn': grid_col, 'gridRow': grid_row}
    if check_collision(test_widget, layout, exclude_id=widget_id):
      return {'status': 'error', 'message': f"Posição ({grid_col}, {grid_row}) já está ocupada."}

    widget['gridColumn'] = grid_col
    widget['gridRow'] = grid_row
    layout['widgets'] = widgets
    return {'status': 'success', 'summary': f"Movendo '{widget.get('label') or widget_id}' para ({grid_col}, {grid_row}){size_note}"}

  elif args.get('position') is not None:
    position = str(args.get('position'))
    columns = layout.get('columns', DEFAULT_COLUMNS)
    named_grid: dict[str, tuple[int, int]] = {
      'top-left':     (0, 0),
      'top-right':    (columns - 1, 0),
      'bottom-left':  (0, 1),
      'bottom-right': (columns - 1, 1),
    }
    if position in named_grid:
      new_col, new_row = named_grid[position]
      test_widget = {**widget, 'gridColumn': new_col, 'gridRow': new_row}
      if not check_collision(test_widget, layout, exclude_id=widget_id):
        widget['gridColumn'] = new_col
        widget['gridRow'] = new_row
      # Se colidir, mantém coordenadas atuais e apenas reordena o array
    else:
      # Índice numérico: reordena no array sem coordenadas explícitas
      target = _resolve_position(position, len(widgets))
      widgets.pop(idx)
      widgets.insert(target, widget)
    layout['widgets'] = widgets
    return {'status': 'success', 'summary': f"Movendo '{widget.get('label') or widget_id}' para {position}{size_note}"}


  elif new_size:
    if check_collision(widget, layout, exclude_id=widget_id):
      columns = layout.get('columns', DEFAULT_COLUMNS)
      rows = layout.get('rows', DEFAULT_ROWS)
      widgets_temp = [w for w in widgets if w.get('id') != widget_id]
      temp_layout = {**layout, 'widgets': widgets_temp}
      auto_position_widget(widget, temp_layout)
      # Verifica se a nova posição realmente não colide
      if check_collision(widget, temp_layout, exclude_id=widget_id):
        # Não há espaço: sugere aumentar colunas
        return {
          'status': 'error',
          'message': (
            f"Não há espaço livre para redimensionar '{widget.get('label') or widget_id}' para {new_size}. "
            f"Considere aumentar o número de colunas do grid."
          )
        }
      else:
        # Realocou com sucesso
        widgets[idx] = widget
        layout['widgets'] = widgets
        return {'status': 'success', 'summary': f"Redimensionando e realocando '{widget.get('label') or widget_id}' para {new_size} em nova posição"}
    else:
      # Não colidiu, só aplicar
      layout['widgets'] = widgets
      return {'status': 'success', 'summary': f"Redimensionando '{widget.get('label') or widget_id}' para {new_size}"}

  else:
    return {'status': 'error', 'message': 'Nenhum destino ou tamanho fornecido.'}


def _handle_change_columns(args: dict, layout: dict) -> dict:
  """Altera o número de colunas do grid."""
  new_columns = args.get('columns')
  if new_columns not in (2, 3, 4):
    return {'status': 'error', 'message': f"columns deve ser 2, 3 ou 4. Recebido: {new_columns}"}
  layout['columns'] = new_columns
  return {'status': 'success', 'summary': f"Grid reorganizado para {new_columns} colunas"}


def _handle_swap(args: dict, layout: dict) -> dict:
  """Troca as posições de dois widgets no grid."""
  widgets = layout.get('widgets', [])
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
  layout['widgets'] = widgets

  label_a = widget_a.get('label') or widget_id_a
  label_b = widget_b.get('label') or widget_id_b
  return {'status': 'success', 'summary': f"Trocando posição de '{label_a}' com '{label_b}'"}


# ---------------------------------------------------------------------------
# Registry de operações — adicionar nova operação = adicionar uma entrada aqui
# ---------------------------------------------------------------------------

_OPERATION_HANDLERS: dict[str, callable] = {
  'update_widget':   _handle_update,
  'remove_widget':   _handle_remove,
  'reorder_widget':  _handle_reorder,
  'change_columns':  _handle_change_columns,
  'swap_widgets':    _handle_swap,
}


def apply_layout_operation(action: str, args: dict, layout: dict | None = None) -> dict:
  """
  Dispatcher de operações de layout. Delega para o handler registrado em _OPERATION_HANDLERS.

  Interface pública inalterada. Retorna dict com:
    status: "success" | "error"
    operation: nome da operação
    resulting_layout: layout completo após a operação (apenas em success)
    summary: descrição legível para o card de aprovação
    message: mensagem de erro (apenas em error)
  """
  if not layout:
    return {'status': 'error', 'message': 'Nenhum layout ativo para modificar.'}

  handler = _OPERATION_HANDLERS.get(action)
  if not handler:
    return {'status': 'error', 'message': f'Operação desconhecida: {action}'}

  layout_copy = copy.deepcopy(layout)
  result = handler(args, layout_copy)

  if result['status'] == 'error':
    return result

  return {
    'status': 'success',
    'operation': action,
    'resulting_layout': {'version': '1.0', 'layout': layout_copy},
    'summary': result['summary'],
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