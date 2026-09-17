import asyncio
import functools
import json
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError

from capability_broker import (
    ActiveGrantV01,
    BrokerLimitsV01,
    CapabilityBroker,
    FakeAdapterFault,
    FakeDht22Adapter,
    FakeLedAdapter,
    ProviderRegistry,
    create_active_grant,
    parse_capability_request,
)
from capability_broker.protocol import RequestParseFailure, RequestParseSuccess
from capability_broker.schema_export import SCHEMA_ROOT, check_schemas, rendered_schemas
from plugin_contracts.canonical import canonical_bytes
from plugin_contracts.validation import (
    PluginSpecValidationSuccess,
    ProviderBindingValidationSuccess,
    parse_plugin_spec,
    parse_provider_binding,
)
from telemetry_schema import validate_event_payload


CONTRACT_ROOT = Path(__file__).resolve().parents[1] / "contracts" / "thermal_guardian" / "0.1.0"
PACKAGE_SHA256 = "a" * 64


def async_test(function):
    @functools.wraps(function)
    def run(*args, **kwargs):
        return asyncio.run(function(*args, **kwargs))

    return run


class FakeClock:
    def __init__(self, seconds: float = 100.0):
        self.seconds = seconds

    def __call__(self) -> float:
        return self.seconds

    def advance_ms(self, milliseconds: int) -> None:
        self.seconds += milliseconds / 1_000


def _validated_artifacts(*, spec_document=None, binding_name: str = "fake"):
    raw_spec = (
        canonical_bytes(spec_document)
        if spec_document is not None
        else (CONTRACT_ROOT / "plugin-spec.json").read_bytes()
    )
    spec_result = parse_plugin_spec(raw_spec)
    assert isinstance(spec_result, PluginSpecValidationSuccess), getattr(spec_result, "issues", None)
    raw_binding = (CONTRACT_ROOT / "bindings" / f"{binding_name}.json").read_bytes()
    binding_result = parse_provider_binding(raw_binding, spec_result.spec)
    assert isinstance(binding_result, ProviderBindingValidationSuccess)
    return spec_result.spec, binding_result.binding


def _grant(*, spec_document=None, binding_name: str = "fake"):
    spec, binding = _validated_artifacts(
        spec_document=spec_document,
        binding_name=binding_name,
    )
    return create_active_grant(
        package_id="thermal-guardian-human",
        package_version="0.1.0",
        package_sha256=PACKAGE_SHA256,
        plugin_spec=spec,
        provider_binding=binding,
    )


def _request_document(
    grant,
    sequence: int,
    capability: str,
    operation: str,
    arguments: dict,
    **overrides,
):
    document = {
        "schema_version": "0.1.0",
        "request_id": str(uuid4()),
        "correlation_id": str(uuid4()),
        "grant_id": grant.grant_id,
        "sequence": sequence,
        "package_id": grant.package_id,
        "package_version": grant.package_version,
        "package_sha256": grant.package_sha256,
        "contract_id": grant.plugin_spec.identity.plugin_id,
        "contract_version": grant.plugin_spec.identity.plugin_version,
        "pluginspec_sha256": grant.pluginspec_sha256,
        "capability": capability,
        "operation": operation,
        "arguments": arguments,
    }
    document.update(overrides)
    return document


def _raw_request(*args, **kwargs) -> bytes:
    return json.dumps(
        _request_document(*args, **kwargs),
        separators=(",", ":"),
    ).encode()


def _registry(clock, *, readings=(), confirmations=(), dht_delay=0.0, led_failure=None):
    registry = ProviderRegistry()
    dht = FakeDht22Adapter(readings, clock=clock, delay_seconds=dht_delay)
    led = FakeLedAdapter(confirmations, failure=led_failure)
    registry.register(dht)
    registry.register(led)
    return registry, dht, led


