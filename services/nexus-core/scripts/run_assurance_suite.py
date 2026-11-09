#!/usr/bin/env python3
"""Run local assurance; every attempted trial is recorded, including early rejection."""

import argparse
import asyncio
import hashlib
import json
import re
import sys
from pathlib import Path
from uuid import UUID

CORE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE_ROOT))

from assurance import AssuranceRunner, parse_assurance_suite
from assurance.install import default_fake_registry, evaluate_install_stage
from assurance.validation import MAX_ASSURANCE_DOCUMENT_BYTES
from assurance.trials import TrialAbort, TrialRecorder
from metrics import log_event, start_writer, stop_writer, telemetry_health, telemetry_scope
from package_runtime import package_file_sha256
from plugin_contracts.b1 import load_b1_bundle
from plugin_contracts.canonical import canonical_sha256
from plugin_contracts.derivation import materialize_derived_policy_bundle
from plugin_contracts.drift import apply_b1_operator, materialize_b2_operator, OPERATORS
from plugin_contracts.experimental import EvaluableInstallPolicyV01
from plugin_contracts.models import ProviderBindingV01
from plugin_contracts.validation import MAX_CONTRACT_DOCUMENT_BYTES, parse_plugin_spec, parse_provider_binding


CONTRACT_ROOT = CORE_ROOT / "contracts/thermal_guardian/0.1.0"
DEFAULT_PACKAGE = CORE_ROOT / "reference_packages/thermal_guardian_human/thermal_guardian/backend.py"


def _require_contract(result, code):
    if result.status != "ok":
        raise TrialAbort("contract_rejected", code, result.issues)
    return result


def _read_contract_input(path, limit):
    with path.open("rb") as source:
        raw = source.read(limit + 1)
    if len(raw) > limit:
        # A prefix is not the digest of the original document; leave its hash unknown.
        raise TrialAbort("contract_rejected", "document-too-large")
    return raw


async def run(args, trial):
    # Capture planned input digests before validation so early rejections remain pairable.
    raw = {}
    for name, path in (("spec", CONTRACT_ROOT / "plugin-spec.json"), ("binding", CONTRACT_ROOT / "bindings/fake.json"),
                       ("suite", args.suite or CONTRACT_ROOT / "assurance-suite.json")):
        trial.stage = name
        limit = MAX_ASSURANCE_DOCUMENT_BYTES if name == "suite" else MAX_CONTRACT_DOCUMENT_BYTES
        raw[name] = _read_contract_input(path, limit)
        setattr(trial.provenance, f"{name}_bytes_sha256", hashlib.sha256(raw[name]).hexdigest())
    trial.stage = "package"
    trial.provenance.backend_sha256 = package_file_sha256(args.package)
    trial.stage = "spec"
    spec = _require_contract(parse_plugin_spec(raw["spec"]), "pluginspec-invalid").spec
    trial.provenance.base_spec_sha256 = canonical_sha256(spec).value
    trial.stage = "binding"
    binding = _require_contract(parse_provider_binding(raw["binding"], spec), "binding-invalid").binding
    documents = None
    install_document = None
    if args.condition == "B1":
        root = CONTRACT_ROOT / "b1"
        bundle, _ = load_b1_bundle(root / "assurance-policy.json", root / "install-policy.json", root / "runtime-policy.json")
        documents = bundle.model_dump(mode="json")
        install_document = documents["install"]
    else:
        bundle, _ = materialize_derived_policy_bundle(spec)
        install_document = bundle.install.model_dump(mode="json")
    if args.operator:
        trial.stage = "operator"
        if args.condition == "B1":
            mutation = apply_b1_operator(bundle, binding, args.operator)
            documents = mutation.policy_documents
            install_document = documents["install"]
            binding = ProviderBindingV01.model_validate(mutation.binding_documents["install"], strict=True)
        else:
            mutation = materialize_b2_operator(spec.model_dump_json().encode(), binding, args.operator)
            _require_contract(mutation.validation, "operator-contract-rejected")
            spec, binding = mutation.validation.spec, mutation.provider_binding
            install_document = mutation.policy_bundle.install.model_dump(mode="json")
    try:
        install_policy = EvaluableInstallPolicyV01.model_validate(install_document, strict=True)
    except ValueError as exc:
        raise TrialAbort("contract_rejected", "install-policy-invalid", ("install-policy-invalid",)) from exc
    if not args.operator:
        trial.stage = "binding"
    rejection_code = evaluate_install_stage(install_policy, binding, default_fake_registry())
    if rejection_code is not None:
        raise TrialAbort("contract_rejected", rejection_code, (rejection_code,))
    trial.provenance.effective_spec_sha256 = canonical_sha256(spec).value
    trial.provenance.effective_binding_sha256 = canonical_sha256(binding).value
    trial.stage = "suite"
    suite = _require_contract(parse_assurance_suite(raw["suite"], spec), "suite-invalid").suite
    trial.stage = "assurance"
    return await AssuranceRunner(spec, binding, args.package, suite, condition=args.condition,
                                 policy_documents=documents, package_id=trial.context.package_id).run()


