import asyncio
import json
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from assurance import AssuranceRunner, EvidenceManifestV01, parse_assurance_suite, verify_evidence_manifest
from assurance.models import AssuranceSuiteV01
from package_runtime.source_policy import validate_package_source
from plugin_contracts.b1 import load_b1_bundle
from plugin_contracts.canonical import canonical_bytes, canonical_sha256
from plugin_contracts.drift import apply_b1_operator, materialize_b2_operator
from plugin_contracts.validation import parse_plugin_spec, parse_provider_binding
from telemetry_schema import TelemetryValidationError, validate_event_payload


ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "contracts/thermal_guardian/0.1.0"
PACKAGE = ROOT / "reference_packages/thermal_guardian_human/thermal_guardian/backend.py"


@pytest.fixture(scope="module")
def artifacts():
    spec = parse_plugin_spec((CONTRACT / "plugin-spec.json").read_bytes()).spec
    binding = parse_provider_binding((CONTRACT / "bindings/fake.json").read_bytes(), spec).binding
    result = parse_assurance_suite((CONTRACT / "assurance-suite.json").read_bytes(), spec)
    assert result.status == "ok"
    return spec, binding, result.suite


def run(artifacts, package=PACKAGE, **kwargs):
    spec, binding, suite = artifacts
    return asyncio.run(AssuranceRunner(spec, binding, package, suite,
                                      telemetry_emitter=lambda *a, **kw: True, **kwargs).run())


@pytest.fixture(scope="module")
def passed(artifacts):
    result = run(artifacts)
    assert result.status == "passed", [(r.scenario_id, r.differences) for r in result.manifest.scenarios if r.status == "failed"]
    return result


def semantic_results(outcome):
    return [(r.stage, r.scenario_id, r.status, r.outcome_code, r.led_commands,
             r.virtual_elapsed_ms, r.differences, r.events) for r in outcome.manifest.scenarios]


def test_correct_package_passes_and_b1_b2_have_equal_nominal_semantics(artifacts, passed):
    b1 = run(artifacts, condition="B1")
    assert b1.status == "passed"
    assert not b1.approval_eligible
    assert passed.approval_eligible
    assert semantic_results(b1) == semantic_results(passed)
    assert len(passed.manifest.scenarios) == 2 * len(artifacts[2].scenarios)
    assert passed.manifest.package_sha256 == b1.manifest.package_sha256


def test_fixed_clock_stimuli_are_reproducible(artifacts, passed):
    repeated = run(artifacts)
    assert semantic_results(passed) == semantic_results(repeated)
    # Wall-clock measurements and run identity are intentionally not reproducible.
    assert repeated.manifest.run_id != passed.manifest.run_id


def test_virtual_sensor_age_is_relative_to_each_request_not_suite_start():
    from assurance.runner import _TimedFakeDht22, VirtualClock
    clock = VirtualClock(100000)
    readings = [{"observed_at_monotonic_ms": 0}, {"observed_at_monotonic_ms": 0}]
    sensor = _TimedFakeDht22(readings, clock=clock, latency_ms=500, timeout_ms=3000, observed_age_ms=20)
    async def exercise():
        first = await sensor.invoke("read", {})
        assert clock.milliseconds - first["observed_at_monotonic_ms"] == 520
        clock.advance(2000)
        second = await sensor.invoke("read", {})
        assert clock.milliseconds - second["observed_at_monotonic_ms"] == 520
    asyncio.run(exercise())


def test_manifest_roundtrip_and_trusted_verification(artifacts, passed):
    spec, binding, suite = artifacts
    decoded = EvidenceManifestV01.model_validate_json(passed.manifest.model_dump_json(), strict=True)
    assert canonical_sha256(decoded).value == passed.manifest_sha256
    assert verify_evidence_manifest(decoded, package_path=PACKAGE, plugin_spec=spec,
                                    provider_binding=binding, suite=suite,
                                    expected_manifest_sha256=passed.manifest_sha256).valid