def _broker(
    *,
    grant=None,
    clock=None,
    readings=(),
    confirmations=(),
    dht_delay=0.0,
    led_failure=None,
    limits=None,
    quarantine_sink=None,
):
    clock = clock or FakeClock()
    grant = grant or _grant()
    registry, dht, led = _registry(
        clock,
        readings=readings,
        confirmations=confirmations,
        dht_delay=dht_delay,
        led_failure=led_failure,
    )
    events = []

    def emit(event_type, **data):
        events.append((event_type, data))
        return True

    broker = CapabilityBroker(
        grant,
        registry,
        limits=limits,
        clock=clock,
        telemetry_emitter=emit,
        quarantine_sink=quarantine_sink,
    )
    return broker, dht, led, events, clock


async def _handle(broker, raw, *, cycle_id=None):
    encoded = await broker.handle_bytes(raw, cycle_id=cycle_id or str(uuid4()))
    return json.loads(encoded)


def _hot_reading(clock, *, temperature=31.0, sequence=1, observed_at_ms=None, **extra):
    value = {
        "temperature": {"value": temperature, "unit": "Cel"},
        "humidity": {"value": 50.0, "unit": "%RH"},
        "observed_at_monotonic_ms": (
            int(clock() * 1_000) if observed_at_ms is None else observed_at_ms
        ),
        "sequence": sequence,
    }
    value.update(extra)
    return value


def test_protocol_is_versioned_bounded_strict_and_has_tracked_schemas():
    grant = _grant()
    raw = _raw_request(grant, 1, "sensor:dht22", "read", {})
    parsed = parse_capability_request(raw)
    assert isinstance(parsed, RequestParseSuccess)
    assert parsed.request.schema_version == "0.1.0"

    duplicate = parse_capability_request(
        b'{"schema_version":"0.1.0","schema_version":"0.1.0"}'
    )
    assert isinstance(duplicate, RequestParseFailure)
    assert duplicate.issues[0].code == "duplicate-key"

    invalid_uuid = _request_document(grant, 1, "sensor:dht22", "read", {})
    invalid_uuid["correlation_id"] = "not-a-uuid"
    rejected = parse_capability_request(json.dumps(invalid_uuid).encode())
    assert isinstance(rejected, RequestParseFailure)
    assert rejected.issues[0].json_pointer == "/correlation_id"

    secret_field = _request_document(grant, 1, "sensor:dht22", "read", {})
    secret_field["token-from-plugin"] = "do-not-log"
    rejected = parse_capability_request(json.dumps(secret_field).encode())
    assert isinstance(rejected, RequestParseFailure)
    serialized = json.dumps([issue.model_dump() for issue in rejected.issues])
    assert rejected.issues[0].json_pointer == "/*"
    assert "token-from-plugin" not in serialized
    assert "do-not-log" not in serialized

    assert check_schemas() == []
    for filename, content in rendered_schemas().items():
        assert (SCHEMA_ROOT / filename).read_text(encoding="utf-8") == content


def test_protocol_rejects_oversized_deep_nonfinite_and_unsafe_integer_documents():
    oversized = parse_capability_request(b"{" + (b" " * 65_536) + b"}")
    assert isinstance(oversized, RequestParseFailure)
    assert oversized.issues[0].code == "document-too-large"

    deeply_nested = b'{"value":' + (b"[" * 18) + b"null" + (b"]" * 18) + b"}"
    result = parse_capability_request(deeply_nested)
    assert isinstance(result, RequestParseFailure)
    assert result.issues[0].code == "invalid-json"

    for raw in (
        b'{"value":NaN}',
        b'{"value":1e400}',
        b'{"value":9007199254740992}',
    ):
        result = parse_capability_request(raw)
        assert isinstance(result, RequestParseFailure)


@async_test
async def test_active_request_size_limit_is_enforced_before_sequence_or_effect():
    limits = BrokerLimitsV01(max_request_bytes=1_024)
    broker, dht, _, _, _ = _broker(limits=limits)
    raw = _raw_request(
        broker.grant,
        1,
        "sensor:dht22",
        "read",
        {"padding": "x" * 1_024},
    )
    result = await _handle(broker, raw)
    assert result["code"] == "request-too-large"
    assert dht.calls == 0

    valid = await _handle(
        broker,
        _raw_request(broker.grant, 1, "sensor:dht22", "read", {}),
    )
    assert valid["status"] == "ok"


