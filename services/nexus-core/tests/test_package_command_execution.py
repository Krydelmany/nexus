"""A2.2 durable administrative execution under one resident owner."""

import asyncio
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from uuid import uuid4

import pytest

from package_lifecycle import LifecycleCommandRequest, LifecycleCommandStore, PackageRepository
from .test_package_execution import PACKAGE, V1, V2, approved_store, runtime


pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"),
                                reason="Command execution requires Linux ownership")
CORE = Path(__file__).resolve().parents[1]


def target(repository, version):
    record = repository.get(PACKAGE, version).record
    return {"target_version": version, "target_approval_id": record.approval_id,
            "target_artifact_sha256": record.manifest.artifact_sha256}


def command(repository, action, revision, *, version=None, request_id=None):
    fields = {} if version is None else target(repository, version)
    return LifecycleCommandRequest(request_id=request_id or str(uuid4()), command=action,
        package_id=PACKAGE, expected_deployment_revision=revision, **fields)


@pytest.fixture
def owned(tmp_path, approved_store):
    root = tmp_path / "store"
    shutil.copytree(approved_store, root)
    repository = PackageRepository(root)
    assert repository.open(migrate=True).status == "ok"
    host, sensor, led, clock = runtime(repository)
    return repository, host, sensor, led, clock


def test_activate_deactivate_and_rollback_are_durable_and_idempotent(owned):
    repository, host, _, led, _ = owned
    activate_v1 = command(repository, "activate", 0, version=V1)
    activate_v2 = command(repository, "activate", 2, version=V2)

    async def scenario():
        assert (await host.acquire()).status == "ok"
        first = await host.execute_command(activate_v1, caller_uid=1000)
        assert first.status == "ok" and first.code == "deployment-activated"
        assert first.receipt.state == "completed"
        assert first.receipt.result.code == "deployment-activated"
        calls = list(led.commands)
        duplicate = await host.execute_command(activate_v1, caller_uid=1000)
        assert duplicate.status == "ok" and duplicate.code == "deployment-activated"
        assert duplicate.receipt == first.receipt and led.commands == calls

        second = await host.execute_command(activate_v2, caller_uid=1000)
        assert second.status == "ok" and second.code == "deployment-activated"
        assert second.receipt.result.deployment.active.package_version == V2
        rollback = command(repository, "rollback", 4, version=V1)
        rolled = await host.execute_command(rollback, caller_uid=1000)
        assert rolled.status == "ok" and rolled.code == "deployment-rolled-back"
        assert rolled.receipt.result.deployment.active.package_version == V1

        deactivate = command(repository, "deactivate", 6)
        disabled = await host.execute_command(deactivate, caller_uid=1000)
        assert disabled.status == "ok" and disabled.code == "deployment-disabled"
        assert disabled.receipt.result.deployment.state == "disabled"
        assert await host.close()
        return first, second, rolled, disabled

    results = asyncio.run(scenario())
    with sqlite3.connect(repository.root / "lifecycle.sqlite3") as connection:
        for result in results:
            operation_id = result.receipt.operation_id
            assert connection.execute(
                "SELECT COUNT(*) FROM lifecycle_journal WHERE operation_id=?", (operation_id,)).fetchone()[0] >= 2


def test_stale_precondition_is_terminal_without_deployment_effect(owned):
    repository, host, _, led, _ = owned
    stale = command(repository, "activate", 9, version=V1)

    async def scenario():
        assert (await host.acquire()).status == "ok"
        result = await host.execute_command(stale, caller_uid=1000)
        assert result.receipt.state == "completed"
        assert result.receipt.result.code == "command-precondition-failed"
        assert result.receipt.result.deployment is None
        assert led.commands == []
        await host.close()
    asyncio.run(scenario())


