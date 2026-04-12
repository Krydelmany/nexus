import asyncio
import time
from contextlib import asynccontextmanager
from layout_store import load_layout
from metrics import log_event, start_writer as start_metrics_writer
from llm_trace import start_writer as start_trace_writer


async def _tick_widget(plugin, widget):
  """Executa on_tick de um único widget com timeout de 3s para não bloquear o ciclo."""
  return await asyncio.wait_for(plugin.on_tick(widget), timeout=3.0)


async def tick_loop(ctx, sio):
  while True:
    await asyncio.sleep(1)
    if not (ctx.current_layout and 'widgets' in ctx.current_layout):
      continue

    t_tick_start = time.perf_counter()
    widgets = ctx.current_layout['widgets']

    # Monta tarefas apenas para widgets que têm plugin com on_tick
    tasks = []
    indices = []
    for i, widget in enumerate(widgets):
      plugin_namespace = widget.get('_source_plugin') or ctx.widget_type_to_plugin.get(widget.get('type'))
      plugin = ctx.plugins.get(plugin_namespace) if plugin_namespace else None
      if plugin and hasattr(plugin, 'on_tick'):
        tasks.append(_tick_widget(plugin, widget))
        indices.append((i, plugin_namespace))

    if not tasks:
      continue

    # Executa todos os on_tick em paralelo — um plugin lento não bloqueia os outros
    results = await asyncio.gather(*tasks, return_exceptions=True)

    changed = False
    errors: list[str] = []
    slowest_plugin = None
    slowest_ms = 0

    t_tick_ms = int((time.perf_counter() - t_tick_start) * 1000)

    for result, (i, plugin_namespace) in zip(results, indices):
      if isinstance(result, Exception):
        ctx.logger.error(f'Error in on_tick for {plugin_namespace}: {result}')
        errors.append(plugin_namespace)
        continue
      if result != widgets[i]:
        ctx.current_layout['widgets'][i] = result
        changed = True

    # Calcula plugin mais lento aproximado via t_tick_ms total (gather não fornece por-task)
    if indices:
      slowest_plugin = indices[0][1] if len(indices) == 1 else None

    log_event('tick_cycle',
              t_tick_ms=t_tick_ms,
              widget_count=len(widgets),
              slowest_plugin=slowest_plugin,
              slowest_ms=slowest_ms,
              errors=errors if errors else None)

    if changed:
      await sio.emit('config_update', {'layout': ctx.current_layout})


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

    ctx.logger.info('Starting background tick loop...')
    tick_task = asyncio.create_task(tick_loop(ctx, sio))
    yield
    tick_task.cancel()
    metrics_task.cancel()
    trace_task.cancel()

  return lifespan