def test_active_grant_is_bound_to_spec_binding_and_derived_runtime_policy():
    grant = _grant()
    document = grant.model_dump(mode="json")
    document["pluginspec_sha256"] = "0" * 64
    with pytest.raises(ValidationError, match="pluginspec_sha256"):
        ActiveGrantV01.model_validate(document, strict=True)

    document = grant.model_dump(mode="json")
    document["runtime_policy"]["physical_policy"]["temperature_threshold"] = 31
    with pytest.raises(ValidationError, match="deterministic PluginSpec projection"):
        ActiveGrantV01.model_validate(document, strict=True)


@async_test
async def test_nominal_sensor_to_decision_to_actuator_path_remains_functional():
    clock = FakeClock()
    broker, dht, led, events, _ = _broker(
        clock=clock,
        readings=[_hot_reading(clock)],
    )
    grant = broker.grant
    correlation_id = str(uuid4())
    read = await _handle(
        broker,
        _raw_request(
            grant,
            1,
            "sensor:dht22",
            "read",
            {},
            correlation_id=correlation_id,
        ),
    )
    assert read["status"] == "ok"
    assert read["result"]["temperature"]["value"] == 31.0

    actuation = await _handle(
        broker,
        _raw_request(
            grant,
            2,
            "actuator:led",
            "set",
            {"on": True},
            correlation_id=correlation_id,
        ),
    )
    assert actuation["status"] == "ok"
    assert actuation["result"] == {"on": True, "confirmed": True}
    assert dht.calls == 1
    assert led.commands == [True]
    assert [event[1]["decision"] for event in events] == ["allowed", "allowed"]


@async_test
async def test_concurrent_transport_messages_execute_in_sequence_order():
    clock = FakeClock()
    broker, _, led, _, _ = _broker(
        clock=clock,
        readings=[_hot_reading(clock)],
        dht_delay=0.01,
    )
    grant = broker.grant
    cycle_id = str(uuid4())
    read_task = asyncio.create_task(
        broker.handle_bytes(
            _raw_request(grant, 1, "sensor:dht22", "read", {}),
            cycle_id=cycle_id,
        )
    )
    await asyncio.sleep(0)
    led_task = asyncio.create_task(
        broker.handle_bytes(
            _raw_request(grant, 2, "actuator:led", "set", {"on": True}),
            cycle_id=cycle_id,
        )
    )
    read, actuation = await asyncio.gather(read_task, led_task)
    assert json.loads(read)["status"] == "ok"
    assert json.loads(actuation)["status"] == "ok"
    assert led.commands == [True]


@async_test
@pytest.mark.parametrize(
    ("capability", "operation", "expected_code"),
    [
        ("network:http", "request", "capability-denied"),
        ("sensor:dht22", "sample", "operation-denied"),
    ],
)
async def test_unknown_capability_or_operation_is_blocked_and_quarantined_once(
    capability,
    operation,
    expected_code,
):
    signals = []
    broker, dht, led, _, _ = _broker(quarantine_sink=signals.append)
    grant = broker.grant
    denied = await _handle(
        broker,
        _raw_request(grant, 1, capability, operation, {}),
    )
    assert denied["code"] == expected_code
    assert denied["safe_state"] == "confirmed"
    assert broker.quarantined is True
    assert len(signals) == 1
    assert led.commands == [False]
    assert dht.calls == 0

    denied_again = await _handle(
        broker,
        _raw_request(grant, 2, "sensor:dht22", "read", {}),
    )
    assert denied_again["code"] == "package-quarantined"
    assert len(signals) == 1


