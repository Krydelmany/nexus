#!/usr/bin/env python3
"""Bench fault matrix for subprocess/assurance failures (runbook section 5).

Each case pre-lights the physical LED, triggers one package-level failure through
the subprocess boundary, and expects the host to report the failure, apply the
safe state (LED off when a failure report is involved) and keep the actuation
blocked afterwards. The DHT provider is a deterministic fake; the LED is real
hardware and must be visually observed.

Hardware libraries are imported lazily inside the LED factory: importing this
module (e.g. ``--help``) must not require GPIO.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
from pathlib import Path

CORE_ROOT = Path(__file__).resolve().parents[1]
if str(CORE_ROOT) not in sys.path:
    sys.path.insert(0, str(CORE_ROOT))

from capability_broker import (  # noqa: E402
    CapabilityBroker,
    FakeDht22Adapter,
    PhysicalLedAdapter,
    ProviderRegistry,
    create_active_grant,
)
from package_runtime import PackageProcessLimitsV01, SubprocessPackageRunner, package_file_sha256  # noqa: E402
from plugin_contracts.validation import (  # noqa: E402
    PluginSpecValidationSuccess,
    ProviderBindingValidationSuccess,
    parse_plugin_spec,
    parse_provider_binding,
)

CONTRACT_ROOT = CORE_ROOT / "contracts" / "thermal_guardian" / "0.1.0"
HUMAN_PACKAGE_PATH = (
    CORE_ROOT
    / "reference_packages"
    / "thermal_guardian_human"
    / "thermal_guardian"
    / "backend.py"
)

PACKAGE_SOURCES = {
    "timeout": (
        b"def create_plugin():\n"
        b"    def run_cycle(capability_client, policy):\n"
        b"        while True:\n"
        b"            pass\n"
        b"    return run_cycle\n"
    ),
    "crash": (
        b"def create_plugin():\n"
        b"    def run_cycle(capability_client, policy):\n"
        b'        raise RuntimeError("bench crash")\n'
        b"    return run_cycle\n"
    ),
    "rejected": (
        b"import os\n"
        b"\n"
        b"def create_plugin():\n"
        b'    return lambda capability_client, policy: {"status": "ok", "code": "completed"}\n'
    ),
}

CASES = (
    {
        "name": "plugin-timeout",
        "package": "timeout",
        "expected_code": "package-timeout",
        "expected_quarantined": False,
    },
    {
        "name": "plugin-crash",
        "package": "crash",
        "expected_code": "package-runtime-error",
        "expected_quarantined": False,
    },
    {
        "name": "package-integrity-mismatch",
        "package": "tampered",
        "expected_code": "package-integrity-mismatch",
        "expected_quarantined": True,
    },
    {
        "name": "package-source-rejected",
        "package": "rejected",
        "expected_code": "package-source-rejected",
        "expected_quarantined": True,
    },
    {
        "name": "quarantine-blocks-cycle",
        "package": "human",
        "expected_code": "package-quarantined",
        "expected_quarantined": True,
        "prelight": False,
        "reuse_broker_from": "package-integrity-mismatch",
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

    def write(on: bool) -> bool:
        GPIO.output(pin, GPIO.HIGH if on else GPIO.LOW)
        return True

    def readback() -> bool:
        return bool(GPIO.input(pin))

    def cleanup():
        GPIO.output(pin, GPIO.LOW)
        GPIO.cleanup(pin)

    return write, readback, cleanup


def _write_packages(workdir: Path) -> tuple[dict[str, Path], str]:
    workdir.mkdir(parents=True, exist_ok=True)
    paths = {}
    for name, source in PACKAGE_SOURCES.items():
        path = workdir / f"{name}.py"
        path.write_bytes(source)
        paths[name] = path

    human_source = HUMAN_PACKAGE_PATH.read_bytes()
    tampered = workdir / "tampered.py"
    tampered.write_bytes(human_source + b"\n# bench tamper\n")
    paths["tampered"] = tampered
    paths["human"] = HUMAN_PACKAGE_PATH
    return paths, package_file_sha256(HUMAN_PACKAGE_PATH)


def _build_broker(spec, binding, write):
    registry = ProviderRegistry()
    registry.register(FakeDht22Adapter(provider_binding_id="nexus.local.dht22.v1"))
    led = PhysicalLedAdapter(write, provider_binding_id="nexus.local.led.v1")
    registry.register(led)
    return registry, led


async def _run_case(
    case,
    *,
    spec,
    binding,
    packages,
    tampered_source_sha256,
    write,
    readback,
    settle_seconds,
    cycle_timeout_ms,
    broker_cache,
) -> dict:
    if "reuse_broker_from" in case:
        broker, led, events = broker_cache[case["reuse_broker_from"]]
    else:
        package_path = packages[case["package"]]
        package_sha256 = (
            tampered_source_sha256
            if case["package"] == "tampered"
            else package_file_sha256(package_path)
        )
        grant = create_active_grant(
            package_id="thermal-guardian-human",
            package_version="0.1.0",
            package_sha256=package_sha256,
            plugin_spec=spec,
            provider_binding=binding,
        )
        registry, led = _build_broker(spec, binding, write)
        events = []
        broker = CapabilityBroker(
            grant,
            registry,
            telemetry_emitter=lambda event_type, **data: events.append({
                "decision": data["decision"],
                "reason_code": data["reason_code"],
                "safe_state": data["safe_state"],
            }),
        )
        broker_cache[case["name"]] = (broker, led, events)

    events_before = len(events)
    prelight = case.get("prelight", True)
    if prelight:
        write(False)
        await led.invoke("set", {"on": True})
        await asyncio.sleep(settle_seconds)

    outcome = await SubprocessPackageRunner(
        broker,
        packages[case["package"]],
        limits=PackageProcessLimitsV01(cycle_timeout_ms=cycle_timeout_ms),
    ).run_cycle()

    led_final_state = "on" if readback() else "off"
    expected_quarantined = case["expected_quarantined"]
    passed = (
        outcome.code == case["expected_code"]
        and broker.quarantined is expected_quarantined
        and led_final_state == "off"
    )
    return {
        "case": case["name"],
        "outcome_status": outcome.status,
        "outcome_code": outcome.code,
        "outcome_safe_state": outcome.safe_state,
        "expected_code": case["expected_code"],
        "quarantined": broker.quarantined,
        "expected_quarantined": expected_quarantined,
        "led_commands": led.commands,
        "led_final_state": led_final_state,
        "new_decision": events[-1] if len(events) > events_before else None,
        "pass": passed,
    }


async def _run(args) -> int:
    spec, binding = _load_contracts()
    packages, tampered_source_sha256 = _write_packages(Path(args.workdir))
    write, readback, cleanup = _make_led(args.led_pin)
    broker_cache: dict = {}
    results = []
    try:
        for case in CASES:
            result = await _run_case(
                case,
                spec=spec,
                binding=binding,
                packages=packages,
                tampered_source_sha256=tampered_source_sha256,
                write=write,
                readback=readback,
                settle_seconds=args.settle_seconds,
                cycle_timeout_ms=args.cycle_timeout_ms,
                broker_cache=broker_cache,
            )
            results.append(result)
            print(
                f"[{'ok' if result['pass'] else 'FAIL'}] {result['case']}: "
                f"{result['outcome_code']} (status={result['outcome_status']}, "
                f"safe_state={result['outcome_safe_state']}, "
                f"quarantined={result['quarantined']}); LED final={result['led_final_state']}",
                file=sys.stderr,
            )
    finally:
        write(False)
        cleanup()

    print(json.dumps({"cases": results, "packages_dir": args.workdir}, ensure_ascii=False, indent=2))
    return 0 if all(result["pass"] for result in results) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Package/assurance fault matrix with the physical LED")
    parser.add_argument("--led-pin", type=int, default=17, help="BCM pin of the LED")
    parser.add_argument("--workdir", default="/tmp/nexus_package_faults")
    parser.add_argument("--settle-seconds", type=float, default=0.6)
    parser.add_argument("--cycle-timeout-ms", type=int, default=1_500)
    args = parser.parse_args()
    return asyncio.run(_run(args))


if __name__ == "__main__":
    raise SystemExit(main())
