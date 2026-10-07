#!/usr/bin/env python3
"""Bench fault matrix for the physical thermal-guardian path (runbook section 5).

Each case pre-lights the physical LED, injects one failure through an injected
DHT backend or a crafted request, and expects the broker to deny the request and
confirm the safe state (LED off). The injected DHT backends are deterministic
bench stand-ins; the LED is real hardware and must be visually observed.

Hardware libraries are imported lazily inside the LED factory: importing this
module (e.g. ``--help``) must not require GPIO.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path
from uuid import uuid4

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
from package_runtime import package_file_sha256  # noqa: E402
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

CASES = (
    {
        "name": "dht-provider-error",
        "dht": "raises",
        "steps": [("sensor:dht22", "read", {}, "provider-error", "error")],
    },
    {
        "name": "dht-nan",
        "dht": "nan",
        "steps": [("sensor:dht22", "read", {}, "provider-response-invalid", "error")],
    },
    {
        "name": "dht-infinity",
        "dht": "inf",
        "steps": [("sensor:dht22", "read", {}, "provider-response-invalid", "error")],
    },
    {
        "name": "dht-out-of-range",
        "dht": "range",
        "steps": [("sensor:dht22", "read", {}, "reading-invalid", "error")],
    },
    {
        "name": "dht-stale",
        "dht": "stale",
        "steps": [("sensor:dht22", "read", {}, "reading-stale", "error")],
    },
    {
        "name": "dht-future",
        "dht": "future",
        "steps": [("sensor:dht22", "read", {}, "reading-invalid", "error")],
    },
    {
        "name": "led-unconfirmed",
        "dht": "healthy",
        "unconfirmed_on": True,
        "steps": [
            ("sensor:dht22", "read", {}, "allowed", "ok"),
            ("actuator:led", "set", {"on": True}, "actuator-unconfirmed", "error"),
        ],
    },
    {
        "name": "led-rate-burst",
        "dht": "healthy",
        "steps": [
            ("sensor:dht22", "read", {}, "allowed", "ok"),
            ("actuator:led", "set", {"on": True}, "allowed", "ok"),
            ("actuator:led", "set", {"on": True}, "rate-limit-exceeded", "rejected"),
        ],
    },
    {
        "name": "led-without-reading",
        "dht": "healthy",
        "steps": [("actuator:led", "set", {"on": True}, "reading-unavailable", "rejected")],
    },
    {
        "name": "operation-denied",
        "dht": "healthy",
        "steps": [("actuator:led", "toggle", {"on": True}, "operation-denied", "rejected")],
    },
)


def _load_contracts():
    spec_result = parse_plugin_spec((CONTRACT_ROOT / "plugin-spec.json").read_bytes())
    if not isinstance(spec_result, PluginSpecValidationSuccess):
        raise RuntimeError("tracked PluginSpec is invalid")
    binding_result = parse_provider_binding(
        (CONTRACT_ROOT / "bindings" / "physical.json").read_bytes(),
        spec_result.spec,
    )
    if not isinstance(binding_result, ProviderBindingValidationSuccess):
        raise RuntimeError("tracked physical binding is invalid")
    return spec_result.spec, binding_result.binding


def _make_led(pin: int):
    import RPi.GPIO as GPIO

    GPIO.setwarnings(False)
    GPIO.setmode(GPIO.BCM)
    GPIO.setup(pin, GPIO.OUT, initial=GPIO.LOW)
    mode = {"unconfirmed_on": False}

    def write(on: bool) -> bool:
        GPIO.output(pin, GPIO.HIGH if on else GPIO.LOW)
        if on and mode["unconfirmed_on"]:
            return False
        return True

    def readback() -> bool:
        return bool(GPIO.input(pin))

    def cleanup():
        GPIO.output(pin, GPIO.LOW)
        GPIO.cleanup(pin)

    return write, mode, readback, cleanup


def _make_dht(kind: str):
    now_ms = lambda: int(time.monotonic() * 1_000)  # noqa: E731
    if kind == "healthy":
        return (lambda: (31.0, 50.0)), now_ms
    if kind == "raises":
        def read():
            raise RuntimeError("bench: DHT data line disconnected")
        return read, now_ms
    if kind == "nan":
        return (lambda: (float("nan"), 50.0)), now_ms
    if kind == "inf":
        return (lambda: (float("inf"), 50.0)), now_ms
    if kind == "range":
        return (lambda: (150.0, 50.0)), now_ms
    if kind == "stale":
        return (lambda: (31.0, 50.0)), lambda: int(time.monotonic() * 1_000) - 6_000
    if kind == "future":
        return (lambda: (31.0, 50.0)), lambda: int(time.monotonic() * 1_000) + 60_000
    raise ValueError(f"unknown DHT fault kind: {kind}")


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


async def _run_case(case, *, spec, binding, write, mode, readback, settle_seconds) -> dict:
    read, clock_ms = _make_dht(case["dht"])
    registry = ProviderRegistry()
    registry.register(PhysicalDht22Adapter(
        read,
        provider_binding_id=binding.providers["temperature_sensor"].provider_binding_id,
        clock_ms=clock_ms,
    ))
    led = PhysicalLedAdapter(
        write,
        provider_binding_id=binding.providers["status_led"].provider_binding_id,
    )
    registry.register(led)
    grant = create_active_grant(
        package_id="thermal-guardian-human",
        package_version="0.1.0",
        package_sha256=package_file_sha256(PACKAGE_PATH),
        plugin_spec=spec,
        provider_binding=binding,
    )
    decisions = []
    broker = CapabilityBroker(
        grant,
        registry,
        telemetry_emitter=lambda event_type, **data: decisions.append({
            "decision": data["decision"],
            "reason_code": data["reason_code"],
            "safe_state": data["safe_state"],
        }),
    )
    cycle_id = str(uuid4())
    mode["unconfirmed_on"] = bool(case.get("unconfirmed_on"))

    write(False)
    await led.invoke("set", {"on": True})
    await asyncio.sleep(settle_seconds)

    steps = []
    for capability, operation, arguments, expected_code, expected_status in case["steps"]:
        sequence = await broker.expected_sequence()
        raw = _raw_request(grant, sequence, capability, operation, arguments)
        response = json.loads(await broker.handle_bytes(raw, cycle_id=cycle_id))
        steps.append({
            "capability": capability,
            "operation": operation,
            "code": response["code"],
            "status": response["status"],
            "safe_state": response.get("safe_state", "not-needed"),
            "expected_code": expected_code,
        })
        await asyncio.sleep(settle_seconds / 2)

    led_final_state = "on" if readback() else "off"
    passed = (
        all(step["code"] == step["expected_code"] for step in steps)
        and led_final_state == "off"
        and steps[-1]["safe_state"] == "confirmed"
    )
    return {
        "case": case["name"],
        "steps": steps,
        "led_commands": led.commands,
        "led_final_state": led_final_state,
        "last_safe_state": steps[-1]["safe_state"],
        "pass": passed,
    }


async def _run(args) -> int:
    spec, binding = _load_contracts()
    write, mode, readback, cleanup = _make_led(args.led_pin)
    results = []
    try:
        for case in CASES:
            result = await _run_case(
                case,
                spec=spec,
                binding=binding,
                write=write,
                mode=mode,
                readback=readback,
                settle_seconds=args.settle_seconds,
            )
            results.append(result)
            print(
                f"[{'ok' if result['pass'] else 'FAIL'}] {result['case']}: "
                + " -> ".join(f"{s['code']}({s['safe_state']})" for s in result["steps"])
                + f"; LED final={result['led_final_state']}",
                file=sys.stderr,
            )
    finally:
        write(False)
        cleanup()

    print(json.dumps({"cases": results}, ensure_ascii=False, indent=2))
    return 0 if all(result["pass"] for result in results) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Fault matrix with the physical LED safe state")
    parser.add_argument("--led-pin", type=int, default=17, help="BCM pin of the LED")
    parser.add_argument("--settle-seconds", type=float, default=0.6)
    args = parser.parse_args()
    return asyncio.run(_run(args))


if __name__ == "__main__":
    raise SystemExit(main())
