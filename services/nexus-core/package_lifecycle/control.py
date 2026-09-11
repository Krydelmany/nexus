"""Private Unix-socket control plane for one resident lifecycle host.

This endpoint is deliberately limited to observing and stopping the process that
already owns a repository. Package mutations need durable request handling and
are added separately.
"""

import asyncio
import errno
import json
import os
from pathlib import Path
import socket
import stat
import struct
from uuid import UUID, uuid4

from .filesystem import directory
from .models import LifecycleError


PROTOCOL_VERSION = 1
MAX_FRAME_BYTES = 4_096
REQUEST_TIMEOUT_SECONDS = 5
CONTROL_SOCKET_NAME = "control.sock"


def _error(code, message):
    return {"version": PROTOCOL_VERSION, "status": "error", "code": code, "message": message}


def _parse_object(raw, *, subject):
    def reject_duplicates(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate key")
            result[key] = value
        return result

    def reject_constant(_):
        raise ValueError("non-finite number")

    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=reject_duplicates,
                           parse_constant=reject_constant)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError):
        raise LifecycleError(f"control-{subject}-invalid", f"Control {subject} must be one strict JSON object") from None
    if type(value) is not dict:
        raise LifecycleError(f"control-{subject}-invalid", f"Control {subject} must be one JSON object")
    return value


def decode_request(raw):
    request = _parse_object(raw, subject="request")
    if set(request) - {"version", "command", "instance_id"}:
        raise LifecycleError("control-request-invalid", "Control request contains unsupported fields")
    if type(request.get("version")) is not int or request["version"] != PROTOCOL_VERSION:
        raise LifecycleError("control-version-unsupported", "Control protocol version is unsupported")
    command = request.get("command")
    if command == "status" and set(request) == {"version", "command"}:
        return request
    if command == "shutdown" and set(request) == {"version", "command", "instance_id"} and isinstance(request["instance_id"], str):
        try:
            if str(UUID(request["instance_id"])) == request["instance_id"]:
                return request
        except ValueError:
            pass
    raise LifecycleError("control-request-invalid", "Control command or fields are invalid")


def decode_response(raw):
    response = _parse_object(raw, subject="response")
    allowed = {"version", "status", "code", "message", "instance_id", "pid", "uid", "state", "close_error_code"}
    if set(response) - allowed or not {"version", "status", "code", "message"} <= set(response):
        raise LifecycleError("control-response-invalid", "Control response fields are invalid")
    if (type(response["version"]) is not int or response["version"] != PROTOCOL_VERSION
            or response["status"] not in {"ok", "error"}
            or not isinstance(response["code"], str) or not isinstance(response["message"], str)):
        raise LifecycleError("control-response-invalid", "Control response is invalid")
    for field in ("pid", "uid"):
        if field in response and (type(response[field]) is not int or response[field] < 0):
            raise LifecycleError("control-response-invalid", "Control response identity is invalid")
    if "instance_id" in response:
        try:
            if not isinstance(response["instance_id"], str) or str(UUID(response["instance_id"])) != response["instance_id"]:
                raise ValueError
        except ValueError:
            raise LifecycleError("control-response-invalid", "Control response instance is invalid") from None
    if "state" in response and response["state"] not in {"ready", "stopping", "close-failed", "stopped"}:
        raise LifecycleError("control-response-invalid", "Control response state is invalid")
    if "close_error_code" in response and not isinstance(response["close_error_code"], str):
        raise LifecycleError("control-response-invalid", "Control response error is invalid")
    return response


def encode_response(response):
    try:
        encoded = json.dumps(response, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                             allow_nan=False).encode("ascii") + b"\n"
    except (TypeError, ValueError) as exc:
        raise LifecycleError("control-response-invalid", "Control response cannot be encoded") from exc
    if len(encoded) > MAX_FRAME_BYTES:
        raise LifecycleError("control-response-invalid", "Control response exceeds the protocol limit")
    return encoded


