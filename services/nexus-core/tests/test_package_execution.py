"""C4 integration with real C3 evidence, real child processes and curated fakes."""

import asyncio
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys

import pytest

from capability_broker import FakeAdapterFault, FakeDht22Adapter, FakeLedAdapter, ProviderRegistry
from package_lifecycle import PackageRepository, PackageLifecycleGate, PackageExecutionHost
from package_lifecycle import execution as execution_module
from package_lifecycle.authorization import DEFAULT_HOST_PROFILE
from package_runtime import SubprocessPackageRunner


CORE = Path(__file__).resolve().parents[1]
PACKAGE = "thermal-guardian-human"
V1, V2 = "0.1.0", "0.1.1"


@pytest.fixture(scope="module")
def approved_store(tmp_path_factory):
    root = tmp_path_factory.mktemp("c4-approved")
    source = root / "candidate"
    source.mkdir()
    (source / "backend.py").write_bytes((CORE / "reference_packages/thermal_guardian_human/thermal_guardian/backend.py").read_bytes())
    (source / "plugin-spec.json").write_bytes((DEFAULT_HOST_PROFILE / "plugin-spec.json").read_bytes())
    repository = PackageRepository(root / "store")
    assert repository.open().status == "ok"
    gate = PackageLifecycleGate(repository)
    # Both versions genuinely pass the host suite. Runtime fault injection happens later.
    for version in (V1, V2):
        assert repository.stage(source, package_id=PACKAGE, package_version=version).status == "ok"
        tested = asyncio.run(gate.assess(PACKAGE, version))
        assert tested.status == "ok", tested
        review = gate.review(PACKAGE, version)
        assert gate.approve(PACKAGE, version, reviewer="c4-test-operator",
                            review_sha256=review.review_sha256).status == "ok"
    return repository.root


class Clock:
    def __init__(self):
        self.seconds = 100.0

    def __call__(self):
        return self.seconds


def runtime(repository, *, readings=(), led=None, clock=None):
    clock = clock or Clock()
    registry = ProviderRegistry()
    sensor = FakeDht22Adapter(readings, clock=clock)
    led = led or FakeLedAdapter()
    registry.register(sensor)
    registry.register(led)
    host = PackageExecutionHost(repository, registry, clock=clock, telemetry_emitter=lambda *a, **kw: None)
    return host, sensor, led, clock


@pytest.fixture
def setup(tmp_path, approved_store):
    root = tmp_path / "store"
    shutil.copytree(approved_store, root)
    profile = tmp_path / "host-profile"
    shutil.copytree(DEFAULT_HOST_PROFILE, profile)
    repository = PackageRepository(root, host_profile_root=profile)
    assert repository.open().status == "ok"
    host, sensor, led, clock = runtime(repository)
    return repository, host, sensor, led, clock


def mutate(repository, version=V2):
    record = repository.get(PACKAGE, version).record
    backend = repository.root / "artifacts" / record.manifest.artifact_sha256 / "backend.py"
    backend.chmod(0o600)
    backend.write_bytes(b"modified after approval")


async def activate_pair(host):
    assert (await host.open()).status == "ok"
    assert (await host.activate(PACKAGE, V1)).status == "ok"
    assert (await host.activate(PACKAGE, V2)).status == "ok"


