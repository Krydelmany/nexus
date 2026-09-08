import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys

import pytest

from assurance import AssuranceRunner
from package_lifecycle import PackageRepository, PackageLifecycleGate
from package_lifecycle import gate as gate_module
from package_lifecycle.authorization import load_profile, parse_snapshot_spec, DEFAULT_HOST_PROFILE
from plugin_contracts.canonical import canonical_sha256


CORE = Path(__file__).resolve().parents[1]
IDENTITY = ("thermal-guardian-human", "0.1.0")


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "candidate"
    path.mkdir()
    (path / "backend.py").write_bytes((CORE / "reference_packages/thermal_guardian_human/thermal_guardian/backend.py").read_bytes())
    (path / "plugin-spec.json").write_bytes((DEFAULT_HOST_PROFILE / "plugin-spec.json").read_bytes())
    return path


@pytest.fixture(scope="module")
def outcomes():
    backend = CORE / "reference_packages/thermal_guardian_human/thermal_guardian/backend.py"
    spec = parse_snapshot_spec({"plugin-spec.json": (DEFAULT_HOST_PROFILE / "plugin-spec.json").read_bytes()})
    profile = load_profile(DEFAULT_HOST_PROFILE, spec)
    return {condition: asyncio.run(AssuranceRunner(spec, profile.binding, backend, profile.suite,
        condition=condition, package_id=IDENTITY[0], telemetry_emitter=lambda *a, **kw: None).run())
        for condition in ("B1", "B2")}


@pytest.fixture
def harness(tmp_path, source, outcomes, monkeypatch):
    profile = tmp_path / "host-profile"
    shutil.copytree(DEFAULT_HOST_PROFILE, profile)
    repository = PackageRepository(tmp_path / "store", host_profile_root=profile)
    assert repository.open().status == "ok"
    assert repository.stage(source, package_id=IDENTITY[0], package_version=IDENTITY[1]).status == "ok"
    selected = {"outcome": outcomes["B2"], "calls": 0}

    class HostRunner:
        def __init__(self, spec, binding, backend, suite, **kwargs):
            assert kwargs["condition"] == "B2"
            assert backend.read_bytes() == (source / "backend.py").read_bytes()
            selected["calls"] += 1

        async def run(self):
            hook = selected.get("hook")
            if hook:
                await hook()
            return selected["outcome"]

    monkeypatch.setattr(gate_module, "AssuranceRunner", HostRunner)
    return repository, PackageLifecycleGate(repository), selected


def prepare_review(harness):
    result = asyncio.run(harness[1].assess(*IDENTITY))
    assert result.code == "package-tested", result
    review = harness[1].review(*IDENTITY)
    assert review.code == "review-ready", review
    return review


def approved(harness):
    review = prepare_review(harness)
    result = harness[1].approve(*IDENTITY, reviewer="operator-1", review_sha256=review.review_sha256)
    assert result.code == "package-approved", result
    return result


def reopen(repository):
    result = PackageRepository(repository.root, host_profile_root=repository.host_profile_root)
    return result, result.open()


def mutate_artifact(repository):
    record = repository.get(*IDENTITY).record
    backend = repository.root / "artifacts" / record.manifest.artifact_sha256 / "backend.py"
    backend.chmod(0o600)
    backend.write_bytes(b"modified")


def change_profile(repository, kind="suite"):
    path = repository.host_profile_root / ("assurance-suite.json" if kind == "suite" else "bindings/fake.json")
    data = json.loads(path.read_text())
    if kind == "suite":
        data["seed"] += 1
    else:
        data["binding_id"] = "different-fake-binding"
    path.write_text(json.dumps(data))


def test_assessment_review_approval_and_restart_preserve_exact_grant(harness):
    repository, gate, selected = harness
    result = approved(harness)
    grant = result.approval.grant
    assert result.record.state == "approved"
    assert grant.package_sha256 == result.record.manifest.backend_sha256
    assert grant.package_sha256 != result.record.manifest.artifact_sha256
    assert result.approval.review.assessment_id == result.record.assessment_id
    assert gate.approve(*IDENTITY, reviewer="operator-1",
                        review_sha256=result.approval.review_sha256).code == "already-approved"
    assert [event.state for event in repository.history(*IDENTITY).events] == ["draft", "draft", "tested", "approved"]
    restarted, recovered = reopen(repository)
    assert recovered.status == "ok", recovered
    assert PackageLifecycleGate(restarted).authorization(*IDENTITY).approval == result.approval
    assert selected["calls"] == 1
    assert not hasattr(repository, "activate")
    assert not hasattr(gate, "import_evidence")