def _peer_uid(sock):
    if os.name != "posix" or not hasattr(socket, "SO_PEERCRED"):
        raise LifecycleError("unsupported-platform", "Unix peer credentials are unavailable", unavailable=True)
    try:
        credentials = sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        _, uid, _ = struct.unpack("3i", credentials)
        return uid
    except OSError as exc:
        raise LifecycleError("control-peer-unavailable", "Unix peer identity is unavailable", unavailable=True) from exc


def _require_peer_credentials():
    if os.name != "posix" or not hasattr(socket, "SO_PEERCRED"):
        raise LifecycleError("unsupported-platform", "Unix peer credentials are unavailable", unavailable=True)


def control_socket_path(root):
    path = Path(root).absolute() / CONTROL_SOCKET_NAME
    if len(os.fsencode(str(path))) >= 108:
        raise LifecycleError("control-path-too-long", "Control socket path exceeds the Unix limit", unavailable=True)
    return path


def _validate_socket(path):
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return None
    if (not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077):
        raise LifecycleError("unsafe-control-socket", "Existing control socket is unsafe", unavailable=True)
    return info


def _remove_refused_socket(path):
    if _validate_socket(path) is None:
        return
    probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        probe.settimeout(1)
        probe.connect(os.fspath(path))
    except OSError as exc:
        if exc.errno not in (errno.ECONNREFUSED, errno.ENOENT):
            raise LifecycleError("control-endpoint-busy", "A control endpoint is already present", unavailable=True) from exc
    else:
        raise LifecycleError("control-endpoint-busy", "A control endpoint is already active", unavailable=True)
    finally:
        probe.close()
    with directory(path.parent) as parent:
        _validate_socket(path)
        os.unlink(path.name, dir_fd=parent)


class ResidentControl:
    """Owns a private endpoint for a previously acquired execution host."""

    def __init__(self, host):
        self.host = host
        self.path = control_socket_path(host.repository.root)
        self.instance_id = str(uuid4())
        self._server = None
        self._stopped = asyncio.Event()
        self._shutdown_task = None
        self._close_error = None
        self._connections = asyncio.Semaphore(16)

    @property
    def state(self):
        if self._stopped.is_set():
            return "stopped"
        if self._shutdown_task is not None and not self._shutdown_task.done():
            return "stopping"
        if self._close_error is not None:
            return "close-failed"
        return "ready"

    def status(self):
        response = {"version": PROTOCOL_VERSION, "status": "ok", "code": "runtime-status",
                    "message": "Resident runtime control status", "instance_id": self.instance_id,
                    "pid": os.getpid(), "uid": os.getuid(), "state": self.state}
        if self._close_error is not None:
            response["close_error_code"] = self._close_error.code
        return response

    async def start(self):
        if not self.host._resident or self.host._owner_lease is None or not self.host._ready:
            raise LifecycleError("execution-host-unavailable", "Acquire and reconcile the runtime host before control starts")
        _require_peer_credentials()
        _remove_refused_socket(self.path)
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            listener.set_inheritable(False)
            previous_umask = os.umask(0o077)
            try:
                listener.bind(os.fspath(self.path))
            finally:
                os.umask(previous_umask)
            os.chmod(self.path, 0o600)
            _validate_socket(self.path)
            listener.listen(16)
            listener.setblocking(False)
            self._server = await asyncio.start_unix_server(self._handle, sock=listener, limit=MAX_FRAME_BYTES)
        except OSError as exc:
            listener.close()
            raise LifecycleError("control-start-failed", "Resident control endpoint could not start", unavailable=True) from exc
        except Exception:
            listener.close()
            raise

    async def wait_closed(self):
        await self._stopped.wait()

    async def close_endpoint(self):
        """Stop accepting connections after the shutdown response has been sent."""
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()

    async def shutdown(self):
        if self._shutdown_task is None or (self._shutdown_task.done() and self._close_error is not None):
            self._shutdown_task = asyncio.create_task(self._close_host())
        return await asyncio.shield(self._shutdown_task)

    async def _close_host(self):
        result = await self.host.close()
        if result.status != "ok":
            self._close_error = result
            return result
        self._close_error = None
        self._stopped.set()
        return result

    async def _handle(self, reader, writer):
        if self._connections.locked():
            writer.close()
            await writer.wait_closed()
            return
        async with self._connections:
            try:
                sock = writer.get_extra_info("socket")
                if sock is None or _peer_uid(sock) != os.getuid():
                    response = _error("control-peer-rejected", "Control peer identity is not permitted")
                else:
                    try:
                        raw = await asyncio.wait_for(reader.readuntil(b"\n"), REQUEST_TIMEOUT_SECONDS)
                        if len(raw) > MAX_FRAME_BYTES:
                            raise LifecycleError("control-frame-too-large", "Control request exceeds the protocol limit")
                        request = decode_request(raw[:-1])
                        response = await self._dispatch(request)
                    except asyncio.LimitOverrunError:
                        response = _error("control-frame-too-large", "Control request exceeds the protocol limit")
                    except asyncio.IncompleteReadError:
                        response = _error("control-request-invalid", "Control request must end with a newline")
                    except asyncio.TimeoutError:
                        response = _error("control-timeout", "Control request did not complete in time")
                    except LifecycleError as exc:
                        response = _error(exc.code, exc.message)
                writer.write(encode_response(response))
                await asyncio.wait_for(writer.drain(), REQUEST_TIMEOUT_SECONDS)
            except (ConnectionError, asyncio.TimeoutError, LifecycleError):
                pass
            finally:
                writer.close()
                await writer.wait_closed()

    async def _dispatch(self, request):
        if request["command"] == "status":
            return self.status()
        if request["instance_id"] != self.instance_id:
            return _error("control-instance-stale", "Control request targets a different runtime instance")
        result = await self.shutdown()
        if result.status == "ok":
            return {"version": PROTOCOL_VERSION, "status": "ok", "code": "runtime-stopped",
                    "message": "Resident runtime stopped", "instance_id": self.instance_id, "state": "stopped"}
        return _error(result.code, result.message)


