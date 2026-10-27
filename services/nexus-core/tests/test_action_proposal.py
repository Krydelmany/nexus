"""A request in Portuguese becomes a contract proposal; a person approves it; then code.

The LLM is faked: each test scripts the replies. No test calls a real model.
"""

import asyncio
import copy
import json
from types import SimpleNamespace

import pytest

from action_packages.candidates import ActionCandidateStore, CandidateError
from action_packages.conformance import find_contract, load_suite
from action_packages.pasted import check_pasted
from action_packages.proposal import (
    PROMPT_VERSION,
    SYSTEM_PROMPT,
    check_proposal,
    proposal_sha256,
    propose,
)
from action_packages.registry import ActionRegistry
from action_packages.synthesis import build_creation_message, synthesize


TOGGLE = {
    "status": "ok",
    "summary_pt": "Um botão liga e desliga o LED.",
    "plugin_spec": {
        "schema_version": "action-spec/0.2.0",
        "identity": {"plugin_id": "toggle-light", "plugin_version": "0.1.0", "title": "Liga e desliga"},
        "backend": {"runtime": "python", "entrypoint": "plugin.backend:create_plugin"},
        "capabilities": [{"capability": "actuator:led", "operation": "set"}],
        "exposed_actions": [{"action_id": "toggle", "label": "Ligar/desligar", "params": []}],
        "listens_to": [],
        "state_fields": [{"name": "on", "type": "boolean"}],
        "limits": {"min_action_interval_ms": 500, "max_led_on_ms": 3600000, "event_timeout_ms": 2000,
                   "min_wake_ms": 500, "max_wake_ms": 1000},
        "safe_state": {"capability": "actuator:led", "operation": "set", "arguments": {"on": False}},
        "ui": {"widget": "action-panel", "show_state": ["on"]},
    },
    "requirement": "Cada toque em toggle inverte o LED: se estava apagado acende, se estava aceso apaga. "
                   "Guarde on igual ao LED. Nunca peça para ser acordado.",
    "scenarios": [
        {"scenario_id": "toggle-turns-on", "title_pt": "Um toque acende",
         "steps": [{"press": "toggle"}, {"expect": {"led_on": True, "idle": True, "state": {"on": True}}}]},
        {"scenario_id": "toggle-twice-turns-off", "title_pt": "Dois toques apagam",
         "steps": [{"press": "toggle"}, {"advance_ms": 500}, {"press": "toggle"},
                   {"expect": {"led_on": False, "state": {"on": False}}}]},
    ],
}

TOGGLE_CODE = '''
def handle_event(client, event, state):
    on = not state["on"]
    response = client.call("actuator:led", "set", {"on": on})
    if response.get("status") != "ok":
        return {"status": "error", "message": "led did not confirm"}
    return {"status": "ok", "state": {"on": on}, "wake_after_ms": None}


def create_plugin():
    return handle_event
'''


def run(coro):
    return asyncio.run(coro)


def answer(value) -> str:
    return f"Aqui está:\n```json\n{json.dumps(value, ensure_ascii=False)}\n```"


def broken(path_edit):
    value = copy.deepcopy(TOGGLE)
    path_edit(value)
    return value


def codes(value, taken=frozenset()):
    result, issues = check_proposal(value, set(taken))
    assert result is None
    return {issue["code"] for issue in issues}


class Script:
    """Stands in for the LLM: returns the scripted texts in order."""

    def __init__(self, *texts):
        self.texts = list(texts)
        self.seen = []

    async def __call__(self, messages):
        self.seen.append(messages)
        text = self.texts.pop(0)
        if isinstance(text, Exception):
            raise text
        return SimpleNamespace(text=text, model="fake-model", tokens_in=100, tokens_out=50, finish_reason="stop")


def _propose(tmp_path, *texts, taken=frozenset({"focus-light", "media-light"})):
    script = Script(*texts)
    store = ActionCandidateStore(tmp_path)
    provenance = run(propose("um botão que liga e desliga o LED", script, store.new_proposal_dir(),
                             taken_ids=set(taken), provider_label="fake:fake-model", params={}))
    return store, provenance, script


# ── the prompt ──────────────────────────────────────────────────────────────


def test_prompt_shows_the_rules_and_one_worked_example():
    assert PROMPT_VERSION == "action-proposal-1.0.0"
    assert '"unsupported"' in SYSTEM_PROMPT
    assert '"plugin_id": "media-light"' in SYSTEM_PROMPT  # the worked example
    assert "Pausar acende o LED" in SYSTEM_PROMPT


# ── what the host checks ────────────────────────────────────────────────────


