"""Portable regressions for the local control protocol and shutdown lifecycle."""

import asyncio
from contextlib import nullcontext
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from package_lifecycle import control
from package_lifecycle.models import LifecycleError, LifecycleResult
from scripts import manage_package_lifecycle as cli


def response(**changes):
    return {"version": 1, "status": "ok", "code": "runtime-status", "message": "ready",
            "instance_id": str(uuid4()), "pid": 1, "uid": 0, "state": "ready", **changes}


@pytest.mark.parametrize("changes", [
    {"status": []}, {"state": {}}, {"code": "arbitrary-success"},
    {"instance_id": None}, {"state": "close-failed"}, {"pid": True},
])
def test_malformed_success_is_a_protocol_error(changes):
    with pytest.raises(LifecycleError, match="Control response"):
        control.decode_response(json.dumps(response(**changes)).encode())


def test_success_requires_process_identity():
    with pytest.raises(LifecycleError):
        control.decode_response(b'{"version":1,"status":"ok","code":"runtime-status","message":"ready"}')


class Writer:
    def __init__(self):
        self.closed = False
        self.sent = []
        self.transport = self

    def get_extra_info(self, _):
        return object()

    def write(self, data):
        self.sent.append(data)

    async def drain(self):
        pass

    def close(self):
        self.closed = True

    def abort(self):
        self.closed = True

    async def wait_closed(self):
        pass


@pytest.fixture
def transport(monkeypatch):
    monkeypatch.setattr(control, "_require_peer_credentials", lambda: None)
    monkeypatch.setattr(control, "control_socket_path", lambda root: Path("control.sock"))
    monkeypatch.setattr(control, "_control_directory", lambda root: nullcontext(0), raising=False)
    monkeypatch.setattr(control, "_validate_socket", lambda *args, **kwargs: object())
    monkeypatch.setattr(control, "_peer_uid", lambda sock: 0)
    monkeypatch.setattr(control.os, "getuid", lambda: 0, raising=False)
    monkeypatch.setattr(control, "REQUEST_TIMEOUT_SECONDS", 0.01)
    def make():
        reader, writer = asyncio.StreamReader(), Writer()

        async def connect(*args, **kwargs):
            return reader, writer

        monkeypatch.setattr(control.asyncio, "open_unix_connection", connect, raising=False)
        return reader, writer
    return make


def test_timeout_after_shutdown_send_reports_unknown_outcome(transport):
    async def scenario():
        _, writer = transport()
        with pytest.raises(LifecycleError) as caught:
            await control.request_control("unused", {"version": 1, "command": "shutdown", "instance_id": str(uuid4())})
        assert caught.value.code == "control-outcome-unknown"
        assert len(writer.sent) == 1 and writer.closed
    asyncio.run(scenario())


def test_status_error_does_not_send_shutdown(monkeypatch, capsys):
    calls = []

    async def request(root, payload):
        calls.append(payload)
        return {"version": 1, "status": "error", "code": "control-peer-rejected", "message": "rejected"}

    monkeypatch.setattr(cli, "request_control", request)
    assert asyncio.run(cli._control(SimpleNamespace(root="unused", command="shutdown"))) == 1
    assert len(calls) == 1
    assert json.loads(capsys.readouterr().out)["code"] == "control-peer-rejected"


@pytest.mark.parametrize("wrong_command", [False, True])
def test_response_must_match_command_and_instance(transport, wrong_command):
    async def scenario():
        reader, writer = transport()
        payload = response() if wrong_command else {
            "version": 1, "status": "ok", "code": "runtime-stopped", "message": "stopped",
            "instance_id": str(uuid4()), "state": "stopped"}
        reader.feed_data(json.dumps(payload).encode() + b"\n")
        reader.feed_eof()
        with pytest.raises(LifecycleError) as caught:
            await control.request_control("unused", {"version": 1, "command": "shutdown", "instance_id": str(uuid4())})
        assert caught.value.code == "control-response-invalid"
        assert writer.closed
    asyncio.run(scenario())


class Host:
    def __init__(self):
        self.repository = SimpleNamespace(root=Path("unused"))
        self.closes = 0

    async def acquire(self):
        return LifecycleResult(status="ok", code="acquired", message="acquired")

    async def close(self):
        self.closes += 1
        return LifecycleResult(status="ok", code="closed", message="closed")


def test_shutdown_waiter_cancellation_does_not_cancel_shared_cleanup(monkeypatch):
    monkeypatch.setattr(control.os, "getuid", lambda: 0, raising=False)

    async def scenario():
        entered, release = asyncio.Event(), asyncio.Event()
        host = Host()

        async def close():
            host.closes += 1
            entered.set()
            await release.wait()
            return LifecycleResult(status="ok", code="closed", message="closed")

        host.close = close
        service = control.ResidentControl(host)
        first = asyncio.create_task(service.shutdown())
        await entered.wait()
        second = asyncio.create_task(service.shutdown())
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        assert service.status()["state"] == "stopping" and host.closes == 1
        release.set()
        assert (await second).status == "ok"
        assert service.state == "stopped" and host.closes == 1
    asyncio.run(scenario())