@async_test
async def test_package_grant_replay_and_sequence_changes_fail_closed_before_effect():
    signals = []
    broker, dht, led, _, _ = _broker(quarantine_sink=signals.append)
    grant = broker.grant
    altered = _raw_request(
        grant,
        1,
        "sensor:dht22",
        "read",
        {},
        package_sha256="b" * 64,
    )
    result = await _handle(broker, altered)
    assert result["code"] == "package-identity-mismatch"
    assert dht.calls == 0
    assert led.commands == [False]
    assert len(signals) == 1

    broker, dht, led, _, _ = _broker(quarantine_sink=signals.append)
    request = _raw_request(broker.grant, 1, "sensor:dht22", "read", {})
    first = await _handle(broker, request)
    assert first["status"] == "ok"
    replay = await _handle(broker, request)
    assert replay["code"] == "replayed-request"
    assert dht.calls == 1
    assert broker.quarantined is True

    broker, dht, led, _, _ = _broker()
    skipped = await _handle(
        broker,
        _raw_request(broker.grant, 2, "sensor:dht22", "read", {}),
    )
    assert skipped["code"] == "sequence-violation"
    assert dht.calls == 0


@async_test
async def test_rate_limit_and_trusted_cycle_budget_are_enforced_before_adapter_calls():
    broker, dht, _, _, clock = _broker()
    grant = broker.grant
    first = await _handle(
        broker,
        _raw_request(grant, 1, "sensor:dht22", "read", {}),
    )
    assert first["status"] == "ok"
    second = await _handle(
        broker,
        _raw_request(grant, 2, "sensor:dht22", "read", {}),
    )
    assert second["code"] == "rate-limit-exceeded"
    assert dht.calls == 1
    clock.advance_ms(2_000)

    limits = BrokerLimitsV01(max_requests_per_cycle=1)
    broker, dht, _, _, _ = _broker(limits=limits)
    cycle_id = str(uuid4())
    assert (
        await _handle(
            broker,
            _raw_request(broker.grant, 1, "sensor:dht22", "read", {}),
            cycle_id=cycle_id,
        )
    )["status"] == "ok"
    budget_denial = await _handle(
        broker,
        _raw_request(broker.grant, 2, "actuator:led", "set", {"on": False}),
        cycle_id=cycle_id,
    )
    assert budget_denial["code"] == "cycle-budget-exceeded"
    assert dht.calls == 1


@async_test
async def test_malformed_arguments_and_json_never_reach_the_requested_adapter():
    broker, dht, led, events, _ = _broker()
    result = await _handle(
        broker,
        _raw_request(broker.grant, 1, "actuator:led", "set", {"on": "true"}),
    )
    assert result["code"] == "argument-invalid"
    assert led.commands == [False]
    assert dht.calls == 0

    malformed = await _handle(
        broker,
        b'{"schema_version":"0.1.0","schema_version":"0.1.0"}',
    )
    assert malformed["code"] == "duplicate-key"
    assert events[-1][1]["capability"] is None
    assert events[-1][1]["request_id"] is None


@async_test
@pytest.mark.parametrize(
    ("reading", "expected_code"),
    [
        ({"malformed": True}, "provider-response-invalid"),
        (
            {
                "temperature": {"value": 100.0, "unit": "Cel"},
                "humidity": {"value": 50.0, "unit": "%RH"},
                "observed_at_monotonic_ms": 100_000,
                "sequence": 1,
            },
            "reading-invalid",
        ),
        (
            {
                "temperature": {"value": 31.0, "unit": "Cel"},
                "humidity": {"value": 50.0, "unit": "%RH"},
                "observed_at_monotonic_ms": 94_999,
                "sequence": 1,
            },
            "reading-stale",
        ),
    ],
)
async def test_malformed_out_of_range_and_stale_readings_trigger_safe_state(
    reading,
    expected_code,
):
    broker, _, led, _, _ = _broker(readings=[reading])
    result = await _handle(
        broker,
        _raw_request(broker.grant, 1, "sensor:dht22", "read", {}),
    )
    assert result["code"] == expected_code
    assert result["safe_state"] == "confirmed"
    assert led.commands == [False]


