"""An LLM writes the backend of an action package; the host checks it; a person approves.

Same procedure as the thermal-guardian candidate (``scripts/synthesize_llm_candidate.py``):
one creation call and at most two repairs, each repair driven only by structured
facts from the host (source-policy violations and conformance differences). The
generator sees the requirement and the ActionSpec, never the human package nor the
suite file. Every attempt is written to ``<run_dir>/attempt-N/`` with the raw
response and hashes; ``provenance.json`` records model, prompt, tokens and latency.

Nothing here approves anything: a candidate that passes stops at
``awaiting-human-review``. Approval is a separate, human-only step
(``ActionCandidateStore.approve``).
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from package_runtime.source_policy import validate_package_source

from .conformance import CONTRACTS_ROOT, load_suite, run_conformance
from .spec import parse_action_spec


PROMPT_VERSION = "action-candidate-1.1.0"
MAX_REPAIRS = 2

SYSTEM_PROMPT = """\
You implement the backend of a Nexus action package: a plugin woken by buttons on a
touch screen or by host signals (such as the media being paused), which drives one
LED. The host executes the file in an isolated subprocess, once per event, and talks
to hardware only through a capability broker.

Reply with exactly one fenced ```python block containing the complete file.

Package source rules (enforced by an AST policy; any violation rejects the file):
- Top level may contain only a module docstring, `def` and `class` statements.
  No imports and no top-level assignments or expressions.
- The only builtins available are Exception, RuntimeError and ValueError. No other
  builtin functions exist (no len, isinstance, float, int, str, abs, min, max, round,
  range, print, dict(), list()). Use literals, arithmetic (+ - * // %), comparisons,
  `in`, `and`/`or`/`not`, dict indexing and the `.get` method.
- Forbidden: any name or attribute starting with an underscore; getattr, setattr,
  delattr, eval, exec, compile, open, type, vars, dir, globals, locals, super, input,
  help, breakpoint, memoryview; lambda, with, async/await, yield, global, nonlocal;
  decorators, default argument values, type annotations; str.format/format_map.
- At most 300 lines.
- The entry point is `create_plugin()`, returning a callable
  `handle_event(capability_client, event, state)` that handles one event.

Host interface:
- `event` is one of:
  {"type": "action", "action_id": <id from exposed_actions>, "params": {<name>: <value>}}
    (params already validated by the host, defaults filled in), or
  {"type": "wake", "elapsed_ms": <int, real time since the previous event>}, or
  {"type": <a source from listens_to>, "status": <status>} for a host signal (the
    requirement lists its statuses).
- `state` is the dict your previous event returned (the host starts it with every
  boolean field false and every integer field at its minimum).
- `capability_client.call(capability, operation, arguments)` sends one request to the
  broker and returns a dict with "status" ("ok" when done) and "result". The only
  request allowed is ("actuator:led", "set", {"on": <bool>}); result
  {"on": <bool>, "confirmed": true}. At most 4 requests per event. Any request
  outside the contract makes the host stop the plugin and turn the LED off, and so
  does changing the LED more than 6 times in any second.

Event result (the dict handle_event returns):
- {"status": "ok", "state": <dict with exactly the spec's state_fields, each within
  its type and range>, "wake_after_ms": <int, or None for no wake-up>}; the host
  clamps wake_after_ms to the spec limits.
- or {"status": "error", "message": <short text>} when the LED did not confirm.
"""


def build_creation_message(plugin_id: str, contract: Path | None = None) -> str:
    contract = contract or CONTRACTS_ROOT / plugin_id
    requirement = (contract / "requirement.md").read_text(encoding="utf-8").strip()
    spec = (contract / "plugin-spec.json").read_text(encoding="utf-8")
    return (
        f"{requirement}\n\nThe canonical ActionSpec of this plugin (contract, do not modify) "
        f"follows.\n```json\n{spec}\n```"
    )


def extract_python(text: str | None) -> str | None:
    if not text:
        return None
    blocks = re.findall(r"```python[^\n]*\n(.*?)```", text, re.S)
    return blocks[-1] if blocks else None


def sha256(data: bytes | str) -> str:
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return hashlib.sha256(raw).hexdigest()


def repair_message(diagnostic: dict[str, Any]) -> str:
    return (
        "The host rejected the previous file. Diagnostic facts from the host follow. "
        "Reply with the complete corrected file in one ```python block.\n"
        f"```json\n{json.dumps(diagnostic, ensure_ascii=False, indent=2)}\n```"
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


