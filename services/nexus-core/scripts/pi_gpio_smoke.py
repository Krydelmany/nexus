#!/usr/bin/env python3
"""Standalone GPIO smoke test for the Raspberry Pi (LED + PIR).

Validates wiring, permissions and 3.3 V logic before the study hardware arrives.
It is intentionally **outside the frozen thermal-guardian contract**: a PIR reports
motion, not temperature, so this proves the physical path (GPIO access, LED and the
"LED off" safe state), not the pre-registered policy-drift study.

Wiring (defaults):
  LED : GPIO17 -> resistor 220-330 ohm -> LED -> GND
  PIR : VCC 5 V (HC-SR501) or 3.3 V (AM312), GND comum, OUT -> GPIO27 (3.3 V logic)

Exit codes: 0 ok, 1 missing gpiozero/hardware, 2 bad usage, 130 interrupted.
"""

from __future__ import annotations

import argparse
import sys
import time

LED_PIN_DEFAULT = 17
PIR_PIN_DEFAULT = 27


class SmokeError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="LED + PIR smoke test on the Raspberry Pi")
    parser.add_argument("--led-pin", type=int, default=LED_PIN_DEFAULT)
    parser.add_argument("--pir-pin", type=int, default=PIR_PIN_DEFAULT)
    parser.add_argument("--blinks", type=int, default=3)
    parser.add_argument("--blink-seconds", type=float, default=0.4)
    parser.add_argument("--watch-seconds", type=float, default=20.0)
    parser.add_argument("--skip-led", action="store_true")
    parser.add_argument("--skip-pir", action="store_true")
    return parser


def load_gpiozero():
    try:
        from gpiozero import LED, MotionSensor
    except Exception as exc:  # pragma: no cover - exercised only without the library
        raise SmokeError(
            "gpiozero-missing",
            "gpiozero nao esta instalado. No Pi: sudo apt install python3-gpiozero "
            "ou pip install gpiozero.",
        ) from exc
    return LED, MotionSensor


def run_smoke(
    args,
    *,
    led_cls=None,
    motion_cls=None,
    sleep=time.sleep,
    clock=time.monotonic,
    out=print,
):
    if led_cls is None or motion_cls is None:
        led_cls, motion_cls = load_gpiozero()

    results = {}

    if not args.skip_led:
        led = led_cls(args.led_pin)
        try:
            for _ in range(args.blinks):
                led.on()
                sleep(args.blink_seconds)
                led.off()
                sleep(args.blink_seconds)
        finally:
            led.off()
            led.close()
        results["blinks"] = args.blinks
        out(f"[led] {args.blinks} piscadas no GPIO{args.led_pin}; estado final = OFF (safe state)")

    if not args.skip_pir:
        pir = motion_cls(args.pir_pin)
        try:
            started = clock()
            last = bool(pir.motion_detected)
            out(
                f"[pir] monitorando GPIO{args.pir_pin} por {args.watch_seconds:.0f}s "
                f"(inicial: {'movimento' if last else 'sem movimento'})"
            )
            transitions = 0
            while clock() - started < args.watch_seconds:
                sleep(0.1)
                current = bool(pir.motion_detected)
                if current != last:
                    transitions += 1
                    elapsed = clock() - started
                    out(f"[pir] {'movimento' if current else 'sem movimento'} (+{elapsed:.1f}s)")
                    last = current
        finally:
            pir.close()
        results["pir_transitions"] = transitions
        if transitions == 0:
            out("[pir] nenhuma transicao: aproxime a mao do sensor por ~1-2 s e repita")

    out("[ok] smoke concluido")
    return results


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.skip_led and args.skip_pir:
        print("[erro] --skip-led e --skip-pir juntos: nada a testar", file=sys.stderr)
        return 2
    try:
        run_smoke(args)
    except SmokeError as exc:
        print(f"[erro] {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:  # pragma: no cover - interactive only
        print("[erro] interrompido; confirme visualmente que o LED ficou apagado", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
