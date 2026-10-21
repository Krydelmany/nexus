"""LED físico do plugin de botão no Raspberry Pi, via ``pinctrl``.

Só o host usa isto; o plugin continua vendo apenas ``actuator:led``. Ligado por
``NEXUS_ACTION_LED_GPIO`` (número BCM, ex.: 17 = pino físico 11). Sem a variável,
o registry segue com o ``FakeLed``, então PC, CI e testes nunca tocam em GPIO.
``pinctrl`` vem no Raspberry Pi OS e não precisa de biblioteca compilada; cada escrita
é lida de volta para confirmar o nível do pino.
"""

from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
from typing import Any

ENV_VAR = "NEXUS_ACTION_LED_GPIO"
# BCM → pino físico do header de 40 pinos (só os usados como saída simples).
BOARD_PIN = {4: 7, 5: 29, 6: 31, 12: 32, 13: 33, 16: 36, 17: 11, 18: 12, 19: 35, 20: 38,
             21: 40, 22: 15, 23: 16, 24: 18, 25: 22, 26: 37, 27: 13}
_TIMEOUT_S = 2.0


def configured_gpio() -> int | None:
    raw = (os.getenv(ENV_VAR) or "").strip()
    if not raw:
        return None
    gpio = int(raw)
    if gpio not in BOARD_PIN:
        raise ValueError(f"{ENV_VAR}={gpio} não é um GPIO de saída permitido: {sorted(BOARD_PIN)}")
    return gpio


class PinctrlLed:
    def __init__(self, gpio: int, runner=None):
        if gpio not in BOARD_PIN:
            raise ValueError(f"GPIO {gpio} não permitido")
        self.gpio = gpio
        self._run = runner or subprocess.run
        self._binary = shutil.which("pinctrl") or "pinctrl"
        self._write(False)

    def _pinctrl(self, *args: str) -> str:
        done = self._run([self._binary, *args], capture_output=True, text=True,
                         timeout=_TIMEOUT_S, check=True)
        return done.stdout

    def _write(self, on: bool) -> bool:
        self._pinctrl("set", str(self.gpio), "op", "dh" if on else "dl")
        return self._pinctrl("lev", str(self.gpio)).strip() == ("1" if on else "0")

    async def set(self, on: bool) -> bool:
        try:
            return await asyncio.to_thread(self._write, on)
        except (OSError, subprocess.SubprocessError):
            return False

    def describe(self) -> dict[str, Any]:
        return {"kind": "gpio", "pin": f"GPIO{self.gpio}", "board_pin": BOARD_PIN[self.gpio]}


def make_led():
    """LED do host: físico quando ``NEXUS_ACTION_LED_GPIO`` está definido, senão simulado."""
    from .host import FakeLed

    gpio = configured_gpio()
    return PinctrlLed(gpio) if gpio is not None else FakeLed()
