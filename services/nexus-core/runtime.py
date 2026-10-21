import asyncio
import copy
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

import activity_log
from layout_store import load_layout, save_layout
from user_profile_store import load_profile_state, get_active_profile
from metrics import log_event, start_writer as start_metrics_writer, stop_writer as stop_metrics_writer
from llm_trace import start_writer as start_trace_writer
from llm import apply_persisted_settings, get_active_provider_name, get_current_model
from profile_theme import with_profile_theme


_TICK_INTERVAL_S = 1.0
_TICK_PERSIST_INTERVAL_S = 10.0
_TICK_METRIC_INTERVAL_S = 60.0

# Campos que mantêm o agendamento interno do plugin, mas não alteram o que o
# usuário vê. Eles precisam voltar ao current_layout sem causar broadcast/I/O.
_TICK_BOOKKEEPING_FIELDS = frozenset({'_tick_counter'})


@dataclass
class _TickLoopState:
  """Estado operacional do loop, separado para permitir testes determinísticos."""

  last_persist_at: float = field(default_factory=time.monotonic)
  persist_dirty: bool = False
  metric_started_at: float = field(default_factory=time.monotonic)
  metric_durations_ms: list[int] = field(default_factory=list)
  metric_updated_widgets: int = 0
  metric_error_cycles: int = 0
  metric_errors: set[str] = field(default_factory=set)
  metric_slowest_plugin: str | None = None
  metric_slowest_ms: int = 0
  metric_widget_count: int = 0


def _observable_widget(widget: dict) -> dict:
  return {
    key: value
    for key, value in widget.items()
    if key not in _TICK_BOOKKEEPING_FIELDS
  }


def _has_observable_change(before: dict, after: dict) -> bool:
  return _observable_widget(before) != _observable_widget(after)


async def _tick_widget(plugin, widget):
  """Executa on_tick de um único widget com timeout de 3s para não bloquear o ciclo."""
  return await asyncio.wait_for(plugin.on_tick(widget), timeout=3.0)


async def _timed_tick_widget(plugin, widget):
  started_at = time.perf_counter()
  result = await _tick_widget(plugin, widget)
  return result, int((time.perf_counter() - started_at) * 1000)


async def _persist_tick_state(ctx, state: _TickLoopState, *, force: bool = False) -> bool:
  """Persiste mudanças duráveis no máximo uma vez por janela, ou no shutdown."""
  if not state.persist_dirty:
    return False

  now = time.monotonic()
  if not force and now - state.last_persist_at < _TICK_PERSIST_INTERVAL_S:
    return False

  saved = False
  async with ctx.layout_lock:
    if ctx.current_layout:
      # Cópia estável e save sob o mesmo lock usado pelos outros escritores. Isso
      # evita duas coroutines disputarem layout.json.tmp.
      saved = save_layout(copy.deepcopy(ctx.current_layout), _skip_history=True)

  if saved:
    state.persist_dirty = False
    state.last_persist_at = now
  return saved


def _accumulate_tick_metrics(
  state: _TickLoopState,
  *,
  duration_ms: int,
  widget_count: int,
  updated_widgets: int,
  errors: list[str],
  slowest_plugin: str | None,
  slowest_ms: int,
) -> None:
  state.metric_durations_ms.append(duration_ms)
  state.metric_widget_count = widget_count
  state.metric_updated_widgets += updated_widgets
  if errors:
    state.metric_error_cycles += 1
    state.metric_errors.update(errors)
  if slowest_plugin and slowest_ms >= state.metric_slowest_ms:
    state.metric_slowest_plugin = slowest_plugin
    state.metric_slowest_ms = slowest_ms


def _flush_tick_metrics(state: _TickLoopState, *, force: bool = False) -> bool:
  """Emite uma amostra agregada por minuto; erros são emitidos imediatamente."""
  if not state.metric_durations_ms:
    return False

  now = time.monotonic()
  due = now - state.metric_started_at >= _TICK_METRIC_INTERVAL_S
  if not force and not due and not state.metric_errors:
    return False

  durations = state.metric_durations_ms
  log_event(
    'tick_cycle',
    cycles=len(durations),
    durations_ms=durations,
    t_tick_ms=round(sum(durations) / len(durations)),
    t_tick_max_ms=max(durations),
    widget_count=state.metric_widget_count,
    updated_widget_count=state.metric_updated_widgets,
    slowest_plugin=state.metric_slowest_plugin,
    slowest_ms=state.metric_slowest_ms,
    error_cycles=state.metric_error_cycles,
    errors=sorted(state.metric_errors) if state.metric_errors else None,
  )

  state.metric_started_at = now
  state.metric_durations_ms = []
  state.metric_updated_widgets = 0
  state.metric_error_cycles = 0
  state.metric_errors = set()
  state.metric_slowest_plugin = None
  state.metric_slowest_ms = 0
  return True