def test_human_package_activation_reuse_and_deactivation(setup):
    repository, host, sensor, led, clock = setup

    async def scenario():
        assert (await host.run_cycle(PACKAGE)).code == "execution-host-unavailable"
        assert (await host.open()).status == "ok"
        activated = await host.activate(PACKAGE, V1)
        assert activated.deployment.active.package_version == V1
        assert repository.get(PACKAGE, V1).record.state == "approved"
        assert repository.retire(PACKAGE, V1).code == "package-in-use"
        assert (await host.activate(PACKAGE, V1)).deployment == activated.deployment
        for _ in range(2):
            cycle = await host.run_cycle(PACKAGE)
            assert cycle.status == "ok" and cycle.cycle.status == "ok", cycle
            assert cycle.cycle.request_count == 2
            clock.seconds += 3
        assert sensor.calls == 2
        disabled = await host.deactivate(PACKAGE)
        assert disabled.deployment.state == "disabled" and disabled.safe_state == "confirmed"
        assert (await host.deactivate(PACKAGE)).deployment == disabled.deployment
        assert (await host.run_cycle(PACKAGE)).code == "deployment-not-active"
        assert led.commands == [False, False, False, False]
        assert repository.retire(PACKAGE, V1).status == "ok"
    asyncio.run(scenario())


def test_draft_and_tested_are_not_executable(setup):
    repository, host, sensor, *_ = setup
    # Removing the current approval through the real profile invalidation path cannot activate a draft.
    profile = repository.host_profile_root / "assurance-suite.json"
    data = json.loads(profile.read_text())
    data["seed"] += 1
    profile.write_text(json.dumps(data))

    async def scenario():
        assert (await host.open()).status == "ok"
        assert (await host.activate(PACKAGE, V1)).code == "package-not-approved"
        assert (await host.run_cycle(PACKAGE)).code == "deployment-not-active"
        assert sensor.calls == 0
    asyncio.run(scenario())


def test_rollback_consumes_previous_without_alternating(setup):
    _, host, _, led, _ = setup

    async def scenario():
        await activate_pair(host)
        result = await host.rollback(PACKAGE)
        assert result.deployment.active.package_version == V1
        assert result.deployment.previous is None
        commands = list(led.commands)
        assert (await host.rollback(PACKAGE)).deployment == result.deployment
        assert led.commands == commands
    asyncio.run(scenario())


@pytest.mark.parametrize("previous_valid", [True, False])
def test_corrupt_current_rolls_back_only_to_valid_previous(setup, previous_valid):
    repository, host, sensor, led, _ = setup

    async def scenario():
        await activate_pair(host)
        mutate(repository)
        if not previous_valid:
            mutate(repository, V1)
        status = await host.status()
        deployment = status.deployments[0]
        assert deployment.state == ("active" if previous_valid else "disabled")
        assert deployment.previous is None
        assert repository.get(PACKAGE, V2).record.state == "quarantined"
        assert sensor.calls == 0 and led.commands[-1] is False
        if previous_valid:
            assert deployment.active.package_version == V1
            assert (await host.run_cycle(PACKAGE)).cycle.status == "ok"
        else:
            assert (await host.run_cycle(PACKAGE)).code == "deployment-not-active"
    asyncio.run(scenario())


def test_corrupt_previous_disables_explicit_rollback(setup):
    repository, host, *_ = setup

    async def scenario():
        await activate_pair(host)
        mutate(repository, V1)
        rolled = await host.rollback(PACKAGE)
        assert rolled.code == "rollback-disabled"
        assert rolled.deployment.active is None and rolled.deployment.previous is None
        assert repository.get(PACKAGE, V2).record.state == "approved"
    asyncio.run(scenario())


def test_changed_file_after_capture_never_changes_executed_bytes(setup):
    repository, host, sensor, led, _ = setup

    async def scenario():
        await activate_pair(host)
        record = repository.get(PACKAGE, V2).record
        path = repository.root / "artifacts" / record.manifest.artifact_sha256 / "backend.py"

        def checkpoint(name):
            if name == "snapshot-captured":
                path.chmod(0o600)
                path.write_bytes(b"raise RuntimeError('must never execute')")
        repository._checkpoint = checkpoint
        result = await host.run_cycle(PACKAGE)
        assert result.cycle.status == "ok" and result.cycle.package_sha256 == record.manifest.backend_sha256
        assert result.deployment.active.package_version == V1
        assert repository.get(PACKAGE, V2).record.state == "quarantined"
        assert sensor.calls == 1 and led.commands[-1] is False
    asyncio.run(scenario())


