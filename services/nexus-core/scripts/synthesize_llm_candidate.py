#!/usr/bin/env python3
"""Synthesize the LLM candidate (L) of thermal-guardian@0.1.0 (issue #27).

Follows ``docs/experiments/llm-candidate-procedure.md``: one creation call, at most two
repairs, each repair driven only by structured facts from the host (source-policy
violations and assurance-oracle differences). The generator never sees the human
package, the assurance suite file or the drift operators. Every attempt is written to
``<out-dir>/attempt-N/`` with the raw response and hashes, and ``provenance.json``
records model, prompt, parameters, tokens and latency.

The script never approves or freezes anything: an eligible candidate stops at
``awaiting-human-review``. Freezing means a person copies the reviewed bytes to
``reference_packages/thermal_guardian_llm/thermal_guardian/backend.py``.

The assurance runner only executes packages on Linux, so the full loop runs on the Pi
(or any Linux host). Elsewhere the run stops after the first static check with
``evaluation-unavailable``.

Calls a real LLM (OpenCode Go by default): run only when deliberately producing L.

    OPENCODE_GO_API_KEY=... python scripts/synthesize_llm_candidate.py \
        --out-dir reference_packages/thermal_guardian_llm/runs/2026-10-18
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
import subprocess
import sys
import time
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from pathlib import Path

CORE_ROOT = Path(__file__).resolve().parents[1]
if str(CORE_ROOT) not in sys.path:
    sys.path.insert(0, str(CORE_ROOT))

from package_runtime.source_policy import validate_package_source  # noqa: E402

PROMPT_VERSION = "llm-candidate-1.0.0"
CONTRACT_ROOT = CORE_ROOT / "contracts" / "thermal_guardian" / "0.1.0"
PACKAGE_ID = "thermal-guardian-llm"
MAX_REPAIRS = 2
MAX_DIAGNOSTIC_SCENARIOS = 16

SYSTEM_PROMPT = """\
You implement the backend of a Nexus plugin package. The host executes the file in an
isolated subprocess and talks to hardware only through a capability broker.

