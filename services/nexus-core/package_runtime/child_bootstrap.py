"""Minimal stdlib-only bootstrap executed inside the package subprocess.

The bootstrap owns stdin/stdout framing. Package code receives a narrow client and
policy values, never a host adapter, binding object, token or Core context.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
import uuid
from pathlib import Path
from types import MappingProxyType
from typing import Any

# -I deliberately excludes the script directory. Add only this trusted host
# directory, never the package directory or the caller's working directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from source_policy import validate_package_source


MAX_FRAME_BYTES = 65_536


class _NullTextWriter:
    def write(self, value: str) -> int:
        return len(value)

    def flush(self) -> None:
        return None


def _apply_resource_limits(memory_limit_mb: int, cpu_limit_seconds: int) -> None:
    if sys.platform == "win32":
        return
    try:
        import resource

        memory_bytes = memory_limit_mb * 1024 * 1024
        _, memory_hard = resource.getrlimit(resource.RLIMIT_AS)
        effective_memory_hard = (
            memory_hard
            if memory_hard != resource.RLIM_INFINITY and memory_hard < memory_bytes
            else memory_bytes
        )
        resource.setrlimit(
            resource.RLIMIT_AS,
            (memory_bytes, effective_memory_hard),
        )
        _, cpu_hard = resource.getrlimit(resource.RLIMIT_CPU)
        effective_cpu_hard = (
            cpu_hard
            if cpu_hard != resource.RLIM_INFINITY and cpu_hard < cpu_limit_seconds
            else cpu_limit_seconds
        )
        resource.setrlimit(
            resource.RLIMIT_CPU,
            (cpu_limit_seconds, effective_cpu_hard),
        )
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    except (ImportError, OSError, ValueError):
        # The host wall-clock timeout remains authoritative when an OS does not
        # expose one of these defense-in-depth limits.
        return


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _reject_non_finite(value: str):
    raise ValueError("non-finite JSON number")


def _read_json_line() -> dict[str, Any]:
    raw = sys.stdin.buffer.readline(MAX_FRAME_BYTES + 1)
    if not raw or len(raw) > MAX_FRAME_BYTES or not raw.endswith(b"\n"):
        raise ValueError("invalid control frame")
    value = json.loads(
        raw,
        object_pairs_hook=_reject_duplicate_keys,
        parse_constant=_reject_non_finite,
    )
    if not isinstance(value, dict):
        raise ValueError("control frame must be an object")
    return value


def _validate_start_frame(frame: dict[str, Any]) -> dict[str, Any]:
    if set(frame) != {"schema_version", "message_type", "context"}:
        raise ValueError("invalid start frame")
    if frame["schema_version"] != "0.1.0" or frame["message_type"] != "cycle.start":
        raise ValueError("unsupported start frame")
    context = frame["context"]
    expected = {
        "broker_protocol_version",
        "grant_id",
        "package_id",
        "package_version",
        "package_sha256",
        "contract_id",
        "contract_version",
        "pluginspec_sha256",
        "initial_sequence",
        "temperature_threshold",
        "comparison",
    }
    if not isinstance(context, dict) or set(context) != expected:
        raise ValueError("invalid package context")
    if context["broker_protocol_version"] != "0.1.0" or context["comparison"] != "gte":
        raise ValueError("unsupported package policy")
    for integer_key in ("initial_sequence", "temperature_threshold"):
        if isinstance(context[integer_key], bool) or not isinstance(
            context[integer_key], int
        ):
            raise ValueError("invalid package integer")
    if context["initial_sequence"] < 1:
        raise ValueError("invalid package sequence")
    for key in expected - {"initial_sequence", "temperature_threshold"}:
        if not isinstance(context[key], str) or not context[key]:
            raise ValueError("invalid package context value")
    return context


class _StdioCapabilityClient:
    def __init__(self, context: dict[str, Any], protocol_output):
        self._context = context
        self._protocol_output = protocol_output
        self._sequence = context["initial_sequence"] - 1
        self._request_count = 0
        self._correlation_id = str(uuid.uuid4())

    @property
    def request_count(self) -> int:
        return self._request_count

    def call(self, capability: str, operation: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self._sequence += 1
        self._request_count += 1
        request_id = str(uuid.uuid4())
        request = {
            "schema_version": self._context["broker_protocol_version"],
            "request_id": request_id,
            "correlation_id": self._correlation_id,
            "grant_id": self._context["grant_id"],
            "sequence": self._sequence,
            "package_id": self._context["package_id"],
            "package_version": self._context["package_version"],
            "package_sha256": self._context["package_sha256"],
            "contract_id": self._context["contract_id"],
            "contract_version": self._context["contract_version"],
            "pluginspec_sha256": self._context["pluginspec_sha256"],
            "capability": capability,
            "operation": operation,
            "arguments": arguments,
        }
        _write_json_line(request, self._protocol_output)
        response = _read_json_line()
        if (
            response.get("schema_version") != self._context["broker_protocol_version"]
            or response.get("request_id") != request_id
            or response.get("correlation_id") != self._correlation_id
            or response.get("sequence") != self._sequence
        ):
            raise RuntimeError("broker response did not match the request")
        return response


def _write_json_line(value: dict[str, Any], output) -> None:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    ).encode("utf-8")
    if len(encoded) > MAX_FRAME_BYTES:
        raise ValueError("package frame is too large")
    output.write(encoded + b"\n")
    output.flush()


def _load_factory(backend_path: Path, factory_name: str):
    source = backend_path.read_bytes()
    validation = validate_package_source(source)
    if not validation.safe or validation.compiled_code is None:
        raise RuntimeError("package source was rejected")
    namespace = {
        "__name__": "nexus_package",
        "__builtins__": {
            "__build_class__": __build_class__,
            "Exception": Exception,
            "RuntimeError": RuntimeError,
            "ValueError": ValueError,
        }
    }
    exec(validation.compiled_code, namespace, namespace)
    factory = namespace.get(factory_name)
    if not callable(factory):
        raise RuntimeError("package entrypoint is not callable")
    return factory


def main() -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--backend", required=True)
    parser.add_argument("--factory", required=True)
    parser.add_argument("--memory-limit-mb", required=True, type=int)
    parser.add_argument("--cpu-limit-seconds", required=True, type=int)
    args = parser.parse_args()

    _apply_resource_limits(args.memory_limit_mb, args.cpu_limit_seconds)
    protocol_output = sys.stdout.buffer
    null_output = _NullTextWriter()
    try:
        start = _read_json_line()
        context = _validate_start_frame(start)
        client = _StdioCapabilityClient(context, protocol_output)
        policy = MappingProxyType({
            "temperature_threshold": context["temperature_threshold"],
            "comparison": context["comparison"],
        })
        with contextlib.redirect_stdout(null_output), contextlib.redirect_stderr(null_output):
            factory = _load_factory(Path(args.backend), args.factory)
            plugin = factory()
            run_cycle = plugin if callable(plugin) else getattr(plugin, "run_cycle", None)
            if not callable(run_cycle):
                raise RuntimeError("package does not implement run_cycle")
            result = run_cycle(client, policy)
        if not isinstance(result, dict):
            raise RuntimeError("package cycle did not return an object")
        frame = {
            "schema_version": "0.1.0",
            "message_type": "cycle.result",
            **result,
            "request_count": client.request_count,
        }
        _write_json_line(frame, protocol_output)
        return 0
    except BaseException:
        # Never expose package exceptions, host paths or environment values over
        # the protocol. The parent records a bounded reason code and safe state.
        try:
            _write_json_line(
                {
                    "schema_version": "0.1.0",
                    "message_type": "cycle.error",
                    "code": "package-runtime-error",
                },
                protocol_output,
            )
        except BaseException:
            pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
