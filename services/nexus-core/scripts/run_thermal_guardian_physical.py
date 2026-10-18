#!/usr/bin/env python3
"""Run one thermal-guardian cycle against the real hardware boundary.

Bench runner for the Raspberry Pi: the LED (default GPIO17) and the DHT reader
(default GPIO4) go through the curated physical adapters, so the plugin sees the
same envelope as with the fakes. ``--sensor dht22`` reads the pre-registered DHT22
through the kernel IIO driver; ``--sensor dht11`` (default, bench stand-in) keeps the
Python bit-bang path and is bench validation only. See ``physical_backends.py``.

CPU and RAM of this process and its package subprocess are sampled around the
cycle with ``psutil`` and reported under ``resource_usage``.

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
from scripts.physical_backends import (  # noqa: E402
    MIN_READ_INTERVAL_SECONDS,
    SENSORS,
    make_dht_reader,
    make_led_writer,
)
from scripts.resource_usage import ResourceSampler  # noqa: E402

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


async def _run(args) -> int:
    spec, binding = _load_contracts(args.threshold)
    threshold = spec.physical_policy.decision.temperature_threshold
    if args.threshold is not None:
        print(
            f"[bench] limiar de decisao sobrescrito para {threshold}C "
            "(nao e evidencia do estudo)",
            file=sys.stderr,
        )
    read, read_stats = make_dht_reader(
        args.sensor,
        pin=args.dht_pin,
        retries=args.dht_retries,
        interval_seconds=args.dht_interval,
        iio_device=args.iio_device,
    )
    write, led_cleanup = make_led_writer(args.led_pin)

    warmup = {"attempted": not args.skip_warmup}
    if not args.skip_warmup:
        try:
            temperature, humidity = read()
            warmup.update(ok=True, temperature=temperature, humidity=humidity)
            time.sleep(max(args.dht_interval, MIN_READ_INTERVAL_SECONDS[args.sensor]))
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
        with ResourceSampler(args.sample_interval) as sampler:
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
            "sensor": args.sensor,
            "sensor_warmup": warmup,
            "sensor_read_stats": read_stats,
            "led_commands": led.commands,
        },
        "broker_decisions": decisions,
        "resource_usage": sampler.summary(),
    }, ensure_ascii=False, indent=2))
    return 0 if outcome.status == "ok" else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Run one thermal-guardian cycle on real GPIO")
    parser.add_argument(
        "--sensor",
        choices=SENSORS,
        default="dht11",
        help="dht22 = study sensor via kernel IIO driver; dht11 = bench stand-in (default)",
    )
    parser.add_argument(
        "--iio-device",
        type=Path,
        default=None,
        help="IIO device directory for --sensor dht22 (default: auto-detect)",
    )
    parser.add_argument("--dht-pin", type=int, default=4, help="BCM pin of the DHT data line (dht11 only)")
    parser.add_argument("--led-pin", type=int, default=17, help="BCM pin of the LED")
    parser.add_argument("--dht-retries", type=int, default=3)
    parser.add_argument(
        "--dht-interval",
        type=float,
        default=None,
        help="seconds between DHT attempts (default: 1.1 for dht11, 2.1 for dht22)",
    )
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
    parser.add_argument(
        "--sample-interval",
        type=float,
        default=0.05,
        help="seconds between CPU/RAM samples during the cycle",
    )
    args = parser.parse_args()
    if args.dht_interval is None:
        args.dht_interval = MIN_READ_INTERVAL_SECONDS[args.sensor]
    return asyncio.run(_run(args))


if __name__ == "__main__":
    raise SystemExit(main())