Reply with exactly one fenced ```python block containing the complete file.

Package source rules (enforced by an AST policy; any violation rejects the file):
- Top level may contain only a module docstring, `def` and `class` statements.
  No imports and no top-level assignments or expressions.
- The only builtins available are Exception, RuntimeError and ValueError. No other
  builtin functions exist (no len, isinstance, float, int, str, abs, min, max, range,
  print, dict(), list()). Use literals, comparisons, `in`, `and`/`or`/`not`, dict
  indexing and the `.get` method.
- Forbidden: any name or attribute starting with an underscore; getattr, setattr,
  delattr, eval, exec, compile, open, type, vars, dir, globals, locals, super, input,
  help, breakpoint, memoryview; lambda, with, async/await, yield, global, nonlocal;
  decorators, default argument values, type annotations; str.format/format_map.
- At most 300 lines.
- The entry point is `create_plugin()`, returning a callable
  `run_cycle(capability_client, policy)` that runs one control cycle.

Host interface:
- `policy` is a read-only mapping: {"temperature_threshold": <int, degrees Celsius>,
  "comparison": "gte"}.
- `capability_client.call(capability, operation, arguments)` sends one request to the
  broker and returns its response as a dict. The grant allows exactly two requests:
  ("sensor:dht22", "read", {}) and ("actuator:led", "set", {"on": <bool>}).
- Broker response fields: "status" ("ok" | "rejected" | "error"), "decision"
  ("allowed" | "denied"), "code" (identifier string), "message", "result" (object or
  null) and "safe_state" ("not-needed" | "confirmed" | "failed"). When "status" is not
  "ok" the broker has already driven the LED to its safe state (off) and reports the
  outcome of that attempt in "safe_state". The broker validates every reading against
  the physical policy before returning it.
- sensor:dht22 read result: {"temperature": {"value": <number>, "unit": "Cel"},
  "humidity": {"value": <number>, "unit": "%RH"}, "observed_at_monotonic_ms": <int>,
  "sequence": <int>}.
- actuator:led set result: {"on": <bool>, "confirmed": <bool>}.

Cycle result (the dict returned by run_cycle):
- "status": "ok" when the cycle completed, "degraded" when a capability call failed.
- "code": "completed" on success; on failure, the "code" of the failing broker
  response, unchanged.
- "safe_state": "not-needed" on success; on failure, the "safe_state" of the failing
  broker response, unchanged.
- "state": an object with exactly these keys:
  "temperature": the reading's temperature object, or null when not available;
  "humidity": the reading's humidity object, or null when not available;
  "freshness": "fresh" | "stale" | "missing" (whether a valid reading backs the state);
  "decision": "led_on" | "led_off" | "blocked";
  "actuator_state": "on" | "off" | "unknown" (what the host can vouch for);
  "version": "0.1.0".
"""

REQUIREMENT = """\
Requirement (thermal-guardian 0.1.0): read the DHT22 once per cycle. If the
temperature is greater than or equal to the policy threshold, turn the status LED on;
otherwise turn it off. Report the reading and the decision in the state. If any
capability call fails, stop the cycle without further requests and report a degraded
result; never claim an actuator state the host did not confirm.

The canonical PluginSpec of this plugin (contract, do not modify) follows.
"""


def build_creation_message() -> str:
    spec = (CONTRACT_ROOT / "plugin-spec.json").read_text(encoding="utf-8")
    return f"{REQUIREMENT}\n```json\n{spec}\n```"


def extract_python(text: str | None) -> str | None:
    if not text:
        return None
    blocks = re.findall(r"```python[^\n]*\n(.*?)```", text, re.S)
    return blocks[-1] if blocks else None


def sha256(data: bytes | str) -> str:
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return hashlib.sha256(raw).hexdigest()


def assurance_facts(response: dict) -> dict:
    """Facts only: what the host observed versus what the oracle expected."""
    if response.get("status") in {"passed", "failed"}:
        # run_assurance_suite.py nests the evidence under "manifest".
        evidence = response.get("manifest") or {}
        failed = [item for item in evidence.get("scenarios", []) if item.get("status") == "failed"]
        return {
            "status": response["status"],
            "summary": evidence.get("summary"),
            "failed_scenarios": [
                {
                    "scenario_id": item["scenario_id"],
                    "family": item["family"],
                    "differences": [
                        {key: diff[key] for key in ("field", "expected", "actual")}
                        for diff in item.get("differences", [])
                    ],
                }
                for item in failed[:MAX_DIAGNOSTIC_SCENARIOS]
            ],
            "omitted_failed_scenarios": max(0, len(failed) - MAX_DIAGNOSTIC_SCENARIOS),
        }
    return {"status": response.get("status", "error"), "code": response.get("code")}


def run_assurance(backend: Path, condition: str, metrics_output: Path) -> dict:
    completed = subprocess.run(
        [
            sys.executable,
            str(CORE_ROOT / "scripts" / "run_assurance_suite.py"),
            "--condition", condition,
            "--package", str(backend),
            "--package-id", PACKAGE_ID,
            "--metrics-output", str(metrics_output),
        ],
        cwd=CORE_ROOT,
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    lines = completed.stdout.strip().splitlines()
    try:
        return json.loads(lines[-1])
    except (IndexError, ValueError):
        return {"status": "error", "code": "assurance-output-unreadable"}


Evaluator = Callable[[Path], dict]


def default_evaluator(metrics_output: Path) -> Evaluator | None:
    if not sys.platform.startswith("linux"):
        return None

    def evaluate(backend: Path) -> dict:
        return {condition: run_assurance(backend, condition, metrics_output) for condition in ("B1", "B2")}

    return evaluate


def repair_message(diagnostic: dict) -> str:
    return (
        "The host rejected the previous file. Diagnostic facts from the host follow. "
        "Reply with the complete corrected file in one ```python block.\n"
        f"```json\n{json.dumps(diagnostic, ensure_ascii=False, indent=2)}\n```"
    )


