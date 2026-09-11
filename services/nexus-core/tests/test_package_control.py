"""Control-plane framing and local Unix transport tests."""

import asyncio
import json
import os
from pathlib import Path
import select
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time
from uuid import uuid4

import pytest

from package_lifecycle.control import (MAX_FRAME_BYTES, ResidentControl, decode_request, decode_response,
                                       request_control)
from package_lifecycle.models import LifecycleError, LifecycleResult
from package_lifecycle.lease import runtime_owner
from package_lifecycle import control as control_module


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
    assert decode_response(json.dumps({"version": 1, "status": "ok", "code": "runtime-status", "message": "ready",
        "instance_id": str(uuid4()), "pid": 1, "uid": 0, "state": "ready"}).encode())["status"] == "ok"
    for payload in (
        b'{"version":true,"status":"ok","code":"runtime-status","message":"ready"}',
        b'{"version":1,"status":"ok","code":"runtime-status","message":"ready","extra":null}',
        b'{"version":1,"status":"unknown","code":"runtime-status","message":"ready"}',
    ):
        with pytest.raises(LifecycleError):
            decode_response(payload)


@pytest.fixture
def held_lease(tmp_path):
    with runtime_owner(tmp_path) as lease:
        yield lease


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Control transport requires Linux peer credentials")
def test_status_and_shutdown_use_one_private_endpoint(tmp_path, held_lease):
    class Host:
        def __init__(self):
            self.repository = type("Repository", (), {"root": Path(tmp_path)})()
            self._resident = True
            self._owner_lease = held_lease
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
def test_control_does_not_accept_an_oversized_frame(tmp_path, held_lease):
    class Host:
        def __init__(self):
            self.repository = type("Repository", (), {"root": Path(tmp_path)})()
            self._resident = True
            self._owner_lease = held_lease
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


def _read_ready(process):
    deadline = time.monotonic() + 15
    data = bytearray()
    while len(data) <= MAX_FRAME_BYTES:
        remaining = deadline - time.monotonic()
        assert remaining > 0 and select.select([process.stdout], [], [], remaining)[0], "Readiness timed out"
        chunk = os.read(process.stdout.fileno(), 1)
        assert chunk, "Process closed stdout before readiness"
        data.extend(chunk)
        if chunk == b"\n":
            return json.loads(data)
    pytest.fail("Readiness frame exceeds the limit")


