"""B1 preparation command contracts and durable identity regressions."""

import asyncio
from pathlib import Path
import sqlite3
from uuid import uuid4

import pytest
from pydantic import ValidationError

from package_lifecycle import (LifecycleAdminRequest, LifecycleCommandStore, PackageRepository,
                               inspect_artifact_files)
from package_lifecycle.authorization import DEFAULT_HOST_PROFILE
from package_lifecycle.commands import parse_command_request
from package_lifecycle.filesystem import capture
from .test_package_commands import MemoryRepository
from .test_package_execution import CORE, PACKAGE, runtime


def request(command="stage", **changes):
    fields = {"request_id": str(uuid4()), "command": command,
              "package_id": "thermal-guardian-human", "target_version": "0.1.2",
              "expected_package_revision": 0 if command == "stage" else 1}
    if command == "stage":
        fields.update(source_path="/private/candidate", source_artifact_sha256="a" * 64)
    fields.update(changes)
    return LifecycleAdminRequest(**fields)


@pytest.mark.parametrize("change", [
    {"source_path": None}, {"source_path": "relative/candidate"},
    {"source_path": "/private/../candidate"},
    {"source_artifact_sha256": None}, {"source_artifact_sha256": "A" * 64},
    {"expected_package_revision": 1}, {"reviewer": "operator"},
])
def test_stage_requires_exact_absent_version_and_canonical_source(change):
    with pytest.raises(ValidationError):
        request(**change)


@pytest.mark.parametrize("change", [
    {"expected_package_revision": 0}, {"source_path": "/private/candidate"},
    {"source_artifact_sha256": "a" * 64}, {"review_sha256": "a" * 64},
])
def test_assess_rejects_mutating_or_ambiguous_fields(change):
    with pytest.raises(ValidationError):
        request("assess", **change)


def test_existing_command_table_stores_new_request_without_schema_migration():
    store = LifecycleCommandStore(MemoryRepository())
    value = request()
    first = store.accept(value, caller_uid=1000)
    assert first.code == "command-accepted"
    assert store.get(value.request_id, caller_uid=1000).receipt == first.receipt
    assert store.accept(value, caller_uid=1000).receipt == first.receipt
    changed = value.model_copy(update={"source_artifact_sha256": "b" * 64})
    assert store.accept(changed, caller_uid=1000).code == "command-request-conflict"
    assert parse_command_request(value.model_dump(mode="json")) == value


def test_admin_request_never_accepts_legacy_execution_fields():
    with pytest.raises(ValidationError):
        LifecycleAdminRequest.model_validate({**request("assess").model_dump(),
            "expected_deployment_revision": 0})


def candidate(tmp_path):
    source = tmp_path / "candidate"
    source.mkdir()
    (source / "backend.py").write_bytes((CORE / "reference_packages/thermal_guardian_human/thermal_guardian/backend.py").read_bytes())
    (source / "plugin-spec.json").write_bytes((DEFAULT_HOST_PROFILE / "plugin-spec.json").read_bytes())
    return source


def test_online_stage_and_assess_bind_journal_to_durable_receipts(tmp_path):
    source = candidate(tmp_path)
    version = "0.1.0"
    inspected = inspect_artifact_files(package_id=PACKAGE, package_version=version, files=capture(source))
    assert inspected.status == "ok"
    repository = PackageRepository(tmp_path / "store")
    assert repository.open().status == "ok"
    host, _, _, _ = runtime(repository)
    staged = request(package_id=PACKAGE, target_version=version,
                     source_path=str(source), source_artifact_sha256=inspected.manifest.artifact_sha256)
    next_manifest = inspect_artifact_files(package_id=PACKAGE, package_version="0.1.1",
                                           files=capture(source)).manifest

    async def scenario():
        assert (await host.acquire()).status == "ok"
        try:
            first = await host.execute_command(staged, caller_uid=1000)
            assert first.code == "package-staged" and first.receipt.state == "completed"
            assert (await host.execute_command(staged, caller_uid=1000)).receipt == first.receipt
            conflict = await host.execute_command(staged.model_copy(update={"request_id": str(uuid4())}),
                                                  caller_uid=1000)
            assert conflict.code == "package-precondition-failed"
            assessed = request("assess", package_id=PACKAGE, target_version=version,
                               expected_package_revision=1)
            tested = await host.execute_command(assessed, caller_uid=1000)
            assert tested.code == "package-tested" and tested.receipt.state == "completed"
            stale = await host.execute_command(assessed.model_copy(update={"request_id": str(uuid4())}),
                                               caller_uid=1000)
            assert stale.code == "assessment-stale"
            with (source / "backend.py").open("ab") as backend:
                backend.write(b"\n# changed after the request was prepared\n")
            changed = request(package_id=PACKAGE, target_version="0.1.1", source_path=str(source),
                              source_artifact_sha256=next_manifest.artifact_sha256)
            rejected = await host.execute_command(changed, caller_uid=1000)
            assert rejected.code == "artifact-changed"
            return first.receipt.operation_id, tested.receipt.operation_id
        finally:
            assert (await host.close()).status == "ok"

    stage_operation, assess_operation = asyncio.run(scenario())
    assert repository.get(PACKAGE, "0.1.1").code == "package-not-found"
    with sqlite3.connect(repository.root / "lifecycle.sqlite3") as connection:
        stage_events = connection.execute(
            "SELECT event_type FROM lifecycle_journal WHERE operation_id=?", (stage_operation,)).fetchall()
        assess_events = connection.execute(
            "SELECT event_type FROM lifecycle_journal WHERE operation_id=? ORDER BY sequence",
            (assess_operation,)).fetchall()
    assert stage_events == [("package_staged",)]
    assert assess_events == [("package_assessment_started",), ("package_assessed",)]


def test_stage_commit_without_receipt_completion_remains_uncertain(tmp_path):
    source = candidate(tmp_path)
    digest = inspect_artifact_files(package_id=PACKAGE, package_version="0.1.0",
                                    files=capture(source)).manifest.artifact_sha256
    repository = PackageRepository(tmp_path / "store")
    assert repository.open().status == "ok"
    host, _, _, _ = runtime(repository)
    value = request(package_id=PACKAGE, target_version="0.1.0", source_path=str(source),
                    source_artifact_sha256=digest)

    async def scenario():
        assert (await host.acquire()).status == "ok"
        def lost_completion(*args, **kwargs):
            raise OSError("completion storage unavailable")
        host._complete_command = lost_completion
        try:
            pending = await host.execute_command(value, caller_uid=1000)
            assert pending.receipt.state == "accepted"
        finally:
            assert (await host.close()).status == "ok"

    asyncio.run(scenario())
    assert repository.get(PACKAGE, "0.1.0").code == "package-found"
    receipt = LifecycleCommandStore(repository).get(value.request_id, caller_uid=1000).receipt
    assert receipt.state == "interrupted" and receipt.result.code == "command-interrupted"