def test_a_complete_proposal_passes_and_becomes_a_suite():
    result, issues = check_proposal(copy.deepcopy(TOGGLE), {"focus-light"})

    assert issues == []
    assert result["suite"]["suite_version"] == "toggle-light-conformance/1.0.0"
    assert [s["scenario_id"] for s in result["suite"]["scenarios"]] == ["toggle-turns-on", "toggle-twice-turns-off"]
    assert result["scenario_titles"]["toggle-turns-on"] == "Um toque acende"
    assert len(result["spec_sha256"]) == 64


def test_an_unsupported_request_is_a_valid_answer():
    result, issues = check_proposal({"status": "unsupported", "reason_pt": "O Nexus não controla ventiladores."}, set())

    assert issues == [] and result == {"unsupported": "O Nexus não controla ventiladores."}


def test_the_host_picks_a_free_plugin_id():
    taken = broken(lambda v: v["plugin_spec"]["identity"].update(plugin_id="focus-light"))
    reserved = broken(lambda v: v["plugin_spec"]["identity"].update(plugin_id="proposals"))

    assert check_proposal(taken, {"focus-light"})[0]["plugin_spec"]["identity"]["plugin_id"] == "focus-light-2"
    assert check_proposal(reserved, set())[0]["plugin_spec"]["identity"]["plugin_id"] == "proposals-2"


@pytest.mark.parametrize(("edit", "code"), [
    (lambda v: v["scenarios"][0]["steps"].__setitem__(0, {"press": "explode"}), "unknown-action"),
    (lambda v: v["scenarios"][1]["steps"].pop(1), "press-too-soon"),
    (lambda v: v["scenarios"][0]["steps"].__setitem__(0, {"signal": "media", "status": "paused"}), "unknown-signal"),
    (lambda v: v["scenarios"][0]["steps"].__setitem__(1, {"expect": {"state": {"brightness": 3}}}), "unknown-state-field"),
    (lambda v: v["scenarios"][0]["steps"].__setitem__(1, {"expect": {"led_on": "yes"}}), "invalid-expect"),
    (lambda v: v["scenarios"][0]["steps"].__setitem__(1, {"advance_ms": 100}), "scenario-without-check"),
    (lambda v: v["scenarios"][0]["steps"].__setitem__(0, {"advance_ms": 100}), "scenario-without-trigger"),
    (lambda v: v["scenarios"][0]["steps"].__setitem__(0, {"press": "toggle", "params": {"minutes": 5}}), "invalid-params"),
    (lambda v: v["scenarios"][0]["steps"].__setitem__(0, {"reboot": True}), "invalid-step"),
    (lambda v: v["scenarios"][1].update(scenario_id="toggle-turns-on"), "invalid-scenario-id"),
    (lambda v: v.update(scenarios=v["scenarios"][:1]), "invalid-scenarios"),
    (lambda v: v.update(requirement="curto"), "invalid-requirement"),
    (lambda v: v["plugin_spec"].update(schema_version="action-spec/0.1.0"), "invalid-schema-version"),
])
def test_what_the_host_refuses(edit, code):
    assert code in codes(broken(edit))


def test_a_spec_past_the_host_ceilings_is_refused_with_its_path():
    value = broken(lambda v: v["plugin_spec"]["limits"].update(max_led_on_ms=99_999_999))

    result, issues = check_proposal(value, set())

    assert result is None
    assert any(issue["path"].startswith("/plugin_spec/limits") for issue in issues)


def test_a_signal_with_an_unknown_status_is_refused():
    value = broken(lambda v: (
        v["plugin_spec"].update(listens_to=["media"]),
        v["scenarios"][0]["steps"].insert(0, {"signal": "media", "status": "stopped"}),
    ))

    assert "unknown-status" in codes(value)


# ── the LLM loop ────────────────────────────────────────────────────────────


def test_a_repair_with_host_facts_reaches_the_person(tmp_path):
    first = broken(lambda v: v["scenarios"][1]["steps"].pop(1))
    store, provenance, script = _propose(tmp_path, answer(first), answer(TOGGLE))

    assert provenance["status"] == "awaiting-human-review"
    assert provenance["repairs_used"] == 1
    assert "press-too-soon" in script.seen[1][-1]["content"]
    assert provenance["proposal_sha256"] == proposal_sha256(provenance["proposal"])
    summary = store.list_proposals()[0]
    assert summary["plugin_id"] == "toggle-light" and summary["title"] == "Liga e desliga"
    assert summary["tokens_in"] == 200
    assert store.proposal_detail(provenance["proposal_id"])["attempt_log"][0]["issues"][0]["code"] == "press-too-soon"


def test_three_bad_answers_stop_without_a_proposal(tmp_path):
    _, provenance, _ = _propose(tmp_path, "sem json", "ainda não", "nada")

    assert provenance["status"] == "rejected-budget-exhausted"
    assert provenance["proposal"] is None


