"""A person's request in Portuguese becomes a contract proposal; a person approves it.

The LLM proposes the ActionSpec, the requirement the code writer will read and the
conformance scenarios, in one JSON answer. It writes no code. The host checks the
proposal against the same fixed rules as any contract (ActionSpec validation, host
ceilings, known signals) and checks that every scenario can run: known buttons and
statuses, valid expectations, presses spaced by the click limit. Facts about what
failed go back to the LLM for at most two repairs.

A proposal that passes stops at ``awaiting-human-review``. Approving it (with the
hash the person reviewed, ``ActionCandidateStore.approve_proposal``) turns it into
a contract; only then can code be written for it, by the person or by the LLM. The
scenarios are fixed before any code exists, so the code writer never chooses its
own tests.
"""

from __future__ import annotations

import copy
import json
import re
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from .conformance import CONTRACTS_ROOT, CONTRACT_ID
from .spec import (
    ACTION_SPEC_V02_SCHEMA_VERSION,
    EVENT_SOURCES,
    ActionSpecV01,
    BooleanField,
    BooleanParam,
    parse_action_spec,
)
from .synthesis import _now, sha256


PROMPT_VERSION = "action-proposal-1.0.0"
MAX_REPAIRS = 2
MIN_REQUEST_CHARS = 5
MAX_REQUEST_CHARS = 500
MIN_SCENARIOS = 2
MAX_SCENARIOS = 10
MAX_STEPS = 30
MAX_ADVANCE_MS = 3_600_000
MAX_REPORTED_ISSUES = 20
SCENARIO_ID = re.compile(r"^[a-z][a-z0-9-]{0,47}$")
# Path segments of /api/actions/... that a plugin id must never take.
RESERVED_IDS = frozenset({"candidates", "proposals", "llm-options"})


def _example() -> str:
    """The media-light contract, as the one worked example the LLM sees."""
    folder = CONTRACTS_ROOT / "media-light"
    spec = json.loads((folder / "plugin-spec.json").read_text(encoding="utf-8"))
    suite = json.loads((folder / "conformance.json").read_text(encoding="utf-8"))
    titles = json.loads((folder / "labels.json").read_text(encoding="utf-8"))["scenario_titles"]
    example = {
        "status": "ok",
        "summary_pt": "O LED acende quando você pausa a mídia e apaga quando ela volta a tocar.",
        "plugin_spec": spec,
        "requirement": (
            "O plugin não tem botões. O host envia {\"type\": \"media\", \"status\": <status>} quando o "
            "status da mídia muda e uma vez quando o plugin começa. Com \"paused\": acenda o LED e "
            "guarde paused = true. Com \"playing\" ou \"none\": apague o LED e guarde paused = false. "
            "Nunca peça para ser acordado (wake_after_ms = None)."
        ),
        "scenarios": [
            {"scenario_id": item["scenario_id"], "title_pt": titles[item["scenario_id"]], "steps": item["steps"]}
            for item in suite["scenarios"][:3]
        ],
    }
    return json.dumps(example, ensure_ascii=False, indent=1)


