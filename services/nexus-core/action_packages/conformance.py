"""Conformance suite for action packages: the requirement as runnable scenarios.

Each scenario runs the package in the real ``ActionHost`` (same subprocess,
source policy and limits as production) against a ``FakeLed`` and a fake clock
the suite advances by hand. A step either presses an action, advances time (and
lets the host deliver the wake-up it owes) or checks what the host observed.

Failures are reported as facts only (scenario, step, field, expected, actual).
That is what a generator may see when asked to repair a candidate: never the
human package, never the suite's own source.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .host import ActionHost, FakeLed
from .spec import ActionSpecV01


CONTRACTS_ROOT = Path(__file__).resolve().with_name("contracts")
MAX_REPORTED_FAILURES = 16


@dataclass
class _Clock:
    now: float = 0.0

    def __call__(self) -> float:
        return self.now


def load_suite(plugin_id: str) -> dict[str, Any]:
    return json.loads((CONTRACTS_ROOT / plugin_id / "conformance.json").read_text(encoding="utf-8"))


def _observed(host: ActionHost) -> dict[str, Any]:
    return {
        "led_on": host.led_on,
        "fault": host.fault,
        "idle": host.seconds_until_wake() is None,
        "state": dict(host.state),
    }


def _differences(expect: dict[str, Any], observed: dict[str, Any]) -> list[dict[str, Any]]:
    # Every check also requires that the host did not stop the plugin.
    wanted = {"fault": None, **{key: value for key, value in expect.items() if key != "state"}}
    found = [
        {"field": key, "expected": value, "actual": observed[key]}
        for key, value in wanted.items()
        if observed[key] != value
    ]
    for name, value in expect.get("state", {}).items():
        actual = observed["state"].get(name)
        if actual != value:
            found.append({"field": f"state.{name}", "expected": value, "actual": actual})
    return found


async def _run_scenario(spec: ActionSpecV01, source: bytes, scenario: dict[str, Any]) -> dict[str, Any]:
    clock = _Clock()
    host = ActionHost(spec, source, hashlib.sha256(source).hexdigest(), FakeLed(), clock=clock)
    for index, step in enumerate(scenario["steps"]):
        if "press" in step:
            result = await host.dispatch_action(step["press"], step.get("params", {}))
            if result.get("code") is not None:
                # A host-side refusal (rate limit, params) is a suite bug, not the plugin's.
                return {"scenario_id": scenario["scenario_id"], "status": "error", "step": index,
                        "code": result["code"]}
        elif "advance_ms" in step:
            clock.now += step["advance_ms"] / 1_000
            await host.wake_if_due()
        elif "expect" in step:
            differences = _differences(step["expect"], _observed(host))
            if differences:
                return {
                    "scenario_id": scenario["scenario_id"],
                    "status": "failed",
                    "step": index,
                    "after": _describe_prefix(scenario["steps"][:index]),
                    "differences": differences,
                }
    return {"scenario_id": scenario["scenario_id"], "status": "passed"}


def _describe_prefix(steps: list[dict[str, Any]]) -> list[str]:
    """The steps before a failed check, in words the generator can act on."""
    described = []
    for step in steps:
        if "press" in step:
            params = step.get("params") or {}
            described.append(f"press {step['press']}" + (f" {json.dumps(params)}" if params else ""))
        elif "advance_ms" in step:
            described.append(f"advance {step['advance_ms']} ms")
    return described


async def run_conformance(spec: ActionSpecV01, source: bytes, suite: dict[str, Any]) -> dict[str, Any]:
    results = [await _run_scenario(spec, source, scenario) for scenario in suite["scenarios"]]
    failed = [item for item in results if item["status"] != "passed"]
    return {
        "suite_version": suite["suite_version"],
        "status": "passed" if not failed else "failed",
        "summary": {"total": len(results), "passed": len(results) - len(failed), "failed": len(failed)},
        "scenarios": [{"scenario_id": item["scenario_id"], "status": item["status"]} for item in results],
        "failures": failed[:MAX_REPORTED_FAILURES],
    }
