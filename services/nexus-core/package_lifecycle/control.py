"""Private Unix-socket control plane for one resident lifecycle host.

Only the authenticated local operator can submit durable version commands to the
resident owner. No approval, provider, or arbitrary method dispatch is exposed.
"""

import asyncio
from contextlib import contextmanager
import errno
import json
import os
from pathlib import Path
import socket
import stat
import struct
import sys
from uuid import UUID, uuid4

from pydantic import ValidationError

from .commands import (LifecycleCommandResult, MAX_COMMAND_BYTES, command_response,
                       parse_command_request)
from .filesystem import directory
from .lease import validate_lease
from .models import LifecycleError, LifecycleResult
from .review import ReviewRequest, ReviewResponse


PROTOCOL_VERSION = 1
MAX_FRAME_BYTES = MAX_COMMAND_BYTES * 2
REQUEST_TIMEOUT_SECONDS = 5
CONTROL_SOCKET_NAME = "control.sock"


def _error(code, message):
    return {"version": PROTOCOL_VERSION, "status": "error", "code": code, "message": message}


def _parse_object(raw, *, subject):
    if len(raw) + 1 > MAX_FRAME_BYTES:
        raise LifecycleError(f"control-{subject}-invalid", f"Control {subject} exceeds the protocol limit")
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
    if type(request.get("version")) is not int or request["version"] != PROTOCOL_VERSION:
        raise LifecycleError("control-version-unsupported", "Control protocol version is unsupported")
    command = request.get("command")
    if command == "status" and set(request) == {"version", "command"}:
        return request
    if command == "review" and set(request) == {"version", "command", "instance_id", "request"}:
        try:
            if type(request["instance_id"]) is not str or str(UUID(request["instance_id"])) != request["instance_id"]:
                raise ValueError
            ReviewRequest.model_validate(request["request"])
            return request
        except (ValueError, ValidationError):
            raise LifecycleError("control-request-invalid", "Invalid review request") from None
    if command in ("execute", "command-status"):
        field = "request" if command == "execute" else "request_id"
        if set(request) == {"version", "command", "instance_id", field}:
            try:
                if type(request["instance_id"]) is not str or str(UUID(request["instance_id"])) != request["instance_id"]:
                    raise ValueError
                if command == "execute":
                    parse_command_request(request["request"])
                elif type(request[field]) is not str or str(UUID(request[field])) != request[field]:
                    raise ValueError
                return request
            except (ValueError, ValidationError):
                pass
    if command == "shutdown" and set(request) == {"version", "command", "instance_id"} and isinstance(request["instance_id"], str):
        try:
            if str(UUID(request["instance_id"])) == request["instance_id"]:
                return request
        except ValueError:
            pass
    raise LifecycleError("control-request-invalid", "Control command or fields are invalid")