SYSTEM_PROMPT = """\
You turn a person's request (in Portuguese) into the contract of a Nexus LED plugin.
You write no code: another step writes it later, and the host tests that code against
the scenarios you write. The person reads your proposal and approves it before any
code exists, so every sentence for the person is in Portuguese and plain.

What exists (nothing else does):
- One LED, on or off. No colors, brightness, sound, other devices, network, files,
  or time of day.
- Buttons on the touch screen (exposed_actions): at most 4, each with at most 4
  params (integer with min/max/default, or boolean with default).
- Host signals (listens_to): "media", with status "playing", "paused" or "none"
  ("none" = no media widget on the screen, nothing playing, or the PC disconnected).
- Wake-ups: after an event the plugin may ask to be woken after a delay between
  limits.min_wake_ms and limits.max_wake_ms; the wake-up tells it the real elapsed time.
- A small state (state_fields, at most 8): booleans, or integers with min/max
  between 0 and 86400.
Fixed host rules: the LED may change at most 6 times in any second (3 flashes); it
is turned off and the plugin stopped if it stays on longer than limits.max_led_on_ms.

If the request needs something that does not exist, or breaks a fixed rule, reply
{"status": "unsupported", "reason_pt": "<one Portuguese sentence saying what is missing>"}.

Otherwise reply with exactly one fenced ```json block:
{
  "status": "ok",
  "summary_pt": "<one Portuguese sentence: what the plugin does>",
  "plugin_spec": <ActionSpec>,
  "requirement": "<in Portuguese, for the programmer: every event, what to do with the
                   LED and the state, when to ask to be woken; exact numbers>",
  "scenarios": [<2 to 10 scenarios>]
}

ActionSpec rules (the host rejects anything else):
- "schema_version": "action-spec/0.2.0".
- "identity": {"plugin_id": "<lowercase letters, digits and dashes>", "plugin_version":
  "0.1.0", "title": "<Portuguese, at most 40 characters>"}.
- "backend": {"runtime": "python", "entrypoint": "plugin.backend:create_plugin"}.
- "capabilities": [{"capability": "actuator:led", "operation": "set"}].
- "exposed_actions": [] when only signals wake the plugin; otherwise
  {"action_id": <name>, "label": "<Portuguese, at most 40 characters>", "params": [...]}.
  Params: {"name": <name>, "type": "integer", "min": .., "max": .., "default": ..} or
  {"name": <name>, "type": "boolean", "default": ..}.
- "listens_to": [] or ["media"]. A plugin needs at least one action or one signal.
- "state_fields": [{"name": <name>, "type": "boolean"} or
  {"name": <name>, "type": "integer", "min": .., "max": ..}].
- "limits": {"min_action_interval_ms": >= 200, "max_led_on_ms": 1..14400000,
  "event_timeout_ms": 2000, "min_wake_ms": >= 250, "max_wake_ms": <= 60000}, with
  min_wake_ms <= max_wake_ms.
- "safe_state": {"capability": "actuator:led", "operation": "set", "arguments": {"on": false}}.
- "ui": {"widget": "action-panel", "show_state": [<up to 4 state field names>]}.
- <name> is lowercase letters, digits and "_", starting with a letter, at most 32.

Scenario: {"scenario_id": "<lowercase-words-with-dashes>", "title_pt": "<short
Portuguese title>", "steps": [...]}. Each step is exactly one of:
- {"press": "<action_id>", "params": {...}}: a person presses a button (params may be
  left out; missing ones take their default);
- {"signal": "media", "status": "paused"}: the host delivers a signal;
- {"advance_ms": <int>}: time passes; if the plugin asked to be woken by then, the host
  wakes it once, with the real elapsed time;
- {"expect": {"led_on": <bool>, "idle": <bool>, "state": {<field>: <value>}}}: checks
  (any of the three keys). led_on is what the host wrote to the LED; idle true means
  no wake-up is pending.
Every scenario starts from a fresh plugin (LED off, booleans false, integers at their
minimum) and needs at least one press or signal and one expect. Put at least
min_action_interval_ms of advance_ms between two presses, or the host refuses the
second one. One advance_ms wakes the plugin at most once: to follow a countdown or a
blink, advance one wake interval at a time. Cover the normal case, the way back to
off, and the edge cases the request implies.

A complete example, for the request "acender o LED quando eu pausar a mídia" (only 3
of its scenarios shown):
```json
EXAMPLE
```
""".replace("EXAMPLE", _example())


def build_proposal_message(request: str) -> str:
    return f"Pedido da pessoa:\n{request.strip()}"


def extract_json(text: str | None) -> Any:
    if not text:
        return None
    blocks = re.findall(r"```json[^\n]*\n(.*?)```", text, re.S)
    candidate = blocks[-1] if blocks else text.strip()
    try:
        return json.loads(candidate)
    except ValueError:
        return None


def proposal_sha256(proposal: dict[str, Any]) -> str:
    """What the person approves: the spec, the requirement, the suite and their texts."""
    reviewed = {key: proposal[key] for key in ("summary_pt", "plugin_spec", "requirement", "suite", "scenario_titles")}
    return sha256(json.dumps(reviewed, ensure_ascii=False, sort_keys=True, separators=(",", ":")))


def _free_id(wanted: str, taken: set[str]) -> str:
    if wanted not in taken:
        return wanted
    for number in range(2, 100):
        suffix = f"-{number}"
        candidate = wanted[:64 - len(suffix)] + suffix
        if candidate not in taken:
            return candidate
    return wanted