def test_same_request_concurrency_shares_one_execution(owned):
    repository, host, _, _, _ = owned
    value = command(repository, "activate", 0, version=V1)

    async def scenario():
        assert (await host.acquire()).status == "ok"
        entered, release = asyncio.Event(), asyncio.Event()
        original = host._safe

        async def blocked(lease, selected):
            entered.set()
            await release.wait()
            return await original(lease, selected)

        host._safe = blocked
        first = asyncio.create_task(host.execute_command(value, caller_uid=1000))
        await entered.wait()
        second = asyncio.create_task(host.execute_command(value, caller_uid=1000))
        await asyncio.sleep(0)
        assert len(host._command_tasks) == 1
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        release.set()
        completed = await second
        assert completed.receipt.state == "completed"
        assert (await host.execute_command(value, caller_uid=1000)).receipt == completed.receipt
        await host.close()
    asyncio.run(asyncio.wait_for(scenario(), 10))


@pytest.mark.parametrize("point,expected_state", [
    ("before-activation-start-commit", "accepted"),
    ("after-activation-start-commit", "running"),
])
def test_start_storage_fault_never_becomes_success(owned, point, expected_state):
    repository, host, _, _, _ = owned
    value = command(repository, "activate", 0, version=V1)
    fired = False

    def checkpoint(name):
        nonlocal fired
        if name == point and not fired:
            fired = True
            raise OSError("private storage fault")

    async def scenario():
        repository._checkpoint = checkpoint
        assert (await host.acquire()).status == "ok"
        result = await host.execute_command(value, caller_uid=1000)
        assert result.status == "error" or result.receipt.state == expected_state
        repository._checkpoint = lambda _: None
        assert (await host.close()).status == "ok"
    asyncio.run(scenario())
    reopened = PackageRepository(repository.root)
    assert reopened.open().status == "ok"
    receipt = LifecycleCommandStore(reopened).get(value.request_id, caller_uid=1000).receipt
    assert receipt.state == "interrupted" and receipt.result.status == "error"


def test_boot_interrupts_accepted_request_without_executing_it(owned):
    repository, _, _, _, _ = owned
    value = command(repository, "activate", 0, version=V1)
    accepted = LifecycleCommandStore(repository).accept(value, caller_uid=1000)
    assert accepted.receipt.state == "accepted"
    successor = PackageRepository(repository.root)
    assert successor.open().status == "ok"
    host, _, led, _ = runtime(successor)

    async def scenario():
        assert (await host.acquire()).status == "ok"
        receipt = LifecycleCommandStore(successor).get(value.request_id, caller_uid=1000,
            _lease=host._owner_lease).receipt
        assert receipt.state == "interrupted"
        assert led.commands == []
        await host.close()
    asyncio.run(scenario())


def test_request_conflict_and_nonresident_execution_are_rejected(owned):
    repository, host, *_ = owned
    request_id = str(uuid4())
    original = command(repository, "activate", 0, version=V1, request_id=request_id)
    changed = command(repository, "activate", 1, version=V1, request_id=request_id)

    async def scenario():
        assert (await host.execute_command(original, caller_uid=1000)).code == "execution-host-unavailable"
        assert (await host.acquire()).status == "ok"
        accepted = await host.execute_command(original, caller_uid=1000)
        conflict = await host.execute_command(changed, caller_uid=1000)
        assert accepted.receipt.state == "completed"
        assert conflict.code == "command-request-conflict"
        await host.close()
    asyncio.run(scenario())


def test_close_winning_the_lock_interrupts_queued_command(owned):
    repository, host, _, led, _ = owned
    value = command(repository, "activate", 0, version=V1)

    async def scenario():
        assert (await host.acquire()).status == "ok"
        await host._op_lock.acquire()
        executing = asyncio.create_task(host.execute_command(value, caller_uid=1000))
        await asyncio.sleep(0)
        stored = host._commands.by_operation(next(iter(host._command_tasks)), _lease=host._owner_lease)
        assert stored.receipt.state == "accepted"
        closing = asyncio.create_task(host.close())
        await asyncio.sleep(0)
        host._op_lock.release()
        result = await executing
        assert result.status == "error" and result.receipt.state == "interrupted"
        assert result.code == "command-interrupted" and led.commands == []
        assert (await closing).status == "ok"
    asyncio.run(asyncio.wait_for(scenario(), 10))


