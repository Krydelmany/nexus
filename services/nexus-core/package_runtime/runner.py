"""Host-owned subprocess transport for a governed package cycle."""

from __future__ import annotations

import asyncio
import hashlib
import json
import math
import os
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from pydantic import ValidationError

from capability_broker import (
    CapabilityBroker,
    CapabilityRequestV01,
    CapabilityResponseV01,
    parse_capability_request,
)
from capability_broker.protocol import RequestParseSuccess

from .models import (
    PackageCycleOutcomeV01,
    PackageCycleResultFrameV01,
    PackageCycleStartV01,
    PackageGrantContextV01,
    PackageProcessLimitsV01,
)
from .source_policy import validate_package_source


_BOOTSTRAP_PATH = Path(__file__).with_name("child_bootstrap.py")
_SUPPORTED_ENTRYPOINT = "thermal_guardian.backend:create_plugin"

RequestTransform = Callable[[bytes, int], bytes]

_FAILURE_MESSAGES = {
    "package-termination-unconfirmed": "Candidate termination is unconfirmed; stop and reap before reuse",
    "package-integrity-mismatch": "Package bytes do not match the active grant",
    "package-unavailable": "Package artifact is unavailable",
    "package-start-failed": "Package subprocess could not be started",
    "package-source-rejected": "Package source violates the restricted backend policy",
    "package-timeout": "Package cycle exceeded the host deadline",
    "package-runtime-error": "Package process failed during the cycle",
    "package-protocol-violation": "Package process violated the control protocol",
    "package-output-limit": "Package process exceeded its output budget",
    "package-quarantined": "Package grant is quarantined",
}


