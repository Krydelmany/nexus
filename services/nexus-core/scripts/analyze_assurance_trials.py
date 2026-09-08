#!/usr/bin/env python3
"""Audit trial coverage and B1/B2 pairs; this does not estimate causal error rates."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

CORE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE_ROOT))

from pydantic import ValidationError
from assurance_trial_schema import AssuranceTrialStartedData, AssuranceTrialCompletedData
from telemetry_schema import TelemetryEnvelope


def analyze_trials(events):
    trials = defaultdict(lambda: {"started": [], "completed": []})
    errors = []
    for index, raw in enumerate(events, 1):
        if raw.get("type") not in {"assurance_trial_started", "assurance_trial_completed"}:
            continue
        kind = "started" if raw["type"] == "assurance_trial_started" else "completed"
        model = AssuranceTrialStartedData if kind == "started" else AssuranceTrialCompletedData
        try:
            record = model.model_validate(raw.get("data"))
        except (ValidationError, ValueError):
            errors.append({"record": index, "code": "invalid-trial-record"})
            continue
        trials[record.trial_id][kind].append(record)

    completed = []
    for trial_id, rows in trials.items():
        if len(rows["started"]) != 1 or len(rows["completed"]) != 1:
            errors.append({"trial_id": trial_id, "code": "incomplete-or-duplicate-trial",
                           "started": len(rows["started"]), "completed": len(rows["completed"])})
            continue
        start, end = rows["started"][0], rows["completed"][0]
        context = {key: end.model_dump()[key] for key in AssuranceTrialStartedData.model_fields}
        if start.model_dump() != context:
            errors.append({"trial_id": trial_id, "code": "trial-context-mismatch"})
            continue
        completed.append(end)

    pair_groups = defaultdict(list)
    outcomes = Counter()
    groups = defaultdict(Counter)
    stages = defaultdict(Counter)
    for trial in completed:
        outcomes[trial.outcome] += 1
        groups[(trial.operator_id, trial.condition)][trial.outcome] += 1
        for stage in trial.stage_summaries:
            counts = stages[(trial.operator_id, trial.condition, stage.stage)]
            counts.update(total=stage.total, passed=stage.passed, failed=stage.failed)
        if trial.pair_id is not None:
            pair_groups[trial.pair_id].append(trial)

    pairs = []
    required_hashes = ("backend_sha256", "spec_bytes_sha256", "binding_bytes_sha256", "suite_bytes_sha256")
    for pair_id, rows in sorted(pair_groups.items()):
        conditions = Counter(row.condition for row in rows)
        differences = []
        if any(count > 1 for count in conditions.values()):
            status = "duplicate-condition"
        elif set(conditions) != {"B1", "B2"}:
            status = "missing-condition"
        else:
            b1 = next(row for row in rows if row.condition == "B1")
            b2 = next(row for row in rows if row.condition == "B2")
            for field in ("experiment_version", "operator_id", "package_id", "package_version", "code_ref", "environment"):
                if getattr(b1, field) != getattr(b2, field):
                    differences.append(field)
            for field in required_hashes:
                left, right = getattr(b1.provenance, field), getattr(b2.provenance, field)
                if left is None or right is None or left != right:
                    differences.append(field)
            status = "incompatible-inputs" if differences else "compatible"
        pairs.append({"pair_id": pair_id, "status": status, "conditions": dict(conditions),
                      "differences": differences})

    if not trials:
        errors.append({"code": "no-trial-records"})
    return {
        "schema_version": "0.1.0",
        "trials_observed": len(trials),
        "trials_completed": len(completed),
        "record_errors": errors,
        "outcomes": dict(sorted(outcomes.items())),
        "operator_results": [
            {"operator_id": key[0], "condition": key[1], "outcomes": dict(sorted(counts.items()))}
            for key, counts in sorted(groups.items())
        ],
        "stage_diagnostics": [
            {"operator_id": key[0], "condition": key[1], "stage": key[2], **dict(counts)}
            for key, counts in sorted(stages.items())
        ],
        "pairs": pairs,
        "unpaired_trial_ids": [row.trial_id for row in completed if row.pair_id is None],
        "unversioned_trial_ids": [row.trial_id for row in completed if row.code_ref is None],
        "causal_rates_computed": False,
        "limitation": "Stage counts are oracle diagnostics, not false-accept rates or effects after admission. "
                      "Pair compatibility does not establish independent-oracle validity or holdout readiness.",
    }


def load_trial_events(path):
    events = []
    problems = []
    with path.open(encoding="utf-8") as source:
        for line_number, line in enumerate(source, 1):
            if not line.strip():
                continue
            try:
                raw = json.loads(line)
                if not isinstance(raw, dict):
                    raise ValueError("not an event")
                # Validate the envelope without silently dropping corrupt or partial lines.
                TelemetryEnvelope.model_validate_json(line)
                events.append(raw)
            except (ValueError, ValidationError):
                problems.append({"line": line_number, "code": "invalid-telemetry-line"})
    return events, problems


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--require-pairs", action="store_true",
                        help="also fail when a complete trial has no pair ID")
    args = parser.parse_args()
    try:
        events, problems = load_trial_events(args.input)
    except (OSError, UnicodeError):
        print(json.dumps({"status": "error", "code": "trial-dataset-unreadable"}))
        return 2
    report = analyze_trials(events)
    report["record_errors"].extend(problems)
    bad_pairs = any(row["status"] != "compatible" for row in report["pairs"])
    failed = bool(report["record_errors"]) or bad_pairs or (args.require_pairs and bool(report["unpaired_trial_ids"]))
    report["coverage_status"] = "incomplete" if failed else "complete"
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
