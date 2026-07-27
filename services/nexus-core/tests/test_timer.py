"""Testes do TimerPlugin (restart e finalização do countdown)."""
import asyncio

from plugins.timer import TimerPlugin


def _run(coro):
    return asyncio.run(coro)


def test_restart_restores_duration_and_starts():
    widget = {
        "id": "timer_1",
        "type": "timer",
        "duration": 60,
        "remaining": 0,
        "running": False,
    }

    result = _run(TimerPlugin().execute("restart", {"widget_state": widget}))

    assert result["status"] == "widget_update"
    assert result["widget"]["remaining"] == 60
    assert result["widget"]["running"] is True


def test_restart_rejects_missing_or_invalid_duration():
    plugin = TimerPlugin()
    invalid = {
        "id": "timer_1",
        "type": "timer",
        "duration": 0,
        "remaining": 0,
        "running": False,
    }

    assert _run(plugin.execute("restart", {}))["status"] == "error"
    assert _run(plugin.execute("restart", {"widget_state": invalid}))["status"] == "error"


def test_last_tick_stops_at_zero():
    widget = {
        "id": "timer_1",
        "type": "timer",
        "duration": 60,
        "remaining": 1,
        "running": True,
    }

    result = _run(TimerPlugin().on_tick(widget))

    assert result["remaining"] == 0
    assert result["running"] is False
