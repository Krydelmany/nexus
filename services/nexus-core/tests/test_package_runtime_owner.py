"""Linux integration: descriptor ownership, actual cycles and durable close."""

import asyncio
import json
import os
import shutil
import subprocess
import sys

import pytest

from package_lifecycle import PackageRepository
from package_lifecycle import execution as execution_module
from package_lifecycle.lease import ExecutionLease, runtime_owner, validate_lease
from package_lifecycle.models import LifecycleError
from package_runtime import SubprocessPackageRunner
from tests.test_package_execution import (
    PACKAGE, V1, V2, CORE, approved_store, setup, activate_pair, runtime,
)

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Runtime ownership requires Linux flock/proc")


def test_fresh_root_and_unopened_repository_boot_under_ownership(tmp_path):
    repository = PackageRepository(tmp_path / "fresh")
    host, *_ = runtime(repository)

    async def scenario():
        assert (await host.acquire()).status == "ok"
        assert repository._ready and host.catalog().status == "ok"
        assert (await host.close()).status == "ok"
    asyncio.run(scenario())


def test_second_owner_refused_between_cycles_and_released_after_close(setup):
    repository, host, *_ = setup

    async def scenario():
        assert (await host.acquire()).status == "ok"
        other, *_ = runtime(PackageRepository(repository.root, host_profile_root=repository.host_profile_root))
        assert (await other.acquire()).code == "lifecycle-busy"
        assert (await host.close()).status == "ok"
        assert (await other.acquire()).status == "ok"
        assert (await other.close()).status == "ok"
    asyncio.run(scenario())


def test_ownership_survives_completed_cycles(setup):
    repository, host, sensor, led, clock = setup

    async def scenario():
        assert (await host.acquire()).status == "ok"
        await activate_pair(host)
        assert (await host.run_cycle(PACKAGE)).status == "ok"
        clock.seconds += 3
        other, *_ = runtime(repository)
        assert (await other.open()).code == "lifecycle-busy"
        assert (await other.acquire()).code == "lifecycle-busy"
        assert (await host.run_cycle(PACKAGE)).status == "ok"
        assert sensor.calls == 2
        assert (await host.close()).status == "ok"
        assert led.commands[-1] is False
    asyncio.run(scenario())


def test_external_repository_and_actual_cli_mutation_are_busy(setup):
    repository, host, *_ = setup

    async def scenario():
        assert (await host.acquire()).status == "ok"
        assert PackageRepository(repository.root).open().code == "lifecycle-busy"
        assert repository.retire(PACKAGE, V1).code == "lifecycle-busy"
        command = [sys.executable, str(CORE / "scripts/manage_package_lifecycle.py"),
                   "--root", str(repository.root), "retire", "--package-id", PACKAGE, "--version", V1]
        result = subprocess.run(command, capture_output=True, text=True, timeout=60)
        assert result.returncode == 1 and json.loads(result.stdout)["code"] == "lifecycle-busy"
        assert (await host.close()).status == "ok"
        result = subprocess.run(command, capture_output=True, text=True, timeout=60)
        assert result.returncode == 0, result.stderr + result.stdout
        assert repository.get(PACKAGE, V1).record.state == "retired"
    asyncio.run(scenario())


def test_catalog_and_repeated_acquire_are_observational(setup):
    _, host, sensor, led, _ = setup

    async def scenario():
        await activate_pair(host)
        assert (await host.acquire()).status == "ok"
        before, commands = host.catalog(), list(led.commands)
        assert before.status == "ok"
        assert (await host.acquire()).code == "runtime-owner-active"
        assert host.catalog() == before
        assert sensor.calls == 0 and led.commands == commands
        assert (await host.close()).status == "ok"
    asyncio.run(scenario())


def test_two_roots_are_independent(setup, tmp_path):
    repository, host, *_ = setup
    other_root = tmp_path / "other"
    shutil.copytree(repository.root, other_root)
    other, *_ = runtime(PackageRepository(other_root, host_profile_root=repository.host_profile_root))

    async def scenario():
        assert (await host.acquire()).status == "ok"
        assert (await other.acquire()).status == "ok"
        assert (await other.close()).status == "ok"
        assert (await host.close()).status == "ok"
    asyncio.run(scenario())


def test_failed_acquire_releases_lock_after_initialization_error(setup, monkeypatch):
    repository, host, *_ = setup
    original = repository._reconcile

    def fail(_):
        raise OSError("injected initialization failure")
    monkeypatch.setattr(repository, "_reconcile", fail)

    async def scenario():
        assert (await host.acquire()).status == "error"
        assert host._owner_lease is None
        with runtime_owner(repository.root):
            pass
        monkeypatch.setattr(repository, "_reconcile", original)
        assert (await host.acquire()).status == "ok"
        assert (await host.close()).status == "ok"
    asyncio.run(scenario())


def test_descriptor_not_inherited_even_when_child_requests_open_fds(setup):
    repository, host, *_ = setup
    program = """
import os
paths = []
for entry in os.listdir('/proc/self/fd'):
    try: paths.append(os.readlink('/proc/self/fd/' + entry))
    except FileNotFoundError: pass
print(paths)
"""

    async def scenario():
        assert (await host.acquire()).status == "ok"
        process = subprocess.run([sys.executable, "-c", program], close_fds=False,
                                 capture_output=True, text=True, timeout=30)
        assert process.returncode == 0, process.stderr
        assert "execution.lock" not in process.stdout
        assert (await host.close()).status == "ok"
    asyncio.run(scenario())


