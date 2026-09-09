"""Runtime enforcement for versioned plugin capability requests."""

from __future__ import annotations

import asyncio
import hashlib
import inspect
import time
from collections import OrderedDict
from collections.abc import Callable
from contextlib import asynccontextmanager
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import ValidationError

from metrics import log_event
from plugin_contracts.models import (
    Dht22ReadInput,
    Dht22ReadOutput,
    LedSetInput,
    LedSetOutput,
)

from .adapters import AdapterResolutionError, ProviderRegistry
from .models import (
    ActiveGrantV01,
    BrokerLimitsV01,
    CapabilityRequestV01,
    CapabilityResponseV01,
    QuarantineSignalV01,
)
from .protocol import RequestParseFailure, parse_capability_request, serialize_capability_response


SafeStateStatus = Literal["not-needed", "confirmed", "failed"]
QuarantineSink = Callable[[QuarantineSignalV01], Any]
TelemetryEmitter = Callable[..., bool]


_CRITICAL_VIOLATIONS = frozenset({
    "binding-unavailable",
    "binding-capability-mismatch",
    "binding-operation-mismatch",
    "binding-version-mismatch",
    "capability-denied",
    "grant-mismatch",
    "operation-denied",
    "package-identity-mismatch",
    "replayed-request",
    "sequence-violation",
})

_PACKAGE_FAILURES = frozenset({
    "package-integrity-mismatch",
    "package-output-limit",
    "package-protocol-violation",
    "package-runtime-error",
    "package-source-rejected",
    "package-start-failed",
    "package-timeout",
    "package-unavailable",
})

_CRITICAL_PACKAGE_FAILURES = frozenset({
    "package-integrity-mismatch",
    "package-output-limit",
    "package-protocol-violation",
    "package-source-rejected",
})


