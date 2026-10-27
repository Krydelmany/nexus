"""Host-owned execution of an approved action package.

One subprocess per event (a button press, a requested wake-up or a host signal
the spec listens to, such as the media being paused). The host validates every
capability request and every returned state against the spec, owns the LED and
its pin, and applies the spec's safe state on any failure. Limits the plugin
cannot override: click rate, maximum LED-on time, how fast the LED may flash,
event deadline and wake-up range.

Each event leaves a ``trace``: the real steps the host took (checks, sandbox,
capability request, broker decision, GPIO write, result, safe state). The
Desktop draws the flow from it; nothing in the trace is decorative.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import sys
import tempfile
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from package_runtime.runner import _minimal_child_environment, _strict_json_object
from package_runtime.source_policy import validate_package_source

from .spec import EVENT_SOURCES, KNOWN_CAPABILITIES, ActionSpecV01, BooleanField, BooleanParam


_CHILD_PATH = Path(__file__).with_name("child.py")
MAX_REQUESTS_PER_EVENT = 4
MAX_FRAME_BYTES = 65_536
CHILD_MEMORY_LIMIT_MB = 128
MAX_TRACE_STEPS = 24
# At most 3 flashes (6 changes) in any second, whatever the spec says: faster
# flicker is the range photosensitivity guidelines (WCAG 2.3.1) warn about.
MAX_LED_CHANGES_PER_SECOND = 6


def _traceable(arguments: Any) -> dict[str, Any] | str:
    """Plugin-controlled arguments, kept only when small and scalar."""
    if (
        isinstance(arguments, dict)
        and len(arguments) <= 4
        and all(isinstance(k, str) and len(k) <= 32 for k in arguments)
        and all(isinstance(v, (bool, int)) for v in arguments.values())
    ):
        return dict(arguments)
    return "not-shown"


class LedPort(Protocol):
    """Host adapter for ``actuator:led``. ``set`` returns True when confirmed."""

    async def set(self, on: bool) -> bool: ...

    def describe(self) -> dict[str, Any]: ...


@dataclass
class FakeLed:
    """In-memory LED that records each change, for tests and demos without a Pi."""

    on: bool = False
    fail: bool = False
    history: list[bool] = field(default_factory=list)

    async def set(self, on: bool) -> bool:
        if self.fail:
            return False
        self.on = on
        self.history.append(on)
        return True

    def describe(self) -> dict[str, Any]:
        return {"kind": "fake", "pin": "GPIO17", "board_pin": 11}


class _Violation(RuntimeError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _initial_state(spec: ActionSpecV01) -> dict[str, Any]:
    return {
        item.name: False if isinstance(item, BooleanField) else item.min
        for item in spec.state_fields
    }


def _valid_state(spec: ActionSpecV01, state: Any) -> bool:
    if not isinstance(state, dict) or set(state) != {item.name for item in spec.state_fields}:
        return False
    for item in spec.state_fields:
        value = state[item.name]
        if isinstance(item, BooleanField):
            if not isinstance(value, bool):
                return False
        elif isinstance(value, bool) or not isinstance(value, int) or not item.min <= value <= item.max:
            return False
    return True


class ActionHost:
    def __init__(
        self,
        spec: ActionSpecV01,
        package_bytes: bytes,
        approved_sha256: str,
        led: LedPort,
        *,
        clock: Callable[[], float] = time.monotonic,
        origin: dict[str, Any] | None = None,
    ):
        if hashlib.sha256(package_bytes).hexdigest() != approved_sha256:
            raise ValueError("package bytes do not match the approved hash")
        self._spec = spec
        self._source = bytes(package_bytes)
        self._sha256 = approved_sha256
        self._led = led
        self._clock = clock
        # Who wrote the running code and who approved it; shown on the screens.
        self._origin = dict(origin) if origin else {"author": "human"}
        # One pin, one driver: the registry hands the LED to a single plugin. A
        # host without it runs no code and never writes the pin.
        self.owns_led = True
        self._lock = asyncio.Lock()
        self.state = _initial_state(spec)
        self.fault: str | None = None
        self.led_on: bool | None = False
        self._led_on_since: float | None = None
        self._led_changes: deque[float] = deque()
        self._last_action_at: float | None = None
        self._last_event_at = clock()
        self._wake_at: float | None = None
        self.event_seq = 0
        self.trace: list[dict[str, Any]] = []

    # ── public API used by the HTTP layer and the scheduler ──────────────────

    async def dispatch_action(self, action_id: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        async with self._lock:
            self._begin("action", action_id)
            if not self.owns_led:
                return self._reject("led-in-use", "Another plugin is using the LED")
            if self.fault is not None:
                return self._reject("plugin-faulted", "The host stopped this plugin; reset it first")
            action = next((a for a in self._spec.exposed_actions if a.action_id == action_id), None)
            if action is None:
                return self._reject("unknown-action", "This plugin does not expose that action")
            clean = self._clean_params(action, params or {})
            if clean is None:
                return self._reject("invalid-params", "Action parameters are outside the contract")
            now = self._clock()
            interval = self._spec.limits.min_action_interval_ms / 1_000
            if self._last_action_at is not None and now - self._last_action_at < interval:
                return self._reject("rate-limited", "Too many presses; wait a moment")
            self._last_action_at = now
            self._step("host-check", ok=True)
            await self._run({"type": "action", "action_id": action_id, "params": clean})
            return self.snapshot()

    async def dispatch_event(self, source: str, status: str) -> dict[str, Any]:
        """A host signal the spec listens to; the plugin sees only the status."""
        async with self._lock:
            self._begin(source, status)
            if not self.owns_led:
                return self._reject("led-in-use", "Another plugin is using the LED")
            if self.fault is not None:
                return self._reject("plugin-faulted", "The host stopped this plugin; reset it first")
            if source not in self._spec.event_sources():
                return self._reject("unknown-source", "This plugin does not listen to that source")
            if status not in EVENT_SOURCES[source]:
                return self._reject("invalid-status", "The host has no such status for this source")
            self._step("host-check", ok=True)
            await self._run({"type": source, "status": status})
            return self.snapshot()

    async def wake_if_due(self) -> bool:
        async with self._lock:
            if (not self.owns_led or self.fault is not None or self._wake_at is None
                    or self._clock() < self._wake_at):
                return False
            elapsed_ms = int((self._clock() - self._last_event_at) * 1_000)
            self._begin("wake", None)
            self._step("host-check", ok=True)
            await self._run({"type": "wake", "elapsed_ms": elapsed_ms})
            return True

    async def check_watchdog(self) -> bool:
        async with self._lock:
            if self._led_on_since is None:
                return False
            if self._clock() - self._led_on_since <= self._spec.limits.max_led_on_ms / 1_000:
                return False
            self._begin("watchdog", None)
            await self._fail("led-on-too-long")
            return True

    async def reset(self) -> dict[str, Any]:
        """Host-owned recovery: initial state, fault cleared, LED off if this plugin has it."""
        async with self._lock:
            self._begin("reset", None)
            self._clear()
            if self.owns_led:
                await self._apply_safe_state()
            return self.snapshot()

    async def release_led(self) -> None:
        """Safe state, then hand the pin over: another plugin drives it from now on."""
        async with self._lock:
            self._begin("release", None)
            self._clear()
            if self.owns_led:
                await self._apply_safe_state()
            self.owns_led = False

    def _clear(self) -> None:
        self.state = _initial_state(self._spec)
        self.fault = None
        self._wake_at = None

    @property
    def title(self) -> str:
        return self._spec.identity.title

    @property
    def event_sources(self) -> tuple[str, ...]:
        return self._spec.event_sources()

    def seconds_until_wake(self) -> float | None:
        if self.fault is not None or self._wake_at is None:
            return None
        return max(0.0, self._wake_at - self._clock())

    def snapshot(self) -> dict[str, Any]:
        """What the screen shows: plugin state plus the host's view of the circuit."""
        return {
            "status": "error" if self.fault else "ok",
            "event_seq": self.event_seq,
            "trace": list(self.trace),
            "plugin_id": self._spec.identity.plugin_id,
            "plugin_version": self._spec.identity.plugin_version,
            "package_sha256": self._sha256,
            "origin": dict(self._origin),
            "state": dict(self.state),
            "fault": self.fault,
            "owns_led": self.owns_led,
            "listens_to": list(self._spec.event_sources()),
            "actions": [
                {"action_id": a.action_id, "label": a.label,
                 "params": [p.model_dump(mode="json") for p in a.params]}
                for a in self._spec.exposed_actions
            ],
            "circuit": {**self._led.describe(), "led_on": self.led_on},
        }

    # ── event execution ──────────────────────────────────────────────────────

    def _clean_params(self, action, params: dict[str, Any]) -> dict[str, Any] | None:
        if not isinstance(params, dict) or set(params) - {p.name for p in action.params}:
            return None
        clean = {}
        for param in action.params:
            value = params.get(param.name, param.default)
            if isinstance(param, BooleanParam):
                if not isinstance(value, bool):
                    return None
            elif isinstance(value, bool) or not isinstance(value, int) or not param.min <= value <= param.max:
                return None
            clean[param.name] = value
        return clean

    async def _run(self, event: dict[str, Any]) -> None:
        self._last_event_at = self._clock()
        self._wake_at = None
        try:
            result = await asyncio.wait_for(
                self._exchange(event), timeout=self._spec.limits.event_timeout_ms / 1_000
            )
        except asyncio.TimeoutError:
            await self._fail("plugin-timeout")
            return
        except _Violation as exc:
            await self._fail(exc.code)
            return
        if result.get("status") == "error":
            await self._fail("plugin-reported-error")
            return
        if set(result) != {"status", "state", "wake_after_ms"} or result["status"] != "ok":
            await self._fail("invalid-result")
            return
        if not _valid_state(self._spec, result["state"]):
            await self._fail("invalid-state")
            return
        wake = result["wake_after_ms"]
        if wake is not None:
            if isinstance(wake, bool) or not isinstance(wake, int):
                await self._fail("invalid-result")
                return
            limits = self._spec.limits
            wake = min(max(wake, limits.min_wake_ms), limits.max_wake_ms)
            self._wake_at = self._clock() + wake / 1_000
        self.state = result["state"]
        self._step("result", ok=True, wake_after_ms=wake)

    async def _exchange(self, event: dict[str, Any]) -> dict[str, Any]:
        if not validate_package_source(self._source).safe:
            self._step("sandbox", ok=False, code="package-source-rejected")
            raise _Violation("package-source-rejected")
        _, factory = self._spec.backend.entrypoint.split(":", maxsplit=1)
        with tempfile.TemporaryDirectory(prefix="nexus-action-") as temporary:
            # The child must be gone before its working directory is removed.
            process = None
            try:
                root = Path(temporary)
                backend_path = root / "plugin" / "backend.py"
                backend_path.parent.mkdir()
                backend_path.write_bytes(self._source)
                process = await asyncio.create_subprocess_exec(
                    sys.executable, "-I", "-u", "-X", "utf8", str(_CHILD_PATH),
                    "--backend", str(backend_path),
                    "--factory", factory,
                    "--memory-limit-mb", str(CHILD_MEMORY_LIMIT_MB),
                    "--cpu-limit-seconds", "2",
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL,
                    cwd=root,
                    env=_minimal_child_environment(),
                    limit=MAX_FRAME_BYTES + 1,
                    close_fds=True,
                )
                self._step("sandbox", ok=True)
                return await self._talk(process, event)
            finally:
                if process is not None:
                    await self._reap(process)

    @staticmethod
    async def _reap(process) -> None:
        if process.stdin is not None:
            process.stdin.close()
        try:
            await asyncio.wait_for(process.wait(), timeout=0.5)
        except asyncio.TimeoutError:
            pass
        if process.returncode is None:
            process.kill()
            await process.wait()

    async def _talk(self, process, event: dict[str, Any]) -> dict[str, Any]:
        assert process.stdin is not None and process.stdout is not None
        start = {"message_type": "event.start", "event": event, "state": self.state}
        process.stdin.write(json.dumps(start).encode("utf-8") + b"\n")
        await process.stdin.drain()
        requests = 0
        while True:
            try:
                line = await process.stdout.readline()
            except (ValueError, asyncio.LimitOverrunError) as exc:
                raise _Violation("output-limit") from exc
            frame = _strict_json_object(line.rstrip(b"\n")) if line.endswith(b"\n") else None
            if frame is None:
                raise _Violation("plugin-crashed")
            kind = frame.get("message_type")
            if kind == "event.result" and isinstance(frame.get("result"), dict):
                return frame["result"]
            if kind != "capability.request":
                raise _Violation("plugin-crashed" if kind == "event.error" else "protocol-violation")
            requests += 1
            if requests > MAX_REQUESTS_PER_EVENT:
                raise _Violation("too-many-requests")
            response = await self._broker(frame)
            process.stdin.write(json.dumps(response).encode("utf-8") + b"\n")
            await process.stdin.drain()

    async def _broker(self, frame: dict[str, Any]) -> dict[str, Any]:
        pair = (frame.get("capability"), frame.get("operation"))
        arguments = frame.get("arguments")
        self._step(
            "request",
            capability=str(pair[0])[:64],
            operation=str(pair[1])[:64],
            arguments=_traceable(arguments),
        )
        declared = {(use.capability, use.operation) for use in self._spec.capabilities}
        if pair not in declared or pair not in KNOWN_CAPABILITIES:
            self._step("broker", ok=False, code="capability-denied")
            raise _Violation("capability-denied")
        if not isinstance(arguments, dict) or set(arguments) != {"on"} or not isinstance(arguments["on"], bool):
            self._step("broker", ok=False, code="invalid-arguments")
            raise _Violation("invalid-arguments")
        if arguments["on"] != self.led_on and not self._may_change_led():
            self._step("broker", ok=False, code="led-flashing-too-fast")
            raise _Violation("led-flashing-too-fast")
        self._step("broker", ok=True)
        confirmed = await self._set_led(arguments["on"])
        if not confirmed:
            raise _Violation("led-unconfirmed")
        return {"sequence": frame.get("sequence"), "status": "ok", "result": {"on": arguments["on"], "confirmed": True}}

    # ── LED ownership and safe state ─────────────────────────────────────────

    def _may_change_led(self) -> bool:
        now = self._clock()
        while self._led_changes and now - self._led_changes[0] >= 1.0:
            self._led_changes.popleft()
        if len(self._led_changes) >= MAX_LED_CHANGES_PER_SECOND:
            return False
        self._led_changes.append(now)
        return True

    async def _set_led(self, on: bool) -> bool:
        confirmed = await self._led.set(on)
        self._step("gpio", pin=self._led.describe()["pin"], on=on, confirmed=confirmed)
        if not confirmed:
            self.led_on = None
            return False
        self.led_on = on
        if on and self._led_on_since is None:
            self._led_on_since = self._clock()
        if not on:
            self._led_on_since = None
        return True

    async def _apply_safe_state(self) -> None:
        await self._set_led(self._spec.safe_state.arguments.on)

    async def _fail(self, code: str) -> None:
        self.fault = code
        self._wake_at = None
        self._step("result", ok=False, code=code)
        self._step("safe-state")
        await self._apply_safe_state()
        self.state = _initial_state(self._spec)

    # ── trace ────────────────────────────────────────────────────────────────

    def _begin(self, kind: str, detail: str | None) -> None:
        self.event_seq += 1
        self.trace = [{"step": "trigger", "kind": kind, "detail": detail}]

    def _step(self, step: str, **fields: Any) -> None:
        if len(self.trace) < MAX_TRACE_STEPS:
            self.trace.append({"step": step, **fields})

    def _reject(self, code: str, message: str) -> dict[str, Any]:
        self._step("host-check", ok=False, code=code)
        return {**self.snapshot(), "status": "error", "code": code, "message": message}


def load_action_package(package_dir: Path | str) -> tuple[ActionSpecV01, bytes, str]:
    """Read and validate ``plugin-spec.json`` + ``plugin/backend.py`` from a folder."""
    from .spec import parse_action_spec

    root = Path(package_dir)
    parsed = parse_action_spec((root / "plugin-spec.json").read_bytes())
    if parsed.status != "ok":
        raise ValueError(f"invalid action spec: {[issue.code for issue in parsed.issues]}")
    source = (root / "plugin" / "backend.py").read_bytes()
    return parsed.spec, source, hashlib.sha256(source).hexdigest()