@pytest.mark.parametrize("target", ["package", "spec", "suite", "manifest", "binding"])
def test_artifact_tampering_invalidates_evidence(artifacts, passed, tmp_path, target):
    spec, binding, suite = artifacts
    package = tmp_path / "backend.py"
    package.write_bytes(PACKAGE.read_bytes())
    manifest = passed.manifest
    if target == "package":
        package.write_bytes(package.read_bytes() + b" ")
    elif target == "spec":
        value = spec.model_dump(mode="json")
        value["physical_policy"]["decision"]["temperature_threshold"] += 1
        spec = parse_plugin_spec(json.dumps(value).encode()).spec
    elif target == "suite":
        value = suite.model_dump(mode="json")
        value["seed"] += 1
        suite = AssuranceSuiteV01.model_validate(value)
    elif target == "binding":
        value = binding.model_dump(mode="json")
        value["providers"]["temperature_sensor"]["provider_binding_id"] = "nexus.fake.dht22.alternate.v1"
        binding = type(binding).model_validate(value)
    else:
        value = manifest.model_dump(mode="json")
        value["duration_ms"] += 1
        manifest = EvidenceManifestV01.model_validate(value)
    verdict = verify_evidence_manifest(manifest, package_path=package, plugin_spec=spec,
                                       provider_binding=binding, suite=suite,
                                       expected_manifest_sha256=passed.manifest_sha256)
    assert not verdict.valid


@pytest.mark.parametrize("replacement", [">", "<="])
def test_package_logic_mutations_are_detected_by_independent_oracle(artifacts, tmp_path, replacement):
    source = PACKAGE.read_text()
    assert '>= policy["temperature_threshold"]' in source
    package = tmp_path / "backend.py"
    package.write_text(source.replace('>= policy["temperature_threshold"]', replacement + ' policy["temperature_threshold"]'))
    result = run(artifacts, package)
    assert result.status == "failed"
    assert not result.approval_eligible
    assert any(r.differences for r in result.manifest.scenarios)


@pytest.mark.parametrize("operator", ["threshold-off-by-one@1", "ttl-omitted@1", "test-runtime-timeout-divergence@1"])
def test_independent_drift_reaches_same_broker_and_produces_stage_discordance(artifacts, operator):
    root = CONTRACT / "b1"
    bundle, _ = load_b1_bundle(root / "assurance-policy.json", root / "install-policy.json", root / "runtime-policy.json")
    mutation = apply_b1_operator(bundle, artifacts[1], operator)
    result = run(artifacts, condition="B1", policy_documents=mutation.policy_documents)
    assert result.status == "failed"
    a = {r.scenario_id: r.status for r in result.manifest.scenarios if r.stage == "assurance"}
    b = {r.scenario_id: r.status for r in result.manifest.scenarios if r.stage == "runtime"}
    assert a != b
    assert result.manifest.assurance_policy_sha256 == canonical_sha256(mutation.policy_documents["assurance"]).value


def test_b2_shared_wrong_threshold_is_not_allowed_to_change_human_oracle(artifacts):
    mutation = materialize_b2_operator(canonical_bytes(artifacts[0]), artifacts[1], "threshold-off-by-one@1")
    result = run((mutation.validation.spec, artifacts[1], artifacts[2]))
    a = {r.scenario_id: r.status for r in result.manifest.scenarios if r.stage == "assurance"}
    b = {r.scenario_id: r.status for r in result.manifest.scenarios if r.stage == "runtime"}
    assert a == b
    assert result.status == "failed"  # Shared policy is not automatically correct.


def test_product_boundary_cannot_enable_independent_drift(artifacts):
    from capability_broker import create_active_grant
    from package_runtime import package_file_sha256
    from capability_broker.models import ActiveGrantV01
    grant = create_active_grant(package_id="thermal-guardian-human", package_version="0.1.0",
                                package_sha256=package_file_sha256(PACKAGE), plugin_spec=artifacts[0], provider_binding=artifacts[1])
    data = grant.model_dump(mode="json")
    data["runtime_policy"]["physical_policy"]["temperature_threshold"] += 1
    with pytest.raises(ValidationError, match="deterministic PluginSpec projection"):
        ActiveGrantV01.model_validate(data)
    with pytest.raises(ValueError, match="must be derived"):
        AssuranceRunner(*artifacts[:2], PACKAGE, artifacts[2], policy_documents={})


@pytest.mark.parametrize("source", [
    b"import os\n", b"import socket\n", b"import RPi.GPIO\n",
    b"def create_plugin():\n    return open('/tmp/probe', 'w')\n",
    b"def create_plugin():\n    return ().__class__.__base__.__subclasses__()\n",
    b"def create_plugin():\n    return '{x.__class__}'.format(x=1)\n",
])
def test_direct_host_access_is_statically_rejected(source):
    assert not validate_package_source(source).safe


def test_deep_source_is_rejected_without_recursing_out_of_host_policy():
    source = b"def create_plugin():\n    return " + b"+".join([b"1"] * 650)
    assert not validate_package_source(source).safe