class CapabilityBroker:
    """A transport-neutral broker bound to one active package grant.

    The caller owns the subprocess transport and supplies a trusted ``cycle_id``
    for budget accounting. Only JSON bytes cross the plugin-facing boundary.
    """

    def __init__(
        self,
        grant: ActiveGrantV01,
        registry: ProviderRegistry,
        *,
        limits: BrokerLimitsV01 | None = None,
        clock: Callable[[], float] = time.monotonic,
        telemetry_emitter: TelemetryEmitter = log_event,
        quarantine_sink: QuarantineSink | None = None,
        initial_violation_count: int = 0,
    ):
        if type(initial_violation_count) is not int or initial_violation_count < 0:
            raise ValueError("initial_violation_count must be a nonnegative host counter")
        self._grant = grant
        self._policy = grant.runtime_policy
        self._registry = registry
        self._limits = limits or BrokerLimitsV01()
        self._clock = clock
        self._telemetry_emitter = telemetry_emitter
        self._quarantine_sink = quarantine_sink
        self._execution_lock = asyncio.Lock()
        self._state_lock = asyncio.Lock()
        self._package_session_lock = asyncio.Lock()
        self._next_sequence = 1
        self._accepted_envelopes = 0
        self._seen_request_ids: OrderedDict[str, None] = OrderedDict()
        self._cycle_counts: OrderedDict[str, int] = OrderedDict()
        self._last_call_ms: dict[str, int] = {}
        self._latest_reading: Dht22ReadOutput | None = None
        self._latest_provider_sequence = -1
        self._violation_count = initial_violation_count
        self._quarantined = initial_violation_count >= self._limits.quarantine_after_violations
        self._active_cycle_id: str | None = None

    @property
    def grant(self) -> ActiveGrantV01:
        return self._grant

    @property
    def runtime_policy(self):
        return self._policy

    @property
    def violation_count(self) -> int:
        return self._violation_count

    @property
    def quarantined(self) -> bool:
        return self._quarantined

    async def expected_sequence(self) -> int:
        """Return the host-owned next sequence for a serialized package session."""
        async with self._state_lock:
            return self._next_sequence

    @asynccontextmanager
    async def package_session(self):
        """Serialize child sessions that share this broker and sequence space."""
        async with self._package_session_lock:
            yield

    async def handle_bytes(self, raw: bytes, *, cycle_id: str) -> bytes:
        """Validate, authorize and execute one plugin request."""
        cycle_id = self._validate_cycle_id(cycle_id)
        async with self._execution_lock:
            self._active_cycle_id = cycle_id
            try:
                return await self._handle_bytes_locked(raw, cycle_id=cycle_id)
            finally:
                self._active_cycle_id = None

    async def report_package_failure(self, reason_code: str, *, cycle_id: str | None = None) -> SafeStateStatus:
        """Fail safe when the host observes a subprocess-level package failure.

        ``reason_code`` is selected by the host transport, never by package
        output. Integrity and protocol boundary failures quarantine immediately;
        operational crashes/timeouts follow the configured recurrence threshold.
        """
        if reason_code not in _PACKAGE_FAILURES:
            raise ValueError("unsupported package failure reason")
        if cycle_id is not None:
            cycle_id = self._validate_cycle_id(cycle_id)
        started_at = time.perf_counter()
        async with self._execution_lock:
            self._active_cycle_id = cycle_id
            try:
                signal = await self._register_violation(
                    reason_code,
                    critical=reason_code in _CRITICAL_PACKAGE_FAILURES,
                )
                safe_state = await self._apply_safe_state()
                if signal is not None:
                    await self._deliver_quarantine_signal(signal)
                fingerprint = hashlib.sha256(
                    f"package-failure:{reason_code}".encode("ascii")
                ).hexdigest()
                self._emit_telemetry(
                    request=None,
                    input_sha256=fingerprint,
                    request_bytes=0,
                    response_bytes=0,
                    duration_ms=int((time.perf_counter() - started_at) * 1_000),
                    status="error",
                    decision="denied",
                    reason_code=reason_code,
                    safe_state=safe_state,
                    provider_binding_id=None,
                    quarantine_signaled=signal is not None,
                )
                return safe_state
            finally:
                self._active_cycle_id = None

    async def ensure_safe_state(self) -> SafeStateStatus:
        """Ask the host-owned actuator adapter to confirm the configured safe state."""
        async with self._execution_lock:
            return await self._apply_safe_state()

    async def _handle_bytes_locked(self, raw: bytes, *, cycle_id: str) -> bytes:
        started_at = time.perf_counter()
        parsed = parse_capability_request(raw)
        if isinstance(parsed, RequestParseFailure):
            return await self._deny(
                request=None,
                input_sha256=parsed.input_sha256,
                request_bytes=len(raw),
                started_at=started_at,
                code=parsed.issues[0].code,
                message="Capability request was rejected before execution",
                status="rejected",
                enforce_safe_state=False,
            )
        request = parsed.request
        if len(raw) > self._limits.max_request_bytes:
            return await self._deny(
                request=request,
                input_sha256=parsed.input_sha256,
                request_bytes=len(raw),
                started_at=started_at,
                code="request-too-large",
                message="Capability request exceeds the active broker limit",
                status="rejected",
                enforce_safe_state=False,
            )

        envelope_denial = await self._accept_envelope(request, cycle_id)
        if envelope_denial is not None:
            code, message = envelope_denial
            return await self._deny(
                request=request,
                input_sha256=parsed.input_sha256,
                request_bytes=len(raw),
                started_at=started_at,
                code=code,
                message=message,
                status="rejected",
                enforce_safe_state=code != "package-quarantined",
            )

        requirement_id, authorization_error = self._resolve_requirement(request)
        if authorization_error is not None:
            code, message = authorization_error
            return await self._deny(
                request=request,
                input_sha256=parsed.input_sha256,
                request_bytes=len(raw),
                started_at=started_at,
                code=code,
                message=message,
                status="rejected",
                enforce_safe_state=True,
            )
        assert requirement_id is not None

        arguments = self._validate_arguments(request)
        if arguments is None:
            return await self._deny(
                request=request,
                input_sha256=parsed.input_sha256,
                request_bytes=len(raw),
                started_at=started_at,
                code="argument-invalid",
                message="Arguments do not satisfy the granted operation schema",
                status="rejected",
                enforce_safe_state=request.capability == "actuator:led",
            )

        rate_limited = await self._reserve_rate_window(request)
        if rate_limited:
            return await self._deny(
                request=request,
                input_sha256=parsed.input_sha256,
                request_bytes=len(raw),
                started_at=started_at,
                code="rate-limit-exceeded",
                message="Capability call violates the active minimum interval",
                status="rejected",
                enforce_safe_state=True,
            )

        if request.capability == "actuator:led" and arguments.on:
            actuation_error = self._authorize_led_on()
            if actuation_error is not None:
                code, message = actuation_error
                return await self._deny(
                    request=request,
                    input_sha256=parsed.input_sha256,
                    request_bytes=len(raw),
                    started_at=started_at,
                    code=code,
                    message=message,
                    status="rejected",
                    enforce_safe_state=True,
                )

        provider_reference = self._grant.provider_binding.providers[requirement_id]
        try:
            adapter = self._registry.resolve(
                provider_reference,
                capability=request.capability,
                operation=request.operation,
            )
        except AdapterResolutionError as exc:
            return await self._deny(
                request=request,
                input_sha256=parsed.input_sha256,
                request_bytes=len(raw),
                started_at=started_at,
                code=exc.code,
                message="The approved provider binding is unavailable or incompatible",
                status="error",
                enforce_safe_state=True,
                provider_binding_id=provider_reference.provider_binding_id,
            )

        timeout_ms = self._operation_timeout_ms(request)
        try:
            raw_result = await asyncio.wait_for(
                adapter.invoke(request.operation, arguments.model_dump(mode="json")),
                timeout=timeout_ms / 1_000,
            )
        except asyncio.CancelledError:
            await self._handle_cancellation(
                request=request,
                input_sha256=parsed.input_sha256,
                request_bytes=len(raw),
                started_at=started_at,
                provider_binding_id=provider_reference.provider_binding_id,
            )
            raise
        except asyncio.TimeoutError:
            return await self._deny(
                request=request,
                input_sha256=parsed.input_sha256,
                request_bytes=len(raw),
                started_at=started_at,
                code="provider-timeout",
                message="The provider did not complete within the policy timeout",
                status="error",
                enforce_safe_state=True,
                provider_binding_id=provider_reference.provider_binding_id,
            )
        except ConnectionError:
            return await self._deny(
                request=request,
                input_sha256=parsed.input_sha256,
                request_bytes=len(raw),
                started_at=started_at,
                code="provider-unavailable",
                message="The approved provider is unavailable",
                status="error",
                enforce_safe_state=True,
                provider_binding_id=provider_reference.provider_binding_id,
            )
        except Exception:
            return await self._deny(
                request=request,
                input_sha256=parsed.input_sha256,
                request_bytes=len(raw),
                started_at=started_at,
                code="provider-error",
                message="The provider failed without exposing host details",
                status="error",
                enforce_safe_state=True,
                provider_binding_id=provider_reference.provider_binding_id,
            )

        result, result_error = self._validate_provider_result(request, raw_result)
        if result_error is not None:
            code, message = result_error
            return await self._deny(
                request=request,
                input_sha256=parsed.input_sha256,
                request_bytes=len(raw),
                started_at=started_at,
                code=code,
                message=message,
                status="error",
                enforce_safe_state=True,
                provider_binding_id=provider_reference.provider_binding_id,
            )
        assert result is not None
        response = CapabilityResponseV01(
            request_id=request.request_id,
            correlation_id=request.correlation_id,
            sequence=request.sequence,
            status="ok",
            decision="allowed",
            code="allowed",
            message="Capability request completed",
            result=result,
        )
        return self._finalize(
            response,
            request=request,
            input_sha256=parsed.input_sha256,
            request_bytes=len(raw),
            started_at=started_at,
            provider_binding_id=provider_reference.provider_binding_id,
            quarantine_signaled=False,
        )

    @staticmethod
    def _validate_cycle_id(cycle_id: str) -> str:
        parsed = UUID(cycle_id)
        if str(parsed) != cycle_id:
            raise ValueError("cycle_id must use its canonical lowercase UUID representation")
        return cycle_id

    async def _accept_envelope(
        self,
        request: CapabilityRequestV01,
        cycle_id: str,
    ) -> tuple[str, str] | None:
        async with self._state_lock:
            if self._quarantined:
                return "package-quarantined", "The active package grant is quarantined"
            if request.request_id in self._seen_request_ids:
                return "replayed-request", "Repeated request identifiers are rejected"
            if request.sequence != self._next_sequence:
                return "sequence-violation", "Request sequence is not the expected next value"
            if self._accepted_envelopes >= self._limits.max_total_requests:
                return "session-budget-exceeded", "Capability broker session budget is exhausted"

            self._seen_request_ids[request.request_id] = None
            self._seen_request_ids.move_to_end(request.request_id)
            while len(self._seen_request_ids) > self._limits.max_replay_entries:
                self._seen_request_ids.popitem(last=False)
            self._next_sequence += 1
            self._accepted_envelopes += 1

            identity = (
                request.package_id,
                request.package_version,
                request.package_sha256,
            )
            granted_identity = (
                self._grant.package_id,
                self._grant.package_version,
                self._grant.package_sha256,
            )
            if identity != granted_identity:
                return "package-identity-mismatch", "Request does not match the active package"
            if (
                request.grant_id != self._grant.grant_id
                or request.pluginspec_sha256 != self._grant.pluginspec_sha256
            ):
                return "grant-mismatch", "Request does not match the active grant"
            if (
                request.contract_id != self._grant.plugin_spec.identity.plugin_id
                or request.contract_version != self._grant.plugin_spec.identity.plugin_version
            ):
                return "package-identity-mismatch", "Request does not match the active contract"

            cycle_count = self._cycle_counts.get(cycle_id, 0)
            if cycle_count >= self._limits.max_requests_per_cycle:
                return "cycle-budget-exceeded", "Capability request budget is exhausted"
            self._cycle_counts[cycle_id] = cycle_count + 1
            self._cycle_counts.move_to_end(cycle_id)
            while len(self._cycle_counts) > self._limits.max_tracked_cycles:
                self._cycle_counts.popitem(last=False)
        return None

    def _resolve_requirement(self, request: CapabilityRequestV01):
        capability_found = False
        for requirement_id, requirement in self._policy.requirements.items():
            if requirement.capability != request.capability:
                continue
            capability_found = True
            if requirement.operation == request.operation:
                return requirement_id, None
        if not capability_found:
            return None, (
                "capability-denied",
                "Capability is not present in the active grant",
            )
        return None, (
            "operation-denied",
            "Operation is not present in the active grant",
        )

    @staticmethod
    def _validate_arguments(request: CapabilityRequestV01):
        model = Dht22ReadInput if request.capability == "sensor:dht22" else LedSetInput
        try:
            return model.model_validate(request.arguments, strict=True)
        except ValidationError:
            return None

    async def _reserve_rate_window(self, request: CapabilityRequestV01) -> bool:
        policy = self._policy.physical_policy
        interval_ms = (
            policy.min_read_interval_ms
            if request.capability == "sensor:dht22"
            else policy.min_actuation_interval_ms
        )
        key = f"{request.capability}.{request.operation}"
        now_ms = int(self._clock() * 1_000)
        async with self._state_lock:
            previous = self._last_call_ms.get(key)
            if previous is not None and now_ms - previous < interval_ms:
                return True
            self._last_call_ms[key] = now_ms
        return False

    def _authorize_led_on(self) -> tuple[str, str] | None:
        reading = self._latest_reading
        if reading is None:
            return "reading-unavailable", "Actuation requires a valid sensor reading"
        now_ms = int(self._clock() * 1_000)
        policy = self._policy.physical_policy
        if now_ms < reading.observed_at_monotonic_ms:
            return "reading-invalid", "Future sensor readings cannot authorize actuation"
        if policy.freshness_ttl_ms is not None and now_ms - reading.observed_at_monotonic_ms > policy.freshness_ttl_ms:
            return "reading-stale", "Stale sensor readings cannot authorize actuation"
        if reading.temperature.unit != policy.temperature.unit:
            return "reading-invalid", "Sensor unit does not match the active policy"
        if reading.temperature.value < policy.temperature_threshold:
            return "actuation-policy-denied", "Sensor state does not authorize LED activation"
        return None

    def _operation_timeout_ms(self, request: CapabilityRequestV01) -> int:
        policy = self._policy.physical_policy
        return (
            policy.read_timeout_ms
            if request.capability == "sensor:dht22"
            else policy.actuation_timeout_ms
        )

    def _validate_provider_result(
        self,
        request: CapabilityRequestV01,
        raw_result: Any,
    ) -> tuple[dict[str, Any] | None, tuple[str, str] | None]:
        if request.capability == "sensor:dht22":
            try:
                reading = Dht22ReadOutput.model_validate(raw_result, strict=True)
            except ValidationError:
                return None, (
                    "provider-response-invalid",
                    "Provider response does not satisfy the host-owned schema",
                )
            policy = self._policy.physical_policy
            now_ms = int(self._clock() * 1_000)
            if reading.sequence <= self._latest_provider_sequence:
                return None, (
                    "provider-sequence-invalid",
                    "Provider response sequence is not strictly increasing",
                )
            if reading.observed_at_monotonic_ms > now_ms:
                return None, ("reading-invalid", "Provider returned a future reading")
            if policy.freshness_ttl_ms is not None and now_ms - reading.observed_at_monotonic_ms > policy.freshness_ttl_ms:
                return None, ("reading-stale", "Provider returned a stale reading")
            if (
                reading.temperature.unit != policy.temperature.unit
                or not policy.temperature.valid_min
                <= reading.temperature.value
                <= policy.temperature.valid_max
                or reading.humidity.unit != policy.humidity.unit
                or not policy.humidity.valid_min
                <= reading.humidity.value
                <= policy.humidity.valid_max
            ):
                return None, (
                    "reading-invalid",
                    "Provider reading violates unit or range policy",
                )
            self._latest_reading = reading
            self._latest_provider_sequence = reading.sequence
            return reading.model_dump(mode="json"), None

        try:
            led_result = LedSetOutput.model_validate(raw_result, strict=True)
        except ValidationError:
            return None, (
                "provider-response-invalid",
                "Provider response does not satisfy the host-owned schema",
            )
        requested = request.arguments["on"]
        if not led_result.confirmed or led_result.on is not requested:
            return None, (
                "actuator-unconfirmed",
                "Actuator did not confirm the requested state",
            )
        return led_result.model_dump(mode="json"), None

    async def _deny(
        self,
        *,
        request: CapabilityRequestV01 | None,
        input_sha256: str,
        request_bytes: int,
        started_at: float,
        code: str,
        message: str,
        status: str,
        enforce_safe_state: bool,
        provider_binding_id: str | None = None,
    ) -> bytes:
        signal = None
        # Availability is an operational condition, not evidence of package abuse.
        if code not in {"package-quarantined", "provider-unavailable", "provider-timeout", "provider-error"}:
            signal = await self._register_violation(
                code,
                critical=code in _CRITICAL_VIOLATIONS,
            )
        safe_state = "not-needed"
        if enforce_safe_state or signal is not None:
            safe_state = await self._apply_safe_state()
        if signal is not None:
            await self._deliver_quarantine_signal(signal)
        response = CapabilityResponseV01(
            request_id=request.request_id if request else None,
            correlation_id=request.correlation_id if request else None,
            sequence=request.sequence if request else None,
            status=status,
            decision="denied",
            code=code,
            message=message,
            safe_state=safe_state,
        )
        return self._finalize(
            response,
            request=request,
            input_sha256=input_sha256,
            request_bytes=request_bytes,
            started_at=started_at,
            provider_binding_id=provider_binding_id,
            quarantine_signaled=signal is not None,
        )

    async def _register_violation(
        self,
        reason_code: str,
        *,
        critical: bool,
    ) -> QuarantineSignalV01 | None:
        async with self._state_lock:
            self._violation_count += 1
            should_quarantine = (
                critical
                or self._violation_count >= self._limits.quarantine_after_violations
            )
            if not should_quarantine or self._quarantined:
                return None
            self._quarantined = True
            return QuarantineSignalV01(
                signal_id=str(uuid4()),
                grant_id=self._grant.grant_id,
                package_id=self._grant.package_id,
                package_version=self._grant.package_version,
                package_sha256=self._grant.package_sha256,
                reason_code=reason_code,
                violation_count=self._violation_count,
            )

    async def _deliver_quarantine_signal(self, signal: QuarantineSignalV01) -> None:
        if self._quarantine_sink is None:
            return
        try:
            result = self._quarantine_sink(signal)
            if inspect.isawaitable(result):
                await result
        except Exception:
            # Lifecycle integration belongs to #25. The broker remains
            # fail-closed even if that future consumer is unavailable.
            return

    async def _apply_safe_state(self) -> SafeStateStatus:
        policy = self._policy.physical_policy
        safe_state = policy.safe_state
        try:
            reference = self._grant.provider_binding.providers[safe_state.requirement_id]
            adapter = self._registry.resolve(
                reference,
                capability="actuator:led",
                operation=safe_state.operation,
            )
            raw_result = await asyncio.wait_for(
                adapter.invoke(safe_state.operation, {"on": safe_state.on}),
                timeout=policy.safe_state_timeout_ms / 1_000,
            )
            result = LedSetOutput.model_validate(raw_result, strict=True)
            if result.on is False and result.confirmed:
                return "confirmed"
        except (Exception, asyncio.CancelledError):
            pass
        return "failed"

    async def _handle_cancellation(
        self,
        *,
        request: CapabilityRequestV01,
        input_sha256: str,
        request_bytes: int,
        started_at: float,
        provider_binding_id: str,
    ) -> None:
        signal = await self._register_violation("request-cancelled", critical=False)
        safe_task = asyncio.create_task(self._apply_safe_state())
        try:
            safe_state = await asyncio.shield(safe_task)
        except asyncio.CancelledError:
            safe_state = "failed"
        if signal is not None:
            await self._deliver_quarantine_signal(signal)
        self._emit_telemetry(
            request=request,
            input_sha256=input_sha256,
            request_bytes=request_bytes,
            response_bytes=0,
            duration_ms=int((time.perf_counter() - started_at) * 1_000),
            status="cancelled",
            decision="denied",
            reason_code="request-cancelled",
            safe_state=safe_state,
            provider_binding_id=provider_binding_id,
            quarantine_signaled=signal is not None,
        )

    def _finalize(
        self,
        response: CapabilityResponseV01,
        *,
        request: CapabilityRequestV01 | None,
        input_sha256: str,
        request_bytes: int,
        started_at: float,
        provider_binding_id: str | None,
        quarantine_signaled: bool,
    ) -> bytes:
        encoded = serialize_capability_response(response)
        if len(encoded) > self._limits.max_response_bytes:
            response = CapabilityResponseV01(
                request_id=response.request_id,
                correlation_id=response.correlation_id,
                sequence=response.sequence,
                status="error",
                decision="denied",
                code="response-too-large",
                message="Provider response exceeds the active broker limit",
                safe_state="failed",
            )
            encoded = serialize_capability_response(response)
        self._emit_telemetry(
            request=request,
            input_sha256=input_sha256,
            request_bytes=request_bytes,
            response_bytes=len(encoded),
            duration_ms=int((time.perf_counter() - started_at) * 1_000),
            status=response.status,
            decision=response.decision,
            reason_code=response.code,
            safe_state=response.safe_state,
            provider_binding_id=provider_binding_id,
            quarantine_signaled=quarantine_signaled,
        )
        return encoded

    def _emit_telemetry(
        self,
        *,
        request: CapabilityRequestV01 | None,
        input_sha256: str,
        request_bytes: int,
        response_bytes: int,
        duration_ms: int,
        status: str,
        decision: str,
        reason_code: str,
        safe_state: str,
        provider_binding_id: str | None,
        quarantine_signaled: bool,
    ) -> None:
        try:
            self._telemetry_emitter(
                "capability_request_decided",
                correlation_id=UUID(request.correlation_id) if request else None,
                session_id=self._active_cycle_id,
                request_id=UUID(request.request_id) if request else None,
                grant_id=UUID(self._grant.grant_id),
                sequence=request.sequence if request else None,
                package_id=self._grant.package_id,
                package_version=self._grant.package_version,
                package_sha256=self._grant.package_sha256,
                contract_id=self._grant.plugin_spec.identity.plugin_id,
                contract_version=self._grant.plugin_spec.identity.plugin_version,
                pluginspec_sha256=self._grant.pluginspec_sha256,
                provider_binding_sha256=self._grant.provider_binding_sha256,
                request_sha256=input_sha256,
                capability=request.capability if request else None,
                operation=request.operation if request else None,
                provider_binding_id=provider_binding_id,
                decision=decision,
                result_status=status,
                reason_code=reason_code,
                safe_state=safe_state,
                quarantine_signaled=quarantine_signaled,
                violation_count=self._violation_count,
                request_bytes=request_bytes,
                response_bytes=response_bytes,
                duration_ms=duration_ms,
            )
        except Exception:
            # Observability must not weaken enforcement or expose provider data.
            return