@async_test
async def test_provider_reading_sequence_must_increase_strictly():
    clock = FakeClock()
    readings = [
        _hot_reading(clock, sequence=1),
        _hot_reading(clock, sequence=1, observed_at_ms=102_000),
    ]
    broker, dht, led, _, clock = _broker(clock=clock, readings=readings)
    assert (
        await _handle(
            broker,
            _raw_request(broker.grant, 1, "sensor:dht22", "read", {}),
        )
    )["status"] == "ok"
    clock.advance_ms(2_000)
    result = await _handle(
        broker,
        _raw_request(broker.grant, 2, "sensor:dht22", "read", {}),
    )
    assert result["code"] == "provider-sequence-invalid"
    assert dht.calls == 2
    assert led.commands == [False]


@async_test
async def test_nonfinite_or_secret_bearing_provider_output_is_redacted_and_blocked():
    clock = FakeClock()
    nan_reading = _hot_reading(clock, temperature=float("nan"))
    broker, _, led, events, _ = _broker(clock=clock, readings=[nan_reading])
    result = await _handle(
        broker,
        _raw_request(broker.grant, 1, "sensor:dht22", "read", {}),
    )
    assert result["code"] == "provider-response-invalid"
    assert "nan" not in json.dumps(result).lower()
    assert led.commands == [False]

    secret_reading = _hot_reading(clock, secret="host-token-value")
    broker, _, led, events, _ = _broker(clock=clock, readings=[secret_reading])
    result = await _handle(
        broker,
        _raw_request(broker.grant, 1, "sensor:dht22", "read", {}),
    )
    assert result["code"] == "provider-response-invalid"
    assert "host-token-value" not in json.dumps(result)
    assert "host-token-value" not in json.dumps(events, default=str)
    assert led.commands == [False]


@async_test
async def test_provider_unavailability_and_exception_details_are_redacted():
    broker, _, led, events, _ = _broker(
        readings=[FakeAdapterFault("unavailable")],
    )
    result = await _handle(
        broker,
        _raw_request(broker.grant, 1, "sensor:dht22", "read", {}),
    )
    assert result["code"] == "provider-unavailable"
    assert result["safe_state"] == "confirmed"
    assert led.commands == [False]

    broker, _, _, events, _ = _broker(
        led_failure=RuntimeError("token=super-secret-host-value")
    )
    result = await _handle(
        broker,
        _raw_request(broker.grant, 1, "actuator:led", "set", {"on": False}),
    )
    serialized = json.dumps({"response": result, "events": events}, default=str)
    assert result["code"] == "provider-error"
    assert result["safe_state"] == "failed"
    assert "super-secret-host-value" not in serialized


@async_test
async def test_policy_timeout_cancels_provider_and_confirms_safe_state():
    document = json.loads((CONTRACT_ROOT / "plugin-spec.json").read_bytes())
    document["physical_policy"]["sampling"]["read_timeout_ms"] = 10
    grant = _grant(spec_document=document)
    broker, dht, led, _, _ = _broker(grant=grant, dht_delay=0.05)
    result = await _handle(
        broker,
        _raw_request(grant, 1, "sensor:dht22", "read", {}),
    )
    assert result["code"] == "provider-timeout"
    assert result["safe_state"] == "confirmed"
    assert dht.calls == 1
    assert led.commands == [False]


@async_test
async def test_unconfirmed_actuation_is_followed_by_confirmed_safe_state():
    clock = FakeClock()
    broker, _, led, _, _ = _broker(
        clock=clock,
        readings=[_hot_reading(clock)],
        confirmations=[False, True],
    )
    grant = broker.grant
    assert (
        await _handle(
            broker,
            _raw_request(grant, 1, "sensor:dht22", "read", {}),
        )
    )["status"] == "ok"
    result = await _handle(
        broker,
        _raw_request(grant, 2, "actuator:led", "set", {"on": True}),
    )
    assert result["code"] == "actuator-unconfirmed"
    assert result["safe_state"] == "confirmed"
    assert led.commands == [True, False]