class _Issues:
    def __init__(self):
        self.items: list[dict[str, str]] = []

    def add(self, code: str, path: str, message: str) -> None:
        self.items.append({"code": code, "path": path, "message": message})


def _text(value: Any, low: int, high: int) -> bool:
    return isinstance(value, str) and low <= len(value.strip()) <= high


def _int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _valid_params(action, params: Any) -> bool:
    if not isinstance(params, dict) or set(params) - {param.name for param in action.params}:
        return False
    for param in action.params:
        if param.name not in params:
            continue
        value = params[param.name]
        if isinstance(param, BooleanParam):
            if not isinstance(value, bool):
                return False
        elif not _int(value) or not param.min <= value <= param.max:
            return False
    return True


def _check_expect(expect: Any, spec: ActionSpecV01, path: str, issues: _Issues) -> None:
    if not isinstance(expect, dict) or not expect or set(expect) - {"led_on", "idle", "state"}:
        issues.add("invalid-expect", path, "expect is an object with led_on, idle and/or state")
        return
    for key in ("led_on", "idle"):
        if key in expect and not isinstance(expect[key], bool):
            issues.add("invalid-expect", f"{path}/{key}", f"{key} must be true or false")
    if "state" not in expect:
        return
    fields = {field.name: field for field in spec.state_fields}
    state = expect["state"]
    if not isinstance(state, dict) or not state:
        issues.add("invalid-expect", f"{path}/state", "state must be an object naming state fields")
        return
    for name, value in state.items():
        field = fields.get(name)
        if field is None:
            issues.add("unknown-state-field", f"{path}/state/{name}", "this name is not in state_fields")
        elif isinstance(field, BooleanField):
            if not isinstance(value, bool):
                issues.add("invalid-expect", f"{path}/state/{name}", "this field is boolean")
        elif not _int(value) or not field.min <= value <= field.max:
            issues.add("invalid-expect", f"{path}/state/{name}",
                       f"this field is an integer from {field.min} to {field.max}")


def _check_steps(steps: list[Any], spec: ActionSpecV01, path: str, issues: _Issues) -> None:
    actions = {action.action_id: action for action in spec.exposed_actions}
    interval = spec.limits.min_action_interval_ms
    now = 0
    last_press: int | None = None
    triggered = checked = False
    for index, step in enumerate(steps):
        here = f"{path}/steps/{index}"
        keys = set(step) if isinstance(step, dict) else set()
        if "press" in keys and keys <= {"press", "params"}:
            action = actions.get(step["press"]) if isinstance(step["press"], str) else None
            if action is None:
                issues.add("unknown-action", f"{here}/press", "press must name an action_id of exposed_actions")
            elif not _valid_params(action, step.get("params", {})):
                issues.add("invalid-params", f"{here}/params",
                           "params must be this action's param names, inside their type and range")
            if last_press is not None and now - last_press < interval:
                issues.add("press-too-soon", here,
                           f"put at least {interval} ms of advance_ms between two presses; the host refuses a faster one")
            last_press = now
            triggered = True
        elif keys == {"signal", "status"}:
            if step["signal"] not in spec.event_sources():
                issues.add("unknown-signal", f"{here}/signal", "signal must be a source in listens_to")
            elif step["status"] not in EVENT_SOURCES[step["signal"]]:
                options = ", ".join(EVENT_SOURCES[step["signal"]])
                issues.add("unknown-status", f"{here}/status", f"status must be one of {options}")
            triggered = True
        elif keys == {"advance_ms"}:
            if not _int(step["advance_ms"]) or not 1 <= step["advance_ms"] <= MAX_ADVANCE_MS:
                issues.add("invalid-advance", f"{here}/advance_ms", f"advance_ms is an integer from 1 to {MAX_ADVANCE_MS}")
            else:
                now += step["advance_ms"]
        elif keys == {"expect"}:
            _check_expect(step["expect"], spec, f"{here}/expect", issues)
            checked = True
        else:
            issues.add("invalid-step", here, "a step is exactly one of press(+params), signal+status, advance_ms or expect")
    if not triggered:
        issues.add("scenario-without-trigger", path, "a scenario needs at least one press or signal")
    if not checked:
        issues.add("scenario-without-check", path, "a scenario needs at least one expect")