def decode_response(raw):
    response = _parse_object(raw, subject="response")
    if response.get("command") == "review":
        try:
            if type(response.get("version")) is not int:
                raise ValueError
            ReviewResponse.model_validate_json(json.dumps(response))
            return response
        except (ValueError, ValidationError):
            raise LifecycleError("control-response-invalid", "Invalid review response") from None
    if "command" in response:
        return _decode_command_response(response)
    allowed = {"version", "status", "code", "message", "instance_id", "pid", "uid", "state", "close_error_code"}
    if set(response) - allowed or not {"version", "status", "code", "message"} <= set(response):
        raise LifecycleError("control-response-invalid", "Control response fields are invalid")
    if (type(response["version"]) is not int or response["version"] != PROTOCOL_VERSION
            or response["status"] not in ("ok", "error")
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
    if "state" in response and response["state"] not in ("starting", "ready", "stopping", "close-failed", "stopped"):
        raise LifecycleError("control-response-invalid", "Control response state is invalid")
    if "close_error_code" in response and not isinstance(response["close_error_code"], str):
        raise LifecycleError("control-response-invalid", "Control response error is invalid")
    base = {"version", "status", "code", "message"}
    if response["status"] == "error":
        if set(response) != base:
            raise LifecycleError("control-response-invalid", "Control response error fields are invalid")
    elif response["code"] == "runtime-status":
        expected = base | {"instance_id", "pid", "uid", "state"}
        if response.get("state") == "close-failed":
            expected.add("close_error_code")
        if set(response) != expected:
            raise LifecycleError("control-response-invalid", "Control response status fields are incomplete")
    elif response["code"] == "runtime-stopped":
        if set(response) != base | {"instance_id", "state"} or response["state"] != "stopped":
            raise LifecycleError("control-response-invalid", "Control response shutdown fields are invalid")
    else:
        raise LifecycleError("control-response-invalid", "Control response success code is unsupported")
    return response


def _decode_command_response(response):
    expected = {"version", "status", "code", "message", "instance_id", "command", "request_id", "receipt"}
    try:
        if (set(response) != expected or type(response["version"]) is not int
                or response["version"] != PROTOCOL_VERSION
                or response["command"] not in ("execute", "command-status")):
            raise ValueError
        for field in ("instance_id", "request_id"):
            if type(response[field]) is not str or str(UUID(response[field])) != response[field]:
                raise ValueError
        # JSON-mode validation preserves strict tuple contracts encoded as arrays.
        result = LifecycleCommandResult.model_validate_json(json.dumps({key: response[key]
            for key in ("status", "code", "message", "receipt")}))
        if result.receipt is None:
            if result.status != "error":
                raise ValueError
        else:
            if result.receipt.request.request_id != response["request_id"]:
                raise ValueError
            if result.code not in ("command-request-conflict", "command-in-progress"):
                if result != command_response(result.receipt):
                    raise ValueError
            elif result.status != "error":
                raise ValueError
    except (ValueError, ValidationError):
        raise LifecycleError("control-response-invalid", "Control command response is invalid") from None
    return response


def encode_response(response):
    try:
        encoded = json.dumps(response, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                             allow_nan=False).encode("utf-8") + b"\n"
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
    if (os.name != "posix" or not hasattr(socket, "SO_PEERCRED")
            or os.getuid() != os.geteuid()):
        raise LifecycleError("unsupported-platform", "Unix peer credentials are unavailable", unavailable=True)


def control_socket_path(root):
    if ".." in Path(root).parts:
        raise LifecycleError("invalid-path", "Parent traversal is not permitted")
    path = Path(root).absolute() / CONTROL_SOCKET_NAME
    if len(os.fsencode(str(path))) >= 108:
        raise LifecycleError("control-path-too-long", "Control socket path exceeds the Unix limit", unavailable=True)
    return path


@contextmanager
def _control_directory(root):
    """Reject symlink traversal and ancestors replaceable by another UID."""
    root = Path(root).absolute()
    with directory(root) as fd:
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise LifecycleError("unsafe-repository", "Control repository must be private to the host user")
        for ancestor in root.parents:
            with directory(ancestor) as parent:
                info = os.fstat(parent)
                if (info.st_uid not in (0, os.getuid())
                        or (info.st_mode & 0o022 and not info.st_mode & stat.S_ISVTX)):
                    raise LifecycleError("unsafe-control-path", "Control path ancestors are not protected")
        yield fd


def _validate_socket(path, *, parent=None):
    try:
        info = os.stat(path if parent is None else path.name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        return None
    if (not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1):
        raise LifecycleError("unsafe-control-socket", "Existing control socket is unsafe", unavailable=True)
    return info


def _remove_refused_socket(path, parent):
    original = _validate_socket(path, parent=parent)
    if original is None:
        return
    probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        probe.settimeout(1)
        probe.connect(os.fspath(path))
    except OSError as exc:
        if exc.errno != errno.ECONNREFUSED:
            raise LifecycleError("control-endpoint-busy", "A control endpoint is already present", unavailable=True) from exc
    else:
        raise LifecycleError("control-endpoint-busy", "A control endpoint is already active", unavailable=True)
    finally:
        probe.close()
    current = _validate_socket(path, parent=parent)
    if current is None or (current.st_dev, current.st_ino) != (original.st_dev, original.st_ino):
        raise LifecycleError("unsafe-control-socket", "Control socket changed during stale endpoint inspection")
    os.unlink(path.name, dir_fd=parent)


async def _close_writer(writer):
    writer.close()
    try:
        await asyncio.wait_for(writer.wait_closed(), REQUEST_TIMEOUT_SECONDS)
    except (OSError, asyncio.TimeoutError):
        # Transport failures must not replace the operation's result/error.
        writer.transport.abort()
    except asyncio.CancelledError:
        writer.transport.abort()
        raise


class ResidentControl:
    """Owns a private endpoint for a previously acquired execution host."""

    def __init__(self, host):
        self.host = host
        self.path = None
        self.instance_id = str(uuid4())
        self._server = None
        self._stopped = asyncio.Event()
        self._shutdown_task = None
        self._close_error = None
        self._handlers = set()

    @property
    def state(self):
        if self._stopped.is_set():
            return "stopped"
        if self._shutdown_task is not None and not self._shutdown_task.done():
            return "stopping"
        if self._close_error is not None:
            return "close-failed"
        return "starting" if self._server is None else "ready"

    def status(self):
        response = {"version": PROTOCOL_VERSION, "status": "ok", "code": "runtime-status",
                    "message": "Resident runtime control status", "instance_id": self.instance_id,
                    "pid": os.getpid(), "uid": os.getuid(), "state": self.state}
        if self.state == "close-failed" and self._close_error is not None:
            response["close_error_code"] = self._close_error.code
        return response

    async def start(self):
        if not self.host._resident or self.host._owner_lease is None or not self.host._ready:
            raise LifecycleError("execution-host-unavailable", "Acquire and reconcile the runtime host before control starts")
        _require_peer_credentials()
        validate_lease(self.host._owner_lease, self.host.repository.root)
        if self._server is not None or self._shutdown_task is not None:
            raise LifecycleError("control-already-started", "Control lifecycle cannot be restarted")
        self.path = control_socket_path(self.host.repository.root)
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            listener.set_inheritable(False)
            with _control_directory(self.path.parent) as parent:
                _remove_refused_socket(self.path, parent)
                previous_umask = os.umask(0o077)
                try:
                    listener.bind(os.fspath(self.path))
                finally:
                    os.umask(previous_umask)
                os.chmod(self.path, 0o600)
                _validate_socket(self.path, parent=parent)
            listener.listen(16)
            listener.setblocking(False)
            # Python 3.13+ unlinks the pathname on close by default; the pathname must
            # outlive this owner (see close_endpoint), so opt out where supported.
            cleanup = {"cleanup_socket": False} if sys.version_info >= (3, 13) else {}
            self._server = await asyncio.start_unix_server(
                self._accept, sock=listener, limit=MAX_FRAME_BYTES, **cleanup
            )
        except OSError as exc:
            listener.close()
            raise LifecycleError("control-start-failed", "Resident control endpoint could not start", unavailable=True) from exc
        except BaseException:
            listener.close()
            raise

    async def wait_closed(self):
        await self._stopped.wait()

    async def close_endpoint(self):
        """Drain responses outside the handler, also on Python 3.10/3.11.

        The pathname intentionally remains. Ownership has already been released,
        so unlinking here could remove a successor's socket. The next owner checks
        the stale inode under its lease before reclaiming it.
        """
        if not self._stopped.is_set():
            raise LifecycleError("control-still-owned", "Safe host shutdown must finish before endpoint cleanup")
        if self._server is not None:
            self._server.close()
            if self._handlers:
                _, pending = await asyncio.wait(tuple(self._handlers), timeout=REQUEST_TIMEOUT_SECONDS * 3)
                for task in pending:
                    task.cancel()
                await asyncio.gather(*pending, return_exceptions=True)
            await self._server.wait_closed()

    async def shutdown(self):
        if self._shutdown_task is None or (self._shutdown_task.done() and self._close_error is not None):
            self._close_error = None
            self._shutdown_task = asyncio.create_task(self._close_host())
        return await asyncio.shield(self._shutdown_task)

    async def _close_host(self):
        try:
            result = await self.host.close()
        except Exception:
            result = LifecycleResult(status="error", code="control-close-failed",
                                     message="Host cleanup failed; ownership release is unconfirmed")
        if result.status != "ok":
            self._close_error = result
            return result
        self._close_error = None
        if self._server is not None:
            self._server.close()
        self._stopped.set()
        return result

    def _accept(self, reader, writer):
        if len(self._handlers) >= 16 or self._stopped.is_set():
            writer.transport.abort()
            return
        task = asyncio.create_task(self._handle(reader, writer))
        self._handlers.add(task)
        task.add_done_callback(self._handlers.discard)

    async def _handle(self, reader, writer):
        try:
            sock = writer.get_extra_info("socket")
            caller_uid = None if sock is None else _peer_uid(sock)
            if caller_uid != os.getuid():
                response = _error("control-peer-rejected", "Control peer identity is not permitted")
            else:
                try:
                    raw = await asyncio.wait_for(reader.readuntil(b"\n"), REQUEST_TIMEOUT_SECONDS)
                    if len(raw) > MAX_FRAME_BYTES:
                        raise LifecycleError("control-frame-too-large", "Control request exceeds the protocol limit")
                    request = decode_request(raw[:-1])
                    response = await self._dispatch(request, caller_uid=caller_uid)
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
        except (OSError, asyncio.TimeoutError, LifecycleError):
            pass
        finally:
            await _close_writer(writer)

    async def _dispatch(self, request, *, caller_uid=None):
        if request["command"] == "status":
            return self.status()
        if request["instance_id"] != self.instance_id:
            return _error("control-instance-stale", "Control request targets a different runtime instance")
        if request["command"] == "review":
            if caller_uid is None or caller_uid != os.getuid():
                return _error("control-peer-rejected", "Control peer identity is not permitted")
            if self.state != "ready":
                return _error("execution-host-unavailable", "Resident runtime is not accepting reviews")
            value = ReviewRequest.model_validate(request["request"])
            result, source = await self.host.review_package(value)
            try:
                response = ReviewResponse(instance_id=self.instance_id, request=value,
                    status=result.status, code=result.code, message=result.message,
                    review=result.review if result.status == "ok" else None,
                    review_sha256=result.review_sha256 if result.status == "ok" else None,
                    backend_source=source).model_dump(mode="json")
            except (ValueError, ValidationError):
                return _error("review-material-invalid", "Review material changed or is inconsistent")
            try:
                encode_response(response)
            except LifecycleError:
                return _error("review-response-too-large", "Complete review exceeds the online frame limit; use offline maintenance review")
            return response
        if request["command"] in ("execute", "command-status"):
            if caller_uid is None or caller_uid != os.getuid():
                return _error("control-peer-rejected", "Control peer identity is not permitted")
            if request["command"] == "execute":
                if self.state != "ready":
                    return _error("execution-host-unavailable", "Resident runtime is not accepting commands")
                command = parse_command_request(request["request"])
                result = await self.host.execute_command(command, caller_uid=caller_uid)
                request_id = command.request_id
            else:
                request_id = request["request_id"]
                result = self.host.query_command(request_id, caller_uid=caller_uid)
            # Storage failures may use the repository's broader LifecycleResult.
            result = LifecycleCommandResult(status=result.status, code=result.code,
                message=result.message, receipt=getattr(result, "receipt", None))
            return {"version": PROTOCOL_VERSION, "instance_id": self.instance_id,
                    "command": request["command"], "request_id": request_id,
                    **result.model_dump(mode="json")}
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
    decode_request(raw[:-1])
    try:
        with _control_directory(path.parent) as parent:
            if _validate_socket(path, parent=parent) is None:
                raise LifecycleError("control-unavailable", "Resident runtime control endpoint is absent")
            reader, writer = await asyncio.wait_for(
                asyncio.open_unix_connection(path, limit=MAX_FRAME_BYTES), REQUEST_TIMEOUT_SECONDS)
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
        if response.get("command") == "review":
            if (request["command"] != "review" or response["instance_id"] != request.get("instance_id")
                    or response["request"] != request.get("request")):
                raise LifecycleError("control-response-invalid", "Review response does not match the request")
        elif "command" in response:
            request_id = request.get("request_id") if request["command"] == "command-status" else request.get("request", {}).get("request_id")
            if (response["command"] != request["command"] or response["instance_id"] != request.get("instance_id")
                    or response["request_id"] != request_id):
                raise LifecycleError("control-response-invalid", "Control response does not match the request")
            receipt = response["receipt"]
            if receipt is not None and (receipt["caller_uid"] != os.getuid()
                    or (request["command"] == "execute" and response["code"] != "command-request-conflict"
                        and parse_command_request(receipt["request"])
                        != parse_command_request(request["request"]))):
                raise LifecycleError("control-response-invalid", "Control receipt does not match the request")
        elif response["status"] == "ok":
            expected = "runtime-status" if request["command"] == "status" else "runtime-stopped"
            if (request["command"] not in ("status", "shutdown") or response["code"] != expected or (request["command"] == "shutdown"
                    and response["instance_id"] != request["instance_id"])):
                raise LifecycleError("control-response-invalid", "Control response does not match the request")
        trailing = await asyncio.wait_for(reader.read(1), REQUEST_TIMEOUT_SECONDS)
        if trailing:
            raise LifecycleError("control-response-invalid", "Control response contains trailing data")
        return response
    except asyncio.LimitOverrunError as exc:
        raise LifecycleError("control-response-invalid", "Control response exceeds the protocol limit") from exc
    except asyncio.IncompleteReadError as exc:
        raise LifecycleError("control-outcome-unknown", "Connection ended before confirmation; operation outcome is unknown") from exc
    except (OSError, asyncio.TimeoutError) as exc:
        raise LifecycleError("control-outcome-unknown", "Control exchange failed; operation outcome is unknown") from exc
    finally:
        await _close_writer(writer)