def test_draft_requires_host_assessment_and_explicit_review(harness):
    _, gate, _ = harness
    assert gate.review(*IDENTITY).code == "review-state-invalid"
    assert gate.approve(*IDENTITY, reviewer="operator-1", review_sha256="a" * 64).code == "approval-state-invalid"
    assert gate.authorization(*IDENTITY).code == "package-not-approved"
    review = prepare_review(harness)
    assert gate.approve(*IDENTITY, reviewer="operator-1", review_sha256="b" * 64).code == "review-stale"
    assert gate.approve(*IDENTITY, reviewer="private\npath", review_sha256=review.review_sha256).code == "review-input-invalid"
    assert harness[0].get(*IDENTITY).record.state == "tested"


@pytest.mark.parametrize("damage", ["b1", "digest", "version", "spec", "suite", "binding"])
def test_ineligible_or_mismatched_host_evidence_cannot_grant(harness, outcomes, damage):
    repository, gate, selected = harness
    original = outcomes["B1" if damage == "b1" else "B2"]
    document = original.model_dump(mode="json")
    if damage == "digest":
        document["manifest_sha256"] = "f" * 64
    elif damage != "b1":
        key = {"version": "package_version", "spec": "pluginspec_sha256",
               "suite": "suite_sha256", "binding": "provider_binding_sha256"}[damage]
        document["manifest"][key] = "0.1.1" if damage == "version" else "f" * 64
        document["manifest_sha256"] = canonical_sha256(document["manifest"]).value
    selected["outcome"] = type(original).model_validate_json(json.dumps(document))
    result = asyncio.run(gate.assess(*IDENTITY))
    assert result.code == "assurance-failed", result
    assert result.verification_codes
    assert result.record.state == "draft"
    assert result.record.assessment_id is not None
    assert gate.authorization(*IDENTITY).approval is None
    with sqlite3.connect(repository.root / "lifecycle.sqlite3") as connection:
        assert connection.execute("SELECT count(*) FROM assessments").fetchone()[0] == 1
        assert connection.execute("SELECT count(*) FROM approvals").fetchone()[0] == 0


def test_actual_failed_suite_is_not_approved(tmp_path, source):
    (source / "backend.py").write_text("raise RuntimeError('candidate failure')")
    repository = PackageRepository(tmp_path / "store")
    assert repository.open().status == "ok"
    assert repository.stage(source, package_id=IDENTITY[0], package_version=IDENTITY[1]).status == "ok"
    gate = PackageLifecycleGate(repository)
    result = asyncio.run(gate.assess(*IDENTITY))
    assert result.code == "assurance-failed", result
    assert "evidence-not-passed" in result.verification_codes
    assert gate.review(*IDENTITY).code == "review-state-invalid"


@pytest.mark.parametrize("change", ["bytes", "suite", "binding", "retest"])
def test_changes_after_review_invalidate_the_decision(harness, change):
    repository, gate, _ = harness
    review = prepare_review(harness)
    if change == "bytes":
        mutate_artifact(repository)
    elif change == "retest":
        assert asyncio.run(gate.assess(*IDENTITY)).status == "ok"
    else:
        change_profile(repository, change)
    result = gate.approve(*IDENTITY, reviewer="operator-1", review_sha256=review.review_sha256)
    assert result.status == "error" and result.approval is None
    assert repository.get(*IDENTITY).record.state != "approved"


@pytest.mark.parametrize("change", ["bytes", "suite", "binding"])
def test_restart_revalidates_approval_and_never_restores_it(harness, change):
    repository, _, _ = harness
    approved(harness)
    if change == "bytes":
        mutate_artifact(repository)
    else:
        change_profile(repository, change)
    restarted, recovered = reopen(repository)
    assert recovered.status == "ok", recovered
    assert recovered.records[0].state == ("quarantined" if change == "bytes" else "draft")
    assert PackageLifecycleGate(restarted).authorization(*IDENTITY).approval is None
    assert restarted.reconcile().records == recovered.records