@pytest.mark.parametrize("raises", [False, True])
def test_failed_close_keeps_endpoint_and_can_retry(monkeypatch, raises):
    monkeypatch.setattr(control.os, "getuid", lambda: 0, raising=False)

    async def scenario():
        host = Host()

        async def fail():
            if raises:
                raise OSError("private storage path")
            return LifecycleResult(status="error", code="safe-state-unconfirmed", message="unsafe")

        original = host.close
        host.close = fail
        service = control.ResidentControl(host)
        endpoint = Writer()
        service._server = endpoint
        assert (await service.shutdown()).status == "error"
        observed = service.status()
        assert observed["state"] == "close-failed"
        assert "private storage path" not in json.dumps(observed)
        assert not endpoint.closed
        with pytest.raises(LifecycleError):
            await service.close_endpoint()
        host.close = original
        assert (await service.shutdown()).status == "ok"
        await service.close_endpoint()
        assert endpoint.closed
    asyncio.run(scenario())


def install_process_fakes(monkeypatch, events):
    loop = asyncio.get_running_loop()
    callbacks = {}
    monkeypatch.setattr(loop, "add_signal_handler", lambda signum, callback: callbacks.setdefault(signum, callback))
    monkeypatch.setattr(loop, "remove_signal_handler", lambda signum: callbacks.pop(signum, None))
    monkeypatch.setattr(control.os, "getuid", lambda: 0, raising=False)

    def start_writer():
        events.append("writer-start")
        return asyncio.create_task(asyncio.Event().wait())

    async def stop_writer(task):
        events.append("writer-stop")
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        return True

    monkeypatch.setattr(cli, "start_writer", start_writer)
    monkeypatch.setattr(cli, "stop_writer", stop_writer)
    return callbacks


@pytest.mark.parametrize("failure", [LifecycleError("control-path-too-long", "long path"), OSError("bind failure")])
def test_startup_failure_unwinds_host_before_telemetry(monkeypatch, failure):
    async def scenario():
        events = []
        callbacks = install_process_fakes(monkeypatch, events)
        host = Host()

        async def acquire():
            assert len(callbacks) == 2
            events.append("acquire")
            return LifecycleResult(status="ok", code="acquired", message="acquired")

        async def close():
            events.append("close")
            return LifecycleResult(status="ok", code="closed", message="closed")

        async def start(self):
            raise failure

        host.acquire, host.close = acquire, close
        monkeypatch.setattr(control.ResidentControl, "start", start)
        assert await cli._serve_host(host) == 1
        assert events == ["writer-start", "acquire", "close", "writer-stop"]
        assert not callbacks
    asyncio.run(scenario())


def test_cancelled_process_finishes_cleanup_through_repeated_cancellation(monkeypatch):
    async def scenario():
        events = []
        install_process_fakes(monkeypatch, events)
        ready, closing, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
        host = Host()

        async def start(self):
            ready.set()

        async def close():
            closing.set()
            await release.wait()
            events.append("closed")
            return LifecycleResult(status="ok", code="closed", message="closed")

        host.close = close
        monkeypatch.setattr(control.ResidentControl, "start", start)
        process = asyncio.create_task(cli._serve_host(host))
        await ready.wait()
        process.cancel()
        await closing.wait()
        process.cancel()
        await asyncio.sleep(0)
        assert not process.done()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await process
        assert events[-2:] == ["closed", "writer-stop"]
    asyncio.run(scenario())


def test_endpoint_drain_waits_for_handlers_independent_of_python_version(monkeypatch):
    async def scenario():
        service = control.ResidentControl(Host())
        service._server = Writer()  # wait_closed does not wait for clients, as on older Python.
        release = asyncio.Event()
        response = asyncio.create_task(release.wait())
        service._handlers.add(response)
        response.add_done_callback(service._handlers.discard)
        await service.shutdown()
        draining = asyncio.create_task(service.close_endpoint())
        await asyncio.sleep(0)
        assert not draining.done()
        release.set()
        await draining
    asyncio.run(scenario())


def test_rejected_peer_cannot_dispatch_shutdown(monkeypatch):
    monkeypatch.setattr(control.os, "getuid", lambda: 0, raising=False)
    monkeypatch.setattr(control, "_peer_uid", lambda sock: 123)

    async def scenario():
        host = Host()
        service = control.ResidentControl(host)
        reader, writer = asyncio.StreamReader(), Writer()
        reader.feed_data(json.dumps({"version": 1, "command": "shutdown",
                                    "instance_id": service.instance_id}).encode() + b"\n")
        await service._handle(reader, writer)
        assert host.closes == 0
        assert json.loads(writer.sent[0])["code"] == "control-peer-rejected"
    asyncio.run(scenario())


