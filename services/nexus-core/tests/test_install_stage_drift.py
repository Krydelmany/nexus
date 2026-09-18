import asyncio
import json
import sys

import metrics
import pytest

from assurance.install import default_fake_registry, evaluate_install_stage
from plugin_contracts.b1 import load_b1_bundle
from plugin_contracts.drift import _bundle_documents, apply_b1_operator
from plugin_contracts.experimental import EvaluableInstallPolicyV01
from plugin_contracts.models import ProviderBindingV01
from plugin_contracts.validation import parse_plugin_spec, parse_provider_binding
from scripts import run_assurance_suite as cli


def _artifacts():
    spec = parse_plugin_spec((cli.CONTRACT_ROOT / "plugin-spec.json").read_bytes()).spec
    binding = parse_provider_binding((cli.CONTRACT_ROOT / "bindings/fake.json").read_bytes(), spec).binding
    root = cli.CONTRACT_ROOT / "b1"
    bundle, _ = load_b1_bundle(root / "assurance-policy.json", root / "install-policy.json", root / "runtime-policy.json")
    return binding, EvaluableInstallPolicyV01.model_validate(_bundle_documents(bundle)["install"], strict=True)


def test_evaluate_install_stage_accepts_nominal_contract():
    binding, policy = _artifacts()
    assert evaluate_install_stage(policy, binding, default_fake_registry()) is None


@pytest.mark.parametrize("operator,expected", [
    ("operation-renamed@1", "install-binding-operation-mismatch"),
    ("binding-stage-swap@1", "install-binding-unavailable"),
])
def test_evaluate_install_stage_rejects_drift(operator, expected):
    binding, _ = _artifacts()
    root = cli.CONTRACT_ROOT / "b1"
    bundle, _ = load_b1_bundle(root / "assurance-policy.json", root / "install-policy.json", root / "runtime-policy.json")
    mutation = apply_b1_operator(bundle, binding, operator)
    policy = EvaluableInstallPolicyV01.model_validate(mutation.policy_documents["install"], strict=True)
    effective_binding = ProviderBindingV01.model_validate(mutation.binding_documents["install"], strict=True)
    assert evaluate_install_stage(policy, effective_binding, default_fake_registry()) == expected


def test_evaluate_install_stage_rejects_missing_provider():
    binding, policy = _artifacts()
    missing = binding.model_copy(update={"providers": {"status_led": binding.providers.status_led}})
    assert evaluate_install_stage(policy, missing, default_fake_registry()) == "install-binding-missing"


@pytest.fixture
def isolated_writer(monkeypatch):
    monkeypatch.setattr(metrics, "_queue", asyncio.Queue())
    monkeypatch.setattr(metrics, "_health", metrics._WriterHealth())
    monkeypatch.setattr(metrics, "_writer_task", None)


@pytest.mark.parametrize("condition,operator,code", [
    ("B1", "operation-renamed@1", "install-binding-operation-mismatch"),
    ("B2", "operation-renamed@1", "operator-contract-rejected"),
    ("B1", "binding-stage-swap@1", "install-binding-unavailable"),
    ("B2", "binding-stage-swap@1", "install-binding-unavailable"),
])
def test_install_drift_cli_persists_contract_rejection(tmp_path, monkeypatch, isolated_writer, capsys, condition, operator, code):
    output = tmp_path / "trials.jsonl"
    monkeypatch.setattr(sys, "argv", ["run_assurance_suite.py", "--condition", condition,
                                       "--operator", operator, "--metrics-output", str(output)])
    assert cli.main() == 1
    assert json.loads(capsys.readouterr().out)["code"] == code
    events = [json.loads(line) for line in output.read_text().splitlines()]
    completed = events[-1]["data"]
    assert [event["type"] for event in events] == ["assurance_trial_started", "assurance_trial_completed"]
    assert completed["outcome"] == "contract_rejected"
    assert completed["reason_code"] == code
    if condition == "B1":
        assert completed["rejection_codes"] == [code]
    else:
        assert completed["rejection_codes"]
    assert completed["manifest_id"] is None and completed["manifest_sha256"] is None