class _PackageTransportError(RuntimeError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def package_file_sha256(path: Path | str, *, max_bytes: int = 262_144) -> str:
    """Hash the exact single-file package artifact used by the child process."""
    package_path = Path(path)
    if package_path.is_symlink() or not package_path.is_file():
        raise ValueError("package artifact must be a regular non-symlink file")
    size = package_path.stat().st_size
    if size <= 0 or size > max_bytes:
        raise ValueError("package artifact size is outside the allowed range")
    return hashlib.sha256(package_path.read_bytes()).hexdigest()


def _read_package_bytes(path: Path, *, max_bytes: int) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise _PackageTransportError("package-unavailable")
    try:
        with path.open("rb") as package_file:
            source = package_file.read(max_bytes + 1)
    except OSError as exc:
        raise _PackageTransportError("package-unavailable") from exc
    if not source or len(source) > max_bytes:
        raise _PackageTransportError("package-unavailable")
    return source


def _minimal_child_environment() -> dict[str, str]:
    environment = {
        "PATH": os.defpath,
        "LANG": "C.UTF-8",
    }
    for name in ("SYSTEMROOT", "WINDIR"):
        value = os.environ.get(name)
        if value:
            environment[name] = value
    return environment


def _strict_json_object(raw: bytes) -> dict[str, Any] | None:
    def reject_duplicates(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate key")
            result[key] = value
        return result

    def reject_non_finite(value):
        raise ValueError("non-finite value")

    try:
        value = json.loads(
            raw,
            object_pairs_hook=reject_duplicates,
            parse_constant=reject_non_finite,
        )
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None
    return value if isinstance(value, dict) else None


class SubprocessPackageRunner:
    """Execute one package cycle without importing package code into Nexus Core."""

    def __init__(
        self,
        broker: CapabilityBroker,
        package_path: Path | str | None = None,
        *,
        package_bytes: bytes | None = None,
        limits: PackageProcessLimitsV01 | None = None,
        request_transform: RequestTransform | None = None,
        terminate_after_requests: int | None = None,
    ):
        if terminate_after_requests is not None and terminate_after_requests < 1:
            raise ValueError("terminate_after_requests must be positive")
        if (package_path is None) == (package_bytes is None):
            raise ValueError("provide exactly one source: path or captured bytes")
        if package_bytes is not None and type(package_bytes) is not bytes:
            raise ValueError("captured package source must be immutable bytes")
        self._broker = broker
        self._package_path = Path(package_path) if package_path is not None else None
        self._package_bytes = package_bytes
        self._limits = limits or PackageProcessLimitsV01()
        self._request_transform = request_transform
        self._terminate_after_requests = terminate_after_requests
        self._active_request_count = 0
        self._active_output_bytes = 0
        self._child_cpu_ms = None
        self._child_peak_memory_bytes = None
        self._process: asyncio.subprocess.Process | None = None
        self._spawn_task: asyncio.Task | None = None

    @property
    def child_stopped(self) -> bool:
        """Whether this runner has no live child process."""
        return ((self._spawn_task is None or self._spawn_task.done())
                and (self._process is None or self._process.returncode is not None))

    async def stop(self) -> bool:
        """Stop the tracked child, returning false if it remains unreaped."""
        return await self._terminate_after_spawn(self._spawn_task, self._process)

    async def run_cycle(self, *, cycle_id: str | None = None) -> PackageCycleOutcomeV01:
        cycle_id = cycle_id or str(uuid4())
        parsed_cycle_id = UUID(cycle_id)
        if str(parsed_cycle_id) != cycle_id:
            raise ValueError("cycle_id must use its canonical lowercase UUID representation")
        async with self._broker.package_session():
            return await self._run_cycle_locked(cycle_id)

    async def _run_cycle_locked(self, cycle_id: str) -> PackageCycleOutcomeV01:
        started_at = time.perf_counter()
        if not self.child_stopped:
            return self._error_outcome("package-termination-unconfirmed",
                safe_state=await self._broker.ensure_safe_state(), request_count=0, started_at=started_at)
        request_count = 0
        self._active_request_count = 0
        self._active_output_bytes = 0
        self._child_cpu_ms = None
        self._child_peak_memory_bytes = None
        grant = self._broker.grant
        if self._broker.quarantined:
            safe_state = await self._broker.ensure_safe_state()
            return self._error_outcome(
                "package-quarantined",
                safe_state=safe_state,
                request_count=0,
                started_at=started_at,
            )

        try:
            source = self._package_bytes
            if source is None:
                source = _read_package_bytes(self._package_path, max_bytes=self._limits.max_package_bytes)
            if not source or len(source) > self._limits.max_package_bytes:
                raise _PackageTransportError("package-unavailable")
        except _PackageTransportError as exc:
            safe_state = await self._broker.report_package_failure(exc.code, cycle_id=cycle_id)
            return self._error_outcome(
                exc.code,
                safe_state=safe_state,
                request_count=0,
                started_at=started_at,
            )

        package_sha256 = hashlib.sha256(source).hexdigest()
        if package_sha256 != grant.package_sha256:
            safe_state = await self._broker.report_package_failure(
                "package-integrity-mismatch", cycle_id=cycle_id,
            )
            return self._error_outcome(
                "package-integrity-mismatch",
                safe_state=safe_state,
                request_count=0,
                started_at=started_at,
                package_sha256=package_sha256,
            )

        entrypoint = grant.plugin_spec.backend.entrypoint
        if entrypoint != _SUPPORTED_ENTRYPOINT:
            safe_state = await self._broker.report_package_failure(
                "package-protocol-violation", cycle_id=cycle_id,
            )
            return self._error_outcome(
                "package-protocol-violation",
                safe_state=safe_state,
                request_count=0,
                started_at=started_at,
            )
        _, factory_name = entrypoint.split(":", maxsplit=1)

        source_validation = validate_package_source(source)
        if not source_validation.safe:
            safe_state = await self._broker.report_package_failure(
                "package-source-rejected", cycle_id=cycle_id,
            )
            return self._error_outcome(
                "package-source-rejected",
                safe_state=safe_state,
                request_count=0,
                started_at=started_at,
            )

        initial_sequence = await self._broker.expected_sequence()
        start_frame = PackageCycleStartV01(
            context=PackageGrantContextV01(
                grant_id=grant.grant_id,
                package_id=grant.package_id,
                package_version=grant.package_version,
                package_sha256=grant.package_sha256,
                contract_id=grant.plugin_spec.identity.plugin_id,
                contract_version=grant.plugin_spec.identity.plugin_version,
                pluginspec_sha256=grant.pluginspec_sha256,
                initial_sequence=initial_sequence,
                temperature_threshold=(
                    self._broker.runtime_policy.physical_policy.temperature_threshold
                ),
                comparison=self._broker.runtime_policy.physical_policy.comparison,
            )
        )

        process: asyncio.subprocess.Process | None = None
        spawn_task: asyncio.Task[asyncio.subprocess.Process] | None = None
        try:
            with tempfile.TemporaryDirectory(prefix="nexus-package-") as temporary:
                package_root = Path(temporary)
                backend_path = package_root / "thermal_guardian" / "backend.py"
                backend_path.parent.mkdir(parents=True)
                backend_path.write_bytes(source)
                spawn_task = asyncio.create_task(self._spawn_process(
                    sys.executable,
                    "-I",
                    "-u",
                    "-X",
                    "utf8",
                    str(_BOOTSTRAP_PATH),
                    "--backend",
                    str(backend_path),
                    "--factory",
                    factory_name,
                    "--memory-limit-mb",
                    str(self._limits.memory_limit_mb),
                    "--cpu-limit-seconds",
                    str(max(1, math.ceil(self._limits.cycle_timeout_ms / 1_000))),
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL,
                    cwd=package_root,
                    env=_minimal_child_environment(),
                    limit=self._limits.max_frame_bytes + 1,
                    close_fds=True,
                ))
                self._spawn_task = spawn_task
                process = await asyncio.shield(spawn_task)
                assert process is not None
                monitor = asyncio.create_task(self._sample_resources(process))
                try:
                    result_frame, request_count = await asyncio.wait_for(
                        self._exchange(process, start_frame, cycle_id=cycle_id),
                        timeout=self._limits.cycle_timeout_ms / 1_000,
                    )
                finally:
                    monitor.cancel()
                    await asyncio.gather(monitor, return_exceptions=True)
        except asyncio.TimeoutError:
            await self._terminate(process)
            request_count = self._active_request_count
            code = "package-timeout"
        except (OSError, PermissionError):
            await self._terminate(process)
            code = "package-start-failed"
        except _PackageTransportError as exc:
            await self._terminate(process)
            request_count = self._active_request_count
            code = exc.code
        except asyncio.CancelledError:
            async def finish_cancelled():
                await self._terminate_after_spawn(spawn_task, process)
                await self._broker.report_package_failure("package-timeout", cycle_id=cycle_id)

            cleanup = asyncio.create_task(finish_cancelled())
            while True:
                try:
                    await asyncio.shield(cleanup)
                    break
                except asyncio.CancelledError:
                    if cleanup.done():
                        cleanup.result()
                        break
            raise
        except Exception:
            # An unexpected transport failure must not leave an unsupervised child.
            await self._terminate(process)
            code = "package-runtime-error"
        else:
            return PackageCycleOutcomeV01(
                status=result_frame.status,
                code=result_frame.code,
                message=(
                    "Package cycle completed"
                    if result_frame.status == "ok"
                    else "Package cycle completed in a safe degraded state"
                ),
                package_sha256=package_sha256,
                state=result_frame.state,
                safe_state=result_frame.safe_state,
                request_count=request_count,
                duration_ms=int((time.perf_counter() - started_at) * 1_000),
                **self._resource_observation(),
            )

        safe_state = await self._broker.report_package_failure(code, cycle_id=cycle_id)
        return self._error_outcome(
            code if self.child_stopped else "package-termination-unconfirmed",
            safe_state=safe_state,
            request_count=request_count,
            started_at=started_at,
        )

    async def _exchange(
        self,
        process: asyncio.subprocess.Process,
        start_frame: PackageCycleStartV01,
        *,
        cycle_id: str,
    ) -> tuple[PackageCycleResultFrameV01, int]:
        if process.stdin is None or process.stdout is None:
            raise _PackageTransportError("package-start-failed")
        encoded_start = start_frame.model_dump_json().encode("utf-8")
        process.stdin.write(encoded_start + b"\n")
        await process.stdin.drain()

        output_bytes = 0
        request_count = 0
        exchanges: list[tuple[CapabilityRequestV01 | None, CapabilityResponseV01]] = []
        for _ in range(self._limits.max_frames):
            try:
                raw_line = await process.stdout.readline()
            except (ValueError, asyncio.LimitOverrunError) as exc:
                raise _PackageTransportError("package-output-limit") from exc
            if not raw_line:
                raise _PackageTransportError("package-runtime-error")
            output_bytes += len(raw_line)
            self._active_output_bytes = output_bytes
            if output_bytes > self._limits.max_output_bytes:
                raise _PackageTransportError("package-output-limit")
            if len(raw_line) > self._limits.max_frame_bytes or not raw_line.endswith(b"\n"):
                raise _PackageTransportError("package-output-limit")
            raw = raw_line[:-1]
            decoded = _strict_json_object(raw)
            message_type = decoded.get("message_type") if decoded is not None else None

            if message_type == "cycle.error":
                raise _PackageTransportError("package-runtime-error")
            if message_type is not None:
                if message_type != "cycle.result" or decoded is None:
                    raise _PackageTransportError("package-protocol-violation")
                try:
                    result = PackageCycleResultFrameV01.model_validate(
                        decoded,
                        strict=True,
                    )
                except ValidationError as exc:
                    raise _PackageTransportError("package-protocol-violation") from exc
                if result.request_count != request_count:
                    raise _PackageTransportError("package-protocol-violation")
                if not self._result_matches_exchanges(result, exchanges):
                    raise _PackageTransportError("package-protocol-violation")
                await self._finish_cleanly(process)
                return result, request_count

            request_count += 1
            self._active_request_count = request_count
            if self._request_transform is not None:
                try:
                    raw = self._request_transform(raw, request_count)
                except Exception as exc:
                    raise _PackageTransportError("package-protocol-violation") from exc
                if not isinstance(raw, bytes):
                    raise _PackageTransportError("package-protocol-violation")
            response = await self._broker.handle_bytes(raw, cycle_id=cycle_id)
            parsed_request = parse_capability_request(raw)
            request = (
                parsed_request.request
                if isinstance(parsed_request, RequestParseSuccess)
                else None
            )
            try:
                parsed_response = CapabilityResponseV01.model_validate_json(
                    response,
                    strict=True,
                )
            except ValidationError as exc:
                raise _PackageTransportError("package-protocol-violation") from exc
            exchanges.append((request, parsed_response))
            if self._terminate_after_requests == request_count:
                await self._terminate(process)
                raise _PackageTransportError("package-runtime-error")
            process.stdin.write(response + b"\n")
            await process.stdin.drain()

        raise _PackageTransportError("package-output-limit")

    @staticmethod
    def _result_matches_exchanges(
        result: PackageCycleResultFrameV01,
        exchanges: list[tuple[CapabilityRequestV01 | None, CapabilityResponseV01]],
    ) -> bool:
        if not exchanges:
            return False
        denied = [response for _, response in exchanges if response.status != "ok"]
        if denied:
            final_denial = denied[-1]
            expected_actuator = "off" if final_denial.safe_state == "confirmed" else "unknown"
            successful_read = next(
                (
                    response.result
                    for request, response in reversed(exchanges)
                    if request is not None
                    and request.capability == "sensor:dht22"
                    and response.status == "ok"
                    and response.result is not None
                    and hasattr(response.result, "temperature")
                ),
                None,
            )
            if successful_read is None:
                reading_matches = (
                    result.state.temperature is None
                    and result.state.humidity is None
                    and result.state.freshness == "missing"
                )
            else:
                reading_matches = (
                    result.state.temperature == successful_read.temperature
                    and result.state.humidity == successful_read.humidity
                    and result.state.freshness == "fresh"
                )
            return (
                result.status == "degraded"
                and result.code == final_denial.code
                and result.safe_state == final_denial.safe_state
                and result.state.decision == "blocked"
                and result.state.actuator_state == expected_actuator
                and reading_matches
            )
        if result.status != "ok":
            return False

        reading_exchange = next(
            (
                (request, response)
                for request, response in exchanges
                if request is not None and request.capability == "sensor:dht22"
            ),
            None,
        )
        actuation_exchange = next(
            (
                (request, response)
                for request, response in reversed(exchanges)
                if request is not None and request.capability == "actuator:led"
            ),
            None,
        )
        if reading_exchange is None or actuation_exchange is None:
            return False
        _, reading_response = reading_exchange
        actuation_request, actuation_response = actuation_exchange
        if reading_response.result is None or actuation_response.result is None:
            return False
        reading = reading_response.result
        actuator = actuation_response.result
        if not hasattr(reading, "temperature") or not hasattr(actuator, "on"):
            return False
        requested_on = actuation_request.arguments.get("on")
        expected_decision = "led_on" if requested_on is True else "led_off"
        expected_actuator = "on" if actuator.on is True else "off"
        return (
            result.state.temperature == reading.temperature
            and result.state.humidity == reading.humidity
            and result.state.freshness == "fresh"
            and result.state.decision == expected_decision
            and result.state.actuator_state == expected_actuator
            and actuator.on is requested_on
            and actuator.confirmed is True
        )

    async def _finish_cleanly(self, process: asyncio.subprocess.Process) -> None:
        if process.stdin is not None:
            process.stdin.close()
        try:
            await asyncio.wait_for(
                process.wait(),
                timeout=self._limits.shutdown_grace_ms / 1_000,
            )
        except asyncio.TimeoutError as exc:
            raise _PackageTransportError("package-protocol-violation") from exc
        if process.returncode != 0:
            raise _PackageTransportError("package-runtime-error")
        assert process.stdout is not None
        remaining = await process.stdout.read(self._limits.max_frame_bytes + 1)
        if remaining.strip():
            raise _PackageTransportError("package-protocol-violation")

    async def _spawn_process(self, *args, **kwargs) -> asyncio.subprocess.Process:
        process = await asyncio.create_subprocess_exec(*args, **kwargs)
        self._process = process
        return process

    async def _terminate_after_spawn(
        self,
        spawn_task: asyncio.Task[asyncio.subprocess.Process] | None,
        process: asyncio.subprocess.Process | None,
    ) -> bool:
        if spawn_task is not None:
            try:
                process = await asyncio.shield(spawn_task)
            except (OSError, PermissionError):
                return await self._terminate(process)
        return await self._terminate(process)

    async def _terminate(self, process: asyncio.subprocess.Process | None) -> bool:
        if process is None or process.returncode is not None:
            return True
        try:
            process.kill()
        except ProcessLookupError:
            pass
        try:
            await asyncio.wait_for(
                process.wait(),
                timeout=self._limits.shutdown_grace_ms / 1_000,
            )
        except asyncio.TimeoutError:
            return False
        return process.returncode is not None

    async def _sample_resources(self, process):
        """Host samples only the child's /proc counters; unavailable off Linux.

        Values are sampled lower bounds, not exact peak RSS or CPU accounting.
        """
        if not sys.platform.startswith("linux"):
            return
        try:
            ticks = os.sysconf("SC_CLK_TCK")
            page_bytes = os.sysconf("SC_PAGE_SIZE")
            while process.returncode is None:
                raw = Path(f"/proc/{process.pid}/stat").read_text()
                fields = raw.rsplit(")", 1)[1].split()
                cpu_ms = (int(fields[11]) + int(fields[12])) * 1000 // ticks
                rss = max(0, int(fields[21])) * page_bytes
                self._child_cpu_ms = max(self._child_cpu_ms or 0, cpu_ms)
                self._child_peak_memory_bytes = max(self._child_peak_memory_bytes or 0, rss)
                await asyncio.sleep(0.005)
        except (OSError, ValueError, IndexError):
            return

    def _resource_observation(self):
        return {
            "output_bytes": self._active_output_bytes,
            "child_cpu_ms": self._child_cpu_ms,
            "child_peak_memory_bytes": self._child_peak_memory_bytes,
            "resource_measurement": "sampled-linux-proc" if self._child_cpu_ms is not None else "unavailable",
        }

    def _error_outcome(
        self,
        code: str,
        *,
        safe_state: str,
        request_count: int,
        started_at: float,
        package_sha256: str | None = None,
    ) -> PackageCycleOutcomeV01:
        return PackageCycleOutcomeV01(
            status="error",
            code=code,
            message=_FAILURE_MESSAGES[code],
            package_sha256=package_sha256 or self._broker.grant.package_sha256,
            state=None,
            safe_state=safe_state,
            request_count=request_count,
            duration_ms=int((time.perf_counter() - started_at) * 1_000),
            **self._resource_observation(),
        )