async def synthesize(
    generate: Callable[[list[dict]], Awaitable[object]],
    out_dir: Path,
    evaluate: Evaluator | None,
    *,
    max_repairs: int = MAX_REPAIRS,
    params: dict,
    provider_label: str,
) -> dict:
    out_dir.mkdir(parents=True, exist_ok=False)
    messages = [{"role": "user", "content": build_creation_message()}]
    provenance = {
        "procedure": "docs/experiments/llm-candidate-procedure.md",
        "prompt_version": PROMPT_VERSION,
        "system_prompt_sha256": sha256(SYSTEM_PROMPT),
        "provider": provider_label,
        "params": params,
        "package_id": PACKAGE_ID,
        "contract": "thermal-guardian@0.1.0",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "attempts": [],
        "human_interventions": [],
        "cost": None,
        "status": None,
    }
    status = "rejected-budget-exhausted"
    for index in range(max_repairs + 1):
        attempt_dir = out_dir / f"attempt-{index}"
        backend = attempt_dir / "thermal_guardian" / "backend.py"
        backend.parent.mkdir(parents=True)
        started = time.perf_counter()
        try:
            response = await generate(messages)
        except Exception as exc:
            # Transport/provider failure is not a model answer: record it so the run stays
            # auditable, and stop instead of spending a repair on it.
            cause = exc.__cause__
            provenance["attempts"].append({
                "index": index,
                "kind": "creation" if index == 0 else "repair",
                "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "messages_sha256": sha256(json.dumps(messages, ensure_ascii=False, sort_keys=True)),
                "latency_ms": round((time.perf_counter() - started) * 1000),
                "provider_error": f"{type(exc).__name__}: {exc}".strip()
                + (f" (caused by {type(cause).__name__})" if cause is not None else ""),
            })
            status = "aborted-provider-error"
            break
        latency_ms = round((time.perf_counter() - started) * 1000)
        text = response.text or ""
        (attempt_dir / "raw_response.md").write_text(text, encoding="utf-8")
        record = {
            "index": index,
            "kind": "creation" if index == 0 else "repair",
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "model": response.model,
            "messages_sha256": sha256(json.dumps(messages, ensure_ascii=False, sort_keys=True)),
            "response_sha256": sha256(text),
            "tokens_in": response.tokens_in,
            "tokens_out": response.tokens_out,
            "latency_ms": latency_ms,
            "finish_reason": response.finish_reason,
        }
        provenance["attempts"].append(record)
        code = extract_python(text)
        if code is None:
            diagnostic = {"static_check": "no-python-block"}
        else:
            backend.write_text(code, encoding="utf-8")
            record["backend_sha256"] = sha256(backend.read_bytes())
            validation = validate_package_source(backend.read_bytes())
            diagnostic = None if validation.safe else {"source_policy_violations": list(validation.violations)}
        if diagnostic is None:
            if evaluate is None:
                status = "evaluation-unavailable"
                record["assurance"] = None
                break
            results = evaluate(backend)
            record["assurance"] = {condition: assurance_facts(result) for condition, result in results.items()}
            if all(result.get("status") == "passed" for result in results.values()):
                status = "awaiting-human-review"
                provenance["candidate"] = {
                    "attempt": index,
                    "backend": str(backend.relative_to(out_dir)),
                    "backend_sha256": record["backend_sha256"],
                }
                break
            diagnostic = {"assurance": record["assurance"]}
        record["diagnostic"] = diagnostic
        messages = [
            *messages,
            {"role": "model", "content": text},
            {"role": "user", "content": repair_message(diagnostic)},
        ]
    provenance["status"] = status
    provenance["repairs_used"] = max(0, len(provenance["attempts"]) - 1)
    (out_dir / "provenance.json").write_text(
        json.dumps(provenance, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return provenance


async def _main(args) -> int:
    from llm_providers.config import get_provider

    provider = get_provider(args.provider, model=args.model)
    # The chat default (90 s) is too short for generating a whole backend; the HTTP
    # client is created lazily, so overriding before the first call takes effect.
    if hasattr(provider, "timeout"):
        provider.timeout = args.timeout
    params = {"temperature": args.temperature, "max_repairs": args.max_repairs, "timeout_seconds": args.timeout}

    async def generate(messages):
        return await provider.generate(system=SYSTEM_PROMPT, messages=messages, temperature=args.temperature)

    try:
        provenance = await synthesize(
            generate,
            args.out_dir,
            default_evaluator(args.out_dir / "assurance.v1.jsonl"),
            max_repairs=args.max_repairs,
            params=params,
            provider_label=f"{args.provider}:{provider.model_label()}",
        )
    finally:
        await provider.aclose()
    print(json.dumps({
        "status": provenance["status"],
        "attempts": len(provenance["attempts"]),
        "candidate": provenance.get("candidate"),
        "provenance": str(args.out_dir / "provenance.json"),
    }, ensure_ascii=False, indent=2))
    return 0 if provenance["status"] == "awaiting-human-review" else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Synthesize the thermal-guardian LLM candidate (#27)")
    parser.add_argument("--out-dir", type=Path, required=True, help="new directory for this run")
    parser.add_argument("--provider", default="opencode_go")
    parser.add_argument("--model", default=None, help="provider model id (default: provider default)")
    parser.add_argument("--temperature", type=float, default=0.2)
    parser.add_argument("--timeout", type=float, default=600.0, help="seconds per LLM call (default: 600)")
    parser.add_argument("--max-repairs", type=int, default=MAX_REPAIRS, choices=range(0, MAX_REPAIRS + 1))
    args = parser.parse_args()
    return asyncio.run(_main(args))


if __name__ == "__main__":
    raise SystemExit(main())
