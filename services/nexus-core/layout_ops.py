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


def _find_widget_by_id(widgets: list, widget_id: str) -> tuple:
  """Retorna (índice, widget) para o widget_id fornecido, ou (-1, None) se não encontrado."""
  for i, w in enumerate(widgets):
    if w.get('id') == widget_id:
      return i, w
  return -1, None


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
    position = str(args.get('position', '0'))
    idx, widget = _find_widget_by_id(widgets, widget_id)
    if widget is None:
      return {'status': 'error', 'message': f"Widget '{widget_id}' não encontrado."}
    target = _resolve_position(position, len(widgets))
    widgets.pop(idx)
    widgets.insert(target, widget)
    summary = f"Movendo '{widget.get('label') or widget_id}' para posição {position}"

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