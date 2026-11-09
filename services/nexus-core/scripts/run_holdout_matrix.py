#!/usr/bin/env python3
"""Plan and run the frozen B1xB2 holdout matrix.

The plan (every trial ID, pair ID and the shuffled order) is written before any trial runs,
so a trial that never started is still visible. Running refuses a dirty working tree or a
code reference that is not HEAD, so the evidence always points at committed code.

    python scripts/run_holdout_matrix.py plan --suite <holdout-suite.json> --out <dir>
    python scripts/run_holdout_matrix.py run --out <dir>
    python scripts/run_holdout_matrix.py run --out <dir> --rehearsal   # development suite only
"""

import argparse
import hashlib
import json
import random
import subprocess
import sys
from pathlib import Path
from uuid import UUID

CORE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE_ROOT))

from plugin_contracts.drift import OPERATORS


PACKAGES = {
    "thermal-guardian-human": "reference_packages/thermal_guardian_human/thermal_guardian/backend.py",
    "thermal-guardian-llm": "reference_packages/thermal_guardian_llm/thermal_guardian/backend.py",
}
DEFAULT_SEED = 20261109


def _uuid(rng):
    return str(UUID(int=rng.getrandbits(128), version=4))


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_plan(suite, repetitions, seed):
    rng = random.Random(seed)
    trials = []
    for package_id, package in PACKAGES.items():
        for operator in [None, *sorted(OPERATORS)]:
            for repetition in range(1, repetitions + 1):
                pair_id = _uuid(rng)
                for condition in ("B1", "B2"):
                    trials.append({"trial_id": _uuid(rng), "pair_id": pair_id, "package_id": package_id,
                                   "package": package, "operator": operator, "repetition": repetition,
                                   "condition": condition})
    rng.shuffle(trials)
    for index, trial in enumerate(trials, 1):
        trial["order"] = index
    return {
        "schema_version": "0.1.0",
        "seed": seed,
        "repetitions": repetitions,
        "suite": (suite.relative_to(CORE_ROOT) if suite.is_relative_to(CORE_ROOT) else suite).as_posix(),
        "suite_sha256": _sha256(suite),
        "packages_sha256": {pid: _sha256(CORE_ROOT / path) for pid, path in PACKAGES.items()},
        "trials": trials,
    }


def _git(*args):
    return subprocess.run(["git", *args], cwd=CORE_ROOT, capture_output=True, text=True, check=True).stdout.strip()


def command_plan(args):
    out = args.out.resolve()
    plan_path = out / "plan.json"
    if plan_path.exists():
        print("plan.json already exists; a plan is never rewritten", file=sys.stderr)
        return 1
    out.mkdir(parents=True, exist_ok=True)
    plan = build_plan(args.suite.resolve(), args.repetitions, args.seed)
    plan_path.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"status": "planned", "trials": len(plan["trials"]), "plan": str(plan_path)}))
    return 0


def command_run(args):
    out = args.out.resolve()
    plan = json.loads((out / "plan.json").read_text(encoding="utf-8"))
    if args.rehearsal:
        code_ref = None  # a rehearsal never claims a commit
    elif _git("status", "--porcelain", "--untracked-files=no"):
        print("tracked files have uncommitted changes; commit before running the holdout", file=sys.stderr)
        return 1
    else:
        code_ref = _git("rev-parse", "HEAD")
    suite = CORE_ROOT / plan["suite"]
    if _sha256(suite) != plan["suite_sha256"]:
        print("suite changed after planning", file=sys.stderr)
        return 1
    for package_id, digest in plan["packages_sha256"].items():
        if _sha256(CORE_ROOT / PACKAGES[package_id]) != digest:
            print(f"package {package_id} changed after planning", file=sys.stderr)
            return 1
    evidence_dir = out / "evidence"
    evidence_dir.mkdir(exist_ok=True)
    metrics = out / "trials.jsonl"
    failures = 0
    for trial in plan["trials"]:
        target = evidence_dir / f"{trial['order']:03d}-{trial['trial_id']}.json"
        if target.exists():
            continue  # resumed run: never overwrite a recorded attempt
        command = [sys.executable, "scripts/run_assurance_suite.py", "--condition", trial["condition"],
                   "--package", trial["package"], "--package-id", trial["package_id"],
                   "--suite", plan["suite"], "--metrics-output", str(metrics),
                   "--trial-id", trial["trial_id"], "--pair-id", trial["pair_id"]]
        if code_ref:
            command += ["--code-ref", code_ref]
        if trial["operator"]:
            command += ["--operator", trial["operator"]]
        result = subprocess.run(command, cwd=CORE_ROOT, capture_output=True, text=True, timeout=600)
        record = {"trial": trial, "code_ref": code_ref, "rehearsal": args.rehearsal, "exit_code": result.returncode,
                  "response": json.loads(result.stdout) if result.stdout.strip().startswith("{") else None}
        if record["response"] is None:
            failures += 1
        target.write_text(json.dumps(record, ensure_ascii=False) + "\n", encoding="utf-8")
        status = record["response"]["status"] if record["response"] else "no-response"
        print(f"{trial['order']:3d}/{len(plan['trials'])} {trial['condition']} {trial['package_id']} "
              f"{trial['operator'] or 'nominal'} r{trial['repetition']}: {status}", flush=True)
    return 1 if failures else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    plan = sub.add_parser("plan")
    plan.add_argument("--suite", type=Path, required=True)
    plan.add_argument("--out", type=Path, required=True)
    plan.add_argument("--repetitions", type=int, default=3)
    plan.add_argument("--seed", type=int, default=DEFAULT_SEED)
    run = sub.add_parser("run")
    run.add_argument("--out", type=Path, required=True)
    run.add_argument("--rehearsal", action="store_true",
                     help="dry run with a development suite: skips the commit check and records no code ref")
    args = parser.parse_args()
    return command_plan(args) if args.command == "plan" else command_run(args)


if __name__ == "__main__":
    raise SystemExit(main())
