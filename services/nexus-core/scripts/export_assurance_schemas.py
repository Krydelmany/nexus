#!/usr/bin/env python3
"""Generate or check the versioned suite and evidence JSON Schemas."""

import argparse
import json
import sys
from pathlib import Path

CORE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE_ROOT))

from assurance.models import AssuranceSuiteV01, EvidenceManifestV01
from assurance_trial_schema import AssuranceTrialStartedData, AssuranceTrialCompletedData

ROOT = CORE_ROOT / "contracts/assurance/0.1.0/schemas"
MODELS = {"assurance-suite": AssuranceSuiteV01, "evidence-manifest": EvidenceManifestV01,
          "assurance-trial-started": AssuranceTrialStartedData,
          "assurance-trial-completed": AssuranceTrialCompletedData}


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--write", action="store_true")
    group.add_argument("--check", action="store_true")
    args = parser.parse_args()
    mismatches = []
    for name, model in MODELS.items():
        schema = model.model_json_schema(mode="validation")
        schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
        schema["$id"] = f"urn:nexus:schema:{name}:0.1.0"
        encoded = json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        path = ROOT / (name + ".schema.json")
        if args.write:
            ROOT.mkdir(parents=True, exist_ok=True)
            path.write_text(encoded, encoding="utf-8")
        elif not path.exists() or path.read_text(encoding="utf-8") != encoded:
            mismatches.append(name)
    if mismatches:
        print("Stale assurance schemas: " + ", ".join(mismatches), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