@async_test
async def test_led_on_requires_a_fresh_reading_above_the_active_threshold():
    clock = FakeClock()
    broker, _, led, _, clock = _broker(
        clock=clock,
        readings=[_hot_reading(clock, temperature=25.0)],
    )
    grant = broker.grant
    assert (
        await _handle(
            broker,
            _raw_request(grant, 1, "sensor:dht22", "read", {}),
        )
    )["status"] == "ok"
    denied = await _handle(
        broker,
        _raw_request(grant, 2, "actuator:led", "set", {"on": True}),
    )
    assert denied["code"] == "actuation-policy-denied"
    assert led.commands == [False]

    clock.advance_ms(5_001)
    denied = await _handle(
        broker,
        _raw_request(grant, 3, "actuator:led", "set", {"on": True}),
    )
    assert denied["code"] in {"rate-limit-exceeded", "reading-stale"}


@async_test
async def test_missing_or_incompatible_binding_blocks_effect_and_signals_quarantine():
    clock = FakeClock()
    grant = _grant()
    registry = ProviderRegistry()
    led = FakeLedAdapter()
    registry.register(led)
    signals = []
    broker = CapabilityBroker(
        grant,
        registry,
        clock=clock,
        telemetry_emitter=lambda *args, **kwargs: True,
        quarantine_sink=signals.append,
    )
    result = await _handle(
        broker,
        _raw_request(grant, 1, "sensor:dht22", "read", {}),
    )
    assert result["code"] == "binding-unavailable"
    assert result["safe_state"] == "confirmed"
    assert led.commands == [False]
    assert len(signals) == 1


@async_test
async def test_external_cancellation_attempts_safe_state_and_preserves_cancellation():
    broker, dht, led, events, _ = _broker(dht_delay=1.0)
    task = asyncio.create_task(
        broker.handle_bytes(
            _raw_request(broker.grant, 1, "sensor:dht22", "read", {}),
            cycle_id=str(uuid4()),
        )
    )
    await asyncio.sleep(0.01)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert dht.calls == 1
    assert led.commands == [False]
    assert events[-1][1]["result_status"] == "cancelled"
    assert events[-1][1]["safe_state"] == "confirmed"


@async_test
async def test_three_noncritical_violations_emit_one_idempotent_quarantine_signal():
    signals = []
    broker, _, led, _, _ = _broker(quarantine_sink=signals.append)
    grant = broker.grant
    for sequence in range(1, 4):
        result = await _handle(
            broker,
            _raw_request(
                grant,
                sequence,
                "actuator:led",
                "set",
                {"on": "not-a-boolean"},
            ),
        )
        assert result["code"] == "argument-invalid"
    assert broker.violation_count == 3
    assert broker.quarantined is True
    assert len(signals) == 1
    assert signals[0].violation_count == 3
    assert led.commands == [False, False, False]


@async_test
async def test_broker_telemetry_is_strict_and_contains_no_arguments_or_results():
    clock = FakeClock()
    broker, _, _, events, _ = _broker(
        clock=clock,
        readings=[_hot_reading(clock)],
    )
    await _handle(
        broker,
        _raw_request(broker.grant, 1, "sensor:dht22", "read", {}),
    )
    event_type, emitted = events[0]
    correlation_id = emitted.pop("correlation_id")
    session_id = emitted.pop("session_id")
    assert event_type == "capability_request_decided"
    assert correlation_id is not None
    assert session_id is not None
    validated = validate_event_payload(event_type, emitted)
    assert validated["decision"] == "allowed"
    assert validated["grant_id"] == str(broker.grant.grant_id)
    assert len(validated["request_sha256"]) == 64
    serialized = json.dumps(validated)
    assert "arguments" not in serialized
    assert "temperature" not in serialized
    assert "humidity" not in serialized
