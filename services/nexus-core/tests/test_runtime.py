import asyncio
import json

from nexus_context import NexusContext
from plugins.ai_dynamic import AiDynamicPlugin
from plugins.http_monitor import HttpMonitorPlugin
import metrics
import runtime


class MockLogger:
    def info(self, msg, *args, **kwargs): pass
    def warning(self, msg, *args, **kwargs): pass
    def error(self, msg, *args, **kwargs): pass
    def exception(self, msg, *args, **kwargs): pass
    def debug(self, msg, *args, **kwargs): pass


class CapturingLogger(MockLogger):
    def __init__(self):
        self.errors = []

    def error(self, msg, *args, **kwargs):
        self.errors.append((msg, args, kwargs))


class MockSocketIO:
    def __init__(self):
        self.emitted = []

    async def emit(self, event, data, to=None):
        self.emitted.append((event, data, to))


class FailingSocketIO:
    async def emit(self, event, data, to=None):
        raise RuntimeError('socket indisponível')


class FakeTickPlugin:
    def __init__(self, update, *, should_tick=True, persist=True):
        self.update = update
        self.tick_enabled = should_tick
        self.persist = persist
        self.calls = 0

    def should_tick(self, widget):
        return self.tick_enabled

    def should_persist_tick(self, widget):
        return self.persist

    async def on_tick(self, widget):
        self.calls += 1
        return self.update(widget)


class LegacyTickPlugin:
    """Simula um plugin anterior aos hooks opcionais do runtime."""

    async def on_tick(self, widget):
        return {**widget, 'value': 'novo'}


class FailingTickPlugin:
    async def on_tick(self, widget):
        raise TimeoutError()


def _ctx(plugin, widget, *, logger=None):
    ctx = NexusContext(
        logger=logger or MockLogger(),
        plugins={'fake': plugin},
        current_layout={'columns': 2, 'widgets': [widget]},
    )
    ctx.widget_type_to_plugin = {widget['type']: 'fake'}
    return ctx


def _run(coro):
    return asyncio.run(coro)


def test_static_html_does_not_enter_tick_loop():
    plugin = AiDynamicPlugin()
    html = {
        'id': 'html-1', 'type': 'html', '_source_plugin': 'ai_dynamic',
        '_dynamic_html': '<p>estático</p>', '_refresh_interval': 0,
    }
    dynamic = {
        'id': 'dynamic-1', 'type': 'stat', '_source_plugin': 'ai_dynamic',
        '_dynamic_code': 'def generate(): return {}', '_refresh_interval': 30,
    }

    assert plugin.should_tick(html) is False
    assert plugin.should_tick(dynamic) is True

    async def unexpected_tick(widget):
        raise AssertionError('HTML estático não deveria entrar em on_tick')

    plugin.on_tick = unexpected_tick
    ctx = NexusContext(
        logger=MockLogger(),
        plugins={'ai_dynamic': plugin},
        current_layout={'columns': 2, 'widgets': [html]},
    )
    result = _run(runtime._run_tick_cycle(ctx, MockSocketIO(), runtime._TickLoopState()))
    assert result['active_widgets'] == 0


def test_legacy_plugin_without_hooks_still_ticks_and_persists(monkeypatch):
    saved = []
    monkeypatch.setattr(runtime, 'save_layout', lambda layout, **kwargs: saved.append(layout) or True)
    plugin = LegacyTickPlugin()
    ctx = _ctx(plugin, {'id': 'legacy-1', 'type': 'stat', 'value': 'antigo'})
    state = runtime._TickLoopState(last_persist_at=runtime.time.monotonic())

    result = _run(runtime._run_tick_cycle(ctx, MockSocketIO(), state))

    assert result['updated_widgets'] == 1
    assert ctx.current_layout['widgets'][0]['value'] == 'novo'
    assert state.persist_dirty is True


