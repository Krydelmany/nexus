"""LLM-written action packages: conformance, the repair loop, and the human gate.

The LLM is faked: each test scripts the replies. No test calls a real model.
"""

import asyncio
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from action_packages.candidates import ActionCandidateStore, CandidateError
from action_packages.conformance import CONTRACTS_ROOT, load_suite, run_conformance
from action_packages.host import load_action_package
from action_packages.registry import ActionRegistry
from action_packages.synthesis import build_creation_message, synthesize


CORE = Path(__file__).resolve().parents[1]
HUMAN = CORE / "reference_packages" / "focus_light_human"
HUMAN_SOURCE = (HUMAN / "plugin" / "backend.py").read_text(encoding="utf-8")

# Counts one second per wake instead of using elapsed_ms: drifts when the host is late.
NAIVE_SOURCE = HUMAN_SOURCE.replace(
    'remaining = state["remaining_s"] - (elapsed_ms + 500) // 1000',
    'remaining = state["remaining_s"] - 1',
)


def reply(code: str) -> SimpleNamespace:
    return SimpleNamespace(text=f"Here it is.\n```python\n{code}```\n", model="fake-model",
                           tokens_in=100, tokens_out=50, finish_reason="stop")


def scripted(*replies):
    queue = list(replies)
    seen: list[list[dict]] = []

    async def generate(messages):
        seen.append([dict(message) for message in messages])
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return generate, seen


async def _no_broadcast(_snapshot):
    return None


def run_synthesis(tmp_path, generate):
    store = ActionCandidateStore(tmp_path)
    run_dir = store.new_run_dir("focus-light")
    provenance = asyncio.run(synthesize("focus-light", generate, run_dir,
                                        provider_label="fake:fake-model", params={}))
    return store, provenance


# ── contract and conformance ────────────────────────────────────────────────

def test_the_human_package_implements_the_published_contract():
    assert (HUMAN / "plugin-spec.json").read_bytes() == (CONTRACTS_ROOT / "focus-light" / "plugin-spec.json").read_bytes()
    spec, source, _ = load_action_package(HUMAN)

    result = asyncio.run(run_conformance(spec, source, load_suite("focus-light")))

    assert result["status"] == "passed"
    assert result["summary"] == {"total": 8, "passed": 8, "failed": 0}


def test_conformance_reports_facts_when_the_countdown_ignores_elapsed_time():
    spec, _, _ = load_action_package(HUMAN)

    result = asyncio.run(run_conformance(spec, NAIVE_SOURCE.encode(), load_suite("focus-light")))

    failure = next(item for item in result["failures"] if item["scenario_id"] == "countdown-uses-elapsed-time")
    assert failure["after"] == ['press start_focus {"minutes": 1}', "advance 1000 ms", "advance 29000 ms"]
    assert failure["differences"] == [{"field": "state.remaining_s", "expected": 30, "actual": 58}]


def test_the_generator_never_sees_the_human_package():
    message = build_creation_message("focus-light")

    assert "start_focus" in message and "elapsed_ms" in message
    assert "def handle_event" not in message
    assert "set_led" not in message


# ── creation and repairs ────────────────────────────────────────────────────

def test_a_policy_violation_is_repaired_with_host_facts_and_stops_for_review(tmp_path):
    generate, seen = scripted(reply("import os\n" + HUMAN_SOURCE), reply(HUMAN_SOURCE))

    store, provenance = run_synthesis(tmp_path, generate)

    assert provenance["status"] == "awaiting-human-review"
    assert [a["source_policy"] for a in provenance["attempts"]] == ["failed", "passed"]
    repair = seen[1][-1]["content"]
    assert "source_policy_violations" in repair
    assert provenance["candidate"]["backend_sha256"] == hashlib.sha256(HUMAN_SOURCE.encode()).hexdigest()
    summary = store.list()[0]
    assert summary["status"] == "awaiting-human-review"
    assert summary["conformance"]["summary"]["passed"] == 8
    assert summary["active"] is False


def test_a_behaviour_failure_is_repaired_with_conformance_differences(tmp_path):
    generate, seen = scripted(reply(NAIVE_SOURCE), reply(HUMAN_SOURCE))

    _, provenance = run_synthesis(tmp_path, generate)

    assert provenance["status"] == "awaiting-human-review"
    facts = json.loads(seen[1][-1]["content"].split("```json\n", 1)[1].rsplit("```", 1)[0])
    assert facts["conformance"]["failures"][0]["differences"][0]["field"] == "state.remaining_s"


