"""Human approval/retirement: exact authority, atomic receipts and real owner recovery."""

import asyncio
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from uuid import uuid4

import pytest

from package_lifecycle import LifecycleAdminRequest, LifecycleCommandRequest, LifecycleCommandStore
from package_lifecycle import PackageLifecycleGate, PackageRepository
from package_lifecycle.authorization import DEFAULT_HOST_PROFILE
from package_lifecycle.catalog import read_catalog
from package_lifecycle.models import LifecycleError
from plugin_contracts.canonical import canonical_sha256
from .test_package_admin_commands import candidate
from .test_package_control_online import run_cli, serve
from .test_package_control import _stop_process
from .test_package_execution import CORE, PACKAGE, V1, runtime


pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"),
                                reason="Online decisions require Linux runtime ownership")


@pytest.fixture(scope="module")
def tested_store(tmp_path_factory):
    base = tmp_path_factory.mktemp("decision-seed")
    source = candidate(base)
    repository = PackageRepository(base / "store")
    assert repository.open().status == "ok"
    assert repository.stage(source, package_id=PACKAGE, package_version=V1).status == "ok"
    assert asyncio.run(PackageLifecycleGate(repository).assess(PACKAGE, V1)).code == "package-tested"
    return repository.root


@pytest.fixture
def prepared(tmp_path_factory, tested_store):
    base = tmp_path_factory.mktemp("decision")
    shutil.copytree(tested_store, base / "store")
    shutil.copytree(DEFAULT_HOST_PROFILE, base / "profile")
    repository = PackageRepository(base / "store", host_profile_root=base / "profile")
    assert repository.open().status == "ok"
    review = PackageLifecycleGate(repository).review(PACKAGE, V1)
    assert review.code == "review-ready"
    return repository, review, runtime(repository)[0]


def decision(review, command="approve", **changes):
    fields = dict(request_id=str(uuid4()), command=command, package_id=PACKAGE,
                  target_version=V1, expected_package_revision=review.record.revision)
    if command == "approve":
        fields.update(reviewer="operator-label", review_sha256=review.review_sha256)
    fields.update(changes)
    return LifecycleAdminRequest(**fields)


def sql(repository, query, parameters=()):
    with sqlite3.connect(repository.root / "lifecycle.sqlite3") as connection:
        return connection.execute(query, parameters).fetchall()


def activation(record):
    return LifecycleCommandRequest(request_id=str(uuid4()), command="activate", package_id=PACKAGE,
        expected_deployment_revision=0, target_version=record.manifest.package_version,
        target_artifact_sha256=record.manifest.artifact_sha256, target_approval_id=record.approval_id)


def test_approval_is_atomic_idempotent_and_bound_to_authenticated_uid(prepared):
    repository, review, host = prepared
    request = decision(review, reviewer="uid-2000")
    schema = sql(repository, "PRAGMA user_version")

    async def scenario():
        assert (await host.acquire()).status == "ok"
        try:
            results = await asyncio.gather(*(host.execute_command(request, caller_uid=1000) for _ in range(3)))
            first = results[0]
            assert all(result.receipt == first.receipt for result in results)
            assert first.code == "package-approved" and first.receipt.state == "completed"
            assert first.receipt.caller_uid == 1000 and first.receipt.request.reviewer == "uid-2000"
            record = first.receipt.result.record
            assert record.state == "approved" and record.revision == review.record.revision + 1
            assert first.receipt.result.approval is None and first.receipt.result.review is None
            assert "grant_id" not in first.model_dump_json()
            assert len(first.receipt.model_dump_json().encode()) < 16384
            assert read_catalog(repository).packages[0].deployment is None
            conflict = await host.execute_command(request.model_copy(update={"reviewer": "changed"}), caller_uid=1000)
            assert conflict.code == "command-request-conflict"
            stale = await host.execute_command(request.model_copy(update={"request_id": str(uuid4())}), caller_uid=1000)
            assert stale.code == "package-precondition-failed" and stale.receipt.state == "completed"
            assert host.query_command(request.request_id, caller_uid=2000).code == "command-not-found"
            return first.receipt
        finally:
            assert (await host.close()).status == "ok"

    receipt = asyncio.run(scenario())
    approvals = sql(repository, "SELECT payload FROM approvals")
    assert len(approvals) == 1
    approval = json.loads(approvals[0][0])
    assert approval["reviewer"] == "uid-1000"
    assert approval["approval_id"] == receipt.result.record.approval_id
    assert sql(repository, "SELECT event_type FROM lifecycle_journal WHERE operation_id=?",
               (receipt.operation_id,)) == [("package_approved",)]
    assert sql(repository, "PRAGMA user_version") == schema
    assert LifecycleCommandStore(repository).get(request.request_id, caller_uid=1000).receipt == receipt
    assert repository.open().status == "ok"


