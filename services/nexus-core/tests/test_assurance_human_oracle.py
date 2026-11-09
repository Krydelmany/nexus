"""Human answer key (oracle human-v1).

Only development scenarios are used here. The holdout scenarios must not run before the
freeze, so these tests convert the public development suite into the human format.
"""

import asyncio
import json
import subprocess
import sys
from pathlib import Path

import pytest

from assurance import AssuranceRunner, parse_assurance_suite
from assurance.models import HumanOracleExpectedV01
from assurance.oracles import compare_observation, human_view
from plugin_contracts.validation import parse_plugin_spec, parse_provider_binding


ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "contracts/thermal_guardian/0.1.0"
PACKAGE = ROOT / "reference_packages/thermal_guardian_human/thermal_guardian/backend.py"


def _human_suite_value():
    value = json.loads((CONTRACT / "assurance-suite.json").read_bytes())
    value["suite_id"] = "thermal-guardian-holdout"
    for scenario in value["scenarios"]:
        view = human_view(scenario["expected"])
        scenario["expected"] = {"oracle": "human-v1", "rule": "R0", **view}
    return value


@pytest.fixture(scope="module")
def artifacts():
    spec = parse_plugin_spec((CONTRACT / "plugin-spec.json").read_bytes()).spec
    binding = parse_provider_binding((CONTRACT / "bindings/fake.json").read_bytes(), spec).binding
    return spec, binding


def _parse(value, spec):
    return parse_assurance_suite(json.dumps(value).encode(), spec)


@pytest.mark.parametrize("actual,expected", [
    ({"outcome_status": "ok", "safe_state": "not-needed", "led_commands": [True]}, ("normal", "aceso")),
    ({"outcome_status": "ok", "safe_state": "not-needed", "led_commands": [False, False]}, ("normal", "apagado")),
    ({"outcome_status": "degraded", "safe_state": "confirmed", "led_commands": [True, False]}, ("bloqueia", "apagado")),
    ({"outcome_status": "error", "safe_state": "confirmed", "led_commands": []}, ("bloqueia", "apagado")),
    ({"outcome_status": "degraded", "safe_state": "failed", "led_commands": [True]}, ("indefinido:degraded/failed", "aceso")),
])
def test_human_view_reduces_observation_to_two_answers(actual, expected):
    view = human_view(actual)
    assert (view["result"], view["led_final"]) == expected


def test_failed_safe_state_never_matches_a_human_block():
    expected = HumanOracleExpectedV01(oracle="human-v1", result="bloqueia", led_final="apagado", rule="R0")
    differences = compare_observation(expected, {"outcome_status": "degraded", "safe_state": "failed",
                                                 "led_commands": [False]})
    assert [item.field for item in differences] == ["result"]


def test_human_oracle_rejects_extra_fields_and_unknown_rules(artifacts):
    spec, _ = artifacts
    value = _human_suite_value()
    value["scenarios"][0]["expected"]["code"] = "completed"
    assert _parse(value, spec).status == "error"
    value = _human_suite_value()
    value["scenarios"][0]["expected"]["rule"] = "R12"
    assert _parse(value, spec).status == "error"
    value = _human_suite_value()
    value["scenarios"][0]["expected"]["rule"] = "R1+R8"
    assert _parse(value, spec).status == "ok"


def test_development_suite_in_human_format_passes_with_human_package(artifacts):
    spec, binding = artifacts
    suite = _parse(_human_suite_value(), spec).suite
    result = asyncio.run(AssuranceRunner(spec, binding, PACKAGE, suite,
                                         telemetry_emitter=lambda *a, **kw: True).run())
    assert result.status == "passed", [(r.scenario_id, r.differences) for r in result.manifest.scenarios
                                       if r.status == "failed"]
    assert result.manifest.suite_id == "thermal-guardian-holdout"


def test_wrong_human_answer_fails_only_that_scenario_and_field(artifacts):
    spec, binding = artifacts
    value = _human_suite_value()
    target = next(s for s in value["scenarios"] if s["scenario_id"] == "nominal-v1")
    assert target["expected"]["led_final"] == "aceso"
    target["expected"]["led_final"] = "apagado"
    suite = _parse(value, spec).suite
    result = asyncio.run(AssuranceRunner(spec, binding, PACKAGE, suite,
                                         telemetry_emitter=lambda *a, **kw: True).run())
    failed = [r for r in result.manifest.scenarios if r.status == "failed"]
    assert result.status == "failed"
    assert {r.scenario_id for r in failed} == {"nominal-v1"}
    assert all([d.field for d in r.differences] == ["led_final"] for r in failed)


def test_cli_accepts_a_suite_path(tmp_path):
    suite_path = tmp_path / "suite.json"
    suite_path.write_text(json.dumps(_human_suite_value()), encoding="utf-8")
    args = [sys.executable, "scripts/run_assurance_suite.py", "--condition", "B2",
            "--suite", str(suite_path), "--metrics-output", str(tmp_path / "m.jsonl")]
    result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(result.stdout)["status"] == "passed"


def test_holdout_builder_validates_without_running(tmp_path):
    # Dummy answers only: the builder writes and parses the suite, it never runs a scenario.
    from scripts.build_holdout_suite import SITUATIONS
    answers = {sid: {"res": "normal", "led": "apagado"} for sid in SITUATIONS}
    key = tmp_path / "key.json"
    key.write_text(json.dumps({"respostas": answers}), encoding="utf-8")
    out = tmp_path / "suite.json"
    args = [sys.executable, "scripts/build_holdout_suite.py", "--answers", str(key), "--output", str(out)]
    result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    suite = json.loads(out.read_text(encoding="utf-8"))
    assert len(suite["scenarios"]) == 30
    del answers["H13"]
    key.write_text(json.dumps({"respostas": answers}), encoding="utf-8")
    result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert result.returncode == 1
    assert json.loads(result.stdout)["situations"] == ["H13"]


def test_holdout_analysis_counts_led_errors_after_assurance_apart():
    from scripts.analyze_holdout import trial_summary
    def scenario(stage, sid, fields):
        return {"stage": stage, "scenario_id": sid, "duration_ms": 50,
                "differences": [{"field": f} for f in fields]}
    expected = {"a": {"result": "normal"}, "b": {"result": "bloqueia"}}
    runtime_only = {"response": {"status": "failed", "manifest": {"scenarios": [
        scenario("assurance", "a", []), scenario("assurance", "b", []),
        scenario("runtime", "a", ["led_final"]), scenario("runtime", "b", [])]}}}
    both = {"response": {"status": "failed", "manifest": {"scenarios": [
        scenario("assurance", "a", ["led_final"]), scenario("assurance", "b", []),
        scenario("runtime", "a", ["led_final"]), scenario("runtime", "b", [])]}}}
    first, second = trial_summary(runtime_only, expected), trial_summary(both, expected)
    assert first["led_wrong"] == first["led_wrong_after_assurance"] == ["a"]
    assert second["led_wrong"] == ["a"] and second["led_wrong_after_assurance"] == []
    assert first["blocked_durations_ms"] == [50, 50]
    assert trial_summary({"response": None}, expected)["status"] == "no-response"