async def _run_tick_cycle(ctx, sio, state: _TickLoopState) -> dict:
  """Executa uma iteração; mudanças visíveis são emitidas, bookkeeping não."""
  await _persist_tick_state(ctx, state)
  _flush_tick_metrics(state)

  async with ctx.layout_lock:
    if not (ctx.current_layout and 'widgets' in ctx.current_layout):
      return {'active_widgets': 0, 'updated_widgets': 0, 'errors': []}
    # Plugins recebem snapshots isolados: até mutações acidentais em estruturas
    # aninhadas ficam fora de current_layout até a fase validada de aplicação.
    widgets_snapshot = copy.deepcopy(ctx.current_layout['widgets'])

  tasks = []
  task_meta = []  # (widget_id, namespace, plugin, estado antes do tick)
  selection_errors: list[str] = []
  for widget in widgets_snapshot:
    plugin_namespace = widget.get('_source_plugin') or ctx.widget_type_to_plugin.get(widget.get('type'))
    plugin = ctx.plugins.get(plugin_namespace) if plugin_namespace else None
    if not plugin or not callable(getattr(plugin, 'on_tick', None)):
      continue
    try:
      should_tick = getattr(plugin, 'should_tick', None)
      if callable(should_tick) and not should_tick(widget):
        continue
    except Exception as exc:
      ctx.logger.exception('Error in should_tick for %s', plugin_namespace)
      selection_errors.append(plugin_namespace)
      continue

    before = copy.deepcopy(widget)
    tasks.append(_timed_tick_widget(plugin, copy.deepcopy(widget)))
    task_meta.append((widget.get('id'), plugin_namespace, plugin, before))

  if not tasks:
    if selection_errors:
      _accumulate_tick_metrics(
        state,
        duration_ms=0,
        widget_count=len(widgets_snapshot),
        updated_widgets=0,
        errors=selection_errors,
        slowest_plugin=None,
        slowest_ms=0,
      )
      _flush_tick_metrics(state)
    return {'active_widgets': 0, 'updated_widgets': 0, 'errors': selection_errors}

  tick_started_at = time.perf_counter()
  outcomes = await asyncio.gather(*tasks, return_exceptions=True)
  tick_duration_ms = int((time.perf_counter() - tick_started_at) * 1000)

  errors = list(selection_errors)
  updates: dict[str, tuple[dict, dict, object, str]] = {}
  slowest_plugin: str | None = None
  slowest_ms = 0

  for outcome, (widget_id, plugin_namespace, plugin, before) in zip(outcomes, task_meta):
    if isinstance(outcome, Exception):
      error_type = type(outcome).__name__
      error_message = str(outcome) or repr(outcome)
      # TimeoutError normalmente não tem mensagem. O tipo, repr e traceback
      # tornam o incidente investigável sem depender de uma string vazia.
      ctx.logger.error(
        'Error in on_tick for %s (widget=%s, %s): %s',
        plugin_namespace,
        widget_id,
        error_type,
        error_message,
        exc_info=(type(outcome), outcome, outcome.__traceback__),
      )
      log_event(
        'tick_plugin_failed',
        plugin_namespace=plugin_namespace,
        widget_id=widget_id,
        error_type=error_type,
        message=error_message,
      )
      errors.append(plugin_namespace)
      continue

    result, duration_ms = outcome
    if duration_ms >= slowest_ms:
      slowest_plugin = plugin_namespace
      slowest_ms = duration_ms
    if not isinstance(result, dict) or result.get('id') != widget_id:
      ctx.logger.error('on_tick de %s retornou widget inválido para %s', plugin_namespace, widget_id)
      errors.append(plugin_namespace)
      continue
    if result != before:
      updates[widget_id] = (before, result, plugin, plugin_namespace)

  visible_updates = 0
  persist_required = False
  if updates:
    async with ctx.layout_lock:
      if ctx.current_layout:
        for index, current in enumerate(ctx.current_layout['widgets']):
          update = updates.get(current.get('id'))
          if not update:
            continue
          before, result, plugin, plugin_namespace = update
          # Não sobrescreve uma ação do usuário/layout aplicada durante o gather.
          if current != before:
            ctx.logger.debug(f'Tick obsoleto ignorado para {current.get("id")} ({plugin_namespace})')
            continue

          ctx.current_layout['widgets'][index] = result
          if not _has_observable_change(before, result):
            continue

          visible_updates += 1
          try:
            should_persist_tick = getattr(plugin, 'should_persist_tick', None)
            if not callable(should_persist_tick) or should_persist_tick(result):
              persist_required = True
          except Exception as exc:
            ctx.logger.exception('Error in should_persist_tick for %s', plugin_namespace)
            persist_required = True

        if persist_required:
          # Marcar antes do await garante flush no shutdown mesmo se o envio for
          # cancelado no meio da finalização do servidor.
          state.persist_dirty = True

        if visible_updates:
          # Emite sob o mesmo lock da aplicação para que um layout novo nunca
          # seja sucedido, no cliente, por um snapshot de tick mais antigo.
          try:
            themed = with_profile_theme(
              copy.deepcopy(ctx.current_layout),
              get_active_profile(ctx.user_profile_state),
            )
            await sio.emit('config_update', {'layout': themed})
          except Exception as exc:
            ctx.logger.exception('Error broadcasting tick update')
            errors.append('runtime.broadcast')

  _accumulate_tick_metrics(
    state,
    duration_ms=tick_duration_ms,
    widget_count=len(widgets_snapshot),
    updated_widgets=visible_updates,
    errors=errors,
    slowest_plugin=slowest_plugin,
    slowest_ms=slowest_ms,
  )
  _flush_tick_metrics(state)
  await _persist_tick_state(ctx, state)

  return {
    'active_widgets': len(tasks),
    'updated_widgets': visible_updates,
    'errors': errors,
  }