def test_cycles_serialize_and_queued_work_is_refused_by_close(setup, monkeypatch):
    repository, host, sensor, _, _ = setup

    async def scenario():
        started, release = asyncio.Event(), asyncio.Event()
        entries = 0

        class WaitingRunner(SubprocessPackageRunner):
            async def run_cycle(self, *, cycle_id=None):
                nonlocal entries
                entries += 1
                started.set()
                await release.wait()
                return await super().run_cycle(cycle_id=cycle_id)

        monkeypatch.setattr(execution_module, "SubprocessPackageRunner", WaitingRunner)
        assert (await host.acquire()).status == "ok"
        await activate_pair(host)
        first = asyncio.create_task(host.run_cycle(PACKAGE))
        await asyncio.wait_for(started.wait(), 5)
        queued = asyncio.create_task(host.run_cycle(PACKAGE))
        await asyncio.sleep(0)
        closing = asyncio.create_task(host.close())
        await asyncio.sleep(0)
        assert not closing.done() and entries == 1
        release.set()
        assert (await first).status == "ok"
        assert (await queued).code == "runtime-owner-closed"
        assert (await closing).status == "ok"
        assert sensor.calls == 1 and entries == 1
        assert repository.get(PACKAGE, V2).record.state == "approved"
    asyncio.run(scenario())


def test_graceful_close_preserves_selection_and_is_idempotent(setup):
    repository, host, sensor, led, _ = setup

    async def scenario():
        assert (await host.acquire()).status == "ok"
        await activate_pair(host)
        before = len(led.commands)
        assert (await host.close()).status == "ok"
        commands = list(led.commands)
        assert len(commands) > before and commands[-1] is False
        assert (await host.close()).status == "ok"
        assert led.commands == commands and sensor.calls == 0
        assert (await host.run_cycle(PACKAGE)).code == "runtime-owner-closed"
        assert (await host.acquire()).code == "runtime-owner-closed"
        selected = host.catalog().packages[0].deployment
        assert (selected.active_version, selected.previous_version) == (V2, V1)
        assert repository.get(PACKAGE, V2).record.state == "approved"
    asyncio.run(scenario())


def test_failed_safe_close_retains_owner_until_explicit_retry(setup):
    repository, host, _, led, _ = setup

    async def scenario():
        assert (await host.acquire()).status == "ok"
        await activate_pair(host)
        led._failure = ConnectionError("injected adapter failure")
        failed = await host.close()
        assert failed.code == "safe-state-unconfirmed"
        assert host.catalog().packages[0].deployment.state == "recovering"
        other, *_ = runtime(repository)
        assert (await other.acquire()).code == "lifecycle-busy"
        assert (await host.run_cycle(PACKAGE)).code == "runtime-owner-closed"
        led._failure = None
        assert (await host.close()).status == "ok"
        assert (await other.acquire()).status == "ok"
        assert (await other.close()).status == "ok"
        assert repository.get(PACKAGE, V2).record.state == "approved"
    asyncio.run(scenario())


@pytest.mark.parametrize("fault_point", ["before-recovery-start-commit", "before-recovery-commit"])
def test_close_commit_failure_never_reports_release(setup, fault_point):
    repository, host, _, led, _ = setup

    async def scenario():
        assert (await host.acquire()).status == "ok"
        await activate_pair(host)
        commands = len(led.commands)
        def fail(point):
            if point == fault_point:
                raise OSError("injected stop commit failure")
        repository._checkpoint = fail
        assert (await host.close()).status == "error"
        assert len(led.commands) > commands and led.commands[-1] is False
        other, *_ = runtime(repository)
        assert (await other.acquire()).code == "lifecycle-busy"
        repository._checkpoint = lambda _: None
        assert (await host.close()).status == "ok"
        assert (await other.acquire()).status == "ok"
        assert (await other.close()).status == "ok"
    asyncio.run(scenario())


def test_closed_copied_forged_and_wrong_root_leases_are_rejected(setup, tmp_path):
    import copy
    repository, host, *_ = setup

    async def scenario():
        assert (await host.acquire()).status == "ok"
        lease = host._owner_lease
        for invalid in (ExecutionLease(repository.root, True), copy.copy(lease)):
            with pytest.raises(LifecycleError):
                validate_lease(invalid, repository.root)
        with pytest.raises(LifecycleError):
            validate_lease(lease, tmp_path / "wrong")
        assert (await host.close()).status == "ok"
        assert not lease.active
        with pytest.raises(LifecycleError):
            validate_lease(lease, repository.root)
    asyncio.run(scenario())


def test_crashed_owner_successor_recovers_before_any_cycle(setup):
    repository, *_ = setup
    program = """
import asyncio, os, sys
from pathlib import Path
from package_lifecycle import PackageRepository
from tests.test_package_execution import runtime, activate_pair, PACKAGE
repository = PackageRepository(Path(sys.argv[1]), host_profile_root=Path(sys.argv[2]))
host, *_ = runtime(repository)
async def prepare():
    assert (await host.acquire()).status == 'ok'
    await activate_pair(host)
    host._begin(host._owner_lease, PACKAGE, 'cycle')
asyncio.run(prepare())
os._exit(73)
"""
    process = subprocess.run([sys.executable, "-c", program, str(repository.root), str(repository.host_profile_root)],
                             cwd=CORE, capture_output=True, timeout=120)
    assert process.returncode == 73, process.stderr

    async def scenario():
        successor, sensor, led, _ = runtime(repository)
        result = await successor.acquire()
        assert result.status == "ok" and result.deployments[0].active.package_version == V1
        assert result.deployments[0].pending_session is None and sensor.calls == 0
        assert led.commands[-1] is False
        assert (await successor.run_cycle(PACKAGE)).status == "ok"
        assert (await successor.close()).status == "ok"
        assert repository.get(PACKAGE, V2).record.state == "quarantined"
    asyncio.run(scenario())
