"""Testes do ReminderPlugin (create / mark_done / reset / on_tick)."""
import asyncio

from plugins.reminder import ReminderPlugin


def _run(coro):
    return asyncio.run(coro)


def test_create_normalizes_time():
    r = _run(ReminderPlugin().execute('create', {'title': 'Remédio', 'time': '8h'}))
    assert r['status'] == 'success'
    w = r['widget']
    assert w['type'] == 'reminder'
    assert w['time'] == '08:00'
    assert w['done'] is False and w['due'] is False
    assert w['title'] == 'Remédio'


def test_create_invalid_time():
    r = _run(ReminderPlugin().execute('create', {'title': 'X', 'time': 'banana'}))
    assert r['status'] == 'error'


def test_mark_done_sets_state():
    p = ReminderPlugin()
    w = _run(p.execute('create', {'title': 'X', 'time': '08:00'}))['widget']
    r = _run(p.execute('mark_done', {'widget_state': w}))
    assert r['status'] == 'widget_update'
    assert r['widget']['done'] is True
    assert r['widget']['due'] is False


def test_mark_done_requires_state():
    r = _run(ReminderPlugin().execute('mark_done', {}))
    assert r['status'] == 'error'


def test_on_tick_due_after_time():
    p = ReminderPlugin()
    p._now_hhmm = lambda: '09:00'
    p._today = lambda: '2026-01-01'
    w = {'type': 'reminder', 'id': 'r1', 'title': 'X', 'time': '08:00',
         'done': False, 'due': False, '_last_reset': '2026-01-01'}
    out = _run(p.on_tick(w))
    assert out['due'] is True


def test_on_tick_not_due_before_time():
    p = ReminderPlugin()
    p._now_hhmm = lambda: '07:00'
    p._today = lambda: '2026-01-01'
    w = {'type': 'reminder', 'id': 'r1', 'title': 'X', 'time': '08:00',
         'done': False, 'due': False, '_last_reset': '2026-01-01'}
    out = _run(p.on_tick(w))
    assert out['due'] is False


def test_on_tick_daily_reset_clears_done():
    p = ReminderPlugin()
    p._now_hhmm = lambda: '07:00'
    p._today = lambda: '2026-01-02'
    w = {'type': 'reminder', 'id': 'r1', 'title': 'X', 'time': '08:00',
         'done': True, 'due': False, '_last_reset': '2026-01-01'}
    out = _run(p.on_tick(w))
    assert out['done'] is False
    assert out['_last_reset'] == '2026-01-02'


def test_on_tick_done_suppresses_due():
    p = ReminderPlugin()
    p._now_hhmm = lambda: '09:00'
    p._today = lambda: '2026-01-01'
    w = {'type': 'reminder', 'id': 'r1', 'title': 'X', 'time': '08:00',
         'done': True, 'due': False, '_last_reset': '2026-01-01'}
    out = _run(p.on_tick(w))
    assert out['due'] is False  # já feito → não cobra
