#!/usr/bin/env python3
"""Measure local capability-broker overhead with deterministic fake adapters."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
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
    BrokerLimitsV01,
    CapabilityBroker,
    FakeDht22Adapter,
    FakeLedAdapter,
    ProviderRegistry,
    create_active_grant,
)
from plugin_contracts.validation import (  # noqa: E402
    PluginSpecValidationSuccess,
    ProviderBindingValidationSuccess,
    parse_plugin_spec,
    parse_provider_binding,
)


CONTRACT_ROOT = CORE_ROOT / "contracts" / "thermal_guardian" / "0.1.0"


class _VirtualClock:
    def __init__(self):
        self.seconds = 1_000.0

    def __call__(self) -> float:
        return self.seconds

    def advance_for_next_read(self) -> None:
        self.seconds += 2.0


def _percentile(values: list[float], percentile: float) -> float:
    ordered = sorted(values)
    index = max(0, math.ceil(percentile * len(ordered)) - 1)
    return ordered[index]


def _request(grant, sequence: int) -> bytes:
    return json.dumps(
        {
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
            "capability": "sensor:dht22",
            "operation": "read",
            "arguments": {},
        },
        separators=(",", ":"),
    ).encode()


async def _run(iterations: int, warmup: int, environment_label: str) -> dict:
    spec_result = parse_plugin_spec((CONTRACT_ROOT / "plugin-spec.json").read_bytes())
    if not isinstance(spec_result, PluginSpecValidationSuccess):
        raise RuntimeError("tracked PluginSpec is invalid")
    binding_result = parse_provider_binding(
        (CONTRACT_ROOT / "bindings" / "fake.json").read_bytes(),
        spec_result.spec,
    )
    if not isinstance(binding_result, ProviderBindingValidationSuccess):
        raise RuntimeError("tracked fake provider binding is invalid")
    grant = create_active_grant(
        package_id="thermal-guardian-benchmark",
        package_version="0.1.0",
        package_sha256=hashlib.sha256(b"capability-broker-benchmark").hexdigest(),
        plugin_spec=spec_result.spec,
        provider_binding=binding_result.binding,
    )
    clock = _VirtualClock()
    registry = ProviderRegistry()
    registry.register(FakeDht22Adapter(clock=clock))
    registry.register(FakeLedAdapter())
    broker = CapabilityBroker(
        grant,
        registry,
        limits=BrokerLimitsV01(
            max_requests_per_cycle=1_024,
            max_replay_entries=65_536,
            max_total_requests=65_536,
        ),
        clock=clock,
        telemetry_emitter=lambda *args, **kwargs: True,
    )
    durations_ms: list[float] = []
    total = warmup + iterations
    cycle_id = str(uuid4())
    for index in range(total):
        if index and index % 1_024 == 0:
            cycle_id = str(uuid4())
        clock.advance_for_next_read()
        started = time.perf_counter_ns()
        response = await broker.handle_bytes(_request(grant, index + 1), cycle_id=cycle_id)
        elapsed_ms = (time.perf_counter_ns() - started) / 1_000_000
        if json.loads(response)["status"] != "ok":
            raise RuntimeError("benchmark request was unexpectedly rejected")
        if index >= warmup:
            durations_ms.append(elapsed_ms)
    return {
        "benchmark": "nexus-capability-broker-local-fake-v1",
        "environment_label": environment_label,
        "iterations": iterations,
        "warmup": warmup,
        "protocol_version": "0.1.0",
        "python": platform.python_version(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "latency_ms": {
            "mean": round(statistics.fmean(durations_ms), 6),
            "p50": round(_percentile(durations_ms, 0.50), 6),
            "p95": round(_percentile(durations_ms, 0.95), 6),
            "p99": round(_percentile(durations_ms, 0.99), 6),
            "max": round(max(durations_ms), 6),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--iterations", type=int, default=1_000)
    parser.add_argument("--warmup", type=int, default=100)
    parser.add_argument("--environment-label", default="local-development")
    args = parser.parse_args()
    if not 1 <= args.iterations <= 60_000:
        parser.error("--iterations must be between 1 and 60000")
    if not 0 <= args.warmup <= 5_000:
        parser.error("--warmup must be between 0 and 5000")
    if args.iterations + args.warmup > 65_536:
        parser.error("iterations plus warmup must not exceed the broker session budget")
    result = asyncio.run(_run(args.iterations, args.warmup, args.environment_label))
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