def _check_scenarios(value: Any, spec: ActionSpecV01, issues: _Issues) -> tuple[list[dict], dict[str, str]]:
    if not isinstance(value, list) or not MIN_SCENARIOS <= len(value) <= MAX_SCENARIOS:
        issues.add("invalid-scenarios", "/scenarios", f"scenarios is a list of {MIN_SCENARIOS} to {MAX_SCENARIOS}")
        return [], {}
    scenarios, titles = [], {}
    for index, scenario in enumerate(value):
        path = f"/scenarios/{index}"
        if not isinstance(scenario, dict) or set(scenario) != {"scenario_id", "title_pt", "steps"}:
            issues.add("invalid-scenario", path, "a scenario has exactly scenario_id, title_pt and steps")
            continue
        scenario_id = scenario["scenario_id"]
        if not isinstance(scenario_id, str) or not SCENARIO_ID.match(scenario_id) or scenario_id in titles:
            issues.add("invalid-scenario-id", f"{path}/scenario_id",
                       "scenario_id is unique, lowercase words with dashes, at most 48 characters")
            continue
        if not _text(scenario["title_pt"], 1, 80):
            issues.add("invalid-title", f"{path}/title_pt", "title_pt is Portuguese text up to 80 characters")
        steps = scenario["steps"]
        if not isinstance(steps, list) or not 2 <= len(steps) <= MAX_STEPS:
            issues.add("invalid-steps", f"{path}/steps", f"steps is a list of 2 to {MAX_STEPS}")
            continue
        _check_steps(steps, spec, path, issues)
        titles[scenario_id] = str(scenario["title_pt"]).strip()
        scenarios.append({"scenario_id": scenario_id, "steps": steps})
    return scenarios, titles


def check_proposal(value: Any, taken_ids: set[str]) -> tuple[dict[str, Any] | None, list[dict[str, str]]]:
    """The host's verdict on one answer: (proposal, []) or (None, issues).

    An "unsupported" answer is a valid verdict too: ({"unsupported": reason}, []).
    """
    issues = _Issues()
    if not isinstance(value, dict):
        issues.add("not-an-object", "", "the answer is one JSON object")
        return None, issues.items
    if value.get("status") == "unsupported":
        if _text(value.get("reason_pt"), 1, 300) and set(value) == {"status", "reason_pt"}:
            return {"unsupported": value["reason_pt"].strip()}, []
        issues.add("invalid-unsupported", "", 'an unsupported answer is {"status": "unsupported", "reason_pt": <up to 300 characters>}')
        return None, issues.items
    if value.get("status") != "ok" or set(value) != {"status", "summary_pt", "plugin_spec", "requirement", "scenarios"}:
        issues.add("invalid-answer", "", "the answer has exactly status, summary_pt, plugin_spec, requirement and scenarios")
        return None, issues.items
    if not _text(value["summary_pt"], 1, 200):
        issues.add("invalid-summary", "/summary_pt", "summary_pt is one Portuguese sentence up to 200 characters")
    if not _text(value["requirement"], 40, 4000):
        issues.add("invalid-requirement", "/requirement", "requirement is Portuguese text of 40 to 4000 characters")
    spec_value = value["plugin_spec"]
    if not isinstance(spec_value, dict):
        issues.add("invalid-spec", "/plugin_spec", "plugin_spec is an ActionSpec object")
        return None, issues.items
    spec_value = copy.deepcopy(spec_value)
    if spec_value.get("schema_version") != ACTION_SPEC_V02_SCHEMA_VERSION:
        issues.add("invalid-schema-version", "/plugin_spec/schema_version", f'schema_version is "{ACTION_SPEC_V02_SCHEMA_VERSION}"')
        return None, issues.items
    identity = spec_value.get("identity")
    if isinstance(identity, dict) and isinstance(identity.get("plugin_id"), str):
        # The LLM cannot know which ids exist; the host picks a free one.
        identity["plugin_id"] = _free_id(identity["plugin_id"], taken_ids | RESERVED_IDS)
    parsed = parse_action_spec(json.dumps(spec_value, ensure_ascii=False).encode("utf-8"))
    if parsed.status != "ok":
        for item in parsed.issues:
            issues.add(item.code, f"/plugin_spec{item.json_pointer}", item.message)
        return None, issues.items
    if not CONTRACT_ID.match(parsed.spec.identity.plugin_id):
        issues.add("invalid-plugin-id", "/plugin_spec/identity/plugin_id", "plugin_id uses lowercase letters, digits and dashes")
        return None, issues.items
    scenarios, titles = _check_scenarios(value["scenarios"], parsed.spec, issues)
    if issues.items:
        return None, issues.items
    plugin_id = parsed.spec.identity.plugin_id
    return {
        "summary_pt": value["summary_pt"].strip(),
        "plugin_spec": spec_value,
        "spec_sha256": parsed.spec_sha256.value,
        "requirement": value["requirement"].strip(),
        "suite": {"suite_version": f"{plugin_id}-conformance/1.0.0", "scenarios": scenarios},
        "scenario_titles": titles,
    }, []


