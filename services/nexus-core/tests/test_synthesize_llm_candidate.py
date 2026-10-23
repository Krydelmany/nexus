from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from package_runtime import source_policy
from scripts import synthesize_llm_candidate as synth

CORE_ROOT = Path(__file__).resolve().parents[1]
HUMAN_BACKEND = CORE_ROOT / "reference_packages" / "thermal_guardian_human" / "thermal_guardian" / "backend.py"

VALID_BACKEND = '''"""Candidate."""


def run_cycle(capability_client, policy):
    return {"status": "ok"}


def create_plugin():
    return run_cycle
'''
UNSAFE_BACKEND = "import os\n\n\ndef create_plugin():\n    return os\n"


def _reply(code: str | None, *, text: str | None = None):
    body = text if text is not None else f"Here it is.\n```python\n{code}```\n"
    return SimpleNamespace(text=body, model="fake-model", tokens_in=10, tokens_out=20, finish_reason="stop")


class ScriptedGenerator:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls: list[list[dict]] = []

    async def __call__(self, messages):
        self.calls.append([dict(message) for message in messages])
        return self.replies.pop(0)


def _evidence(status: str) -> dict:
    scenarios = [{"scenario_id": "nominal-v1", "family": "nominal", "status": "passed", "differences": []}]
    if status == "failed":
        scenarios.append({
            "scenario_id": "unit-mismatch-v1",
            "family": "unit-mismatch",
            "status": "failed",
            "differences": [{"field": "code", "expected": "reading-invalid", "actual": "completed",
                             "policy_pointer": "/physical_policy", "event_index": None}],
        })
    # Same shape run_assurance_suite.py prints: evidence nested under "manifest".
    return {
        "status": status,
        "approval_eligible": status == "passed",
        "manifest": {"status": status, "summary": {"total": len(scenarios)}, "scenarios": scenarios},
        "manifest_sha256": "0" * 64,
    }


def _run(generator, tmp_path, evaluate, **kwargs):
    return asyncio.run(synth.synthesize(
        generator, tmp_path / "run", evaluate, params={"temperature": 0.2}, provider_label="fake", **kwargs
    ))


def test_passing_candidate_stops_at_human_review_with_matching_hash(tmp_path):
    generator = ScriptedGenerator(_reply(VALID_BACKEND))
    evaluated = []

    def evaluate(backend):
        evaluated.append(backend)
        return {"B1": _evidence("passed"), "B2": _evidence("passed")}

    provenance = _run(generator, tmp_path, evaluate)

    assert provenance["status"] == "awaiting-human-review"
    assert len(provenance["attempts"]) == 1
    backend = tmp_path / "run" / provenance["candidate"]["backend"]
    assert backend == evaluated[0]
    assert provenance["candidate"]["backend_sha256"] == hashlib.sha256(backend.read_bytes()).hexdigest()
    saved = json.loads((tmp_path / "run" / "provenance.json").read_text(encoding="utf-8"))
    assert saved["prompt_version"] == synth.PROMPT_VERSION
    assert saved["attempts"][0]["kind"] == "creation"
    assert saved["attempts"][0]["tokens_out"] == 20


def test_source_policy_violation_is_repaired_with_facts_only(tmp_path):
    generator = ScriptedGenerator(_reply(UNSAFE_BACKEND), _reply(VALID_BACKEND))

    provenance = _run(generator, tmp_path, lambda _: {"B1": _evidence("passed"), "B2": _evidence("passed")})

    assert provenance["status"] == "awaiting-human-review"
    assert provenance["repairs_used"] == 1
    assert provenance["attempts"][0]["diagnostic"] == {
        "source_policy_violations": ["blocked-syntax:Import", "module-level-execution"]
    }
    repair_request = generator.calls[1]
    assert [message["role"] for message in repair_request] == ["user", "model", "user"]
    assert "blocked-syntax:Import" in repair_request[-1]["content"]


