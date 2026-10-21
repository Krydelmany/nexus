import asyncio
import subprocess

import pytest

from action_packages import gpio_led
from action_packages.gpio_led import PinctrlLed, configured_gpio, make_led
from action_packages.host import FakeLed


class FakePinctrl:
    """Simula o pinctrl: guarda o nível de cada pino; ``stuck`` ignora escritas."""

    def __init__(self, stuck: bool = False, fail: bool = False):
        self.levels: dict[str, str] = {}
        self.calls: list[list[str]] = []
        self.stuck = stuck
        self.fail = fail

    def __call__(self, argv, **kwargs):
        assert kwargs.get('shell', False) is False
        self.calls.append(argv[1:])
        if self.fail:
            raise subprocess.CalledProcessError(1, argv)
        if argv[1] == 'set' and not self.stuck:
            self.levels[argv[2]] = '1' if argv[4] == 'dh' else '0'
        out = self.levels.get(argv[2], '0') + '\n' if argv[1] == 'lev' else ''
        return subprocess.CompletedProcess(argv, 0, stdout=out)


def test_starts_off_and_confirms_each_write_by_reading_back():
    pins = FakePinctrl()
    led = PinctrlLed(17, runner=pins)
    assert pins.calls[0] == ['set', '17', 'op', 'dl']
    assert asyncio.run(led.set(True)) is True and pins.levels['17'] == '1'
    assert pins.calls[-1] == ['lev', '17']
    assert asyncio.run(led.set(False)) is True and pins.levels['17'] == '0'
    assert led.describe() == {'kind': 'gpio', 'pin': 'GPIO17', 'board_pin': 11}


def test_unconfirmed_or_failed_write_returns_false():
    stuck = PinctrlLed(17, runner=FakePinctrl(stuck=True))
    assert asyncio.run(stuck.set(True)) is False
    pins = FakePinctrl()
    broken = PinctrlLed(17, runner=pins)
    pins.fail = True
    assert asyncio.run(broken.set(True)) is False


def test_only_plain_output_gpios_are_allowed():
    with pytest.raises(ValueError):
        PinctrlLed(2, runner=FakePinctrl())  # I2C, com pull-up na placa


def test_make_led_is_simulated_unless_configured(monkeypatch):
    monkeypatch.delenv(gpio_led.ENV_VAR, raising=False)
    assert configured_gpio() is None
    assert isinstance(make_led(), FakeLed)

    monkeypatch.setenv(gpio_led.ENV_VAR, '3')
    with pytest.raises(ValueError):
        configured_gpio()

    monkeypatch.setenv(gpio_led.ENV_VAR, '17')
    monkeypatch.setattr(gpio_led.subprocess, 'run', FakePinctrl())
    led = make_led()
    assert isinstance(led, PinctrlLed) and led.gpio == 17