@pytest.mark.parametrize("action,version,revision", [
    ("activate", V1, 0), ("deactivate", None, 2), ("rollback", V1, 4),
])
@pytest.mark.parametrize("phase", ["before-start", "after-start", "before-finish", "after-finish"])
def test_process_crash_preserves_command_deployment_atomicity(owned, action, version, revision, phase):
    repository, _, _, _, _ = owned
    value = command(repository, action, revision, version=version)
    operation = {"activate": "activation", "deactivate": "deactivation", "rollback": "rollback"}[action]
    point = {
        "before-start": f"before-{operation}-start-commit",
        "after-start": f"after-{operation}-start-commit",
        "before-finish": f"before-{operation}-commit",
        "after-finish": f"after-{operation}-commit",
    }[phase]
    program = r"""
import asyncio, os, sys
from pathlib import Path
from package_lifecycle import LifecycleCommandRequest, PackageRepository
from tests.test_package_execution import PACKAGE, V1, V2, runtime

root, action, point, raw = sys.argv[1:]
repository = PackageRepository(Path(root))
assert repository.open().status == 'ok'
host, *_ = runtime(repository)
request = LifecycleCommandRequest.model_validate_json(raw)

async def main():
    assert (await host.acquire()).status == 'ok'
    if action in {'deactivate', 'rollback'}:
        assert (await host.activate(PACKAGE, V1)).status == 'ok'
    if action == 'rollback':
        assert (await host.activate(PACKAGE, V2)).status == 'ok'
    repository._checkpoint = lambda name: os._exit(73) if name == point else None
    await host.execute_command(request, caller_uid=1000)

asyncio.run(main())
"""
    crashed = subprocess.run([sys.executable, "-c", program, str(repository.root), action, point,
                              value.model_dump_json()], cwd=CORE, capture_output=True, timeout=30)
    assert crashed.returncode == 73, crashed.stderr

    reopened = PackageRepository(repository.root)
    assert reopened.open().status == "ok"
    successor, *_ = runtime(reopened)

    async def recover():
        assert (await successor.acquire()).status == "ok"
        receipt = LifecycleCommandStore(reopened).get(value.request_id, caller_uid=1000,
            _lease=successor._owner_lease).receipt
        if phase == "after-finish":
            assert receipt.state == "completed"
            assert receipt.result.status == "ok"
        else:
            assert receipt.state == "interrupted"
            assert receipt.result.code == "command-interrupted"
        status = await successor.status()
        deployment = next((item for item in status.deployments if item.package_id == PACKAGE), None)
        assert deployment is None or deployment.pending_session is None
        expected_active = {
            ("activate", "before-start"): None,
            ("activate", "after-start"): None,
            ("activate", "before-finish"): None,
            ("activate", "after-finish"): V1,
            ("deactivate", "before-start"): V1,
            ("deactivate", "after-start"): None,
            ("deactivate", "before-finish"): None,
            ("deactivate", "after-finish"): None,
            ("rollback", "before-start"): V2,
            ("rollback", "after-start"): V1,
            ("rollback", "before-finish"): V1,
            ("rollback", "after-finish"): V1,
        }[(action, phase)]
        actual_active = None if deployment is None or deployment.active is None else deployment.active.package_version
        assert actual_active == expected_active
        with sqlite3.connect(reopened.root / "lifecycle.sqlite3") as connection:
            events = connection.execute(
                "SELECT COUNT(*) FROM lifecycle_journal WHERE operation_id=?", (receipt.operation_id,)).fetchone()[0]
            assert events == (0 if phase == "before-start" else 2)
        assert (await successor.close()).status == "ok"
    asyncio.run(recover())