def test_budget_is_two_repairs_and_failed_candidate_is_not_eligible(tmp_path):
    generator = ScriptedGenerator(*[_reply(VALID_BACKEND) for _ in range(3)])

    provenance = _run(generator, tmp_path, lambda _: {"B1": _evidence("passed"), "B2": _evidence("failed")})

    assert provenance["status"] == "rejected-budget-exhausted"
    assert len(generator.calls) == 3
    assert "candidate" not in provenance
    facts = provenance["attempts"][-1]["diagnostic"]["assurance"]["B2"]["failed_scenarios"]
    assert facts == [{
        "scenario_id": "unit-mismatch-v1",
        "family": "unit-mismatch",
        "differences": [{"field": "code", "expected": "reading-invalid", "actual": "completed"}],
    }]
    assert "unit-mismatch-v1" in generator.calls[-1][-1]["content"]


def test_missing_code_block_counts_as_an_attempt(tmp_path):
    generator = ScriptedGenerator(_reply(None, text="I cannot do that."), _reply(VALID_BACKEND))

    provenance = _run(generator, tmp_path, lambda _: {"B1": _evidence("passed"), "B2": _evidence("passed")})

    assert provenance["attempts"][0]["diagnostic"] == {"static_check": "no-python-block"}
    assert provenance["status"] == "awaiting-human-review"


def test_without_linux_evaluation_the_run_stops_unapproved(tmp_path):
    provenance = _run(ScriptedGenerator(_reply(VALID_BACKEND)), tmp_path, None)

    assert provenance["status"] == "evaluation-unavailable"
    assert "candidate" not in provenance


def test_provider_failure_is_recorded_and_does_not_spend_a_repair(tmp_path):
    class TimedOut(Exception):
        pass

    async def failing(messages):
        raise RuntimeError("falha de rede:") from TimedOut()

    provenance = _run(failing, tmp_path, lambda _: {"B1": _evidence("passed"), "B2": _evidence("passed")})

    assert provenance["status"] == "aborted-provider-error"
    assert provenance["repairs_used"] == 0
    assert provenance["attempts"][0]["provider_error"] == "RuntimeError: falha de rede: (caused by TimedOut)"
    assert "candidate" not in provenance
    assert json.loads((tmp_path / "run" / "provenance.json").read_text())["status"] == "aborted-provider-error"


def test_run_directory_is_never_reused(tmp_path):
    (tmp_path / "run").mkdir()

    try:
        _run(ScriptedGenerator(_reply(VALID_BACKEND)), tmp_path, None)
    except FileExistsError:
        return
    raise AssertionError("an existing run directory must not be overwritten")


def test_generator_context_excludes_hidden_material():
    context = synth.SYSTEM_PROMPT + synth.build_creation_message()
    suite = json.loads((CORE_ROOT / "contracts/thermal_guardian/0.1.0/assurance-suite.json").read_text("utf-8"))

    for scenario in suite["scenarios"]:
        assert scenario["scenario_id"] not in context
    assert "blocked_state" not in context  # human package helper
    assert HUMAN_BACKEND.read_text(encoding="utf-8") not in context
    assert '"plugin_id": "thermal-guardian"' in context  # the contract itself is provided


def test_prompt_lists_every_name_blocked_by_the_source_policy():
    for name in source_policy._BLOCKED_NAMES:
        assert name in synth.SYSTEM_PROMPT


def test_extract_python_uses_the_last_block():
    text = "```python\nfirst\n```\nfix:\n```python\nsecond\n```"

    assert synth.extract_python(text) == "second\n"
    assert synth.extract_python("no code") is None


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Package runner requires Linux")
def test_facts_from_the_real_suite_output_are_not_empty(tmp_path):
    response = synth.run_assurance(HUMAN_BACKEND, "B2", tmp_path / "assurance.v1.jsonl")

    facts = synth.assurance_facts(response)

    assert facts["status"] == "passed"
    assert facts["summary"]["total"] > 0


def test_non_evidence_responses_are_reduced_to_status_and_code():
    assert synth.assurance_facts({"status": "rejected", "code": "binding-invalid", "x": 1}) == {
        "status": "rejected",
        "code": "binding-invalid",
    }
