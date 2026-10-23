#!/usr/bin/env python3
"""Bench latency comparison: fake vs physical adapters (runbook section 5.5).

Measures adapter-level invoke latency for the deterministic fakes and for the
physical boundary (DHT read + GPIO LED write) on the Pi, plus broker request
latency with the physical adapters on a real clock. ``--sensor dht22`` uses the
study sensor through the kernel IIO driver; ``--sensor dht11`` (default) is the bench
stand-in and does not replace the pre-registered DHT22 study.

Each phase is wrapped in a ``ResourceSampler`` and its CPU/RAM usage is reported
under ``resource_usage``.

Hardware libraries are imported lazily inside the backend factories: importing
this module (e.g. ``--help``) must not require GPIO.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import platform
import statistics
import sys
import time
from pathlib import Path
from uuid import uuid4

CORE_ROOT = Path(__file__).resolve().parents[1]
if str(CORE_ROOT) not in sys.path:
    sys.path.insert(0, str(CORE_ROOT))

from capability_broker import (  # noqa: E402
    CapabilityBroker,
    FakeDht22Adapter,
    FakeLedAdapter,
    PhysicalDht22Adapter,
    PhysicalLedAdapter,
    ProviderRegistry,
    create_active_grant,
)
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


def _percentile(values: list[float], percentile: float) -> float:
    ordered = sorted(values)
    index = max(0, math.ceil(percentile * len(ordered)) - 1)
    return ordered[index]


def _summary(durations_ms: list[float]) -> dict:
    return {
        "samples": len(durations_ms),
        "mean": round(statistics.fmean(durations_ms), 6),
        "p50": round(_percentile(durations_ms, 0.50), 6),
        "p95": round(_percentile(durations_ms, 0.95), 6),
        "max": round(max(durations_ms), 6),
    }


async def _invoke_latencies(
    adapter,
    operation: str,
    arguments: dict,
    *,
    samples: int,
    interval: float,
    tolerate_failures: bool = False,
):
    durations = []
    failures = 0
    for _ in range(samples):
        started = time.perf_counter_ns()
        try:
            response = await adapter.invoke(operation, arguments)
        except RuntimeError:
            if not tolerate_failures:
                raise
            failures += 1
            if interval:
                await asyncio.sleep(interval)
            continue
        durations.append((time.perf_counter_ns() - started) / 1_000_000)
        if response.get("confirmed") is False:
            raise RuntimeError("physical adapter could not confirm a bench write")
        if interval:
            await asyncio.sleep(interval)
    if not durations:
        raise RuntimeError("no successful adapter invocations during the benchmark")
    return durations, failures


def _raw_request(grant, sequence, capability, operation, arguments) -> bytes:
    document = {
        "schema_version": "0.1.0",
        "request_id": str(uuid4()),
        "correlation_id": str(uuid4()),
        "grant_id": grant.grant_id,
        "sequence": sequence,
        "package_id": grant.package_id,
        "package_version": grant.package_version,
        "package_sha256": grant.package_sha256,
        "contract_id": grant.plugin_spec.identity.plugin_id,
        "contract_version": grant.plugin_spec.identity.plugin_version,
        "pluginspec_sha256": grant.pluginspec_sha256,
        "capability": capability,
        "operation": operation,
        "arguments": arguments,
    }
    return json.dumps(document, separators=(",", ":")).encode()


async def _broker_latencies(grant, registry, *, reads: int, read_interval: float):
    broker = CapabilityBroker(
        grant,
        registry,
        telemetry_emitter=lambda *args, **kwargs: True,
    )
    cycle_id = str(uuid4())
    durations: dict[str, list[float]] = {"sensor:dht22.read": [], "actuator:led.set": []}

    async def _call(capability: str, operation: str, arguments: dict) -> None:
        sequence = await broker.expected_sequence()
        raw = _raw_request(grant, sequence, capability, operation, arguments)
        started = time.perf_counter_ns()
        response = json.loads(await broker.handle_bytes(raw, cycle_id=cycle_id))
        durations[f"{capability}.{operation}"].append(
            (time.perf_counter_ns() - started) / 1_000_000
        )
        if response["status"] != "ok":
            raise RuntimeError(f"benchmark request rejected: {response['code']}")

    read_failures = 0
    for index in range(reads):
        try:
            await _call("sensor:dht22", "read", {})
        except RuntimeError:
            read_failures += 1
            await asyncio.sleep(read_interval)
            continue
        await _call("actuator:led", "set", {"on": True})
        await asyncio.sleep(read_interval)
        await _call("actuator:led", "set", {"on": False})
        await asyncio.sleep(read_interval)
    return durations, read_failures


async def _run(args) -> int:
    spec, binding = _load_contracts(args.threshold)
    if args.threshold is not None:
        print(
            f"[bench] limiar de decisao sobrescrito para {args.threshold}C "
            "(nao e evidencia do estudo)",
            file=sys.stderr,
        )
    result: dict = {
        "benchmark": "nexus-physical-adapters-bench-v2",
        "environment_label": args.environment_label,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "sensor": args.sensor,
        "resource_usage": {},
    }
    resources = result["resource_usage"]

    fake_dht = FakeDht22Adapter()
    fake_led = FakeLedAdapter()
    with ResourceSampler(args.sample_interval) as sampler:
        fake_dht_durations, _ = await _invoke_latencies(
            fake_dht, "read", {}, samples=args.fake_samples, interval=0
        )
        fake_led_durations, _ = await _invoke_latencies(
            fake_led, "set", {"on": True}, samples=args.fake_samples, interval=0
        )
    resources["fake_adapters"] = sampler.summary()
    result["fake_adapter_latency_ms"] = {
        "sensor:dht22.read": _summary(fake_dht_durations),
        "actuator:led.set": _summary(fake_led_durations),
    }
    if args.fake_only:
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
        return 0

    min_interval = MIN_READ_INTERVAL_SECONDS[args.sensor]
    write, cleanup = make_led_writer(args.led_pin)
    read, read_stats = make_dht_reader(
        args.sensor,
        pin=args.dht_pin,
        retries=args.dht_retries,
        interval_seconds=min_interval,
        iio_device=args.iio_device,
    )
    try:
        physical_dht = PhysicalDht22Adapter(
            read,
            provider_binding_id=binding.providers["temperature_sensor"].provider_binding_id,
        )
        physical_led = PhysicalLedAdapter(
            write,
            provider_binding_id=binding.providers["status_led"].provider_binding_id,
        )
        try:
            read()
            await asyncio.sleep(min_interval)
        except RuntimeError:
            pass
        with ResourceSampler(args.sample_interval) as sampler:
            dht_durations, dht_failures = await _invoke_latencies(
                physical_dht,
                "read",
                {},
                samples=args.dht_samples,
                interval=args.dht_interval,
                tolerate_failures=True,
            )
            led_durations, _ = await _invoke_latencies(
                physical_led, "set", {"on": True}, samples=args.led_samples, interval=0
            )
        resources["physical_adapters"] = sampler.summary()
        result["physical_adapter_latency_ms"] = {
            "sensor:dht22.read": _summary(dht_durations),
            "actuator:led.set": _summary(led_durations),
        }
        result["physical_sensor_read_failures"] = dht_failures
        result["physical_sensor_read_stats"] = dict(read_stats)

        grant = create_active_grant(
            package_id="thermal-guardian-benchmark",
            package_version="0.1.0",
            package_sha256="0" * 64,
            plugin_spec=spec,
            provider_binding=binding,
        )
        registry = ProviderRegistry()
        registry.register(PhysicalDht22Adapter(
            read,
            provider_binding_id=binding.providers["temperature_sensor"].provider_binding_id,
        ))
        registry.register(PhysicalLedAdapter(
            write,
            provider_binding_id=binding.providers["status_led"].provider_binding_id,
        ))
        with ResourceSampler(args.sample_interval) as sampler:
            broker_durations, broker_read_failures = await _broker_latencies(
                grant, registry, reads=args.broker_reads, read_interval=args.broker_interval
            )
        resources["physical_broker"] = sampler.summary()
        result["physical_broker_request_latency_ms"] = {
            key: _summary(values) for key, values in broker_durations.items()
        }
        result["physical_broker_read_failures"] = broker_read_failures
    finally:
        cleanup()

    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Fake vs physical adapter latency benchmark")
    parser.add_argument(
        "--sensor",
        choices=SENSORS,
        default="dht11",
        help="dht22 = study sensor via kernel IIO driver; dht11 = bench stand-in (default)",
    )
    parser.add_argument("--iio-device", type=Path, default=None)
    parser.add_argument("--dht-pin", type=int, default=4)
    parser.add_argument("--led-pin", type=int, default=17)
    parser.add_argument("--dht-samples", type=int, default=8)
    parser.add_argument(
        "--dht-interval",
        type=float,
        default=None,
        help="seconds between sensor samples (default: 1.2 for dht11, 2.2 for dht22)",
    )
    parser.add_argument("--dht-retries", type=int, default=3)
    parser.add_argument("--led-samples", type=int, default=20)
    parser.add_argument("--fake-samples", type=int, default=200)
    parser.add_argument("--broker-reads", type=int, default=5)
    parser.add_argument(
        "--broker-interval",
        type=float,
        default=None,
        help="seconds between broker requests (default: the sensor minimum read interval)",
    )
    parser.add_argument("--sample-interval", type=float, default=0.05)
    parser.add_argument("--fake-only", action="store_true")
    parser.add_argument(
        "--threshold",
        type=int,
        default=20,
        help="bench override for the tracked decision threshold (default 20 so the actuation path runs at ambient)",
    )
    parser.add_argument("--environment-label", default="raspberry-pi-bench")
    args = parser.parse_args()
    if not 1 <= args.broker_reads <= 5:
        parser.error("--broker-reads must be between 1 and 5 (3 requests per read, 16 per cycle)")
    min_interval = MIN_READ_INTERVAL_SECONDS[args.sensor]
    if args.dht_interval is None:
        args.dht_interval = round(min_interval + 0.1, 3)
    if args.broker_interval is None:
        args.broker_interval = min_interval
    return asyncio.run(_run(args))


if __name__ == "__main__":
    raise SystemExit(main())