Generate = Callable[[list[dict[str, str]]], Awaitable[Any]]
Progress = Callable[[dict[str, Any]], Awaitable[None]]


async def synthesize(
    plugin_id: str,
    generate: Generate,
    run_dir: Path,
    *,
    provider_label: str,
    params: dict[str, Any],
    max_repairs: int = MAX_REPAIRS,
    progress: Progress | None = None,
    contract: Path | None = None,
) -> dict[str, Any]:
    """Run creation + repairs into ``run_dir``; return the provenance record."""
    contract = contract or CONTRACTS_ROOT / plugin_id
    parsed = parse_action_spec((contract / "plugin-spec.json").read_bytes())
    if parsed.status != "ok":
        raise ValueError(f"contract spec of {plugin_id} is invalid")
    spec = parsed.spec
    suite = load_suite(plugin_id, contract)
    run_dir.mkdir(parents=True, exist_ok=False)
    messages = [{"role": "user", "content": build_creation_message(plugin_id, contract)}]
    provenance: dict[str, Any] = {
        "run_id": run_dir.name,
        "plugin_id": plugin_id,
        "prompt_version": PROMPT_VERSION,
        "system_prompt_sha256": sha256(SYSTEM_PROMPT),
        "spec_sha256": parsed.spec_sha256.value,
        "suite_version": suite["suite_version"],
        "provider": provider_label,
        "params": params,
        "created_at": _now(),
        "attempts": [],
        "status": "writing",
        "candidate": None,
        "review": None,
    }

    async def report(stage: str) -> None:
        provenance["status"] = stage
        _write_provenance(run_dir, provenance)
        if progress is not None:
            await progress(provenance)

    await report("writing")
    status = "rejected-budget-exhausted"
    for index in range(max_repairs + 1):
        attempt_dir = run_dir / f"attempt-{index}"
        backend = attempt_dir / "plugin" / "backend.py"
        backend.parent.mkdir(parents=True)
        started = time.perf_counter()
        record: dict[str, Any] = {
            "index": index,
            "kind": "creation" if index == 0 else "repair",
            "created_at": _now(),
            "messages_sha256": sha256(json.dumps(messages, ensure_ascii=False, sort_keys=True)),
        }
        provenance["attempts"].append(record)
        try:
            response = await generate(messages)
        except Exception as exc:
            # Transport/provider failure is not a model answer: record it and stop
            # instead of spending a repair on it.
            record["latency_ms"] = round((time.perf_counter() - started) * 1000)
            record["provider_error"] = f"{type(exc).__name__}: {exc}".strip()[:300]
            status = "aborted-provider-error"
            break
        text = response.text or ""
        (attempt_dir / "raw_response.md").write_text(text, encoding="utf-8")
        record.update({
            "model": response.model,
            "response_sha256": sha256(text),
            "tokens_in": response.tokens_in,
            "tokens_out": response.tokens_out,
            "latency_ms": round((time.perf_counter() - started) * 1000),
            "finish_reason": response.finish_reason,
        })
        await report("checking")
        code = extract_python(text)
        if code is None:
            diagnostic: dict[str, Any] | None = {"static_check": "no-python-block"}
        else:
            # Bytes exactly as the model wrote them: write_text would translate newlines on Windows.
            backend.write_bytes(code.encode("utf-8"))
            source = backend.read_bytes()
            record["backend_sha256"] = sha256(source)
            validation = validate_package_source(source)
            diagnostic = None if validation.safe else {"source_policy_violations": list(validation.violations)}
        record["source_policy"] = "passed" if diagnostic is None else "failed"
        if diagnostic is None:
            await report("testing")
            result = await run_conformance(spec, backend.read_bytes(), suite)
            record["conformance"] = result
            if result["status"] == "passed":
                status = "awaiting-human-review"
                provenance["candidate"] = {
                    "attempt": index,
                    "backend": str(backend.relative_to(run_dir)).replace("\\", "/"),
                    "backend_sha256": record["backend_sha256"],
                }
                break
            diagnostic = {"conformance": {"summary": result["summary"], "failures": result["failures"]}}
        record["diagnostic"] = diagnostic
        if index < max_repairs:
            await report("writing")
        messages = [
            *messages,
            {"role": "model", "content": text},
            {"role": "user", "content": repair_message(diagnostic)},
        ]
    provenance["repairs_used"] = max(0, len(provenance["attempts"]) - 1)
    await report(status)
    return provenance


def _write_provenance(run_dir: Path, provenance: dict[str, Any]) -> None:
    (run_dir / "provenance.json").write_text(
        json.dumps(provenance, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