def test_the_budget_is_two_repairs(tmp_path):
    generate, seen = scripted(*[reply(NAIVE_SOURCE)] * 3)

    store, provenance = run_synthesis(tmp_path, generate)

    assert provenance["status"] == "rejected-budget-exhausted"
    assert len(seen) == 3
    assert provenance["candidate"] is None
    with pytest.raises(CandidateError) as error:
        store.approve(provenance["run_id"], "0" * 64)
    assert error.value.code == "not-awaiting-review"


def test_a_provider_failure_stops_without_spending_repairs(tmp_path):
    generate, seen = scripted(RuntimeError("quota"))

    _, provenance = run_synthesis(tmp_path, generate)

    assert provenance["status"] == "aborted-provider-error"
    assert len(seen) == 1
    assert "quota" in provenance["attempts"][0]["provider_error"]


# ── the human gate ──────────────────────────────────────────────────────────

def _awaiting(tmp_path):
    generate, _ = scripted(reply(HUMAN_SOURCE))
    store, provenance = run_synthesis(tmp_path, generate)
    return store, provenance["run_id"], provenance["candidate"]["backend_sha256"]


def test_approval_needs_the_reviewed_hash(tmp_path):
    store, run_id, _ = _awaiting(tmp_path)

    with pytest.raises(CandidateError) as error:
        store.approve(run_id, "f" * 64)

    assert error.value.code == "hash-mismatch"
    assert store.installed() == []


def test_code_changed_after_review_is_refused(tmp_path):
    store, run_id, sha = _awaiting(tmp_path)
    backend = tmp_path / "candidates" / run_id / "attempt-0" / "plugin" / "backend.py"
    backend.write_text(HUMAN_SOURCE + "\n\ndef extra():\n    return 1\n", encoding="utf-8")

    with pytest.raises(CandidateError) as error:
        store.approve(run_id, sha)

    assert error.value.code == "hash-mismatch"


def test_approved_code_is_installed_and_loaded_with_its_origin(tmp_path):
    store, run_id, sha = _awaiting(tmp_path)

    spec, source, approval = store.approve(run_id, sha)

    assert approval["author"] == "llm" and approval["backend_sha256"] == sha
    assert store.provenance(run_id)["review"]["by"] == "human (Desktop)"
    assert store.list()[0]["active"] is True
    registry = ActionRegistry.from_packages(_no_broadcast, store)
    snapshot = registry.get("focus-light").snapshot()
    assert snapshot["origin"]["author"] == "llm"
    assert snapshot["origin"]["run_id"] == run_id
    assert snapshot["package_sha256"] == sha
    with pytest.raises(CandidateError):
        store.approve(run_id, sha)


def test_an_installed_file_that_no_longer_matches_its_approval_is_ignored(tmp_path):
    store, run_id, sha = _awaiting(tmp_path)
    store.approve(run_id, sha)
    (tmp_path / "installed" / "focus-light" / "plugin" / "backend.py").write_text("def create_plugin():\n    return 1\n")

    registry = ActionRegistry.from_packages(_no_broadcast, store)

    assert registry.get("focus-light").snapshot()["origin"] == {"author": "human"}


def test_swapping_code_turns_the_led_off_first(tmp_path):
    store, run_id, sha = _awaiting(tmp_path)
    registry = ActionRegistry.from_packages(_no_broadcast, store)
    asyncio.run(registry.dispatch("focus-light", "start_focus", {"minutes": 5}))
    assert registry.get("focus-light").led_on is True

    spec, source, approval = store.approve(run_id, sha)
    snapshot = asyncio.run(registry.install(spec, source, sha, {"author": "llm"}))

    assert snapshot["circuit"]["led_on"] is False
    assert registry._leds["focus-light"].history[-1] is False


def test_rejection_is_final_and_reference_code_can_come_back(tmp_path):
    store, run_id, sha = _awaiting(tmp_path)
    store.reject(run_id)
    with pytest.raises(CandidateError):
        store.approve(run_id, sha)

    store2, run2, sha2 = _awaiting(tmp_path / "second")
    store2.approve(run2, sha2)
    assert store2.uninstall("focus-light") is True
    assert store2.installed() == []
    assert store2.list()[0]["active"] is False


def test_unknown_contract_and_bad_run_ids_are_refused(tmp_path):
    store = ActionCandidateStore(tmp_path)
    with pytest.raises(CandidateError):
        store.new_run_dir("relay-bomb")
    with pytest.raises(CandidateError):
        store.detail("../../etc")