@pytest.mark.parametrize("competing_command", ["approve", "retire"])
def test_distinct_requests_compete_on_the_same_package_revision(prepared, competing_command):
    repository, review, host = prepared

    async def scenario():
        assert (await host.acquire()).status == "ok"
        try:
            results = await asyncio.gather(
                host.execute_command(decision(review), caller_uid=1000),
                host.execute_command(decision(review, competing_command), caller_uid=1000))
            assert [result.code for result in results] == ["package-approved", "package-precondition-failed"]
            assert all(result.receipt.state == "completed" for result in results)
        finally:
            assert (await host.close()).status == "ok"

    asyncio.run(scenario())
    assert sql(repository, "SELECT COUNT(*) FROM approvals") == [(1,)]
    assert repository.get(PACKAGE, V1).record.state == "approved"


@pytest.mark.parametrize("change,code", [
    ({"review_sha256": "f" * 64}, "review-stale"),
    ({"expected_package_revision": 99}, "package-precondition-failed"),
    ({"target_version": "99.0.0"}, "package-not-found"),
])
def test_rejected_approval_is_a_terminal_receipt_without_a_grant(prepared, change, code):
    repository, review, host = prepared
    request = decision(review, **change)

    async def scenario():
        assert (await host.acquire()).status == "ok"
        try:
            result = await host.execute_command(request, caller_uid=1000)
            assert result.code == code and result.receipt.state == "completed"
            assert (await host.execute_command(request, caller_uid=1000)).receipt == result.receipt
        finally:
            assert (await host.close()).status == "ok"

    asyncio.run(scenario())
    assert sql(repository, "SELECT COUNT(*) FROM approvals") == [(0,)]
    assert repository.get(PACKAGE, V1).record == review.record


@pytest.mark.parametrize("damage", ["artifact", "suite", "evidence"])
def test_changed_authority_never_receives_online_approval(prepared, damage):
    repository, review, host = prepared
    request = decision(review)

    async def scenario():
        assert (await host.acquire()).status == "ok"
        try:
            if damage == "artifact":
                backend = repository.root / "artifacts" / review.record.manifest.artifact_sha256 / "backend.py"
                backend.chmod(0o600)
                backend.write_bytes(b"changed after review")
            elif damage == "suite":
                path = repository.host_profile_root / "assurance-suite.json"
                payload = json.loads(path.read_text())
                payload["seed"] += 1
                path.write_text(json.dumps(payload))
            else:
                with sqlite3.connect(repository.root / "lifecycle.sqlite3") as connection:
                    connection.row_factory = sqlite3.Row
                    evidence = repository._host_record(connection, "assessments", review.record.assessment_id)
                    evidence = evidence.model_copy(update={"verification_codes": ("evidence-invalid",)})
                    connection.execute("UPDATE assessments SET payload=?,sha256=? WHERE id=?",
                        (evidence.model_dump_json(), canonical_sha256(evidence).value, evidence.assessment_id))
            result = await host.execute_command(request, caller_uid=1000)
            assert result.status == "error" and result.receipt.state == "completed"
            assert result.receipt.result.approval is None
        finally:
            assert (await host.close()).status == "ok"

    asyncio.run(scenario())
    assert sql(repository, "SELECT COUNT(*) FROM approvals") == [(0,)]
    assert repository.get(PACKAGE, V1).record.state not in {"tested", "approved"}