def test_invalid_plugin_result_cannot_mutate_nested_current_state():
    def mutate_and_invalidate(widget):
        widget['config']['color'] = 'red'
        widget['id'] = 'outro-id'
        return widget

    plugin = FakeTickPlugin(mutate_and_invalidate)
    widget = {'id': 'w1', 'type': 'stat', 'config': {'color': 'blue'}}
    ctx = _ctx(plugin, widget)

    result = _run(runtime._run_tick_cycle(ctx, MockSocketIO(), runtime._TickLoopState()))

    assert result['errors'] == ['fake']
    assert ctx.current_layout['widgets'][0]['config']['color'] == 'blue'


def test_tick_plugin_failure_logs_trace_and_emits_diagnostic_event(monkeypatch):
    emitted = []
    monkeypatch.setattr(runtime, 'log_event', lambda event_type, **data: emitted.append((event_type, data)))
    logger = CapturingLogger()
    ctx = _ctx(
        FailingTickPlugin(),
        {'id': 'weather-1', 'type': 'weather'},
        logger=logger,
    )

    result = _run(runtime._run_tick_cycle(ctx, MockSocketIO(), runtime._TickLoopState()))

    assert result['errors'] == ['fake']
    assert emitted[0] == ('tick_plugin_failed', {
        'plugin_namespace': 'fake',
        'widget_id': 'weather-1',
        'error_type': 'TimeoutError',
        'message': 'TimeoutError()',
    })
    assert emitted[1][0] == 'tick_cycle'
    assert emitted[1][1]['errors'] == ['fake']
    log_message, log_args, log_kwargs = logger.errors[0]
    assert 'Error in on_tick for %s' in log_message
    assert log_args[:3] == ('fake', 'weather-1', 'TimeoutError')
    assert log_kwargs['exc_info'][0] is TimeoutError


def test_bookkeeping_is_applied_without_broadcast_or_persistence():
    plugin = FakeTickPlugin(
        lambda widget: {**widget, '_tick_counter': widget.get('_tick_counter', 0) + 1},
    )
    ctx = _ctx(plugin, {'id': 'w1', 'type': 'stat', 'value': '10', '_tick_counter': 0})
    sio = MockSocketIO()
    state = runtime._TickLoopState()

    result = _run(runtime._run_tick_cycle(ctx, sio, state))

    assert result['active_widgets'] == 1
    assert result['updated_widgets'] == 0
    assert ctx.current_layout['widgets'][0]['_tick_counter'] == 1
    assert sio.emitted == []
    assert state.persist_dirty is False


def test_visible_update_broadcasts_now_and_persists_after_debounce(monkeypatch):
    clock = [5.0]
    monkeypatch.setattr(runtime.time, 'monotonic', lambda: clock[0])
    saved = []
    monkeypatch.setattr(runtime, 'save_layout', lambda layout, **kwargs: saved.append(layout) or True)

    plugin = FakeTickPlugin(lambda widget: {**widget, 'value': '11'})
    ctx = _ctx(plugin, {'id': 'w1', 'type': 'stat', 'value': '10'})
    sio = MockSocketIO()
    state = runtime._TickLoopState(last_persist_at=0.0, metric_started_at=5.0)

    first = _run(runtime._run_tick_cycle(ctx, sio, state))
    assert first['updated_widgets'] == 1
    assert len(sio.emitted) == 1
    assert saved == []
    assert state.persist_dirty is True

    plugin.tick_enabled = False
    clock[0] = 11.0
    _run(runtime._run_tick_cycle(ctx, sio, state))
    assert len(saved) == 1
    assert saved[0]['widgets'][0]['value'] == '11'
    assert state.persist_dirty is False


def test_ephemeral_live_update_is_broadcast_but_never_marks_disk_dirty(monkeypatch):
    saved = []
    monkeypatch.setattr(runtime, 'save_layout', lambda layout, **kwargs: saved.append(layout) or True)

    plugin = FakeTickPlugin(lambda widget: {**widget, 'cpu_percent': 42}, persist=False)
    ctx = _ctx(plugin, {'id': 'sys', 'type': 'system_monitor', 'cpu_percent': 10})
    sio = MockSocketIO()
    state = runtime._TickLoopState(last_persist_at=0.0)

    result = _run(runtime._run_tick_cycle(ctx, sio, state))

    assert result['updated_widgets'] == 1
    assert len(sio.emitted) == 1
    assert state.persist_dirty is False
    assert saved == []


