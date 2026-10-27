"""Conformance suite for action packages: the requirement as runnable scenarios.

Each scenario runs the package in the real ``ActionHost`` (same subprocess,
source policy and limits as production) against a ``FakeLed`` and a fake clock
the suite advances by hand. A step either presses an action, sends a host signal
(``{"signal": "media", "status": "paused"}``), advances time (and lets the host
deliver the wake-up it owes) or checks what the host observed.

Failures are reported as facts only (scenario, step, field, expected, actual).
That is what a generator may see when asked to repair a candidate: never the
human package, never the suite's own source.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .host import ActionHost, FakeLed
from .spec import ActionSpecV01


# Contracts shipped with Nexus. Contracts a person approved from an LLM proposal
# live under the host-owned root (``<root>/contracts/<plugin_id>/``, never versioned).
CONTRACTS_ROOT = Path(__file__).resolve().with_name("contracts")
APPROVED_CONTRACTS_DIR = "contracts"
CONTRACT_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
MAX_REPORTED_FAILURES = 16


@dataclass
class _Clock:
    now: float = 0.0

    def __call__(self) -> float:
        return self.now


def find_contract(plugin_id: str, store_root: Path | None = None) -> Path | None:
    """The folder of a contract: shipped with Nexus first, then approved by a person."""
    if not CONTRACT_ID.match(plugin_id):
        return None
    shipped = CONTRACTS_ROOT / plugin_id
    if (shipped / "plugin-spec.json").is_file():
        return shipped
    if store_root is not None:
        approved = Path(store_root) / APPROVED_CONTRACTS_DIR / plugin_id
        if (approved / "approval.json").is_file() and (approved / "plugin-spec.json").is_file():
            return approved
    return None


def contract_folders(store_root: Path | None = None) -> list[Path]:
    """Every contract, shipped ones first; an approved one never shadows a shipped one."""
    folders = [path for path in sorted(CONTRACTS_ROOT.iterdir()) if (path / "plugin-spec.json").is_file()]
    approved_root = Path(store_root) / APPROVED_CONTRACTS_DIR if store_root is not None else None
    if approved_root is not None and approved_root.is_dir():
        folders += [
            path for path in sorted(approved_root.iterdir())
            if find_contract(path.name, store_root) == path
        ]
    return folders


def load_suite(plugin_id: str, contract: Path | None = None) -> dict[str, Any]:
    folder = contract or CONTRACTS_ROOT / plugin_id
    return json.loads((folder / "conformance.json").read_text(encoding="utf-8"))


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
        if "press" in step or "signal" in step:
            if "press" in step:
                result = await host.dispatch_action(step["press"], step.get("params", {}))
            else:
                result = await host.dispatch_event(step["signal"], step["status"])
            if result.get("code") is not None:
                # A host-side refusal (rate limit, params, unknown signal) is a suite bug, not the plugin's.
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
        elif "signal" in step:
            described.append(f"{step['signal']} {step['status']}")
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
