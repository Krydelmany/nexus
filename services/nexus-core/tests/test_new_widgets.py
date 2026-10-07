"""Testes dos widgets novos: clock, stopwatch e battery."""
import asyncio

import psutil
import pytest

from plugins.battery import BatteryPlugin
from plugins.clock import ClockPlugin
from plugins.stopwatch import StopwatchPlugin


def _run(coro):
    return asyncio.run(coro)


# ── Clock ──────────────────────────────────────────────────────────────────


def test_clock_create_defaults():
    result = _run(ClockPlugin().execute("create", {}))

    assert result["status"] == "success"
    widget = result["widget"]
    assert widget["type"] == "clock"
    assert widget["use_24h"] is True
    assert widget["show_seconds"] is False
    assert widget["show_date"] is True
    assert widget["timezone"] is None
    assert widget["id"].startswith("clock_")


def test_clock_accepts_valid_timezone():
    result = _run(ClockPlugin().execute("create", {"timezone": "America/Sao_Paulo", "use_24h": False}))

    assert result["status"] == "success"
    assert result["widget"]["timezone"] == "America/Sao_Paulo"
    assert result["widget"]["use_24h"] is False


def test_clock_rejects_invalid_timezone():
    result = _run(ClockPlugin().execute("create", {"timezone": "Mars/Olympus"}))

    assert result["status"] == "error"
    assert "timezone" in result["message"]


def test_clock_does_not_tick():
    plugin = ClockPlugin()

    assert plugin.should_tick({"type": "clock"}) is False
    assert _run(plugin.execute("nope", {}))["status"] == "error"


# ── Stopwatch ──────────────────────────────────────────────────────────────


def test_stopwatch_create_defaults():
    result = _run(StopwatchPlugin().execute("create", {}))

    assert result["status"] == "success"
    widget = result["widget"]
    assert widget["type"] == "stopwatch"
    assert widget["running"] is False
    assert widget["elapsed_cs"] == 0
    assert widget["laps"] == []


def test_stopwatch_toggle_and_tick_advance():
    plugin = StopwatchPlugin()
    widget = _run(plugin.execute("create", {}))["widget"]

    toggled = _run(plugin.execute("toggle", {"widget_state": widget}))["widget"]
    assert toggled["running"] is True

    ticked = _run(plugin.on_tick(toggled))
    assert ticked["elapsed_cs"] == 100

    paused = _run(plugin.execute("toggle", {"widget_state": ticked}))["widget"]
    assert paused["running"] is False
    assert _run(plugin.on_tick(paused))["elapsed_cs"] == 100


def test_stopwatch_reset_clears_state():
    plugin = StopwatchPlugin()
    widget = {"type": "stopwatch", "id": "s1", "running": True, "elapsed_cs": 1250, "laps": [{"index": 1, "total_cs": 500}]}

    reset = _run(plugin.execute("reset", {"widget_state": widget}))["widget"]

    assert reset["running"] is False
    assert reset["elapsed_cs"] == 0
    assert reset["laps"] == []


def test_stopwatch_lap_records_total_and_caps_history():
    plugin = StopwatchPlugin()
    widget = {"type": "stopwatch", "id": "s1", "running": True, "elapsed_cs": 340, "laps": []}

    result = _run(plugin.execute("lap", {"widget_state": widget}))["widget"]

    assert result["laps"] == [{"index": 1, "total_cs": 340}]

    for _ in range(25):
        widget = _run(plugin.execute("lap", {"widget_state": result}))["widget"]
        result = widget

    assert len(result["laps"]) == 20
    assert result["laps"][-1]["index"] == 26


def test_stopwatch_requires_widget_state():
    result = _run(StopwatchPlugin().execute("toggle", {}))

    assert result["status"] == "error"


# ── Battery ────────────────────────────────────────────────────────────────


class _FakeBattery:
    def __init__(self, percent, plugged, secsleft):
        self.percent = percent
        self.power_plugged = plugged
        self.secsleft = secsleft


def test_battery_reports_host_state(monkeypatch):
    monkeypatch.setattr(psutil, "sensors_battery", lambda: _FakeBattery(72.5, False, 3600))

    result = _run(BatteryPlugin().execute("get", {}))

    assert result["status"] == "success"
    widget = result["widget"]
    assert widget["present"] is True
    assert widget["percent"] == 72.5
    assert widget["plugged"] is False
    assert widget["time_left_min"] == 60


def test_battery_without_hardware(monkeypatch):
    monkeypatch.setattr(psutil, "sensors_battery", lambda: None)

    widget = _run(BatteryPlugin().execute("get", {}))["widget"]

    assert widget["present"] is False
    assert widget["percent"] == 0.0
    assert widget["time_left_min"] is None


def test_battery_unknown_time_left_is_none(monkeypatch):
    monkeypatch.setattr(psutil, "sensors_battery", lambda: _FakeBattery(100, True, psutil.POWER_TIME_UNLIMITED))

    widget = _run(BatteryPlugin().execute("get", {}))["widget"]

    assert widget["time_left_min"] is None


def test_battery_tick_refreshes(monkeypatch):
    monkeypatch.setattr(psutil, "sensors_battery", lambda: _FakeBattery(50.0, True, -1))
    widget = {"type": "battery", "id": "b1", "present": True, "percent": 10.0, "plugged": False}

    updated = _run(BatteryPlugin().on_tick(widget))

    assert updated["percent"] == 50.0
    assert updated["plugged"] is True
    assert BatteryPlugin().should_persist_tick(widget) is False