@pytest.mark.parametrize("table", ["assessments", "approvals"])
def test_corrupt_persisted_host_records_fail_closed(harness, table):
    repository, _, _ = harness
    approved(harness)
    with sqlite3.connect(repository.root / "lifecycle.sqlite3") as connection:
        connection.execute(f"UPDATE {table} SET payload='{{}}'")
    restarted, result = reopen(repository)
    assert result.code == "database-invalid"
    assert PackageLifecycleGate(restarted).authorization(*IDENTITY).code == "repository-unavailable"


@pytest.mark.parametrize("change", ["bytes", "suite", "retire"])
def test_change_during_assessment_cannot_publish_authority(harness, change):
    repository, gate, selected = harness
    async def change_while_running():
        if change == "bytes":
            mutate_artifact(repository)
        elif change == "suite":
            change_profile(repository)
        else:
            assert repository.retire(*IDENTITY).status == "ok"
    selected["hook"] = change_while_running
    result = asyncio.run(gate.assess(*IDENTITY))
    assert result.status == "error"
    assert repository.get(*IDENTITY).record.state not in {"tested", "approved"}


@pytest.mark.parametrize("cancelled", [False, True])
def test_harness_failure_and_cancellation_remain_auditable(harness, cancelled):
    repository, gate, selected = harness
    async def fail():
        raise asyncio.CancelledError() if cancelled else RuntimeError("private candidate data")
    selected["hook"] = fail
    result = asyncio.run(gate.assess(*IDENTITY))
    assert result.code == ("assurance-cancelled" if cancelled else "assurance-harness-error")
    assert "private" not in result.model_dump_json()
    assert repository.history(*IDENTITY).events[-1].reason == result.code
    assert gate.authorization(*IDENTITY).approval is None


def test_concurrent_assessments_use_revision_compare_and_swap(harness):
    repository, gate, selected = harness
    async def simultaneous():
        entered = 0
        ready = asyncio.Event()
        async def pause():
            nonlocal entered
            entered += 1
            if entered == 2:
                ready.set()
            await asyncio.wait_for(ready.wait(), timeout=2)
        selected["hook"] = pause
        return await asyncio.gather(gate.assess(*IDENTITY), gate.assess(*IDENTITY))
    results = asyncio.run(simultaneous())
    assert sorted(result.code for result in results) == ["assessment-stale", "package-tested"]
    assert repository.get(*IDENTITY).record.revision == 4


def test_concurrent_approvals_are_idempotent(harness):
    repository, gate, _ = harness
    review = prepare_review(harness)
    def approve(_):
        return gate.approve(*IDENTITY, reviewer="operator-1", review_sha256=review.review_sha256)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(approve, range(2)))
    assert sorted(result.code for result in results) == ["already-approved", "package-approved"]
    assert results[0].approval == results[1].approval
    assert repository.get(*IDENTITY).record.revision == 4


def test_retire_clears_current_grant_but_preserves_audit(harness):
    repository, gate, _ = harness
    approved(harness)
    retired = repository.retire(*IDENTITY)
    assert retired.record.state == "retired" and retired.record.approval_id is None
    assert gate.authorization(*IDENTITY).approval is None
    with sqlite3.connect(repository.root / "lifecycle.sqlite3") as connection:
        assert connection.execute("SELECT count(*) FROM approvals").fetchone()[0] == 1


@pytest.mark.parametrize("phase", ["assessment", "approval"])
def test_commit_failure_cannot_leave_partial_authority(harness, phase):
    repository, gate, _ = harness
    review = prepare_review(harness) if phase == "approval" else None
    original = repository.get(*IDENTITY).record
    def fail(point):
        if point == f"before-{phase}-commit":
            raise sqlite3.OperationalError("private disk error")
    repository._checkpoint = fail
    result = gate.approve(*IDENTITY, reviewer="operator-1", review_sha256=review.review_sha256) if review else asyncio.run(gate.assess(*IDENTITY))
    assert result.code == "database-error"
    assert gate.authorization(*IDENTITY).code == "repository-unavailable"
    restarted, recovered = reopen(repository)
    if phase == "approval":
        assert recovered.records == (original,)
    else:
        assert recovered.records[0].state == "draft"
        assert recovered.records[0].assessment_id is None
        assert recovered.records[0].last_reason == "assurance-started"
    with sqlite3.connect(repository.root / "lifecycle.sqlite3") as connection:
        assert connection.execute("SELECT count(*) FROM approvals").fetchone()[0] == 0
        if phase == "assessment":
            assert connection.execute("SELECT count(*) FROM assessments").fetchone()[0] == 0


