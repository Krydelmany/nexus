import copy
import jsonpatch
from nexus_context import NexusContext
from command_registry import find_invalid_html_commands
from html_lint import lint_html
from layout_grid import (
    DEFAULT_WIDGET_SIZES,
    SIZE_DIMENSIONS,
    DEFAULT_COLUMNS,
    DEFAULT_ROWS,
    GridFullError,
    _find_widget_by_id,
    get_widget_size,
    get_size_dimensions,
    build_occupied_grid,
    find_free_slot,
    auto_position_widget,
    check_collision,
    compact_layout,
    normalize_widget_positions,
    validate_fixed_layout,
    _resolve_position,
)


def register_plugins(ctx: NexusContext) -> None:
  """
  Popula ctx.widget_type_to_plugin e ctx.singleton_namespaces a partir dos plugins em ctx.plugins.

  Deve ser chamado em main.py após criar o NexusContext.
  """
  ctx.widget_type_to_plugin.clear()
  ctx.singleton_namespaces.clear()
  for namespace, plugin in ctx.plugins.items():
    wt = getattr(plugin, 'widget_type', None)
    if wt:
      ctx.widget_type_to_plugin[wt] = namespace
    if getattr(plugin, 'is_singleton', False):
      ctx.singleton_namespaces.add(namespace)


def check_duplicate_in(namespace: str, layout: dict, ctx: NexusContext) -> bool:
  """
  Verifica se já existe um widget desse namespace no layout fornecido.
  Apenas namespaces singleton são verificados.
  """
  if namespace not in ctx.singleton_namespaces:
    return False
  for w in layout.get('widgets', []):
    source = w.get('_source_plugin') or ctx.widget_type_to_plugin.get(w.get('type', ''))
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

def _normalize_flat_button_actions(widget: dict) -> None:
  """
  Corrige em memória botões de button_grid patcheados com command/args SOLTOS no
  nível do botão, sem o wrapper 'action' — erro de geração recorrente em
  layout_update_widget: o LLM aprende o formato PLANO de controls_deck_create
  (label/command/args/icon soltos — ControlsPlugin.execute() embrulha em 'action'
  só na CRIAÇÃO) e reusa o mesmo formato ao editar um deck já existente via JSON
  Patch, cujo alvo já precisa vir no formato embrulhado. Os dados estavam todos
  certos, só no lugar errado — normaliza em vez de rejeitar um patch por lugar errado.

  Só embrulha quando 'args' está ausente OU já é um dict (formato plausível). Um
  'args' de tipo errado (ex: inteiro) fica como está — sinal de dado genuinamente
  malformado, não só de forma; find_invalid_commands continua rejeitando esse caso.
  """
  if widget.get('type') != 'button_grid':
    return
  buttons = widget.get('buttons')
  if not isinstance(buttons, list):
    return
  for i, b in enumerate(buttons):
    if not isinstance(b, dict):
      continue
    command = b.get('command')
    action = b.get('action')
    has_valid_args = 'args' not in b or isinstance(b.get('args'), dict)
    if isinstance(command, str) and command and not isinstance(action, dict) and has_valid_args:
      fixed = {k: v for k, v in b.items() if k not in ('command', 'args')}
      new_action = {'command': command}
      if 'args' in b:
        new_action['args'] = b['args']
      fixed['action'] = new_action
      buttons[i] = fixed


def _handle_update(args: dict, layout: dict) -> dict:
  """Atualiza campos de um widget existente via JSON Patch (RFC 6902)."""
  widgets = layout.get('widgets', [])
  widget_id = args.get('widget_id')
  patch = args.get('patch', [])

  idx, widget = _find_widget_by_id(widgets, widget_id)
  if widget is None:
    return {'status': 'error', 'message': f"Widget '{widget_id}' não encontrado no layout."}

  try:
    # Normaliza o patch:
    # 1. Adiciona 'op': 'replace' se o LLM omitiu o campo (erro comum de geração).
    # 2. Converte 'replace' para 'add' em paths que não existem no widget
    #    (RFC 6902 exige 'add' para campos novos).
    normalized_patch = []
    for op in patch:
      op = dict(op)  # cópia para não mutar o original
      if 'op' not in op:
        op['op'] = 'replace'  # default: assume replace quando LLM omite
      if op.get('op') == 'replace':
        path = op.get('path', '')
        top_field = path.lstrip('/').split('/')[0]
        if top_field and top_field not in widget:
          op['op'] = 'add'
      normalized_patch.append(op)

    patched = jsonpatch.apply_patch(widget, normalized_patch)
    patched['id'] = widget_id  # garante que o id não foi removido/alterado
    _normalize_flat_button_actions(patched)
    # Sincroniza remaining com duration em timers para evitar estado inconsistente
    if patched.get('type') == 'timer' and patched.get('duration') != widget.get('duration'):
      patched['remaining'] = patched['duration']
    widgets[idx] = patched
  except Exception as e:
    return {'status': 'error', 'message': f'Patch inválido: {str(e)}'}

  layout['widgets'] = widgets
  return {'status': 'success', 'summary': f"Atualizando '{widget.get('label') or widget_id}'"}


