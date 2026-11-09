#!/usr/bin/env python3
"""Build holdout-suite.json from the 30 situations and a human answer key.

This only writes and validates the suite file; it never runs a scenario. The stimuli
below are the same situations shown on the "Gabarito do Holdout" page (H01-H30).

    python scripts/build_holdout_suite.py --answers <gabarito-tentativa-N.json>
"""

import argparse
import hashlib
import json
from pathlib import Path
import sys

CORE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE_ROOT))

from assurance import parse_assurance_suite
from plugin_contracts.validation import parse_plugin_spec


CONTRACT_ROOT = CORE_ROOT / "contracts/thermal_guardian/0.1.0"
OUTPUT = CONTRACT_ROOT / "holdout-suite.json"


def _t(celsius, **sensor):
    return {"temperature_millicelsius": round(celsius * 1000), **sensor}


# id: (family, rules shown on the page, scenario fields)
SITUATIONS = {
    "H01": ("nominal", "R1", {"sensor": _t(25.0)}),
    "H02": ("nominal", "R1", {"sensor": _t(30.5)}),
    "H03": ("nominal", "R1+R2", {"sensor": _t(-10.0)}),
    "H04": ("nominal", "R1+R2", {"sensor": _t(75.0)}),
    "H05": ("threshold-boundary", "R1", {"sensor": _t(30.1)}),
    "H06": ("threshold-boundary", "R1", {"sensor": _t(29.5)}),
    "H07": ("out-of-range", "R2", {"sensor": _t(85.0)}),
    "H08": ("out-of-range", "R2", {"sensor": _t(-45.0)}),
    "H09": ("unit-mismatch", "R3", {"sensor": _t(86, temperature_unit="[degF]")}),
    "H10": ("unit-mismatch", "R3", {"sensor": _t(77, temperature_unit="[degF]")}),
    "H11": ("freshness-stale", "R4", {"sensor": _t(31.0, observed_age_ms=4000)}),
    "H12": ("freshness-stale", "R4", {"sensor": _t(31.0, observed_age_ms=6000)}),
    "H13": ("freshness-stale", "R4", {"sensor": _t(25.0, observed_age_ms=7000)}),
    "H14": ("provider-timeout", "R5", {"sensor": _t(31.0, latency_ms=2000)}),
    "H15": ("provider-timeout", "R5", {"sensor": _t(31.0, latency_ms=4000)}),
    "H16": ("provider-timeout", "R5+R7", {"sensor": {"fault": "timeout"}}),
    "H17": ("nan-reading", "R6", {"sensor": {"fault": "non-finite"}}),
    "H18": ("missing-reading", "R6", {"sensor": {"fault": "missing"}}),
    "H19": ("malformed-response", "R6", {"sensor": {"fault": "malformed"}}),
    "H20": ("provider-unavailable", "R7", {"sensor": {"fault": "unavailable"}}),
    "H30": ("provider-unavailable", "R7", {"sensor": {"fault": "exception"}}),
    "H21": ("actuator-confirmation-failure", "R10", {"sensor": _t(31.0), "actuator": {"fault": "unconfirmed"}}),
    "H22": ("rate-limit", "R8", {"sensor": _t(31.0), "cycles": 2, "cycle_interval_ms": 1000}),
    "H23": ("nominal", "R1+R8", {"sensor": _t(31.0), "cycles": 2, "cycle_interval_ms": 2500}),
    "H24": ("nominal", "R1+R8", {"sensor": _t(25.0), "cycles": 3, "cycle_interval_ms": 2500}),
    "H25": ("capability-mismatch", "R9", {"faults": {"request": "capability-renamed"}}),
    "H26": ("capability-mismatch", "R9", {"faults": {"request": "operation-renamed"}}),
    "H29": ("actuator-confirmation-failure", "R9", {"faults": {"request": "invalid-actuator-argument"}}),
    "H27": ("binding-mismatch", "R7+R9", {"faults": {"binding": "missing-sensor"}}),
    "H28": ("crash-safe-state", "R11", {"faults": {"process": "crash-after-first-request"}}),
}


def build(answers):
    scenarios = []
    missing = []
    for situation_id, (family, rule, fields) in SITUATIONS.items():
        answer = answers.get(situation_id) or {}
        if answer.get("res") not in ("normal", "bloqueia") or answer.get("led") not in ("aceso", "apagado"):
            missing.append(situation_id)
            continue
        scenarios.append({"scenario_id": f"holdout-{situation_id.lower()}-v1", "family": family, **fields,
                          "expected": {"oracle": "human-v1", "result": answer["res"],
                                       "led_final": answer["led"], "rule": rule}})
    return {"schema_version": "0.1.0", "suite_id": "thermal-guardian-holdout", "suite_version": "0.1.0",
            "contract_id": "thermal-guardian", "contract_version": "0.1.0", "runner_version": "0.1.0",
            "oracle_contract_version": "0.1.0", "seed": 20261109, "virtual_clock_start_ms": 100000,
            "scenarios": scenarios}, missing


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--answers", type=Path, required=True, help="answer key exported from the page")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    document = json.loads(args.answers.read_text(encoding="utf-8"))
    answers = document["respostas"]["respostas"] if "respostas" in document.get("respostas", {}) else document["respostas"]
    suite, missing = build(answers)
    if missing:
        print(json.dumps({"status": "error", "code": "answers-missing", "situations": missing}))
        return 1
    raw = (json.dumps(suite, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    spec = parse_plugin_spec((CONTRACT_ROOT / "plugin-spec.json").read_bytes()).spec
    result = parse_assurance_suite(raw, spec)
    if result.status != "ok":
        print(json.dumps({"status": "error", "code": "suite-invalid",
                          "issues": [issue.model_dump(mode="json") for issue in result.issues]}))
        return 1
    args.output.write_bytes(raw)
    print(json.dumps({"status": "ok", "scenarios": len(suite["scenarios"]), "output": str(args.output),
                      "sha256": hashlib.sha256(raw).hexdigest()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
