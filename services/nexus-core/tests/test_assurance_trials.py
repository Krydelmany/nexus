import argparse
import asyncio
import json
import shutil
import subprocess
import sys
from uuid import uuid4

import pytest
import pydantic

import metrics
from assurance_trial_schema import AssuranceTrialStartedData, AssuranceTrialCompletedData
from scripts import run_assurance_suite as cli
from scripts.analyze_assurance_trials import analyze_trials, load_trial_events


@pytest.fixture
def isolated_writer(monkeypatch):
    monkeypatch.setattr(metrics, "_queue", asyncio.Queue())
    monkeypatch.setattr(metrics, "_health", metrics._WriterHealth())
    monkeypatch.setattr(metrics, "_writer_task", None)
    monkeypatch.setattr(metrics, "_LOG_FILE", metrics._LOG_FILE)


def arguments(tmp_path, **overrides):
    values = dict(condition="B2", operator="ttl-omitted@1", package=cli.DEFAULT_PACKAGE,
                  package_id=None, metrics_output=tmp_path / "trials.jsonl",
                  trial_id=None, pair_id=None, code_ref=None, suite=None)
    values.update(overrides)
    return argparse.Namespace(**values)


def records(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_early_rejection_is_persisted_with_no_fabricated_manifest(tmp_path):
    output = tmp_path / "early.jsonl"
    result = subprocess.run(
        [sys.executable, "scripts/run_assurance_suite.py", "--condition", "B2",
         "--operator", "ttl-omitted@1", "--metrics-output", str(output)],
        cwd=cli.CORE_ROOT, capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 1, result.stderr
    assert json.loads(result.stdout)["status"] == "rejected"
    events = records(output)
    assert [row["type"] for row in events] == ["assurance_trial_started", "assurance_trial_completed"]
    start = AssuranceTrialStartedData.model_validate(events[0]["data"])
    end = AssuranceTrialCompletedData.model_validate(events[1]["data"])
    assert start.trial_id == end.trial_id == events[0]["correlation_id"] == events[1]["correlation_id"]
    assert end.outcome == "contract_rejected"
    assert end.final_stage == "operator"
    assert end.manifest_id is None and end.manifest_sha256 is None
    assert end.provenance.backend_sha256
    assert end.provenance.suite_bytes_sha256
    assert end.provenance.effective_spec_sha256 is None
    assert end.environment.pydantic == pydantic.__version__
    assert "temperature" not in json.dumps(end.model_dump())


@pytest.mark.parametrize("file,stage", [
    ("plugin-spec.json", "spec"), ("bindings/fake.json", "binding"), ("assurance-suite.json", "suite"),
])
def test_invalid_contracts_are_terminal_trials(tmp_path, monkeypatch, isolated_writer, capsys, file, stage):
    contract = tmp_path / "contract"
    shutil.copytree(cli.CONTRACT_ROOT, contract)
    (contract / file).write_text("{}")
    monkeypatch.setattr(cli, "CONTRACT_ROOT", contract)
    args = arguments(tmp_path, operator=None)
    assert asyncio.run(cli.run_with_metrics(args)) == 1
    assert json.loads(capsys.readouterr().out)["status"] == "rejected"
    end = records(args.metrics_output)[-1]["data"]
    assert end["outcome"] == "contract_rejected" and end["final_stage"] == stage
    assert end["manifest_id"] is None


def test_missing_package_is_input_error(tmp_path, isolated_writer, capsys):
    args = arguments(tmp_path, package=tmp_path / "private-does-not-exist.py")
    assert asyncio.run(cli.run_with_metrics(args)) == 2
    output = capsys.readouterr().out
    assert "private-does-not-exist" not in output
    end = records(args.metrics_output)[-1]["data"]
    assert end["outcome"] == "input_invalid"
    assert end["final_stage"] == "package"
    assert end["provenance"]["backend_sha256"] is None


def test_oversized_contract_is_rejected_without_hashing_a_prefix(tmp_path, monkeypatch, isolated_writer, capsys):
    contract = tmp_path / "contract"
    shutil.copytree(cli.CONTRACT_ROOT, contract)
    (contract / "plugin-spec.json").write_bytes(b" " * (cli.MAX_CONTRACT_DOCUMENT_BYTES + 1))
    monkeypatch.setattr(cli, "CONTRACT_ROOT", contract)
    args = arguments(tmp_path)
    assert asyncio.run(cli.run_with_metrics(args)) == 1
    assert json.loads(capsys.readouterr().out)["code"] == "document-too-large"
    end = records(args.metrics_output)[-1]["data"]
    assert end["outcome"] == "contract_rejected" and end["final_stage"] == "spec"
    assert end["provenance"]["spec_bytes_sha256"] is None


@pytest.mark.parametrize("cancelled", [False, True])
def test_harness_error_and_cancellation_remain_distinct(tmp_path, monkeypatch, isolated_writer, capsys, cancelled):
    async def broken(*args):
        if cancelled:
            raise asyncio.CancelledError()
        raise RuntimeError("private-test-secret")
    monkeypatch.setattr(cli, "run", broken)
    args = arguments(tmp_path)
    assert asyncio.run(cli.run_with_metrics(args)) == (130 if cancelled else 2)
    assert "private-test-secret" not in capsys.readouterr().out
    events = records(args.metrics_output)
    assert len(events) == 2
    assert events[-1]["data"]["outcome"] == ("cancelled" if cancelled else "harness_error")


@pytest.mark.parametrize("startup", [False, True])
def test_persistence_failure_never_reports_completed_collection(tmp_path, isolated_writer, capsys, startup):
    destination = tmp_path / "missing" / "parent" / "file.jsonl" if startup else tmp_path
    args = arguments(tmp_path, metrics_output=destination)
    assert asyncio.run(cli.run_with_metrics(args)) == 2
    assert json.loads(capsys.readouterr().out)["code"] == "assurance-telemetry-incomplete"


def trial_events(condition="B1", pair_id=None):
    start = dict(trial_schema_version="0.1.0", experiment_version="v0.1-implementation-freeze",
                 trial_id=str(uuid4()), pair_id=pair_id, condition=condition, operator_id="ttl-omitted@1",
                 package_id="thermal-guardian-human", package_version="0.1.0", code_ref="a" * 40,
                 environment=dict(python="3.12.13", pydantic="2.12.5", platform="linux", machine="x86_64"))
    completed = dict(start, outcome="contract_rejected", final_stage="operator",
                     reason_code="operator-contract-rejected", rejection_codes=["validation-error"],
                     provenance=dict(backend_sha256="b" * 64, spec_bytes_sha256="c" * 64,
                                     binding_bytes_sha256="d" * 64, suite_bytes_sha256="e" * 64),
                     duration_ms=2)
    return [{"type": "assurance_trial_started", "data": start},
            {"type": "assurance_trial_completed", "data": completed}]


def test_pairs_include_early_rejection_without_assigning_causal_rates():
    pair_id = str(uuid4())
    report = analyze_trials(trial_events("B1", pair_id) + trial_events("B2", pair_id))
    assert report["trials_completed"] == 2
    assert report["pairs"][0]["status"] == "compatible"
    assert report["outcomes"] == {"contract_rejected": 2}
    assert report["stage_diagnostics"] == []
    assert not report["causal_rates_computed"]


@pytest.mark.parametrize("damage,expected", [
    ("missing", "missing-condition"), ("duplicate", "duplicate-condition"),
    ("backend", "incompatible-inputs"), ("unknown-hash", "incompatible-inputs"),
    ("environment", "incompatible-inputs"), ("operator", "incompatible-inputs"),
])
def test_pairing_rejects_missing_duplicate_or_incompatible_inputs(damage, expected):
    pair_id = str(uuid4())
    left, right = trial_events("B1", pair_id), trial_events("B2", pair_id)
    if damage == "missing":
        right = []
    elif damage == "duplicate":
        right += trial_events("B2", pair_id)
    elif damage in {"backend", "unknown-hash"}:
        right[-1]["data"]["provenance"]["backend_sha256"] = "f" * 64 if damage == "backend" else None
    elif damage == "environment":
        for row in right:
            row["data"]["environment"] = dict(row["data"]["environment"], python="3.10.0")
    else:
        for row in right:
            row["data"]["operator_id"] = "nominal"
    assert analyze_trials(left + right)["pairs"][0]["status"] == expected


@pytest.mark.parametrize("damage", ["missing-end", "duplicate-end", "context", "bad-record"])
def test_incomplete_or_corrupt_trials_do_not_enter_completed_counts(damage):
    events = trial_events()
    if damage == "missing-end":
        events.pop()
    elif damage == "duplicate-end":
        events.append(events[-1])
    elif damage == "context":
        events[-1]["data"]["condition"] = "B2"
    else:
        events[-1]["data"]["provenance"]["backend_sha256"] = "not-a-hash"
    report = analyze_trials(events)
    assert report["record_errors"]
    assert report["trials_completed"] == 0


def test_unpaired_and_unversioned_trials_are_visible():
    events = trial_events()
    for event in events:
        event["data"]["code_ref"] = None
    report = analyze_trials(events)
    assert report["unpaired_trial_ids"] == report["unversioned_trial_ids"]
    assert len(report["unpaired_trial_ids"]) == 1


def test_loader_exposes_truncated_json_instead_of_skipping_it(tmp_path):
    source = tmp_path / "truncated.jsonl"
    source.write_text('{"schema_version":')
    events, problems = load_trial_events(source)
    assert not events
    assert problems == [{"line": 1, "code": "invalid-telemetry-line"}]


def test_analyzer_cli_fails_for_missing_file_or_empty_dataset(tmp_path):
    source = tmp_path / "empty.jsonl"
    args = [sys.executable, "scripts/analyze_assurance_trials.py", "--input", str(source)]
    missing = subprocess.run(args, cwd=cli.CORE_ROOT, capture_output=True, text=True)
    assert missing.returncode == 2
    source.write_text("")
    empty = subprocess.run(args, cwd=cli.CORE_ROOT, capture_output=True, text=True)
    assert empty.returncode == 1
    assert json.loads(empty.stdout)["coverage_status"] == "incomplete"
