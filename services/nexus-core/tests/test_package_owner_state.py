"""Portable async state-machine tests; OS lease behavior is tested on Linux."""

import asyncio
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from capability_broker import ProviderRegistry
from package_lifecycle.execution import PackageExecutionHost
from package_lifecycle import execution as execution_module
from package_lifecycle.models import LifecycleError
from package_lifecycle.repository import _ok, _error


@pytest.fixture
def owner(tmp_path, monkeypatch):
    issued = []
    repository = SimpleNamespace(root=tmp_path, _ready=False, _reconcile=lambda _: _ok("reconciled", "test"))

    def initialize(action, *, opening=False, _lease=None):
        assert opening and _lease is issued[-1] and _lease.active
        repository._ready = True
        return _ok("reconciled", "test")

    repository._run = initialize

    @contextmanager
    def lease(_):
        handle = SimpleNamespace(active=True)
        issued.append(handle)
        try:
            yield handle
        finally:
            handle.active = False

    def validate(handle, root):
        if handle is not issued[-1] or not handle.active:
            raise LifecycleError("execution-lease-invalid", "test", unavailable=True)

    monkeypatch.setattr(execution_module, "runtime_owner", lease)
    monkeypatch.setattr(execution_module, "validate_lease", validate)
    host = PackageExecutionHost(repository, ProviderRegistry())
    host._all = lambda held: _ok("selections", "test", deployments=())
    host._interrupt_incomplete_commands = lambda held, *, state: _ok("commands-interrupted", "test")
    host._reconcile = AsyncMock(return_value=_ok("reconciled", "test"))
    return host, issued


def test_acquire_initializes_and_awaits_an_async_action(owner):
    host, issued = owner

    async def scenario():
        assert (await host.acquire()).code == "runtime-owner-acquired"
        assert issued[-1].active and host.repository._ready
        assert (await host.acquire()).code == "runtime-owner-active"
        assert host._reconcile.await_count == 1
        assert (await host.close()).code == "runtime-owner-released"
        assert not issued[-1].active
        assert (await host.close()).code == "runtime-owner-released"
        assert (await host.acquire()).code == "runtime-owner-closed"
    asyncio.run(scenario())


def test_close_rejects_queued_work_and_shields_cleanup_from_repeated_cancellation(owner):
    host, issued = owner

    async def scenario():
        started, release = asyncio.Event(), asyncio.Event()
        calls = 0

        async def action(lease):
            nonlocal calls
            calls += 1
            started.set()
            await release.wait()
            return _ok("completed", "test")

        assert (await host.acquire()).status == "ok"
        running = asyncio.create_task(host._operate(action))
        await started.wait()
        queued = asyncio.create_task(host._operate(action))
        await asyncio.sleep(0)
        stopping = asyncio.create_task(host.close())
        await asyncio.sleep(0)
        stopping.cancel()
        await asyncio.sleep(0)
        stopping.cancel()
        assert issued[-1].active
        repeated = asyncio.create_task(host.close())
        release.set()
        assert (await running).status == "ok"
        assert (await queued).code == "runtime-owner-closed"
        assert (await stopping).status == "ok"
        assert (await repeated).status == "ok"
        assert calls == 1 and not issued[-1].active
    asyncio.run(asyncio.wait_for(scenario(), timeout=5))


def test_acquire_cancelled_during_recovery_unwinds_ownership(owner):
    host, issued = owner

    async def scenario():
        started = asyncio.Event()

        async def reconcile(lease, *, boot=False):
            if boot:
                started.set()
                await asyncio.Event().wait()
            return _ok("reconciled", "test")

        host._reconcile = reconcile
        opening = asyncio.create_task(host.acquire())
        await started.wait()
        opening.cancel()
        with pytest.raises(asyncio.CancelledError):
            await opening
        assert not issued[-1].active and host._owner_lease is None and not host._ready
    asyncio.run(asyncio.wait_for(scenario(), timeout=5))


def test_unconfirmed_child_prevents_success_and_releases_only_after_retry(owner):
    host, issued = owner

    class Child:
        child_stopped = False
        async def stop(self):
            return self.child_stopped

    async def scenario():
        assert (await host.acquire()).status == "ok"
        child = Child()
        host._runners.add(child)
        assert (await host.close()).code == "runtime-child-unconfirmed"
        assert issued[-1].active
        assert (await host.status()).code == "runtime-owner-closed"
        child.child_stopped = True
        assert (await host.close()).status == "ok"
        assert not issued[-1].active
    asyncio.run(scenario())


def test_close_during_startup_prevents_admission(owner):
    host, issued = owner

    async def scenario():
        started, release = asyncio.Event(), asyncio.Event()

        async def reconcile(lease, *, boot=False):
            started.set()
            await release.wait()
            return _ok("reconciled", "test")

        host._reconcile = reconcile
        opening = asyncio.create_task(host.acquire())
        await started.wait()
        stopping = asyncio.create_task(host.close())
        await asyncio.sleep(0)
        release.set()
        assert (await opening).code == "runtime-owner-closed"
        assert (await stopping).status == "ok" and not issued[-1].active
    asyncio.run(asyncio.wait_for(scenario(), timeout=5))


def test_unavailable_storage_still_attempts_cached_safety(owner):
    host, issued = owner

    async def scenario():
        assert (await host.acquire()).status == "ok"
        initialize = host.repository._run
        safety = AsyncMock(return_value="confirmed")
        host._brokers["known-grant"] = SimpleNamespace(ensure_safe_state=safety)
        host.repository._ready = False
        host.repository._run = lambda *args, **kwargs: _error("storage-error", "injected storage failure")
        failed = await host.close()
        assert failed.code == "storage-error" and issued[-1].active
        assert safety.await_count == 1 and not host._ready
        host.repository._run = initialize
        assert (await host.close()).status == "ok"
    asyncio.run(scenario())