async def run_with_metrics(args):
    before = telemetry_health()
    writer = start_writer(output_path=args.metrics_output)
    package_id = args.package_id or ("thermal-guardian-human" if args.package.resolve() == DEFAULT_PACKAGE.resolve()
                                     else "thermal-guardian-candidate")
    trial = TrialRecorder(args, package_id, log_event)
    evidence = None
    rejected = ()
    outcome, reason, exit_code = "harness_error", "assurance-harness-error", 2
    response = {"status": "error", "code": reason}
    try:
        with telemetry_scope(trial.context.trial_id):
            evidence = await run(args, trial)
        outcome = "suite_passed" if evidence.status == "passed" else "suite_failed"
        reason = "oracle-agreement" if evidence.status == "passed" else "oracle-disagreement"
        exit_code = 0 if evidence.status == "passed" else 1
        response = evidence.model_dump(mode="json")
    except TrialAbort as exc:
        outcome, reason, rejected, exit_code = exc.outcome, exc.code, exc.rejection_codes, 1
        response = {"status": "rejected", "condition": args.condition, "operator": args.operator,
                    "code": reason, "rejection_codes": rejected}
    except (OSError, ValueError):
        if trial.stage != "assurance":
            outcome, reason = "input_invalid", "assurance-input-invalid"
        response = {"status": "error", "code": reason}
    except asyncio.CancelledError:
        outcome, reason, exit_code = "cancelled", "assurance-cancelled", 130
        response = {"status": "error", "code": reason}
    except Exception:
        # Do not expose candidate contents, filesystem paths or raw exception messages.
        response = {"status": "error", "code": reason}
    finally:
        trial.finish(outcome, reason, evidence=evidence, rejection_codes=rejected)
        # A writer can fail at startup before consuming its first queued event.
        await asyncio.sleep(0)
        writer_failed = writer.done() and (writer.cancelled() or writer.exception() is not None)
        flushed = False if writer_failed else await stop_writer(writer)
        if writer_failed:
            await asyncio.gather(writer, return_exceptions=True)
        after = telemetry_health()
        unhealthy = any(after[key] > before[key] for key in
                        ("write_failures", "rejected_validation", "dropped_queue_full", "shutdown_timeouts"))
        if not flushed or unhealthy:
            response = {"status": "error", "code": "assurance-telemetry-incomplete",
                        "trial_id": trial.context.trial_id}
            exit_code = 2
    # Never print a successful response before persistence has been checked.
    print(json.dumps(response, ensure_ascii=False))
    return exit_code


def _uuid(value):
    try:
        return str(UUID(value))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected a UUID") from exc


def _code_ref(value):
    if not re.fullmatch(r"[a-f0-9]{40}", value):
        raise argparse.ArgumentTypeError("expected a full lowercase commit SHA")
    return value


def _package_id(value):
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,127}", value):
        raise argparse.ArgumentTypeError("invalid package ID")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--condition", choices=("B1", "B2"), default="B2")
    parser.add_argument("--package", type=Path, default=DEFAULT_PACKAGE)
    parser.add_argument("--suite", type=Path,
                        help="assurance suite JSON (default: the development suite of the contract)")
    parser.add_argument("--package-id", type=_package_id)
    parser.add_argument("--metrics-output", type=Path, default=CORE_ROOT / "logs/assurance.v1.jsonl")
    parser.add_argument("--trial-id", type=_uuid, help="unique UUID for this attempt; generated when omitted")
    parser.add_argument("--pair-id", type=_uuid, help="shared UUID for exactly one B1/B2 pair")
    parser.add_argument("--code-ref", type=_code_ref, help="audited commit SHA; unknown when omitted")
    parser.add_argument("--operator", choices=sorted(OPERATORS))
    return asyncio.run(run_with_metrics(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
