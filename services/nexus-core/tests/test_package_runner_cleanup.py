import asyncio
import functools
from unittest.mock import AsyncMock

import pytest

from package_runtime import PackageProcessLimitsV01, SubprocessPackageRunner
from tests.test_package_runtime import _runtime


def async_test(function):
    @functools.wraps(function)
    def run(*args, **kwargs):
        return asyncio.run(function(*args, **kwargs))

    return run


class FakeProcess:
    def __init__(self, *, lookup_race=False):
        self.returncode = None
        self.lookup_race = lookup_race
        self.kills = 0
        self.wait_started = asyncio.Event()
        self.release_wait = asyncio.Event()

    def kill(self):
        self.kills += 1
        if self.lookup_race:
            raise ProcessLookupError

    async def wait(self):
        self.wait_started.set()
        await self.release_wait.wait()
        self.returncode = -9
        return self.returncode


def _runner(process=None):
    runner = object.__new__(SubprocessPackageRunner)
    runner._limits = PackageProcessLimitsV01(shutdown_grace_ms=50)
    runner._process = process
    runner._spawn_task = None
    return runner


@async_test
async def test_stop_timeout_does_not_claim_the_child_stopped():
    process = FakeProcess()
    runner = _runner(process)

    assert await runner.stop() is False
    assert runner.child_stopped is False
    assert process.kills == 1


@async_test
async def test_stop_reaps_a_processlookup_kill_race():
    process = FakeProcess(lookup_race=True)
    runner = _runner(process)
    process.release_wait.set()

    assert await runner.stop() is True
    assert runner.child_stopped is True
    assert process.kills == 1


@async_test
async def test_cancelled_spawn_is_captured_and_cleaned_up(monkeypatch):
    process = FakeProcess()
    runner = _runner()
    launched = asyncio.Event()
    allow_spawn = asyncio.Event()
    spawn_kwargs = {}

    async def create_process(*args, **kwargs):
        spawn_kwargs.update(kwargs)
        launched.set()
        await allow_spawn.wait()
        return process

    monkeypatch.setattr(asyncio, "create_subprocess_exec", create_process)
    spawn_task = asyncio.create_task(runner._spawn_process("child", close_fds=True))
    await launched.wait()
    cleanup = asyncio.create_task(runner._terminate_after_spawn(spawn_task, None))
    cancellation_seen = asyncio.Event()
    keep_waiting = asyncio.Event()

    async def cancellation_waiter():
        try:
            await asyncio.shield(cleanup)
        except asyncio.CancelledError:
            cancellation_seen.set()
            await keep_waiting.wait()

    waiter = asyncio.create_task(cancellation_waiter())
    await asyncio.sleep(0)
    waiter.cancel()
    await cancellation_seen.wait()
    waiter.cancel()
    with pytest.raises(asyncio.CancelledError):
        await waiter

    allow_spawn.set()
    process.release_wait.set()
    # Repeated cancellation of the owner does not cancel the detached cleanup.
    assert await cleanup is True
    await spawn_task
    assert runner._process is process
    assert runner.child_stopped is True
    assert spawn_kwargs["close_fds"] is True


@async_test
async def test_cycle_surfaces_unconfirmed_termination_and_refuses_another_spawn(monkeypatch):
    runner, *_ = _runtime(limits=PackageProcessLimitsV01(shutdown_grace_ms=50))
    process = FakeProcess()
    spawn = AsyncMock(return_value=process)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn)
    monkeypatch.setattr(runner, "_exchange", AsyncMock(side_effect=asyncio.TimeoutError))
    monkeypatch.setattr(runner, "_sample_resources", AsyncMock())
    outcome = await runner.run_cycle()
    assert outcome.status == "error" and outcome.code == "package-termination-unconfirmed"
    assert not runner.child_stopped
    assert (await runner.run_cycle()).code == "package-termination-unconfirmed"
    assert spawn.await_count == 1
    process.release_wait.set()
    assert await runner.stop() and runner.child_stopped


@async_test
async def test_run_cycle_waits_for_cancelled_spawn_cleanup_even_after_second_cancel(monkeypatch):
    runner, *_ = _runtime(limits=PackageProcessLimitsV01(shutdown_grace_ms=50))
    process = FakeProcess()
    started, release = asyncio.Event(), asyncio.Event()

    async def spawn(*args, **kwargs):
        assert kwargs["close_fds"] is True
        started.set()
        await release.wait()
        return process

    monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn)
    running = asyncio.create_task(runner.run_cycle())
    await started.wait()
    running.cancel()
    await asyncio.sleep(0)
    running.cancel()
    await asyncio.sleep(0)
    assert not running.done() and not runner.child_stopped
    process.release_wait.set()
    release.set()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(running, timeout=5)
    assert runner.child_stopped


@async_test
async def test_stop_does_not_confuse_previous_dead_process_with_pending_spawn(monkeypatch):
    previous = FakeProcess()
    previous.returncode = 0
    runner = _runner(previous)
    process = FakeProcess()
    release = asyncio.Event()

    async def spawn(*args, **kwargs):
        await release.wait()
        return process

    monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn)
    runner._spawn_task = asyncio.create_task(runner._spawn_process("child"))
    stopping = asyncio.create_task(runner.stop())
    await asyncio.sleep(0)
    assert not stopping.done() and not runner.child_stopped
    release.set()
    process.release_wait.set()
    assert await stopping and runner.child_stopped and process.kills == 1