def test_unsupported_stops_at_once_and_keeps_the_reason(tmp_path):
    _, provenance, script = _propose(tmp_path, answer({"status": "unsupported", "reason_pt": "Não há som."}))

    assert provenance["status"] == "unsupported"
    assert provenance["unsupported_reason"] == "Não há som."
    assert len(script.seen) == 1


def test_a_provider_failure_is_recorded_not_repaired(tmp_path):
    _, provenance, _ = _propose(tmp_path, RuntimeError("402 sem créditos"))

    assert provenance["status"] == "aborted-provider-error"
    assert "402" in provenance["attempts"][0]["provider_error"]


# ── the person approves; then code ─────────────────────────────────────────


def test_approval_needs_the_reviewed_hash_and_writes_a_contract(tmp_path):
    store, provenance, _ = _propose(tmp_path, answer(TOGGLE))
    proposal_id = provenance["proposal_id"]

    with pytest.raises(CandidateError) as wrong:
        store.approve_proposal(proposal_id, "a" * 64)
    folder = store.approve_proposal(proposal_id, provenance["proposal_sha256"])

    assert wrong.value.code == "hash-mismatch"
    assert sorted(path.name for path in folder.iterdir()) == [
        "approval.json", "conformance.json", "labels.json", "plugin-spec.json", "requirement.md",
    ]
    assert find_contract("toggle-light", tmp_path) == folder
    assert "toggle-light" in store.taken_contract_ids()
    assert json.loads((folder / "approval.json").read_text(encoding="utf-8"))["request"] == "um botão que liga e desliga o LED"
    assert store.proposal(proposal_id)["status"] == "approved"
    with pytest.raises(CandidateError) as again:
        store.approve_proposal(proposal_id, provenance["proposal_sha256"])
    assert again.value.code == "not-awaiting-review"


def test_a_rejected_proposal_never_becomes_a_contract(tmp_path):
    store, provenance, _ = _propose(tmp_path, answer(TOGGLE))

    store.reject_proposal(provenance["proposal_id"])

    assert find_contract("toggle-light", tmp_path) is None
    with pytest.raises(CandidateError):
        store.approve_proposal(provenance["proposal_id"], provenance["proposal_sha256"])


def test_a_proposal_for_a_name_taken_meanwhile_is_refused(tmp_path):
    store, first, _ = _propose(tmp_path, answer(TOGGLE))
    second = run(propose("de novo", Script(answer(TOGGLE)), store.new_proposal_dir(), taken_ids=set(),
                         provider_label="fake", params={}))
    store.approve_proposal(first["proposal_id"], first["proposal_sha256"])

    with pytest.raises(CandidateError) as error:
        store.approve_proposal(second["proposal_id"], second["proposal_sha256"])

    assert error.value.code == "contract-exists"


def test_code_is_then_written_for_the_approved_contract_and_tested_against_its_scenarios(tmp_path):
    store, provenance, _ = _propose(tmp_path, answer(TOGGLE))
    folder = store.approve_proposal(provenance["proposal_id"], provenance["proposal_sha256"])

    pasted = run(check_pasted("toggle-light", TOGGLE_CODE, store.new_run_dir("toggle-light"), contract=folder))
    message = build_creation_message("toggle-light", folder)

    assert pasted["status"] == "awaiting-human-review"
    assert pasted["attempts"][0]["conformance"]["summary"] == {"total": 2, "passed": 2, "failed": 0}
    assert "Cada toque em toggle inverte o LED" in message
    assert "toggle-twice-turns-off" not in message  # the code writer never sees the scenarios
    assert load_suite("toggle-light", folder)["scenarios"][0]["scenario_id"] == "toggle-turns-on"

    spec, source, approval = store.approve(pasted["run_id"], pasted["candidate"]["backend_sha256"])
    registry = ActionRegistry.from_packages(lambda _s: asyncio.sleep(0), store)
    snapshot = run(registry.activate("toggle-light"))
    assert snapshot["owns_led"] is True and snapshot["origin"]["author"] == "human"


def test_the_llm_writes_code_for_the_approved_contract_too(tmp_path):
    store, provenance, _ = _propose(tmp_path, answer(TOGGLE))
    folder = store.approve_proposal(provenance["proposal_id"], provenance["proposal_sha256"])
    writer = Script(f"```python\n{TOGGLE_CODE}```")

    result = run(synthesize("toggle-light", writer, store.new_run_dir("toggle-light"),
                            provider_label="fake", params={}, contract=folder))

    assert result["status"] == "awaiting-human-review"
    assert "Liga e desliga" in writer.seen[0][0]["content"]
