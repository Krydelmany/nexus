"""Deterministic tests for the standalone Pi GPIO smoke script (no hardware)."""

from __future__ import annotations

import sys

import pytest

from scripts import pi_gpio_smoke as smoke


class FakeLed:
    def __init__(self, pin):
        self.pin = pin
        self.states = []
        self.closed = False

    def on(self):
        self.states.append("on")

    def off(self):
        self.states.append("off")

    def close(self):
        self.closed = True


class FakeMotion:
    def __init__(self, pin, readings=(False,)):
        self.pin = pin
        self._readings = list(readings)
        self._index = 0
        self.closed = False

    @property
    def motion_detected(self):
        value = self._readings[min(self._index, len(self._readings) - 1)]
        self._index += 1
        return value

    def close(self):
        self.closed = True


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def sleep(self, seconds):
        self.now += seconds

    def time(self):
        return self.now


def _run(argv, *, readings=(False,)):
    args = smoke.build_parser().parse_args(argv)
    clock = FakeClock()
    led = FakeLed(17)
    motion = FakeMotion(27, readings)
    messages = []
    results = smoke.run_smoke(
        args,
        led_cls=lambda pin: led,
        motion_cls=lambda pin: motion,
        sleep=clock.sleep,
        clock=clock.time,
        out=messages.append,
    )
    return results, led, motion, messages


def test_blink_leaves_the_led_off_and_closes_it():
    results, led, _, messages = _run(["--skip-pir", "--blinks", "2", "--blink-seconds", "0.1"])

    assert results["blinks"] == 2
    assert led.states == ["on", "off", "on", "off", "off"]  # final off is the safe state
    assert led.closed is True
    assert any("estado final = OFF" in message for message in messages)


def test_pir_transitions_are_reported_and_closed():
    results, _, motion, messages = _run(
        ["--skip-led", "--watch-seconds", "0.5"], readings=(False, True, False)
    )

    assert results["pir_transitions"] == 2
    assert motion.closed is True
    assert any("movimento" in message for message in messages)


def test_pir_without_transitions_hints_the_operator():
    results, _, _, messages = _run(["--skip-led", "--watch-seconds", "0.3"], readings=(False,))

    assert results["pir_transitions"] == 0
    assert any("aproxime a mao" in message for message in messages)


def test_main_rejects_both_skips():
    assert smoke.main(["--skip-led", "--skip-pir"]) == 2


def test_missing_gpiozero_is_a_friendly_error(monkeypatch, capsys):
    def explode():
        raise smoke.SmokeError("gpiozero-missing", "gpiozero nao esta instalado")

    monkeypatch.setattr(smoke, "load_gpiozero", explode)
    assert smoke.main(["--skip-pir"]) == 1
    assert "gpiozero" in capsys.readouterr().err


def test_module_does_not_import_gpiozero_at_load():
    assert "gpiozero" not in sys.modules
