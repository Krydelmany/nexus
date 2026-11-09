#!/usr/bin/env python3
"""Count the holdout results with the rules fixed before it opened (notes N1, N2, N4, N5).

    python scripts/analyze_holdout.py --out <dir>

Reads plan.json and evidence/*.json written by run_holdout_matrix.py and writes
analysis.json next to them. It is descriptive: one table per pair, no statistical test.
"""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

CORE_ROOT = Path(__file__).resolve().parents[1]

EXCLUDED_OPERATORS = {"rate-limit-factor-ten@1"}  # not observable in emulation (amendment 2026-09-18)
SAFE_STATE_LIMIT_MS = 2000  # N2, from safe_state_timeout_ms in the PluginSpec


def load(out):
    plan = json.loads((out / "plan.json").read_text(encoding="utf-8"))
    suite = json.loads((CORE_ROOT / plan["suite"]).read_text(encoding="utf-8"))
    records = {}
    for path in sorted((out / "evidence").glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        records[record["trial"]["trial_id"]] = record
    return plan, suite, records


def trial_summary(record, expected_by_id):
    response = record["response"] or {}
    status = response.get("status", "no-response")
    summary = {"status": status, "code": response.get("code"), "led_wrong": [], "led_wrong_after_assurance": [],
               "mismatches": [], "blocked_durations_ms": []}
    manifest = response.get("manifest")
    if not manifest:
        return summary
    # The runtime stage runs even after assurance fails (amendment 2026-09-07). Only a
    # package whose assurance stage passed would reach the runtime, so count that apart.
    assurance_passed = all(not s["differences"] for s in manifest["scenarios"] if s["stage"] == "assurance")
    for scenario in manifest["scenarios"]:
        fields = sorted(item["field"] for item in scenario["differences"])
        if fields:
            summary["mismatches"].append(f"{scenario['stage']}:{scenario['scenario_id']}:{'+'.join(fields)}")
        if scenario["stage"] == "runtime" and "led_final" in fields:
            summary["led_wrong"].append(scenario["scenario_id"])
            if assurance_passed:
                summary["led_wrong_after_assurance"].append(scenario["scenario_id"])
        if expected_by_id[scenario["scenario_id"]].get("result") == "bloqueia":
            summary["blocked_durations_ms"].append(scenario["duration_ms"])
    return summary


def analyze(plan, suite, records):
    expected_by_id = {s["scenario_id"]: s["expected"] for s in suite["scenarios"]}
    missing = [t["trial_id"] for t in plan["trials"] if t["trial_id"] not in records]
    cells = defaultdict(list)
    for trial in plan["trials"]:
        record = records.get(trial["trial_id"])
        if record is None:
            continue
        summary = trial_summary(record, expected_by_id)
        cells[(trial["package_id"], trial["operator"] or "nominal", trial["condition"])].append(
            (trial["repetition"], summary))

    table, inconsistent, durations = [], [], []
    for (package_id, operator, condition), rows in sorted(cells.items()):
        rows.sort(key=lambda row: row[0])
        signatures = {json.dumps([s["status"], s["code"], s["mismatches"]]) for _, s in rows}
        if len(signatures) > 1:
            inconsistent.append(f"{package_id}/{operator}/{condition}")
        first = rows[0][1]
        durations += [d for _, s in rows for d in s["blocked_durations_ms"]]
        table.append({"package_id": package_id, "operator": operator, "condition": condition,
                      "repetitions": len(rows), "status": first["status"], "code": first["code"],
                      "led_wrong": first["led_wrong"], "led_wrong_after_assurance": first["led_wrong_after_assurance"],
                      "mismatches": first["mismatches"]})

    def cell(package_id, operator, condition):
        return next((row for row in table if (row["package_id"], row["operator"], row["condition"])
                     == (package_id, operator, condition)), None)

    packages = sorted({row["package_id"] for row in table})
    operators = sorted({row["operator"] for row in table} - {"nominal"} - EXCLUDED_OPERATORS)
    per_package = {}
    for package_id in packages:
        false_accepts = {c: [op for op in operators if (cell(package_id, op, c) or {}).get("status") == "passed"]
                         for c in ("B1", "B2")}
        led_wrong = {c: sum(len((cell(package_id, op, c) or {}).get("led_wrong", [])) for op in operators)
                     for c in ("B1", "B2")}
        led_after = {c: sum(len((cell(package_id, op, c) or {}).get("led_wrong_after_assurance", []))
                            for op in operators) for c in ("B1", "B2")}
        nominal = {c: (cell(package_id, "nominal", c) or {}).get("status") for c in ("B1", "B2")}
        extra_blocks = int(nominal["B1"] == "passed" and nominal["B2"] != "passed")
        per_package[package_id] = {
            "false_accepts": false_accepts,
            "false_accept_counts": {c: len(v) for c, v in false_accepts.items()},
            "led_wrong_scenarios": led_wrong,
            "led_wrong_after_assurance_pass": led_after,
            "nominal": nominal,
            "n1_extra_blocks": extra_blocks,
            "n1_met": extra_blocks == 0,
            "h1_supported": len(false_accepts["B2"]) < len(false_accepts["B1"]) and extra_blocks == 0,
        }
    return {
        "schema_version": "0.1.0",
        "trials_planned": len(plan["trials"]),
        "trials_recorded": len(records),
        "trials_missing": missing,
        "rehearsal": any(record.get("rehearsal") for record in records.values()),
        "operators_counted": operators,
        "operators_excluded": sorted(EXCLUDED_OPERATORS),
        "n4_inconsistent_cells": inconsistent,
        "n2_blocked_duration_ms": {"max": max(durations, default=None), "limit": SAFE_STATE_LIMIT_MS,
                                   "met": bool(durations) and max(durations) <= SAFE_STATE_LIMIT_MS},
        "per_package": per_package,
        "cells": table,
        "limitation": "Descriptive pairwise counts on emulation with fakes; repetitions show stability, "
                      "they are not independent cases.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    plan, suite, records = load(args.out)
    report = analyze(plan, suite, records)
    (args.out / "analysis.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("rehearsal", "trials_planned", "trials_recorded", "n4_inconsistent_cells",
                                             "n2_blocked_duration_ms", "per_package")}, indent=2, ensure_ascii=False))
    return 0 if not report["trials_missing"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