def test_retirement_requires_exact_revision_and_never_deactivates_a_selected_version(prepared):
    repository, review, host = prepared

    async def scenario():
        assert (await host.acquire()).status == "ok"
        try:
            approved = await host.execute_command(decision(review), caller_uid=1000)
            record = approved.receipt.result.record
            assert (await host.execute_command(activation(record), caller_uid=1000)).code == "deployment-activated"
            request = decision(review, "retire", expected_package_revision=record.revision)
            refused = await host.execute_command(request, caller_uid=1000)
            assert refused.code == "package-in-use" and refused.receipt.state == "completed"
            assert read_catalog(repository).packages[0].deployment.active_version == V1
            disabled = LifecycleCommandRequest(request_id=str(uuid4()), command="deactivate", package_id=PACKAGE,
                                                expected_deployment_revision=2)
            assert (await host.execute_command(disabled, caller_uid=1000)).code == "deployment-disabled"
            assert (await host.execute_command(request, caller_uid=1000)).receipt == refused.receipt
            fresh = request.model_copy(update={"request_id": str(uuid4())})
            retired = await host.execute_command(fresh, caller_uid=1000)
            assert retired.code == "package-retired" and retired.receipt.state == "completed"
            assert retired.receipt.result.record.approval_id is None
            assert (await host.execute_command(fresh, caller_uid=1000)).receipt == retired.receipt
            stale = await host.execute_command(fresh.model_copy(update={"request_id": str(uuid4())}), caller_uid=1000)
            assert stale.code == "package-precondition-failed"
            return retired.receipt
        finally:
            assert (await host.close()).status == "ok"

    receipt = asyncio.run(scenario())
    assert (repository.root / "artifacts" / review.record.manifest.artifact_sha256 / "backend.py").is_file()
    assert sql(repository, "SELECT COUNT(*) FROM approvals") == [(1,)]
    assert sql(repository, "SELECT event_type FROM lifecycle_journal WHERE operation_id=?",
               (receipt.operation_id,)) == [("package_retired",)]


def test_operational_error_rolls_back_decision_before_completing_error_receipt(prepared, monkeypatch):
    repository, review, host = prepared
    original = repository._retire

    def partial(*args, **kwargs):
        original(*args, **kwargs)
        raise LifecycleError("decision-refused", "Injected failure after mutation")

    monkeypatch.setattr(repository, "_retire", partial)

    async def scenario():
        assert (await host.acquire()).status == "ok"
        try:
            result = await host.execute_command(decision(review, "retire"), caller_uid=1000)
            assert result.code == "decision-refused" and result.receipt.state == "completed"
            assert sql(repository, "SELECT COUNT(*) FROM lifecycle_journal WHERE operation_id=?",
                       (result.receipt.operation_id,)) == [(0,)]
        finally:
            assert (await host.close()).status == "ok"

    asyncio.run(scenario())
    assert repository.get(PACKAGE, V1).record == review.record


@pytest.mark.parametrize("command,transaction", [("approve", "approval"), ("retire", "retirement")])
@pytest.mark.parametrize("when", ["before", "after"])
def test_process_crash_never_separates_decision_and_receipt(prepared, command, transaction, when):
    repository, review, host = prepared
    request = decision(review, command)
    program = """
import asyncio, os, sys
from pathlib import Path
from package_lifecycle import LifecycleAdminRequest, PackageRepository
from tests.test_package_execution import runtime
async def main():
    repository = PackageRepository(Path(sys.argv[1]), host_profile_root=Path(sys.argv[2]))
    assert repository.open().status == 'ok'
    host = runtime(repository)[0]
    assert (await host.acquire()).status == 'ok'
    repository._checkpoint = lambda point: os._exit(93) if point == sys.argv[3] else None
    await host.execute_command(LifecycleAdminRequest.model_validate_json(sys.stdin.read()), caller_uid=1000)
asyncio.run(main())
"""
    process = subprocess.run([sys.executable, "-c", program, str(repository.root),
        str(repository.host_profile_root), f"{when}-{transaction}-commit"], input=request.model_dump_json(),
        cwd=CORE, text=True, capture_output=True, timeout=30)
    assert process.returncode == 93, process.stderr
    receipt = LifecycleCommandStore(repository).get(request.request_id, caller_uid=1000).receipt
    assert receipt.state == ("completed" if when == "after" else "accepted")
    record = repository.get(PACKAGE, V1).record
    assert record.state == (("approved" if command == "approve" else "retired") if when == "after" else "tested")
    events = sql(repository, "SELECT COUNT(*) FROM lifecycle_journal WHERE operation_id=?", (receipt.operation_id,))
    assert events == [(1 if when == "after" else 0,)]

    async def recover():
        assert (await host.acquire()).status == "ok"
        try:
            result = await host.execute_command(request, caller_uid=1000)
            assert result.receipt.state == ("completed" if when == "after" else "interrupted")
            assert result.code == (f"package-{'approved' if command == 'approve' else 'retired'}"
                                   if when == "after" else "command-interrupted")
            if when == "after":
                assert result.receipt == receipt
        finally:
            assert (await host.close()).status == "ok"

    asyncio.run(recover())
    assert repository.get(PACKAGE, V1).record == record


