#!/usr/bin/env python3
"""Run one manual thermal-guardian package cycle against local fake adapters."""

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
    FakeDht22Adapter,
    FakeLedAdapter,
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


def _load_contracts():
    spec_result = parse_plugin_spec((CONTRACT_ROOT / "plugin-spec.json").read_bytes())
    if not isinstance(spec_result, PluginSpecValidationSuccess):
        raise RuntimeError("tracked PluginSpec is invalid")
    binding_result = parse_provider_binding(
        (CONTRACT_ROOT / "bindings" / "fake.json").read_bytes(),
        spec_result.spec,
    )
    if not isinstance(binding_result, ProviderBindingValidationSuccess):
        raise RuntimeError("tracked fake binding is invalid")
    return spec_result.spec, binding_result.binding


async def _run(temperature: float, humidity: float) -> int:
    spec, binding = _load_contracts()
    package_sha256 = package_file_sha256(PACKAGE_PATH)
    grant = create_active_grant(
        package_id="thermal-guardian-human",
        package_version="0.1.0",
        package_sha256=package_sha256,
        plugin_spec=spec,
        provider_binding=binding,
    )
    observed_at_ms = int(time.monotonic() * 1_000)
    dht = FakeDht22Adapter([{
        "temperature": {"value": temperature, "unit": "Cel"},
        "humidity": {"value": humidity, "unit": "%RH"},
        "observed_at_monotonic_ms": observed_at_ms,
        "sequence": 1,
    }])
    led = FakeLedAdapter()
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
    outcome = await SubprocessPackageRunner(broker, PACKAGE_PATH).run_cycle()
    print(json.dumps({
        "outcome": outcome.model_dump(mode="json"),
        "fake_adapter_observation": {
            "dht_calls": dht.calls,
            "led_commands": led.commands,
        },
        "broker_decisions": decisions,
    }, ensure_ascii=False, indent=2))
    return 0 if outcome.status == "ok" else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--temperature", type=float, default=31.0)
    parser.add_argument("--humidity", type=float, default=55.0)
    args = parser.parse_args()
    return asyncio.run(_run(args.temperature, args.humidity))


if __name__ == "__main__":
    raise SystemExit(main())
