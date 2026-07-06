import asyncio
import time
from contextlib import asynccontextmanager
from layout_store import load_layout
from user_profile_store import load_profile_state, get_active_profile
from metrics import log_event, start_writer as start_metrics_writer
from llm_trace import start_writer as start_trace_writer
from profile_theme import with_profile_theme


async def _tick_widget(plugin, widget):
  """Executa on_tick de um único widget com timeout de 3s para não bloquear o ciclo."""
  return await asyncio.wait_for(plugin.on_tick(widget), timeout=3.0)


async def tick_loop(ctx, sio):
  while True:
    await asyncio.sleep(1)

    # Snapshot protegido — evita race condition com update_config ou chat_service
    async with ctx.layout_lock:
      if not (ctx.current_layout and 'widgets' in ctx.current_layout):
        continue
      # Copia rasa da lista — os dicts de widget são imutáveis durante on_tick
      widgets_snapshot = list(ctx.current_layout['widgets'])

    t_tick_start = time.perf_counter()

    # Monta tarefas apenas para widgets que têm plugin com on_tick
    tasks = []
    task_meta = []  # (widget_id, plugin_namespace)
    for widget in widgets_snapshot:
      plugin_namespace = widget.get('_source_plugin') or ctx.widget_type_to_plugin.get(widget.get('type'))
      plugin = ctx.plugins.get(plugin_namespace) if plugin_namespace else None
      if plugin and hasattr(plugin, 'on_tick'):
        tasks.append(_tick_widget(plugin, widget))
        task_meta.append((widget.get('id'), plugin_namespace))

    if not tasks:
      continue

    # Executa todos os on_tick em paralelo — um plugin lento não bloqueia os outros
    results = await asyncio.gather(*tasks, return_exceptions=True)

    t_tick_ms = int((time.perf_counter() - t_tick_start) * 1000)

    errors: list[str] = []
    updates: dict[str, dict] = {}  # widget_id → novo dict

    for result, (widget_id, plugin_namespace) in zip(results, task_meta):
      if isinstance(result, Exception):
        ctx.logger.error(f'Error in on_tick for {plugin_namespace}: {result}')
        errors.append(plugin_namespace)
        continue
      # Compara por identidade e conteúdo — se mudou, agenda atualização
      original = next((w for w in widgets_snapshot if w.get('id') == widget_id), None)
      if original is not None and result is not original:
        updates[widget_id] = result

    changed = False
    if updates:
      # Aplica os resultados no layout atual protegido pelo lock
      # Busca por ID para não corromper caso o layout tenha sido substituído durante o gather
      async with ctx.layout_lock:
        if ctx.current_layout:
          for j, w in enumerate(ctx.current_layout['widgets']):
            wid = w.get('id')
            if wid in updates:
              ctx.current_layout['widgets'][j] = updates[wid]
              changed = True

    slowest_plugin = task_meta[0][1] if len(task_meta) == 1 else None
    log_event('tick_cycle',
              t_tick_ms=t_tick_ms,
              widget_count=len(widgets_snapshot),
              slowest_plugin=slowest_plugin,
              slowest_ms=0,
              errors=errors if errors else None)

    if changed:
      async with ctx.layout_lock:
        layout_to_emit = ctx.current_layout
      themed = with_profile_theme(layout_to_emit, get_active_profile(ctx.user_profile_state))
      await sio.emit('config_update', {'layout': themed})


def create_lifespan(sio, ctx):
  @asynccontextmanager
  async def lifespan(app):
    # Inicia writers assíncronos de métricas e trace (fora do caminho crítico dos requests)
    metrics_task = start_metrics_writer()
    trace_task = start_trace_writer()

    # Carrega layout salvo do disco (se existir)
    loaded_layout = load_layout()
    if loaded_layout:
      ctx.current_layout = loaded_layout
      ctx.logger.info(f"Layout restaurado: {len(ctx.current_layout.get('widgets', []))} widgets")
    else:
      ctx.logger.info('Nenhum layout salvo encontrado. Iniciando com layout vazio.')

    # Carrega perfis de usuário (cria seeds se primeira execução)
    ctx.user_profile_state = load_profile_state()
    active_id = ctx.user_profile_state.get('active_profile_id')
    n_profiles = len(ctx.user_profile_state.get('profiles', []))
    ctx.logger.info(f"Perfis carregados: {n_profiles} (ativo={active_id})")

    ctx.logger.info('Starting background tick loop...')
    tick_task = asyncio.create_task(tick_loop(ctx, sio))
    yield
    tick_task.cancel()
    metrics_task.cancel()
    trace_task.cancel()

  return lifespan