def install_fault(monkeypatch, *, critical):
    class FaultRunner(SubprocessPackageRunner):
        def __init__(self, *args, **kwargs):
            def transform(raw, count):
                data = json.loads(raw)
                if critical:
                    data["package_version"] = "99.0.0"
                elif count == 2:
                    data["arguments"] = {"on": "not-a-boolean"}
                return json.dumps(data).encode()
            super().__init__(*args, request_transform=transform, **kwargs)
    monkeypatch.setattr(execution_module, "SubprocessPackageRunner", FaultRunner)


def test_critical_duplicate_signal_has_one_recovery_and_no_deadlock(setup, monkeypatch):
    repository, host, _, led, _ = setup
    install_fault(monkeypatch, critical=True)
    original = host._queue_signal
    received = []

    def duplicate(signal):
        received.append(signal)
        original(signal)
        original(signal)
    host._queue_signal = duplicate

    async def scenario():
        await activate_pair(host)
        before = len(led.commands)
        result = await asyncio.wait_for(host.run_cycle(PACKAGE), timeout=10)
        assert result.code == "deployment-rolled-back", result
        assert result.status == "error"
        assert result.deployment.active.package_version == V1
        assert led.commands[before:] == [False]
        assert len(received) == 1
        history = await host.history(PACKAGE)
        signal_ids = [sid for event in history.deployment_events for sid in event.signal_ids]
        assert signal_ids == [received[0].signal_id]
        original(received[0])
        assert (await host.history(PACKAGE)).deployment_events == history.deployment_events
        assert repository.get(PACKAGE, V2).record.state == "quarantined"
    asyncio.run(scenario())


def test_noncritical_recurrence_survives_new_host_instances(setup, monkeypatch):
    repository, first, *_ = setup
    install_fault(monkeypatch, critical=False)

    async def scenario():
        await activate_pair(first)
        for count in range(1, 4):
            host, *_ = runtime(repository)
            assert (await host.open()).status == "ok"
            result = await host.run_cycle(PACKAGE)
            with sqlite3.connect(repository.root / "lifecycle.sqlite3") as conn:
                assert conn.execute("SELECT MAX(violation_count) FROM execution_grants").fetchone()[0] == count
            assert result.deployment.active.package_version == (V1 if count == 3 else V2)
        assert repository.get(PACKAGE, V2).record.state == "quarantined"
    asyncio.run(scenario())


def test_repeated_provider_offline_degrades_without_quarantining(setup):
    repository, *_ = setup
    host, sensor, led, clock = runtime(repository, readings=[FakeAdapterFault("unavailable")] * 4)

    async def scenario():
        assert (await host.open()).status == "ok"
        assert (await host.activate(PACKAGE, V1)).status == "ok"
        for _ in range(4):
            result = await host.run_cycle(PACKAGE)
            assert result.cycle.code == "provider-unavailable"
            assert result.deployment.state == "degraded"
            assert result.safe_state == "confirmed"
            clock.seconds += 3
        assert repository.get(PACKAGE, V1).record.state == "approved"
        assert sensor.calls == 4 and all(command is False for command in led.commands)
    asyncio.run(scenario())


def test_missing_adapter_and_incompatible_adapter_are_distinct(setup):
    repository, host, sensor, _, _ = setup

    async def scenario():
        await activate_pair(host)
        descriptor = sensor.descriptor
        del host.registry._adapters[descriptor.provider_binding_id]
        assert (await host.status()).deployments[0].state == "degraded"
        assert repository.get(PACKAGE, V2).record.state == "approved"
        assert (await host.run_cycle(PACKAGE)).code == "provider-unavailable"
        sensor._descriptor = descriptor.model_copy(update={"provider_api_version": "2.0.0"})
        host.registry.register(sensor)
        assert (await host.status()).deployments[0].state == "disabled"
        assert repository.get(PACKAGE, V2).record.state == "quarantined"
        assert sensor.calls == 0
    asyncio.run(scenario())