def test_accept_limit_does_not_create_unbounded_handler_tasks(monkeypatch):
    async def scenario():
        service = control.ResidentControl(Host())
        release = asyncio.Event()

        async def handler(reader, writer):
            await release.wait()

        monkeypatch.setattr(service, "_handle", handler)
        writers = [Writer() for _ in range(32)]
        for writer in writers:
            service._accept(None, writer)
        assert len(service._handlers) == 16
        assert all(writer.closed for writer in writers[16:])
        release.set()
        await asyncio.gather(*service._handlers)
    asyncio.run(scenario())


def test_startup_failed_close_stays_alive_until_explicit_signal(monkeypatch):
    async def scenario():
        events = []
        callbacks = install_process_fakes(monkeypatch, events)
        failed = asyncio.Event()
        host = Host()

        async def start(self):
            raise LifecycleError("control-start-failed", "bind failed")

        async def close():
            host.closes += 1
            if host.closes == 1:
                failed.set()
                return LifecycleResult(status="error", code="safe-state-unconfirmed", message="unsafe")
            return LifecycleResult(status="ok", code="closed", message="closed")

        host.close = close
        monkeypatch.setattr(control.ResidentControl, "start", start)
        process = asyncio.create_task(cli._serve_host(host))
        await failed.wait()
        await asyncio.sleep(0)
        assert not process.done() and "writer-stop" not in events
        callbacks[cli.signal.SIGTERM]()
        assert await process == 1
        assert host.closes == 2 and events[-1] == "writer-stop"
    asyncio.run(scenario())


def test_status_before_start_does_not_claim_ready(monkeypatch):
    monkeypatch.setattr(control.os, "getuid", lambda: 0, raising=False)
    async def scenario():
        host = Host()
        service = control.ResidentControl(host)
        assert service.status()["state"] == "starting"
        assert host.closes == 0
    asyncio.run(scenario())


def test_broken_readiness_output_still_closes_host(monkeypatch):
    async def scenario():
        events = []
        install_process_fakes(monkeypatch, events)
        host = Host()

        async def start(self):
            pass

        def broken_print(*args, **kwargs):
            raise BrokenPipeError("caller disconnected")

        monkeypatch.setattr(control.ResidentControl, "start", start)
        monkeypatch.setattr(cli, "print", broken_print, raising=False)
        assert await cli._serve_host(host) == 1
        assert host.closes == 1 and events[-1] == "writer-stop"
    asyncio.run(scenario())


def test_overlong_endpoint_is_rejected_before_host_creation(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "_require_peer_credentials", lambda: None)

    def forbidden(*args, **kwargs):
        pytest.fail("Host created before endpoint preflight")

    monkeypatch.setattr(cli, "PackageExecutionHost", forbidden)
    root = tmp_path / ("x" * 150)
    assert asyncio.run(cli._serve(SimpleNamespace(root=root), SimpleNamespace(fake_providers=True))) == 1
    assert json.loads(capsys.readouterr().out)["code"] == "control-path-too-long"
    assert not root.exists()


def test_stop_during_acquire_and_failed_telemetry_preserve_close_result(monkeypatch, capsys):
    async def scenario():
        events = []
        callbacks = install_process_fakes(monkeypatch, events)
        stop_writer = cli.stop_writer
        host = Host()

        async def acquire():
            callbacks[cli.signal.SIGTERM]()
            return LifecycleResult(status="ok", code="acquired", message="acquired")

        async def failed_flush(writer):
            await stop_writer(writer)
            return False

        async def forbidden_start(self):
            pytest.fail("Endpoint started despite shutdown requested during recovery")

        host.acquire = acquire
        monkeypatch.setattr(cli, "stop_writer", failed_flush)
        monkeypatch.setattr(control.ResidentControl, "start", forbidden_start)
        assert await cli._serve_host(host) == 0
        assert host.closes == 1
    asyncio.run(scenario())
    assert json.loads(capsys.readouterr().err)["code"] == "execution-telemetry-incomplete"


def test_signal_cancels_and_awaits_incomplete_acquisition(monkeypatch):
    async def scenario():
        events = []
        callbacks = install_process_fakes(monkeypatch, events)
        entered = asyncio.Event()
        host = Host()

        async def acquire():
            entered.set()
            try:
                await asyncio.Event().wait()
            finally:
                events.append("acquire-unwound")

        host.acquire = acquire
        process = asyncio.create_task(cli._serve_host(host))
        await entered.wait()
        callbacks[cli.signal.SIGTERM]()
        assert await asyncio.wait_for(process, 1) == 0
        assert host.closes == 0
        assert events[-2:] == ["acquire-unwound", "writer-stop"]
        assert not callbacks
    asyncio.run(scenario())