def test_broadcast_failure_is_reported_and_durable_update_is_still_persisted(monkeypatch):
    clock = [20.0]
    monkeypatch.setattr(runtime.time, 'monotonic', lambda: clock[0])
    saved = []
    monkeypatch.setattr(runtime, 'save_layout', lambda layout, **kwargs: saved.append(layout) or True)

    plugin = FakeTickPlugin(lambda widget: {**widget, 'value': '11'})
    ctx = _ctx(plugin, {'id': 'w1', 'type': 'stat', 'value': '10'})
    state = runtime._TickLoopState(last_persist_at=0.0, metric_started_at=20.0)

    result = _run(runtime._run_tick_cycle(ctx, FailingSocketIO(), state))

    assert result['errors'] == ['runtime.broadcast']
    assert saved[0]['widgets'][0]['value'] == '11'
    assert state.persist_dirty is False


def test_http_monitor_counter_advances_without_fetching_early(monkeypatch):
    plugin = HttpMonitorPlugin()
    widget = {
        'id': 'http-1', 'type': 'stat', 'value': '10', 'interval': 3,
        '_tick_counter': 0, '_url': 'https://example.test/data', '_json_path': 'value',
    }
    monkeypatch.setattr('plugins.http_monitor.requests.get', lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError('fetch antecipado')))

    after_one = _run(plugin.on_tick(widget))
    after_two = _run(plugin.on_tick(after_one))

    assert after_one['_tick_counter'] == 1
    assert after_two['_tick_counter'] == 2
    assert widget['_tick_counter'] == 0


def test_sampled_tick_metrics_preserve_real_cycle_count(tmp_path, monkeypatch):
    log_file = tmp_path / 'metrics.jsonl'
    events = [
        {
            'ts': '2026-01-01T00:00:00+00:00', 'type': 'tick_cycle',
            'cycles': 3, 'durations_ms': [1, 2, 3], 'error_cycles': 1,
            'slowest_plugin': 'timer', 'slowest_ms': 3,
        },
        {
            'ts': '2026-01-01T00:01:00+00:00', 'type': 'tick_cycle',
            't_tick_ms': 4, 'errors': None,
        },
    ]
    log_file.write_text('\n'.join(json.dumps(event) for event in events), encoding='utf-8')
    monkeypatch.setattr(metrics, '_LOG_FILE', log_file)

    result = metrics.read_metrics(tail=100)

    assert result['tick']['total'] == 4
    assert result['tick']['error_rate'] == 0.25
    assert result['tick']['duration_mean_ms'] == 2


def test_tick_metrics_are_emitted_as_one_aggregate(monkeypatch):
    clock = [0.0]
    emitted = []
    monkeypatch.setattr(runtime.time, 'monotonic', lambda: clock[0])
    monkeypatch.setattr(runtime, 'log_event', lambda event_type, **data: emitted.append((event_type, data)))
    state = runtime._TickLoopState(metric_started_at=0.0)

    runtime._accumulate_tick_metrics(
        state,
        duration_ms=2,
        widget_count=2,
        updated_widgets=1,
        errors=[],
        slowest_plugin='timer',
        slowest_ms=2,
    )
    runtime._accumulate_tick_metrics(
        state,
        duration_ms=5,
        widget_count=2,
        updated_widgets=0,
        errors=[],
        slowest_plugin='weather',
        slowest_ms=5,
    )
    assert runtime._flush_tick_metrics(state) is False

    clock[0] = 60.0
    assert runtime._flush_tick_metrics(state) is True
    assert emitted == [('tick_cycle', {
        'cycles': 2,
        'durations_ms': [2, 5],
        't_tick_ms': 4,
        't_tick_max_ms': 5,
        'widget_count': 2,
        'updated_widget_count': 1,
        'slowest_plugin': 'weather',
        'slowest_ms': 5,
        'error_cycles': 0,
        'errors': None,
    })]
