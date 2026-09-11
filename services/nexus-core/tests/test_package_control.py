"""Control-plane framing and local Unix transport tests."""

import asyncio
import json
from pathlib import Path
import select
import subprocess
import sys
from uuid import uuid4

import pytest

from package_lifecycle.control import (MAX_FRAME_BYTES, ResidentControl, decode_request, decode_response,
                                       request_control)
from package_lifecycle.models import LifecycleError, LifecycleResult


CORE = Path(__file__).resolve().parents[1]
CLI = CORE / "scripts" / "manage_package_lifecycle.py"


def test_control_request_is_strict_and_bounded():
    assert decode_request(b'{"version":1,"command":"status"}')["command"] == "status"
    assert decode_request(b'{"version":1,"command":"shutdown","instance_id":"12345678-1234-1234-1234-123456789012"}')["command"] == "shutdown"
    for payload in (
        b'{"version":true,"command":"status"}',
        b'{"version":1,"command":"status","extra":null}',
        b'{"version":1,"command":"status","command":"shutdown"}',
        b'{"version":1,"command":"status","value":NaN}',
        b'{"version":1,"command":"status","nested":' + b"[" * 2_000 + b"]" * 2_000 + b"}",
        b'[]',
        b'\xff',
    ):
        with pytest.raises(LifecycleError):
            decode_request(payload)
    assert decode_response(b'{"version":1,"status":"ok","code":"runtime-status","message":"ready"}')["status"] == "ok"
    for payload in (
        b'{"version":true,"status":"ok","code":"runtime-status","message":"ready"}',
        b'{"version":1,"status":"ok","code":"runtime-status","message":"ready","extra":null}',
        b'{"version":1,"status":"unknown","code":"runtime-status","message":"ready"}',
    ):
        with pytest.raises(LifecycleError):
            decode_response(payload)


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Control transport requires Linux peer credentials")
def test_status_and_shutdown_use_one_private_endpoint(tmp_path):
    class Host:
        def __init__(self):
            self.repository = type("Repository", (), {"root": Path(tmp_path)})()
            self._resident = True
            self._owner_lease = object()
            self._ready = True
            self.closes = 0

        async def close(self):
            self.closes += 1
            self._ready = False
            return LifecycleResult(status="ok", code="runtime-owner-closed", message="closed")

    async def scenario():
        host = Host()
        control = ResidentControl(host)
        await control.start()
        assert control.path.stat().st_mode & 0o777 == 0o600
        status = await request_control(tmp_path, {"version": 1, "command": "status"})
        assert status["status"] == "ok" and status["state"] == "ready"
        stale = await request_control(tmp_path, {"version": 1, "command": "shutdown", "instance_id": str(uuid4())})
        assert stale["code"] == "control-instance-stale" and host.closes == 0
        stopped = await request_control(tmp_path, {
            "version": 1, "command": "shutdown", "instance_id": status["instance_id"],
        })
        assert stopped["status"] == "ok" and stopped["state"] == "stopped" and host.closes == 1
        await control.wait_closed()
        await control.close_endpoint()

    asyncio.run(scenario())


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Control transport requires Linux peer credentials")
def test_control_does_not_accept_an_oversized_frame(tmp_path):
    class Host:
        def __init__(self):
            self.repository = type("Repository", (), {"root": Path(tmp_path)})()
            self._resident = True
            self._owner_lease = object()
            self._ready = True

        async def close(self):
            return LifecycleResult(status="ok", code="runtime-owner-closed", message="closed")

    async def scenario():
        control = ResidentControl(Host())
        await control.start()
        reader, writer = await asyncio.open_unix_connection(control.path)
        writer.write(b"x" * (MAX_FRAME_BYTES + 1) + b"\n")
        await writer.drain()
        response = await reader.readline()
        assert b"control-frame-too-large" in response
        writer.close()
        await writer.wait_closed()
        await control.shutdown()
        await control.close_endpoint()

    asyncio.run(scenario())


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Control transport requires Linux peer credentials")
def test_cli_controls_one_resident_fake_host(tmp_path):
    root = tmp_path / "runtime"
    serve = subprocess.Popen([sys.executable, str(CLI), "--root", str(root), "serve", "--fake-providers"],
                             cwd=CORE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert serve.stdout is not None and serve.stderr is not None
        assert select.select([serve.stdout], [], [], 15)[0], serve.stderr.read()
        ready = serve.stdout.readline()
        assert ready, serve.stderr.read()
        announced = json.loads(ready)
        assert announced["status"] == "ok" and announced["state"] == "ready"
        status = subprocess.run([sys.executable, str(CLI), "--root", str(root), "runtime-status"],
                                cwd=CORE, capture_output=True, text=True, timeout=15)
        assert status.returncode == 0, status.stderr + status.stdout
        assert json.loads(status.stdout)["instance_id"] == announced["instance_id"]
        blocked = subprocess.run([sys.executable, str(CLI), "--root", str(root), "list"],
                                 cwd=CORE, capture_output=True, text=True, timeout=15)
        assert blocked.returncode == 1 and json.loads(blocked.stdout)["code"] == "lifecycle-busy"
        stopped = subprocess.run([sys.executable, str(CLI), "--root", str(root), "shutdown"],
                                 cwd=CORE, capture_output=True, text=True, timeout=15)
        assert stopped.returncode == 0, stopped.stderr + stopped.stdout
        assert json.loads(stopped.stdout)["state"] == "stopped"
        assert serve.wait(timeout=15) == 0, serve.stderr.read()
    finally:
        if serve.poll() is None:
            serve.terminate()
            serve.wait(timeout=15)