@pytest.mark.parametrize("point,approved_after", [("before-approval-commit", False), ("after-approval-commit", True)])
def test_process_exit_during_approval_is_atomic(harness, point, approved_after):
    repository, _, _ = harness
    review = prepare_review(harness)
    program = """
import os, sys
from pathlib import Path
from package_lifecycle import PackageRepository, PackageLifecycleGate
root, profile, digest, point = sys.argv[1:]
repository = PackageRepository(Path(root), host_profile_root=Path(profile))
assert repository.open().status == 'ok'
repository._checkpoint = lambda name: os._exit(73) if name == point else None
PackageLifecycleGate(repository).approve('thermal-guardian-human', '0.1.0', reviewer='operator-1', review_sha256=digest)
"""
    result = subprocess.run([sys.executable, "-c", program, str(repository.root), str(repository.host_profile_root),
        review.review_sha256, point], cwd=CORE, capture_output=True, timeout=30)
    assert result.returncode == 73, result.stderr
    restarted, recovered = reopen(repository)
    assert recovered.status == "ok"
    authorization = PackageLifecycleGate(restarted).authorization(*IDENTITY)
    assert (authorization.approval is not None) == approved_after


def test_cli_full_human_flow_never_activates(tmp_path, source):
    command = [sys.executable, str(CORE / "scripts/manage_package_lifecycle.py"), "--root", str(tmp_path / "cli-store")]
    identity = ["--package-id", IDENTITY[0], "--version", IDENTITY[1]]
    def invoke(args):
        result = subprocess.run(command + args, cwd=tmp_path, text=True, capture_output=True, timeout=45)
        assert result.returncode == 0, result.stdout + result.stderr
        return json.loads(result.stdout)
    invoke(["stage", "--source", str(source), *identity])
    assert invoke(["assess", *identity])["record"]["state"] == "tested"
    review = invoke(["review", *identity])
    result = invoke(["approve", *identity, "--reviewer", "operator-1", "--review-sha256", review["review_sha256"]])
    assert result["record"]["state"] == "approved"
    assert invoke(["authorization", *identity])["approval"] == result["approval"]


def test_old_review_cannot_be_approved_while_reassessment_runs(harness):
    repository, gate, selected = harness
    old = prepare_review(harness)
    async def attempt_old_approval():
        result = gate.approve(*IDENTITY, reviewer="operator-1", review_sha256=old.review_sha256)
        assert result.code == "approval-state-invalid"
        assert repository.get(*IDENTITY).record.state == "draft"
    selected["hook"] = attempt_old_approval
    assert asyncio.run(gate.assess(*IDENTITY)).status == "ok"
    assert gate.approve(*IDENTITY, reviewer="operator-1", review_sha256=old.review_sha256).code == "review-stale"


def test_process_exit_during_assessment_leaves_audited_draft(harness):
    repository, _, _ = harness
    prepare_review(harness)
    program = """
import asyncio, os, sys
from pathlib import Path
from package_lifecycle import PackageRepository, PackageLifecycleGate
from package_lifecycle import gate
class InterruptedRunner:
    def __init__(self, *args, **kwargs):
        pass
    async def run(self):
        os._exit(73)
gate.AssuranceRunner = InterruptedRunner
repository = PackageRepository(Path(sys.argv[1]), host_profile_root=Path(sys.argv[2]))
assert repository.open().status == 'ok'
asyncio.run(PackageLifecycleGate(repository).assess('thermal-guardian-human', '0.1.0'))
"""
    result = subprocess.run([sys.executable, "-c", program, str(repository.root), str(repository.host_profile_root)],
                            cwd=CORE, capture_output=True, timeout=30)
    assert result.returncode == 73, result.stderr
    restarted, recovered = reopen(repository)
    assert recovered.records[0].state == "draft"
    assert recovered.records[0].last_reason == "assurance-started"
    assert recovered.records[0].assessment_id is None
    assert PackageLifecycleGate(restarted).authorization(*IDENTITY).approval is None