async def tick_loop(ctx, sio):
  state = _TickLoopState()
  try:
    while True:
      await asyncio.sleep(_TICK_INTERVAL_S)
      await _run_tick_cycle(ctx, sio, state)
  finally:
    # Uma contagem regressiva não deve voltar vários segundos após um shutdown
    # limpo só porque ainda estava dentro da janela de debounce.
    await _persist_tick_state(ctx, state, force=True)
    _flush_tick_metrics(state, force=True)


def create_lifespan(sio, ctx, action_registry=None):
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
    ctx.logger.info('Perfis carregados: %s (ativo=%s)', n_profiles, active_id)

    # Restaura provider/modelo escolhidos na tela de Configurações (se houver)
    apply_persisted_settings()
    ctx.logger.info(
        f"LLM: provider={get_active_provider_name()} model={get_current_model()}"
    )

    # Diário de atividade: envio ao vivo para os clientes e marca de início do Core
    activity_log.configure_broadcast(sio)
    activity_log.record('core_started', 'Nexus Core iniciado', category='system', actor='system')

    ctx.logger.info('Starting background tick loop...')
    tick_task = asyncio.create_task(tick_loop(ctx, sio))
    # Relógio dos plugins de botão (acorda o plugin e vigia o LED aceso).
    action_task = asyncio.create_task(action_registry.run()) if action_registry else None
    try:
      yield
    finally:
      activity_log.configure_broadcast(None)
      tick_task.cancel()
      await asyncio.gather(tick_task, return_exceptions=True)
      if action_task is not None:
        action_task.cancel()
        await asyncio.gather(action_task, return_exceptions=True)
        # O pino do LED real fica no último nível se o Core parar com ele aceso.
        try:
          await action_registry.shutdown()
        except Exception:
          ctx.logger.exception('Action registry did not reach the safe state during shutdown')
      metrics_drained = await stop_metrics_writer(metrics_task)
      if not metrics_drained:
        ctx.logger.error('Metrics writer did not drain completely during shutdown')
      trace_task.cancel()
      await asyncio.gather(trace_task, return_exceptions=True)

  return lifespan
