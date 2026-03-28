import asyncio
import time
from contextlib import asynccontextmanager
from layout_ops import WIDGET_TYPE_TO_PLUGIN
from layout_store import load_layout
from metrics import log_event, start_writer as start_metrics_writer
from llm_trace import start_writer as start_trace_writer


async def tick_loop(ctx, sio):
  while True:
    await asyncio.sleep(1)
    if ctx.current_layout and 'widgets' in ctx.current_layout:
      changed = False
      t_tick_start = time.perf_counter()
      slowest_plugin = None
      slowest_ms = 0
      errors: list[str] = []

      for i, widget in enumerate(ctx.current_layout['widgets']):
        widget_type = widget.get('type')

        # Determina qual plugin deve atualizar este widget
        # Prioridade: campo _source_plugin > mapeamento por tipo
        plugin_namespace = widget.get('_source_plugin') or WIDGET_TYPE_TO_PLUGIN.get(widget_type)

        if plugin_namespace and plugin_namespace in ctx.plugins and hasattr(ctx.plugins[plugin_namespace], 'on_tick'):
          try:
            _t0 = time.perf_counter()
            new_state = await ctx.plugins[plugin_namespace].on_tick(widget)
            _elapsed = int((time.perf_counter() - _t0) * 1000)
            if _elapsed > slowest_ms:
              slowest_ms = _elapsed
              slowest_plugin = plugin_namespace
            if new_state is not widget:
              ctx.current_layout['widgets'][i] = new_state
              changed = True
          except Exception as e:
            ctx.logger.error(f'Error in on_tick for {plugin_namespace}: {str(e)}')
            errors.append(plugin_namespace)

      t_tick_ms = int((time.perf_counter() - t_tick_start) * 1000)
      widget_count = len(ctx.current_layout['widgets'])
      log_event('tick_cycle',
                t_tick_ms=t_tick_ms,
                widget_count=widget_count,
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