def test_real_cli_approves_activates_and_retires_with_restart_and_no_grant_exposure(prepared):
    repository, review, _ = prepared
    request = decision(review, reviewer="uid-0")
    approve_args = ["approve", "--online", "--package-id", PACKAGE, "--version", V1,
        "--request-id", request.request_id, "--expected-package-revision", str(review.record.revision),
        "--reviewer", request.reviewer, "--review-sha256", request.review_sha256]
    process = serve(repository.root)
    try:
        code, result, stderr = run_cli(repository.root, *approve_args)
        assert code == 0 and result["code"] == "package-approved", (result, stderr)
        receipt = result["receipt"]
        assert receipt["caller_uid"] == os.getuid()
        assert "grant_id" not in json.dumps(result)
        assert json.loads(stderr)["request_id"] == request.request_id
        record = receipt["result"]["record"]
        code, active, _ = run_cli(repository.root, "activate", "--online", "--package-id", PACKAGE,
            "--version", V1, "--expected-deployment-revision", "0", "--approval-id", record["approval_id"],
            "--artifact-sha256", record["manifest"]["artifact_sha256"])
        assert code == 0 and active["code"] == "deployment-activated"
        assert run_cli(repository.root, "deactivate", "--online", "--package-id", PACKAGE,
                       "--expected-deployment-revision", "2")[0] == 0
        code, retired, _ = run_cli(repository.root, "retire", "--online", "--package-id", PACKAGE,
            "--version", V1, "--expected-package-revision", str(record["revision"]))
        assert code == 0 and retired["code"] == "package-retired"
        assert run_cli(repository.root, "shutdown")[0] == 0
        assert process.wait(timeout=15) == 0
    finally:
        _stop_process(process)
    process = serve(repository.root)
    try:
        code, duplicate, _ = run_cli(repository.root, *approve_args)
        assert code == 0 and duplicate["receipt"] == receipt
        assert read_catalog(repository).packages[0].versions[0].state == "retired"
        assert run_cli(repository.root, "shutdown")[0] == 0
        assert process.wait(timeout=15) == 0
    finally:
        _stop_process(process)


@pytest.mark.parametrize("command", ["approve", "retire"])
def test_cli_never_falls_back_to_maintenance_or_guesses_revision(tmp_path, command):
    root = tmp_path / "absent"
    args = [command, "--online", "--package-id", PACKAGE, "--version", V1]
    if command == "approve":
        args += ["--reviewer", "operator", "--review-sha256", "a" * 64]
    code, result, _ = run_cli(root, *args)
    assert code == 1 and result["code"] == "command-request-invalid"
    code, result, _ = run_cli(root, *args, "--expected-package-revision", "1")
    assert code == 1 and result["outcome"] == "rejected"
    assert not root.exists()
    offline_args = [arg for arg in args if arg != "--online"]
    process = subprocess.run([sys.executable, str(CORE / "scripts/manage_package_lifecycle.py"),
        "--root", str(root), *offline_args, "--expected-package-revision", "1"],
        capture_output=True, text=True, timeout=15)
    assert process.returncode == 2 and "require --online" in process.stderr
    assert not root.exists()
