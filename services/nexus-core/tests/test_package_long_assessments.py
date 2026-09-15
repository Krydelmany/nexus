"""Resident assessments: durable progress, responsive control and shutdown."""

import asyncio
import sqlite3
import subprocess
import sys
from uuid import uuid4

import pytest

from package_lifecycle import PackageRepository
from package_lifecycle import gate as gate_module
from package_lifecycle.database import SCHEMA_VERSION
from package_lifecycle.repository import _error
from .test_package_admin_commands import candidate, request
from .test_package_execution import PACKAGE, V1, approved_store, runtime
from .test_package_gate import outcomes


@pytest.fixture
def pending(tmp_path, outcomes, monkeypatch):
    repository = PackageRepository(tmp_path / "store")
    assert repository.open().status == "ok"
    assert repository.stage(candidate(tmp_path), package_id=PACKAGE, package_version="0.1.0").status == "ok"
    control = {"calls": 0, "started": asyncio.Event(), "release": asyncio.Event()}

    class Runner:
        child_stopped = True

        def __init__(self, *args, **kwargs):
            control["runner"] = self

        async def run(self):
            control["calls"] += 1
            control["started"].set()
            await control["release"].wait()
            return outcomes["B2"]

        async def stop(self):
            return self.child_stopped

    monkeypatch.setattr(gate_module, "AssuranceRunner", Runner)
    host, _, _, _ = runtime(repository)
    value = request("assess", package_id=PACKAGE, target_version="0.1.0")
    return repository, host, value, control


def test_progress_control_duplicate_and_saturation(pending):
    repository, host, value, control = pending

    async def scenario():
        assert (await host.acquire()).status == "ok"
        first = asyncio.create_task(host.execute_command(value, caller_uid=1000))
        await asyncio.wait_for(control["started"].wait(), 3)
        observed = host.query_command(value.request_id, caller_uid=1000)
        assert observed.receipt.state == "running"
        assert (await asyncio.wait_for(host.status(), 3)).status == "ok"
        duplicate = asyncio.create_task(host.execute_command(value, caller_uid=1000))
        other = value.model_copy(update={"request_id": str(uuid4())})
        assert (await host.execute_command(other, caller_uid=1000)).code == "assessment-busy"
        assert host.query_command(other.request_id, caller_uid=1000).receipt is None
        first.cancel()  # A disconnected client cannot cancel host-owned work.
        with pytest.raises(asyncio.CancelledError):
            await first
        assert host.query_command(value.request_id, caller_uid=1000).receipt.state == "running"
        control["release"].set()
        result = await duplicate
        assert result.code == "package-tested" and result.receipt.state == "completed"
        assert control["calls"] == 1
        assert (await host.execute_command(value, caller_uid=1000)).receipt == result.receipt
        assert (await host.close()).status == "ok"

    asyncio.run(scenario())
    assert repository.get(PACKAGE, "0.1.0").record.state == "tested"


def test_retirement_during_assessment_prevents_late_evidence(pending):
    repository, host, value, control = pending

    async def scenario():
        assert (await host.acquire()).status == "ok"
        task = asyncio.create_task(host.execute_command(value, caller_uid=1000))
        await control["started"].wait()
        retired = request("retire", package_id=PACKAGE, target_version="0.1.0", expected_package_revision=2)
        assert (await asyncio.wait_for(host.execute_command(retired, caller_uid=1000), 3)).code == "package-retired"
        control["release"].set()
        result = await task
        assert result.code == "assessment-stale" and result.receipt.state == "completed"
        assert (await host.close()).status == "ok"

    asyncio.run(scenario())
    assert repository.get(PACKAGE, "0.1.0").record.state == "retired"
    with sqlite3.connect(repository.root / "lifecycle.sqlite3") as connection:
        assert connection.execute("SELECT COUNT(*) FROM assessments").fetchone()[0] == 0


