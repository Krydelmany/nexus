"""Stdlib-only bootstrap executed inside the action package subprocess.

Same isolation as ``package_runtime/child_bootstrap.py`` (``-I``, minimal env,
source policy, restricted builtins, rlimits), with an event protocol instead of
the thermal-guardian cycle. Package code only sees a narrow capability client.
"""

from __future__ import annotations

import argparse
import contextlib
import sys
from pathlib import Path
from types import MappingProxyType

# -I excludes the script directory. Add only the trusted host runtime directory.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "package_runtime"))
from child_bootstrap import (  # noqa: E402
    _NullTextWriter,
    _apply_resource_limits,
    _load_factory,
    _read_json_line,
    _write_json_line,
)


class _EventCapabilityClient:
    def __init__(self, protocol_output):
        self._protocol_output = protocol_output
        self._sequence = 0

    def call(self, capability, operation, arguments):
        self._sequence += 1
        _write_json_line({
            "message_type": "capability.request",
            "sequence": self._sequence,
            "capability": capability,
            "operation": operation,
            "arguments": arguments,
        }, self._protocol_output)
        response = _read_json_line()
        if response.get("sequence") != self._sequence:
            raise RuntimeError("host response did not match the request")
        return response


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
        if set(start) != {"message_type", "event", "state"} or start["message_type"] != "event.start":
            raise ValueError("invalid start frame")
        client = _EventCapabilityClient(protocol_output)
        event = MappingProxyType(dict(start["event"]))
        state = dict(start["state"])
        with contextlib.redirect_stdout(null_output), contextlib.redirect_stderr(null_output):
            factory = _load_factory(Path(args.backend), args.factory)
            plugin = factory()
            handle_event = plugin if callable(plugin) else getattr(plugin, "handle_event", None)
            if not callable(handle_event):
                raise RuntimeError("package does not implement handle_event")
            result = handle_event(client, event, state)
        if not isinstance(result, dict):
            raise RuntimeError("package event did not return an object")
        _write_json_line({"message_type": "event.result", "result": result}, protocol_output)
        return 0
    except BaseException:
        # Never expose package exceptions or host paths over the protocol.
        try:
            _write_json_line({"message_type": "event.error"}, protocol_output)
        except BaseException:
            pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