async def request_control(root, request):
    """Send one bounded request without creating a repository or endpoint."""
    _require_peer_credentials()
    path = control_socket_path(root)
    raw = json.dumps(request, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                     allow_nan=False).encode("ascii") + b"\n"
    if len(raw) > MAX_FRAME_BYTES:
        raise LifecycleError("control-frame-too-large", "Control request exceeds the protocol limit")
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_unix_connection(path), REQUEST_TIMEOUT_SECONDS)
    except (OSError, asyncio.TimeoutError) as exc:
        raise LifecycleError("control-unavailable", "Resident runtime control endpoint is unavailable", unavailable=True) from exc
    try:
        sock = writer.get_extra_info("socket")
        if sock is None or _peer_uid(sock) != os.getuid():
            raise LifecycleError("control-peer-rejected", "Connected control endpoint identity is not permitted", unavailable=True)
        writer.write(raw)
        await asyncio.wait_for(writer.drain(), REQUEST_TIMEOUT_SECONDS)
        received = await asyncio.wait_for(reader.readuntil(b"\n"), REQUEST_TIMEOUT_SECONDS)
        if len(received) > MAX_FRAME_BYTES:
            raise LifecycleError("control-response-invalid", "Control response exceeds the protocol limit")
        response = decode_response(received[:-1])
        trailing = await asyncio.wait_for(reader.read(1), REQUEST_TIMEOUT_SECONDS)
        if trailing:
            raise LifecycleError("control-response-invalid", "Control response contains trailing data")
        return response
    except asyncio.LimitOverrunError as exc:
        raise LifecycleError("control-response-invalid", "Control response exceeds the protocol limit") from exc
    except asyncio.IncompleteReadError as exc:
        raise LifecycleError("control-response-invalid", "Control response is incomplete") from exc
    finally:
        writer.close()
        await writer.wait_closed()