def _valid_html_variants(widget: dict) -> dict[str, str]:
  """Retorna somente variantes HTML persistidas com chave/valor válidos."""
  raw_variants = widget.get('_html_variants')
  if not isinstance(raw_variants, dict):
    return {}
  return {
    size: html
    for size, html in raw_variants.items()
    if size in SIZE_DIMENSIONS and isinstance(html, str) and html.strip()
  }


def _remember_active_html_variant(widget: dict, variants: dict[str, str]) -> str:
  """Guarda o documento ativo sem confundir seu design com a geometria atual."""
  active_size = widget.get('_html_variant_active')
  if active_size not in SIZE_DIMENSIONS:
    active_size = get_widget_size(widget)
  current_html = widget.get('html') or widget.get('_dynamic_html')
  if isinstance(current_html, str) and current_html.strip():
    variants[active_size] = current_html
  return active_size


def _handle_update_html(args: dict, layout: dict) -> dict:
  """Substitui o HTML de um widget do tipo 'html' diretamente, sem JSON Patch."""
  widgets = layout.get('widgets', [])
  widget_id = args.get('widget_id')
  html = args.get('html', '').strip()

  if not html:
    return {'status': 'error', 'message': "Campo 'html' é obrigatório"}

  idx, widget = _find_widget_by_id(widgets, widget_id)
  if widget is None:
    return {'status': 'error', 'message': f"Widget '{widget_id}' não encontrado."}
  if widget.get('type') != 'html':
    return {'status': 'error', 'message': f"Widget '{widget_id}' não é do tipo html — use layout_update_widget."}

  widget = dict(widget)
  variants = _valid_html_variants(widget)
  active_size = _remember_active_html_variant(widget, variants)
  requested_size = args.get('size')
  target_size = requested_size if requested_size in SIZE_DIMENSIONS else get_widget_size(widget)

  # Uma edição normal no mesmo tamanho invalida versões semanticamente antigas.
  # Em uma adaptação de tamanho, preserva a versão anterior para uma troca futura
  # instantânea e sem nova chamada ao LLM. O flag cobre update/reorder em qualquer ordem.
  preserve_variants = bool(args.get('_preserve_variants')) or target_size != active_size
  if not preserve_variants:
    variants = {}
  variants[target_size] = html

  widget['html'] = html
  widget['_dynamic_html'] = html
  widget['_html_variants'] = variants
  widget['_html_variant_active'] = target_size
  if args.get('label'):
    widget['label'] = args['label']
  if requested_size in SIZE_DIMENSIONS:
    widget['size'] = requested_size

  # Se o LLM enviou novo config_schema (regeneração), faz merge com valores existentes
  new_schema = args.get('config_schema')
  if new_schema is not None:
    old_config = widget.get('_config', {})
    new_schema_keys = {f['key'] for f in new_schema}
    new_defaults: dict = {}
    for f in new_schema:
      d = f.get('default', '')
      ftype = f.get('type', 'text')
      if ftype == 'toggle':
        new_defaults[f['key']] = bool(d) if isinstance(d, bool) else str(d).lower() in ('true', '1', 'yes')
      elif ftype in ('number', 'range'):
        try:
          new_defaults[f['key']] = float(d) if d != '' else 0.0
        except (ValueError, TypeError):
          new_defaults[f['key']] = 0.0
      else:
        new_defaults[f['key']] = str(d)
    widget['_config_schema'] = new_schema
    # Mantém valores existentes para chaves que continuam; usa defaults para chaves novas
    widget['_config'] = {**new_defaults, **{k: v for k, v in old_config.items() if k in new_schema_keys}}

  widgets[idx] = widget
  layout['widgets'] = widgets

  summary = f"Atualizando HTML de '{widget.get('label') or widget_id}'"
  lint_warnings = lint_html(html)
  if lint_warnings:
    summary += " ⚠️ " + " ".join(lint_warnings)
  dead = find_invalid_html_commands(html)
  if dead:
    summary += f" ⚠️ comandos inexistentes (botões não funcionam): {', '.join(dead)}"
  return {'status': 'success', 'summary': summary}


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
    if widget.get('type') == 'html':
      variants = _valid_html_variants(widget)
      _remember_active_html_variant(widget, variants)
      cached_html = variants.get(new_size)
      if cached_html:
        widget['html'] = cached_html
        widget['_dynamic_html'] = cached_html
        widget['_html_variant_active'] = new_size
      widget['_html_variants'] = variants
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
    # Só redimensionamento, sem mover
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

  # Se os tamanhos diferem, cada widget assume o tamanho do slot que está ocupando.
  # Exceção: widgets HTML têm conteúdo gerado para dimensões específicas —
  # trocar o size distorceria o iframe (ex: SVG projetado para tall ficaria oval em small).
  html_involved = widget_a.get('type') == 'html' or widget_b.get('type') == 'html'
  if a_size != b_size and not html_involved:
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