def test_admission_does_not_hide_storage_errors_as_saturation(pending, monkeypatch):
    _, host, value, control = pending

    async def scenario():
        assert (await host.acquire()).status == "ok"
        task = asyncio.create_task(host.execute_command(value, caller_uid=1000))
        await control["started"].wait()
        with monkeypatch.context() as patch:
            patch.setattr(host._commands, "get", lambda *a, **kw: _error("database-busy", "Storage is busy"))
            other = value.model_copy(update={"request_id": str(uuid4())})
            assert (await host.execute_command(other, caller_uid=1000)).code == "database-busy"
        control["release"].set()
        assert (await task).code == "package-tested"
        assert (await host.close()).status == "ok"

    asyncio.run(scenario())


def test_shutdown_cancels_harness_and_persists_interruption(pending):
    repository, host, value, control = pending

    async def scenario():
        assert (await host.acquire()).status == "ok"
        task = asyncio.create_task(host.execute_command(value, caller_uid=1000))
        await control["started"].wait()
        assert (await asyncio.wait_for(host.close(), 3)).code == "runtime-owner-released"
        await task
        replacement, _, _, _ = runtime(repository)
        assert (await replacement.acquire()).status == "ok"
        result = await replacement.execute_command(value, caller_uid=1000)
        assert result.receipt.state == "interrupted"
        assert control["calls"] == 1
        assert (await replacement.close()).status == "ok"

    asyncio.run(scenario())
    assert repository.get(PACKAGE, "0.1.0").record.state == "draft"


def test_shutdown_retains_owner_until_assessment_child_is_confirmed(pending):
    _, host, value, control = pending

    async def scenario():
        assert (await host.acquire()).status == "ok"
        task = asyncio.create_task(host.execute_command(value, caller_uid=1000))
        await control["started"].wait()
        control["runner"].child_stopped = False
        assert (await host.close()).code == "runtime-child-unconfirmed"
        assert host._owner_lease is not None
        assert (await host.status()).status == "error"
        await task
        control["runner"].child_stopped = True
        assert (await host.close()).code == "runtime-owner-released"

    asyncio.run(scenario())


def test_storage_failure_rolls_back_evidence_and_recovers_receipt(pending):
    repository, host, value, control = pending

    def fail(point):
        if point == "before-assessment-commit":
            raise sqlite3.OperationalError("database is locked")

    async def scenario():
        assert (await host.acquire()).status == "ok"
        task = asyncio.create_task(host.execute_command(value, caller_uid=1000))
        await control["started"].wait()
        repository._checkpoint = fail
        control["release"].set()
        assert (await task).status == "error"
        repository._checkpoint = lambda _: None
        assert (await host.close()).status == "ok"

    asyncio.run(scenario())
    with sqlite3.connect(repository.root / "lifecycle.sqlite3") as connection:
        assert connection.execute("SELECT COUNT(*) FROM assessments").fetchone()[0] == 0
        assert connection.execute("SELECT state FROM lifecycle_commands").fetchone()[0] == "interrupted"


def test_active_deployment_can_stop_during_another_version_assessment(pending, approved_store):
    import shutil

    repository, _, value, control = pending
    # Use an independently approved version plus a fresh version for assessment.
    root = repository.root.parent / "approved"
    shutil.copytree(approved_store, root)
    repository = PackageRepository(root)
    assert repository.open().status == "ok"
    source = root.parent / "candidate"
    assert repository.stage(source, package_id=PACKAGE, package_version="0.1.2").status == "ok"
    host, _, _, _ = runtime(repository)
    value = value.model_copy(update={"target_version": "0.1.2"})

    async def scenario():
        assert (await host.acquire()).status == "ok"
        assert (await host.activate(PACKAGE, V1)).status == "ok"
        task = asyncio.create_task(host.execute_command(value, caller_uid=1000))
        await control["started"].wait()
        assert (await asyncio.wait_for(host.deactivate(PACKAGE), 3)).status == "ok"
        control["release"].set()
        # The reused fixture outcome belongs to 0.1.0, so cannot authorize 0.1.2.
        assert (await task).code == "assurance-failed"
        assert (await host.close()).status == "ok"

    asyncio.run(scenario())