def test_failed_safe_state_blocks_previous_until_confirmed(setup, monkeypatch):
    repository, host, sensor, led, _ = setup
    install_fault(monkeypatch, critical=True)

    async def scenario():
        await activate_pair(host)
        led._failure = ConnectionError("private provider failure")
        failed = await host.run_cycle(PACKAGE)
        assert failed.code == "safe-state-unconfirmed" and failed.deployment.state == "recovering"
        assert failed.deployment.active.package_version == V2
        assert (await host.run_cycle(PACKAGE)).code == "safe-state-unconfirmed"
        assert "private provider failure" not in failed.model_dump_json()
        led._failure = None
        recovered = await host.open()
        assert recovered.deployments[0].active.package_version == V1
        assert recovered.deployments[0].pending_session is None
        assert sensor.calls == 0
    asyncio.run(scenario())


def test_async_session_excludes_other_hosts_and_repository_writes_without_sqlite_lock(setup, monkeypatch):
    repository, host, *_ = setup

    async def scenario():
        await activate_pair(host)
        other, *_ = runtime(repository)
        assert (await other.open()).status == "ok"
        started, release = asyncio.Event(), asyncio.Event()

        class WaitingRunner(SubprocessPackageRunner):
            async def run_cycle(self, *, cycle_id=None):
                started.set()
                await release.wait()
                return await super().run_cycle(cycle_id=cycle_id)
        monkeypatch.setattr(execution_module, "SubprocessPackageRunner", WaitingRunner)
        task = asyncio.create_task(host.run_cycle(PACKAGE))
        await started.wait()
        assert repository.retire(PACKAGE, V2).code == "lifecycle-busy"
        assert repository.open().code == "lifecycle-busy"
        # Opening another repository is rejected without entering a database transaction.
        assert PackageRepository(repository.root).open().code == "lifecycle-busy"
        assert (await other.run_cycle(PACKAGE)).code == "lifecycle-busy"
        with sqlite3.connect(repository.root / "lifecycle.sqlite3", timeout=0.1) as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.rollback()
        release.set()
        assert (await task).cycle.status == "ok"
    asyncio.run(scenario())


def test_cancellation_waits_for_recovery_and_releases_the_lease(setup, monkeypatch):
    repository, host, sensor, led, _ = setup

    async def scenario():
        await activate_pair(host)
        started = asyncio.Event()

        class WaitingRunner(SubprocessPackageRunner):
            async def run_cycle(self, *, cycle_id=None):
                started.set()
                await asyncio.Event().wait()
        monkeypatch.setattr(execution_module, "SubprocessPackageRunner", WaitingRunner)
        task = asyncio.create_task(host.run_cycle(PACKAGE))
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        status = await host.status()
        assert status.deployments[0].active.package_version == V1
        assert status.deployments[0].pending_session is None
        assert repository.get(PACKAGE, V2).record.state == "quarantined"
        assert led.commands[-1] is False and sensor.calls == 0
    asyncio.run(scenario())


@pytest.mark.parametrize("point,effects", [("before-cycle-start-commit", 0), ("before-cycle-commit", 1)])
def test_persistence_failure_blocks_sessions_and_requires_explicit_reopen(setup, point, effects):
    repository, host, sensor, led, _ = setup

    async def scenario():
        await activate_pair(host)

        def fail(name):
            if name == point:
                raise sqlite3.OperationalError("private write failure")
        repository._checkpoint = fail
        result = await host.run_cycle(PACKAGE)
        assert result.code == "database-error"
        assert sensor.calls == effects
        assert led.commands[-1] is False
        assert (await host.run_cycle(PACKAGE)).code == "execution-host-unavailable"
        repository._checkpoint = lambda name: None
        assert repository.open().status == "ok"
        recovered = await host.open()
        assert recovered.deployments[0].active.package_version == (V1 if effects else V2)
        assert "private write failure" not in result.model_dump_json()
    asyncio.run(scenario())