def repair_message(issues: list[dict[str, str]]) -> str:
    return (
        "The host rejected the previous answer. Facts from the host follow. Reply with "
        "the complete corrected answer in one ```json block.\n"
        f"```json\n{json.dumps(issues[:MAX_REPORTED_ISSUES], ensure_ascii=False, indent=2)}\n```"
    )


Generate = Callable[[list[dict[str, str]]], Awaitable[Any]]
Progress = Callable[[dict[str, Any]], Awaitable[None]]


async def propose(
    request: str,
    generate: Generate,
    run_dir: Path,
    *,
    taken_ids: set[str],
    provider_label: str,
    params: dict[str, Any],
    max_repairs: int = MAX_REPAIRS,
    progress: Progress | None = None,
) -> dict[str, Any]:
    """Run creation + repairs into ``run_dir``; return the provenance record."""
    run_dir.mkdir(parents=True, exist_ok=False)
    messages = [{"role": "user", "content": build_proposal_message(request)}]
    provenance: dict[str, Any] = {
        "proposal_id": run_dir.name,
        "request": request.strip(),
        "prompt_version": PROMPT_VERSION,
        "system_prompt_sha256": sha256(SYSTEM_PROMPT),
        "provider": provider_label,
        "params": params,
        "created_at": _now(),
        "attempts": [],
        "status": "writing",
        "proposal": None,
        "proposal_sha256": None,
        "unsupported_reason": None,
        "review": None,
    }

    async def report(stage: str) -> None:
        provenance["status"] = stage
        write_record(run_dir, provenance)
        if progress is not None:
            await progress(provenance)

    await report("writing")
    status = "rejected-budget-exhausted"
    for index in range(max_repairs + 1):
        attempt_dir = run_dir / f"attempt-{index}"
        attempt_dir.mkdir()
        started = time.perf_counter()
        record: dict[str, Any] = {"index": index, "kind": "creation" if index == 0 else "repair", "created_at": _now()}
        provenance["attempts"].append(record)
        try:
            response = await generate(messages)
        except Exception as exc:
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
        value = extract_json(text)
        if value is None:
            result, issues = None, [{"code": "no-json-block", "path": "", "message": "reply with one ```json block"}]
        else:
            result, issues = check_proposal(value, taken_ids)
        if result is not None and "unsupported" in result:
            provenance["unsupported_reason"] = result["unsupported"]
            status = "unsupported"
            break
        if result is not None:
            provenance["proposal"] = result
            provenance["proposal_sha256"] = proposal_sha256(result)
            status = "awaiting-human-review"
            break
        record["issues"] = issues[:MAX_REPORTED_ISSUES]
        if index < max_repairs:
            await report("writing")
        messages = [
            *messages,
            {"role": "model", "content": text},
            {"role": "user", "content": repair_message(issues)},
        ]
    provenance["repairs_used"] = max(0, len(provenance["attempts"]) - 1)
    await report(status)
    return provenance


def write_record(run_dir: Path, provenance: dict[str, Any]) -> None:
    (run_dir / "provenance.json").write_text(
        json.dumps(provenance, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def contract_files(proposal: dict[str, Any], approval: dict[str, Any]) -> dict[str, bytes]:
    """The files of an approved proposal, the same layout as a shipped contract."""
    def dumps(value: Any) -> bytes:
        return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

    return {
        "plugin-spec.json": dumps(proposal["plugin_spec"]),
        "requirement.md": (proposal["requirement"] + "\n").encode("utf-8"),
        "conformance.json": dumps(proposal["suite"]),
        "labels.json": dumps({"summary_pt": proposal["summary_pt"], "scenario_titles": proposal["scenario_titles"]}),
        "approval.json": dumps(approval),
    }