def test_schema_five_migration_is_explicit_and_preserves_payloads(tmp_path):
    repository = PackageRepository(tmp_path / "store")
    assert repository.open().status == "ok"
    assert repository.stage(candidate(tmp_path), package_id=PACKAGE, package_version="0.1.0").status == "ok"
    database = repository.root / "lifecycle.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA user_version=5")
        before = list(connection.iterdump())
    original = database.read_bytes()
    reopened = PackageRepository(repository.root)
    assert reopened.open().code == "database-migration-required"
    assert database.read_bytes() == original
    assert reopened.open(migrate=True).status == "ok"
    with sqlite3.connect(database) as connection:
        assert list(connection.iterdump()) == before
        assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION == 6


def test_assurance_retains_cancelled_child_until_stop_is_confirmed(monkeypatch):
    from assurance import AssuranceRunner
    from assurance import runner as assurance_module
    from package_lifecycle.authorization import DEFAULT_HOST_PROFILE, load_profile, parse_snapshot_spec
    from .test_package_execution import CORE

    spec = parse_snapshot_spec({"plugin-spec.json": (DEFAULT_HOST_PROFILE / "plugin-spec.json").read_bytes()})
    profile = load_profile(DEFAULT_HOST_PROFILE, spec)

    async def scenario():
        started = asyncio.Event()

        class Child:
            child_stopped = False

            def __init__(self, *args, **kwargs):
                pass

            async def run_cycle(self):
                started.set()
                await asyncio.Event().wait()

            async def stop(self):
                return self.child_stopped

        monkeypatch.setattr(assurance_module, "SubprocessPackageRunner", Child)
        runner = AssuranceRunner(spec, profile.binding,
            CORE / "reference_packages/thermal_guardian_human/thermal_guardian/backend.py",
            profile.suite, telemetry_emitter=lambda *a, **kw: None)
        task = asyncio.create_task(runner.run())
        await asyncio.wait_for(started.wait(), 3)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert not runner.child_stopped
        assert not await runner.stop()
        Child.child_stopped = True
        assert await runner.stop()
        assert runner.child_stopped

    asyncio.run(scenario())


@pytest.mark.parametrize("point,state,version_state", [
    ("before-assessment-start-commit", "accepted", "draft"),
    ("after-assessment-start-commit", "running", "draft"),
    ("before-assessment-commit", "running", "draft"),
    ("after-assessment-commit", "completed", "tested"),
])
def test_process_exit_preserves_atomic_assessment_and_receipt(pending, outcomes, tmp_path, point, state, version_state):
    repository, _, value, _ = pending
    outcome = tmp_path / "outcome.json"
    outcome.write_text(outcomes["B2"].model_dump_json())
    program = """
import asyncio, os, sys
from pathlib import Path
from assurance.models import AssuranceRunOutcomeV01
from package_lifecycle import PackageRepository, LifecycleAdminRequest
from package_lifecycle import gate
from tests.test_package_execution import runtime
root, payload, outcome, point = sys.argv[1:]
class Runner:
    child_stopped = True
    def __init__(self, *args, **kwargs): pass
    async def run(self):
        return AssuranceRunOutcomeV01.model_validate_json(Path(outcome).read_text())
gate.AssuranceRunner = Runner
repository = PackageRepository(Path(root), _checkpoint=lambda name: os._exit(93) if name == point else None)
assert repository.open().status == 'ok'
host, _, _, _ = runtime(repository)
async def run():
    assert (await host.acquire()).status == 'ok'
    await host.execute_command(LifecycleAdminRequest.model_validate_json(payload), caller_uid=1000)
asyncio.run(run())
"""
    result = subprocess.run([sys.executable, "-c", program, str(repository.root), value.model_dump_json(),
                             str(outcome), point], capture_output=True, timeout=20)
    assert result.returncode == 93, result.stderr
    with sqlite3.connect(repository.root / "lifecycle.sqlite3") as connection:
        assert connection.execute("SELECT state FROM lifecycle_commands").fetchone()[0] == state
        assert connection.execute("SELECT state FROM packages").fetchone()[0] == version_state
    reopened = PackageRepository(repository.root)
    assert reopened.open().status == "ok"
    host, _, _, _ = runtime(reopened)

    async def recover():
        assert (await host.acquire()).status == "ok"
        result = await host.execute_command(value, caller_uid=1000)
        assert result.receipt.state == ("completed" if state == "completed" else "interrupted")
        assert (await host.close()).status == "ok"

    asyncio.run(recover())