@pytest.mark.parametrize("operation,point,expected", [
    ("activate", "before-activation-start-commit", V1),
    ("activate", "after-activation-start-commit", V1),
    ("activate", "before-activation-commit", V1),
    ("activate", "after-activation-commit", V2),
    ("run_cycle", "snapshot-captured", V1),
    ("run_cycle", "cycle-returned", V1),
    ("run_cycle", "before-cycle-commit", V1),
    ("run_cycle", "after-cycle-commit", V2),
    ("deactivate", "after-deactivation-start-commit", None),
    ("rollback", "after-rollback-start-commit", V1),
])
def test_process_exit_recovers_auditable_slots(setup, operation, point, expected):
    repository, host, *_ = setup
    program = """
import asyncio, os, sys
from pathlib import Path
from package_lifecycle import PackageRepository, PackageExecutionHost
from capability_broker import ProviderRegistry, FakeDht22Adapter, FakeLedAdapter
root, profile, operation, point = sys.argv[1:]
enabled = False
def checkpoint(name):
    if enabled and name == point:
        os._exit(73)
repository = PackageRepository(Path(root), host_profile_root=Path(profile), _checkpoint=checkpoint)
assert repository.open().status == 'ok'
registry = ProviderRegistry()
registry.register(FakeDht22Adapter())
registry.register(FakeLedAdapter())
host = PackageExecutionHost(repository, registry)
async def main():
    global enabled
    assert (await host.open()).status == 'ok'
    assert (await host.activate('thermal-guardian-human', '0.1.0')).status == 'ok'
    if operation != 'activate':
        assert (await host.activate('thermal-guardian-human', '0.1.1')).status == 'ok'
    enabled = True
    if operation == 'activate':
        await host.activate('thermal-guardian-human', '0.1.1')
    else:
        await getattr(host, operation)('thermal-guardian-human')
asyncio.run(main())
"""
    completed = subprocess.run([sys.executable, "-c", program, str(repository.root),
        str(repository.host_profile_root), operation, point], cwd=CORE, capture_output=True, timeout=30)
    assert completed.returncode == 73, completed.stderr.decode()
    assert repository.open().status == "ok"
    recovered = asyncio.run(host.open())
    assert recovered.status == "ok", recovered
    deployment = recovered.deployments[0]
    assert (deployment.active.package_version if deployment.active else None) == expected
    assert deployment.pending_session is None
    assert repository.open().status == "ok"


def test_clean_restart_revalidates_and_applies_safe_state_without_spawning(setup):
    repository, first, *_ = setup

    async def scenario():
        await activate_pair(first)
        second, sensor, led, _ = runtime(repository)
        reopened = await second.open()
        assert reopened.deployments[0].active.package_version == V2
        assert sensor.calls == 0 and led.commands == [False]
    asyncio.run(scenario())


@pytest.mark.parametrize("table", ["deployments", "deployment_events"])
def test_corrupt_deployment_database_is_not_recreated(setup, table):
    repository, host, sensor, *_ = setup
    asyncio.run(activate_pair(host))
    with sqlite3.connect(repository.root / "lifecycle.sqlite3") as conn:
        conn.execute(f"UPDATE {table} SET payload='{{}}'")
    assert repository.open().code == "database-invalid"
    assert asyncio.run(host.run_cycle(PACKAGE)).code == "execution-host-unavailable"
    assert sensor.calls == 0


