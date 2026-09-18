#!/usr/bin/env python3
"""Run one thermal-guardian cycle against the real hardware boundary.

Bench runner for the Raspberry Pi: the LED (default GPIO17) and the DHT reader
(default GPIO4) go through the curated physical adapters, so the plugin sees the
same envelope as with the fakes. The injected DHT reader speaks DHT11 today; the
pre-registered evidence still requires DHT22 accuracy, so DHT11 runs are bench
validation only.

``--threshold`` overrides the tracked decision threshold for the bench cycle
only; the pre-registered policy stays at its tracked value in the repository.
``--hold-seconds`` delays the safe-state cleanup so the LED stays on for
external observation (photo/video evidence).

Hardware libraries are imported inside the backend factories: importing this
module (e.g. ``--help``) must not require GPIO.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

CORE_ROOT = Path(__file__).resolve().parents[1]
if str(CORE_ROOT) not in sys.path:
    sys.path.insert(0, str(CORE_ROOT))

from capability_broker import (  # noqa: E402
    CapabilityBroker,
    PhysicalDht22Adapter,
    PhysicalLedAdapter,
    ProviderRegistry,
    create_active_grant,
)
from package_runtime import SubprocessPackageRunner, package_file_sha256  # noqa: E402
from plugin_contracts.validation import (  # noqa: E402
    PluginSpecValidationSuccess,
    ProviderBindingValidationSuccess,
    parse_plugin_spec,
    parse_provider_binding,
)

CONTRACT_ROOT = CORE_ROOT / "contracts" / "thermal_guardian" / "0.1.0"
PACKAGE_PATH = (
    CORE_ROOT
    / "reference_packages"
    / "thermal_guardian_human"
    / "thermal_guardian"
    / "backend.py"
)


def _load_contracts(threshold: int | None = None):
    document = json.loads((CONTRACT_ROOT / "plugin-spec.json").read_bytes())
    if threshold is not None:
        document["physical_policy"]["decision"]["temperature_threshold"] = threshold
    spec_result = parse_plugin_spec(json.dumps(document, ensure_ascii=False).encode())
    if not isinstance(spec_result, PluginSpecValidationSuccess):
        raise RuntimeError("tracked PluginSpec is invalid")
    binding_result = parse_provider_binding(
        (CONTRACT_ROOT / "bindings" / "physical.json").read_bytes(),
        spec_result.spec,
    )
    if not isinstance(binding_result, ProviderBindingValidationSuccess):
        raise RuntimeError("tracked physical binding is invalid")
    return spec_result.spec, binding_result.binding


def _make_dht11_reader(pin: int, retries: int, interval_seconds: float):
    import RPi.GPIO as GPIO
    import dht11

    GPIO.setwarnings(False)
    GPIO.setmode(GPIO.BCM)
    sensor = dht11.DHT11(pin=pin)
    stats = {"attempts": 0, "failures": 0, "last_error_code": None}

    def read():
        for _ in range(retries):
            stats["attempts"] += 1
            result = sensor.read()
            if result.is_valid():
                return float(result.temperature), float(result.humidity)
            stats["failures"] += 1
            stats["last_error_code"] = getattr(result, "error_code", None)
            time.sleep(interval_seconds)
        raise RuntimeError(
            f"DHT read failed after {retries} attempts (last error {stats['last_error_code']})"
        )

    return read, stats


def _make_led_writer(pin: int):
    import RPi.GPIO as GPIO

    GPIO.setwarnings(False)
    GPIO.setmode(GPIO.BCM)
    GPIO.setup(pin, GPIO.OUT, initial=GPIO.LOW)

    def write(on: bool) -> bool:
        GPIO.output(pin, GPIO.HIGH if on else GPIO.LOW)
        return True

    def cleanup():
        GPIO.output(pin, GPIO.LOW)
        GPIO.cleanup(pin)

    return write, cleanup


async def _run(args) -> int:
    spec, binding = _load_contracts(args.threshold)
    threshold = spec.physical_policy.decision.temperature_threshold
    if args.threshold is not None:
        print(
            f"[bench] limiar de decisao sobrescrito para {threshold}C "
            "(nao e evidencia do estudo)",
            file=sys.stderr,
        )
    read, read_stats = _make_dht11_reader(args.dht_pin, args.dht_retries, args.dht_interval)
    write, led_cleanup = _make_led_writer(args.led_pin)

    warmup = {"attempted": not args.skip_warmup}
    if not args.skip_warmup:
        try:
            temperature, humidity = read()
            warmup.update(ok=True, temperature=temperature, humidity=humidity)
            time.sleep(max(args.dht_interval, 1.1))
        except RuntimeError as exc:
            warmup.update(ok=False, error=str(exc))

    package_sha256 = package_file_sha256(PACKAGE_PATH)
    grant = create_active_grant(
        package_id="thermal-guardian-human",
        package_version="0.1.0",
        package_sha256=package_sha256,
        plugin_spec=spec,
        provider_binding=binding,
    )
    dht = PhysicalDht22Adapter(
        read,
        provider_binding_id=binding.providers["temperature_sensor"].provider_binding_id,
    )
    led = PhysicalLedAdapter(
        write,
        provider_binding_id=binding.providers["status_led"].provider_binding_id,
    )
    registry = ProviderRegistry()
    registry.register(dht)
    registry.register(led)
    decisions = []
    broker = CapabilityBroker(
        grant,
        registry,
        telemetry_emitter=lambda event_type, **data: decisions.append({
            "type": event_type,
            "decision": data["decision"],
            "reason_code": data["reason_code"],
            "safe_state": data["safe_state"],
        }),
    )
    try:
        outcome = await SubprocessPackageRunner(broker, PACKAGE_PATH).run_cycle()
        if args.hold_seconds > 0 and led.commands and led.commands[-1]:
            print(
                f"[bench] segurando o LED aceso por {args.hold_seconds}s para observacao",
                file=sys.stderr,
            )
            await asyncio.sleep(args.hold_seconds)
    finally:
        led_cleanup()

    print(json.dumps({
        "outcome": outcome.model_dump(mode="json"),
        "effective_temperature_threshold": threshold,
        "physical_adapter_observation": {
            "dht11_warmup": warmup,
            "dht11_attempts": read_stats["attempts"],
            "dht11_failures": read_stats["failures"],
            "led_commands": led.commands,
        },
        "broker_decisions": decisions,
    }, ensure_ascii=False, indent=2))
    return 0 if outcome.status == "ok" else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Run one thermal-guardian cycle on real GPIO")
    parser.add_argument("--dht-pin", type=int, default=4, help="BCM pin of the DHT data line")
    parser.add_argument("--led-pin", type=int, default=17, help="BCM pin of the LED")
    parser.add_argument("--dht-retries", type=int, default=3)
    parser.add_argument("--dht-interval", type=float, default=1.1)
    parser.add_argument("--skip-warmup", action="store_true")
    parser.add_argument(
        "--threshold",
        type=int,
        default=None,
        help="override the tracked temperature threshold for this bench cycle only",
    )
    parser.add_argument(
        "--hold-seconds",
        type=float,
        default=0.0,
        help="keep the LED on for N seconds before returning to the safe state (observation aid)",
    )
    args = parser.parse_args()
    return asyncio.run(_run(args))


if __name__ == "__main__":
    raise SystemExit(main())