_SKIN_SUPPORTED_TYPES = {'media_player', 'system_monitor', 'button_grid'}

def _handle_apply_skin(args: dict, layout: dict) -> dict:
  """Aplica ou remove um skin HTML em um widget media_player, system_monitor ou button_grid."""
  widget_id = args.get('widget_id')
  skin_html = args.get('skin_html', '')
  source_prompt = args.get('source_prompt')

  widgets = layout.get('widgets', [])
  _, widget = _find_widget_by_id(widgets, widget_id)
  if widget is None:
    return {'status': 'error', 'message': f"Widget '{widget_id}' não encontrado no layout."}
  widget_type = widget.get('type')
  if widget_type not in _SKIN_SUPPORTED_TYPES:
    supported = ', '.join(sorted(_SKIN_SUPPORTED_TYPES))
    return {'status': 'error', 'message': f"layout_apply_skin só funciona em widgets {supported} (tipo atual: '{widget_type}')."}

  if skin_html:
    widget['_skin_html'] = skin_html
    if source_prompt:
      widget['_skin_source_prompt'] = source_prompt
    summary = f"Skin aplicado em '{widget.get('label') or widget_id}'"
  else:
    widget.pop('_skin_html', None)
    widget.pop('_skin_source_prompt', None)
    summary = f"Skin removido de '{widget.get('label') or widget_id}'"

  return {'status': 'success', 'summary': summary}


_MAX_ROLLBACK_STEPS = 20  # espelha MAX_HISTORY_ENTRIES de layout_store.py

def _handle_rollback(args: dict, layout: dict) -> dict:
  """
  Desfaz as últimas N operações de layout restaurando um snapshot do histórico.
  Diferente dos outros handlers: opera diretamente sobre o arquivo de histórico
  e substitui o conteúdo de `layout` pelo estado restaurado (in-place).
  """
  from layout_store import rollback_layout
  steps = max(1, min(int(args.get('steps', 1)), _MAX_ROLLBACK_STEPS))
  restored = rollback_layout(steps)
  if restored is None:
    return {'status': 'error', 'message': f'Histórico insuficiente para desfazer {steps} passo(s). Tente um número menor.'}

  # Substitui o conteúdo do layout in-place para o dispatcher retornar o estado correto
  layout.clear()
  layout.update(restored)

  if steps == 1:
    summary = 'Última operação desfeita'
  else:
    summary = f'Últimas {steps} operações desfeitas'
  return {'status': 'success', 'summary': summary}


_OPERATION_HANDLERS: dict[str, callable] = {
  'update_widget':      _handle_update,
  'update_html_widget': _handle_update_html,
  'remove_widget':      _handle_remove,
  'reorder_widget':     _handle_reorder,
  'change_columns':     _handle_change_columns,
  'swap_widgets':       _handle_swap,
  'apply_skin':         _handle_apply_skin,
  'rollback':           _handle_rollback,
}