def test_cli_fake_cycle_reuses_approval_without_llm(setup):
    repository, *_ = setup
    base = [sys.executable, str(CORE / "scripts/manage_package_lifecycle.py"), "--root", str(repository.root)]
    for command in (["activate", "--package-id", PACKAGE, "--version", V1],
                    ["run-fake", "--package-id", PACKAGE, "--temperature", "31"],
                    ["deactivate", "--package-id", PACKAGE]):
        result = subprocess.run(base + command, cwd=CORE, capture_output=True, text=True, timeout=20)
        assert result.returncode == 0, result.stdout + result.stderr
        decoded = json.loads(result.stdout)
        if command[0] == "run-fake":
            assert decoded["cycle"]["state"]["actuator_state"] == "on"


def test_real_child_cancellation_reaps_process_before_unlock(setup, monkeypatch):
    repository, host, sensor, led, _ = setup

    async def scenario():
        await activate_pair(host)
        children = []
        spawn = asyncio.create_subprocess_exec

        async def tracked_spawn(*args, **kwargs):
            process = await spawn(*args, **kwargs)
            children.append(process)
            return process
        monkeypatch.setattr(asyncio, "create_subprocess_exec", tracked_spawn)
        sensor._delay_seconds = 10
        task = asyncio.create_task(host.run_cycle(PACKAGE))
        for _ in range(200):
            if sensor.calls:
                break
            await asyncio.sleep(0.01)
        assert sensor.calls == 1
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert len(children) == 1 and children[0].returncode is not None
        assert (await host.status()).deployments[0].active.package_version == V1
        assert repository.get(PACKAGE, V2).record.state == "quarantined"
        assert led.commands[-1] is False
    asyncio.run(scenario())


def test_lost_runtime_counter_fails_closed(setup):
    repository, host, *_ = setup

    async def scenario():
        await activate_pair(host)
        assert (await host.run_cycle(PACKAGE)).cycle.status == "ok"
        with sqlite3.connect(repository.root / "lifecycle.sqlite3") as conn:
            conn.execute("DELETE FROM execution_grants")
        assert (await host.run_cycle(PACKAGE)).code == "database-invalid"
        assert (await host.run_cycle(PACKAGE)).code == "execution-host-unavailable"
    asyncio.run(scenario())


def test_shared_physical_binding_cannot_have_two_active_owners(setup):
    repository, host, sensor, *_ = setup
    source_record = repository.get(PACKAGE, V1).record
    source = repository.root / "artifacts" / source_record.manifest.artifact_sha256
    other_id = "another-guardian"
    assert repository.stage(source, package_id=other_id, package_version=V1).status == "ok"
    gate = PackageLifecycleGate(repository)

    async def scenario():
        assert (await gate.assess(other_id, V1)).status == "ok"
        review = gate.review(other_id, V1)
        assert gate.approve(other_id, V1, reviewer="operator", review_sha256=review.review_sha256).status == "ok"
        assert (await host.open()).status == "ok"
        assert (await host.activate(PACKAGE, V1)).status == "ok"
        assert (await host.activate(other_id, V1)).code == "provider-in-use"
        assert sensor.calls == 0
    asyncio.run(scenario())


def test_repository_failure_outside_host_still_attempts_safe_state(setup):
    repository, host, sensor, led, _ = setup

    async def scenario():
        await activate_pair(host)
        with sqlite3.connect(repository.root / "lifecycle.sqlite3") as conn:
            conn.execute("UPDATE deployment_events SET payload='{}'")
        assert repository.open().code == "database-invalid"
        before = len(led.commands)
        assert (await host.run_cycle(PACKAGE)).code == "execution-host-unavailable"
        assert len(led.commands) > before and led.commands[-1] is False
        assert sensor.calls == 0
    asyncio.run(scenario())


def test_retired_previous_is_never_restored(setup):
    repository, host, *_ = setup

    async def scenario():
        await activate_pair(host)
        assert repository.retire(PACKAGE, V1).status == "ok"
        result = await host.rollback(PACKAGE)
        assert result.deployment.state == "disabled"
        assert repository.get(PACKAGE, V1).record.state == "retired"
    asyncio.run(scenario())
