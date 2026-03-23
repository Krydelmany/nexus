import asyncio
from contextlib import asynccontextmanager
from layout_ops import WIDGET_TYPE_TO_PLUGIN
from layout_store import load_layout


async def tick_loop(ctx, sio):
  while True:
    await asyncio.sleep(1)
    if ctx.current_layout and 'widgets' in ctx.current_layout:
      changed = False
      for i, widget in enumerate(ctx.current_layout['widgets']):
        widget_type = widget.get('type')

        # Determina qual plugin deve atualizar este widget
        # Prioridade: campo _source_plugin > mapeamento por tipo
        plugin_namespace = widget.get('_source_plugin') or WIDGET_TYPE_TO_PLUGIN.get(widget_type)

        if plugin_namespace and plugin_namespace in ctx.plugins and hasattr(ctx.plugins[plugin_namespace], 'on_tick'):
          try:
            new_state = await ctx.plugins[plugin_namespace].on_tick(widget)
            if new_state is not widget:
              ctx.current_layout['widgets'][i] = new_state
              changed = True
          except Exception as e:
            ctx.logger.error(f'Error in on_tick for {plugin_namespace}: {str(e)}')

      if changed:
        await sio.emit('config_update', {'layout': ctx.current_layout})


def create_lifespan(sio, ctx):
  @asynccontextmanager
  async def lifespan(app):
    # Carrega layout salvo do disco (se existir)
    loaded_layout = load_layout()
    if loaded_layout:
      ctx.current_layout = loaded_layout
      ctx.logger.info(f"Layout restaurado: {len(ctx.current_layout.get('widgets', []))} widgets")
      await sio.emit('config_update', {'layout': ctx.current_layout})
    else:
      ctx.logger.info('Nenhum layout salvo encontrado. Iniciando com layout vazio.')

    ctx.logger.info('Starting background tick loop...')
    task = asyncio.create_task(tick_loop(ctx, sio))
    yield
    task.cancel()

  return lifespan