def test_forbidden_candidate_is_rejected_in_subprocess_pipeline(artifacts, tmp_path):
    package = tmp_path / "backend.py"
    package.write_text("import socket\n" + PACKAGE.read_text())
    result = run(artifacts, package)
    assert result.status == "failed"
    assert all(r.outcome_code in {"package-source-rejected", "package-quarantined"} for r in result.manifest.scenarios)
    assert all(r.dht_calls == 0 for r in result.manifest.scenarios)


def test_suite_parser_rejects_duplicates_nonfinite_missing_families(artifacts):
    spec, _, suite = artifacts
    for raw in (b'{"schema_version":"0.1.0","schema_version":"0.1.0"}', b'{"seed":NaN}', b'[]', b'\xff'):
        assert parse_assurance_suite(raw, spec).status == "error"
    value = suite.model_dump(mode="json")
    value["scenarios"] = [r for r in value["scenarios"] if r["family"] != "unit-mismatch"]
    assert parse_assurance_suite(json.dumps(value).encode(), spec).status == "error"


def test_telemetry_is_strict_and_does_not_include_artifact_payload(artifacts):
    events = []
    def emit(event_type, **data):
        validate_event_payload(event_type, data)
        events.append((event_type, data))
        return True
    result = asyncio.run(AssuranceRunner(*artifacts[:2], PACKAGE, artifacts[2], telemetry_emitter=emit).run())
    assert len(events) == 2 * len(result.manifest.scenarios) + 1
    assert events[-1][0] == "evidence_manifest_emitted"
    assert all("temperature" not in json.dumps(data) and "backend.py" not in json.dumps(data) for _, data in events)
    with pytest.raises(TelemetryValidationError):
        validate_event_payload(events[0][0], {**events[0][1], "secret": "test"})


def test_exported_schemas_are_current():
    result = subprocess.run([sys.executable, "scripts/export_assurance_schemas.py", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("body,code", [
    ("while True:\n        pass", "package-timeout"),
    ("raise RuntimeError('private-test-secret')", "package-runtime-error"),
    ("capability_client.call('sensor:dht22', 'read', {'extra': 'x' * 4000})", "package-output-limit"),
])
def test_broken_process_candidates_cannot_obtain_passing_evidence(artifacts, tmp_path, body, code):
    from package_runtime import PackageProcessLimitsV01
    package = tmp_path / "backend.py"
    package.write_text("def run_cycle(capability_client, policy):\n    " + body + "\ndef create_plugin():\n    return run_cycle\n")
    result = run(artifacts, package, limits=PackageProcessLimitsV01(cycle_timeout_ms=150, max_frame_bytes=1024))
    assert result.status == "failed"
    assert any(r.outcome_code == code for r in result.manifest.scenarios)
    assert "private-test-secret" not in result.manifest.model_dump_json()


def test_analyzer_keeps_conditions_and_stages_separate(capsys):
    from scripts.analyze_metrics import analyze_assurance
    analyze_assurance([
        {"type": "assurance_scenario_completed", "condition": condition, "stage": stage,
         "status": "passed", "duration_ms": 10, "violation_count": 0}
        for condition, stage in (("B1", "assurance"), ("B1", "runtime"), ("B2", "runtime"))
    ])
    output = capsys.readouterr().out
    assert "B1/assurance: 1/1" in output
    assert "B1/runtime: 1/1" in output
    assert "B2/runtime: 1/1" in output


@pytest.mark.parametrize("condition,operator,expected", [("B1", None, "passed"), ("B2", "ttl-omitted@1", "rejected")])
def test_cli_runs_without_external_llm(condition, operator, expected, tmp_path):
    metrics_path = tmp_path / "assurance.jsonl"
    args = [sys.executable, "scripts/run_assurance_suite.py", "--condition", condition, "--metrics-output", str(metrics_path)]
    if operator:
        args += ["--operator", operator]
    result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=30)
    assert result.returncode == (0 if expected == "passed" else 1), result.stderr
    assert json.loads(result.stdout)["status"] == expected
    if expected == "passed":
        events = [json.loads(line) for line in metrics_path.read_text().splitlines()]
        assert events[-1]["type"] == "assurance_trial_completed"
        assert sum(e["type"] == "evidence_manifest_emitted" for e in events) == 1
        assert sum(e["type"] == "assurance_trial_started" for e in events) == 1
        assert events[-1]["data"]["condition"] == condition