def _stop_process(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=15)


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Control transport requires Linux peer credentials")
@pytest.mark.parametrize("stop_with_signal", [False, True])
def test_cli_controls_one_resident_fake_host(tmp_path, stop_with_signal):
    root = tmp_path / "runtime"
    serve = subprocess.Popen([sys.executable, str(CLI), "--root", str(root), "serve", "--fake-providers"],
                             cwd=CORE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert serve.stdout is not None and serve.stderr is not None
        announced = _read_ready(serve)
        assert announced["status"] == "ok" and announced["state"] == "ready"
        status = subprocess.run([sys.executable, str(CLI), "--root", str(root), "runtime-status"],
                                cwd=CORE, capture_output=True, text=True, timeout=15)
        assert status.returncode == 0, status.stderr + status.stdout
        assert json.loads(status.stdout)["instance_id"] == announced["instance_id"]
        blocked = subprocess.run([sys.executable, str(CLI), "--root", str(root), "list"],
                                 cwd=CORE, capture_output=True, text=True, timeout=15)
        assert blocked.returncode == 1 and json.loads(blocked.stdout)["code"] == "lifecycle-busy"
        if stop_with_signal:
            serve.terminate()
        else:
            stopped = subprocess.run([sys.executable, str(CLI), "--root", str(root), "shutdown"],
                                     cwd=CORE, capture_output=True, text=True, timeout=15)
            assert stopped.returncode == 0, stopped.stderr + stopped.stdout
            assert json.loads(stopped.stdout)["state"] == "stopped"
        assert serve.wait(timeout=15) == 0, serve.stderr.read()
        endpoint = root / "control.sock"
        assert stat.S_ISSOCK(endpoint.lstat().st_mode)
    finally:
        _stop_process(serve)


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Control transport requires Linux peer credentials")
def test_absent_client_does_not_create_repository(tmp_path):
    root = tmp_path / "missing"
    with pytest.raises(LifecycleError):
        asyncio.run(request_control(root, {"version": 1, "command": "status"}))
    assert not root.exists()


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Control transport requires Linux peer credentials")
@pytest.mark.parametrize("unsafe", ["file", "fifo", "symlink", "permissions"])
def test_client_rejects_unsafe_endpoint_before_connecting(tmp_path, monkeypatch, unsafe):
    path = tmp_path / "control.sock"
    listener = None
    if unsafe == "file":
        path.write_text("preserve")
    elif unsafe == "fifo":
        os.mkfifo(path, 0o600)
    elif unsafe == "symlink":
        path.symlink_to(tmp_path / "other.sock")
    else:
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        listener.bind(str(path))
        path.chmod(0o666)

    async def forbidden(*args, **kwargs):
        pytest.fail("Unsafe endpoint reached connect")

    monkeypatch.setattr(asyncio, "open_unix_connection", forbidden)
    try:
        with pytest.raises(LifecycleError) as caught:
            asyncio.run(request_control(tmp_path, {"version": 1, "command": "status"}))
        assert caught.value.code == "unsafe-control-socket"
        assert path.lstat()
    finally:
        if listener is not None:
            listener.close()


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Control transport requires Linux peer credentials")
def test_live_socket_is_preserved_and_refused_socket_is_reclaimed(tmp_path, held_lease):
    path = tmp_path / "control.sock"
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        listener.bind(str(path))
        path.chmod(0o600)
        listener.listen(1)
        before = path.stat().st_ino
        with control_module._control_directory(tmp_path) as parent:
            with pytest.raises(LifecycleError, match="already active"):
                control_module._remove_refused_socket(path, parent)
            assert path.stat().st_ino == before
            listener.close()
            control_module._remove_refused_socket(path, parent)
        assert not path.exists()
    finally:
        listener.close()


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Control transport requires Linux peer credentials")
def test_changed_stale_socket_is_never_unlinked(tmp_path, held_lease, monkeypatch):
    path = tmp_path / "control.sock"
    stale = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    stale.bind(str(path))
    stale.close()
    path.chmod(0o600)
    stale_inode = path.stat().st_ino
    real_socket = socket.socket
    replacement = None

    class SwappingProbe:
        def __init__(self, *args, **kwargs):
            self.probe = real_socket(*args, **kwargs)

        def settimeout(self, timeout):
            self.probe.settimeout(timeout)

        def connect(self, endpoint):
            nonlocal replacement
            try:
                self.probe.connect(endpoint)
            except OSError:
                path.unlink()
                for attempt in range(32):
                    # Some filesystems immediately reuse the unlinked inode. Consume
                    # another inode until this is an actual pathname replacement.
                    (tmp_path / f"inode-reservation-{attempt}").touch()
                    replacement = real_socket(socket.AF_UNIX, socket.SOCK_STREAM)
                    replacement.bind(str(path))
                    path.chmod(0o600)
                    if path.stat().st_ino != stale_inode:
                        break
                    replacement.close()
                    replacement = None
                    path.unlink()
                assert replacement is not None, "Filesystem kept reusing the stale socket inode"
                raise

        def close(self):
            self.probe.close()

    monkeypatch.setattr(control_module.socket, "socket", SwappingProbe)
    try:
        with control_module._control_directory(tmp_path) as parent:
            with pytest.raises(LifecycleError, match="changed"):
                control_module._remove_refused_socket(path, parent)
        assert path.exists()
    finally:
        if replacement is not None:
            replacement.close()


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Control transport requires Linux peer credentials")
def test_unprotected_ancestor_is_rejected(tmp_path):
    parent = tmp_path / "writable"
    parent.mkdir()
    parent.chmod(0o777)
    root = parent / "private"
    root.mkdir(mode=0o700)
    with pytest.raises(LifecycleError, match="ancestors"):
        with control_module._control_directory(root):
            pytest.fail("Unprotected ancestor accepted")


@pytest.mark.skipif(not sys.platform.startswith("linux") or os.geteuid() != 0,
                    reason="Real cross-UID control test requires Linux root")
def test_kernel_peer_credentials_reject_another_uid():
    import pwd

    try:
        account = pwd.getpwnam("nobody")
    except KeyError:
        pytest.skip("No unprivileged nobody account")
    root = Path(tempfile.mkdtemp(prefix="nexus-control-peer-", dir="/tmp"))
    root.chmod(0o700)

    class Host:
        def __init__(self, lease):
            self.repository = type("Repository", (), {"root": root})()
            self._resident = True
            self._owner_lease = lease
            self._ready = True

        async def close(self):
            return LifecycleResult(status="ok", code="runtime-owner-closed", message="closed")

    async def scenario(lease):
        control = ResidentControl(Host(lease))
        await control.start()
        root.chmod(0o711)
        control.path.chmod(0o666)
        program = """
import asyncio, json, sys
async def main():
    reader, writer = await asyncio.open_unix_connection(sys.argv[1])
    writer.write(b'{\"version\":1,\"command\":\"status\"}\\n')
    await writer.drain()
    print((await reader.readline()).decode(), end='')
asyncio.run(main())
"""

        def demote():
            os.setgid(account.pw_gid)
            os.setuid(account.pw_uid)

        process = await asyncio.create_subprocess_exec(
            sys.executable, "-c", program, str(control.path), preexec_fn=demote,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        stdout, stderr = await asyncio.wait_for(process.communicate(), 15)
        assert process.returncode == 0, stderr.decode()
        assert json.loads(stdout)["code"] == "control-peer-rejected"
        root.chmod(0o700)
        control.path.chmod(0o600)
        await control.shutdown()
        await control.close_endpoint()

    try:
        with runtime_owner(root) as lease:
            asyncio.run(scenario(lease))
    finally:
        shutil.rmtree(root)