# Chaves de `args` que identificam o(s) widget(s) alvo de cada operação — usadas
# para o frontend destacar visualmente qual(is) widget(s) foram afetados no grid
# preview do chat. remove_widget não entra aqui: o frontend já identifica o widget
# removido comparando o layout antigo com o novo (o id simplesmente some).
_ID_ARG_KEYS: dict[str, tuple[str, ...]] = {
  'update_widget':      ('widget_id',),
  'update_html_widget': ('widget_id',),
  'reorder_widget':     ('widget_id',),
  'apply_skin':         ('widget_id',),
  'swap_widgets':       ('widget_id_a', 'widget_id_b'),
}


def _changed_widget_ids(action: str, args: dict) -> list[str]:
  """Extrai o(s) widget_id(s) alvo da operação, a partir de `args`."""
  keys = _ID_ARG_KEYS.get(action, ())
  return [args[k] for k in keys if args.get(k)]


def _should_compact(action: str, args: dict) -> bool:
  """
  Decide se a operação pode ter deixado lacunas que justificam reempacotar o grid
  (gravidade da tela de apps do Android: widgets sobem/encostam para preencher
  espaço livre).

  Compactamos quando o tamanho, a contagem ou as colunas mudam — remoção,
  redimensionamento e mudança de colunas. NÃO compactamos em movimentações
  explícitas (gridColumn/gridRow, named/numeric position) nem em swap: nelas o
  usuário escolheu a posição e ela deve ser respeitada.
  """
  if action in ('remove_widget', 'change_columns'):
    return True
  if action == 'reorder_widget':
    # Redimensionamento (com ou sem mover). Movimentação pura não compacta.
    return args.get('size') in SIZE_DIMENSIONS
  if action == 'update_html_widget':
    return bool(args.get('size'))
  if action == 'update_widget':
    # Patch que altera o size do widget.
    return any(op.get('path') == '/size' for op in args.get('patch', []))
  return False


def apply_layout_operation(action: str, args: dict, layout: dict | None = None) -> dict:
  """
  Dispatcher de operações de layout. Delega para o handler registrado em _OPERATION_HANDLERS.

  Interface pública inalterada. Retorna dict com:
    status: "success" | "error"
    operation: nome da operação
    resulting_layout: layout completo após a operação (apenas em success)
    summary: descrição legível para o card de aprovação
    changed_widget_ids: id(s) do(s) widget(s) alvo (apenas em success)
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

  # Gravidade do grid: após remover/redimensionar/mudar colunas, reempacota os
  # widgets para cima/esquerda eliminando lacunas — igual à tela de apps do Android.
  if _should_compact(action, args):
    layout_copy = compact_layout(layout_copy)

  geometry_changed = bool(
    action in {'remove_widget', 'change_columns', 'reorder_widget', 'swap_widgets'}
    or (action == 'update_html_widget' and args.get('size'))
    or (
      action == 'update_widget'
      and any(op.get('path') == '/size' for op in args.get('patch', []))
    )
  )
  if geometry_changed:
    fixed_grid_error = validate_fixed_layout(layout_copy)
    if fixed_grid_error:
      return {'status': 'error', 'message': fixed_grid_error}

  return {
    'status': 'success',
    'operation': action,
    'resulting_layout': {'version': '1.0', 'layout': layout_copy},
    'summary': result['summary'],
    'changed_widget_ids': _changed_widget_ids(action, args),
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

  # WeatherPlugin.execute() nunca define size/gridColumn/gridRow/_style (isso é
  # responsabilidade de quem posiciona o widget na criação) — sem copiar do
  # antigo aqui, o novo widget perde a posição/tamanho reais e cai no fallback
  # de DEFAULT_WIDGET_SIZE do frontend, que pode ser diferente (ex: widget
  # antigo em 'medium' salta pra 'large' se o padrão mudou nesse meio tempo).
  for field in ('size', 'gridColumn', 'gridRow', '_style'):
    if field in old_widget:
      new_widget[field] = old_widget[field]

  # Insere novo widget na mesma posição do antigo
  widgets.insert(idx, new_widget)
  layout_copy['widgets'] = widgets

  return {
    'status': 'success',
    'operation': 'change_weather_city',
    'resulting_layout': {'version': '1.0', 'layout': layout_copy},
    'summary': f'Atualizando clima para {new_city}'
  }
