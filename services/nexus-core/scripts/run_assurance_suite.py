#!/usr/bin/env python3
"""Run the tracked local suite; stdout is a self-contained JSON evidence record."""

import argparse
import asyncio
import json
import sys
from pathlib import Path

CORE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE_ROOT))

from assurance import AssuranceRunner, parse_assurance_suite
from metrics import start_writer, stop_writer, telemetry_health
from plugin_contracts.b1 import load_b1_bundle
from plugin_contracts.drift import apply_b1_operator, materialize_b2_operator, OPERATORS
from plugin_contracts.validation import parse_plugin_spec, parse_provider_binding


CONTRACT_ROOT = CORE_ROOT / "contracts/thermal_guardian/0.1.0"
DEFAULT_PACKAGE = CORE_ROOT / "reference_packages/thermal_guardian_human/thermal_guardian/backend.py"


async def run(args):
    spec_result = parse_plugin_spec((CONTRACT_ROOT / "plugin-spec.json").read_bytes())
    if spec_result.status != "ok":
        raise ValueError("invalid tracked PluginSpec")
    spec = spec_result.spec
    binding_result = parse_provider_binding((CONTRACT_ROOT / "bindings/fake.json").read_bytes(), spec)
    if binding_result.status != "ok":
        raise ValueError("invalid tracked binding")
    binding = binding_result.binding
    documents = None
    if args.operator:
        if args.condition == "B1":
            root = CONTRACT_ROOT / "b1"
            bundle, _ = load_b1_bundle(root / "assurance-policy.json", root / "install-policy.json", root / "runtime-policy.json")
            mutation = apply_b1_operator(bundle, binding, args.operator)
            documents = mutation.policy_documents
        else:
            mutation = materialize_b2_operator(spec.model_dump_json().encode(), binding, args.operator)
            if mutation.validation.status != "ok":
                print(json.dumps({"status": "rejected", "condition": "B2", "operator": args.operator,
                                  "issues": [item.model_dump(mode="json") for item in mutation.validation.issues]}))
                return 1
            spec, binding = mutation.validation.spec, mutation.provider_binding
    suite_result = parse_assurance_suite((CONTRACT_ROOT / "assurance-suite.json").read_bytes(), spec)
    if suite_result.status != "ok":
        raise ValueError("invalid tracked assurance suite")
    outcome = await AssuranceRunner(spec, binding, args.package, suite_result.suite,
                                    condition=args.condition, policy_documents=documents,
                                    package_id=args.package_id or ("thermal-guardian-human" if args.package.resolve() == DEFAULT_PACKAGE.resolve() else "thermal-guardian-candidate")).run()
    print(outcome.model_dump_json(indent=2))
    return 0 if outcome.status == "passed" else 1


async def run_with_metrics(args):
    writer = start_writer(output_path=args.metrics_output)
    try:
        return await run(args)
    finally:
        if not await stop_writer(writer):
            raise RuntimeError("assurance telemetry could not be flushed")
        health = telemetry_health()
        if any(health[key] for key in ("write_failures", "rejected_validation", "dropped_queue_full")):
            raise RuntimeError("assurance telemetry was not completely persisted")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--condition", choices=("B1", "B2"), default="B2")
    parser.add_argument("--package", type=Path, default=DEFAULT_PACKAGE)
    parser.add_argument("--package-id")
    parser.add_argument("--metrics-output", type=Path, default=CORE_ROOT / "logs/assurance.v1.jsonl")
    # Installation/binding drift needs the lifecycle in #25; don't silently
    # claim to exercise a stage this runner cannot execute.
    supported = [key for key, op in OPERATORS.items() if op.b1_stage in {"assurance", "runtime"}]
    parser.add_argument("--operator", choices=supported)
    args = parser.parse_args()
    try:
        return asyncio.run(run_with_metrics(args))
    except (OSError, ValueError):
        print(json.dumps({"status": "error", "code": "assurance-input-invalid"}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
