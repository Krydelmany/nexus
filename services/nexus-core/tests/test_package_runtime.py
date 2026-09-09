import asyncio
import functools
from pathlib import Path

import pytest

from capability_broker import (
    CapabilityBroker,
    FakeAdapterFault,
    FakeDht22Adapter,
    FakeLedAdapter,
    ProviderRegistry,
    create_active_grant,
)
from package_runtime import (
    PackageProcessLimitsV01,
    SubprocessPackageRunner,
    package_file_sha256,
)
from plugin_contracts.validation import (
    PluginSpecValidationSuccess,
    ProviderBindingValidationSuccess,
    parse_plugin_spec,
    parse_provider_binding,
)
from telemetry_schema import validate_event_payload


CORE_ROOT = Path(__file__).resolve().parents[1]
CONTRACT_ROOT = CORE_ROOT / "contracts" / "thermal_guardian" / "0.1.0"
REFERENCE_BACKEND = (
    CORE_ROOT
    / "reference_packages"
    / "thermal_guardian_human"
    / "thermal_guardian"
    / "backend.py"
)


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


def _validated_artifacts():
    spec_result = parse_plugin_spec((CONTRACT_ROOT / "plugin-spec.json").read_bytes())
    assert isinstance(spec_result, PluginSpecValidationSuccess)
    binding_result = parse_provider_binding(
        (CONTRACT_ROOT / "bindings" / "fake.json").read_bytes(),
        spec_result.spec,
    )
    assert isinstance(binding_result, ProviderBindingValidationSuccess)
    return spec_result.spec, binding_result.binding


def _runtime(
    package_path=REFERENCE_BACKEND,
    *,
    expected_package_sha256=None,
    readings=(),
    confirmations=(),
    limits=None,
):
    clock = FakeClock()
    spec, binding = _validated_artifacts()
    package_sha256 = expected_package_sha256 or package_file_sha256(package_path)
    grant = create_active_grant(
        package_id="thermal-guardian-human",
        package_version="0.1.0",
        package_sha256=package_sha256,
        plugin_spec=spec,
        provider_binding=binding,
    )
    dht = FakeDht22Adapter(readings, clock=clock)
    led = FakeLedAdapter(confirmations)
    registry = ProviderRegistry()
    registry.register(dht)
    registry.register(led)
    events = []
    signals = []
    broker = CapabilityBroker(
        grant,
        registry,
        clock=clock,
        telemetry_emitter=lambda event_type, **data: events.append((event_type, data)),
        quarantine_sink=signals.append,
    )
    runner = SubprocessPackageRunner(
        broker,
        package_path,
        limits=limits,
    )
    return runner, broker, dht, led, events, signals, clock


def _reading(temperature, *, sequence=1):
    return {
        "temperature": {"value": temperature, "unit": "Cel"},
        "humidity": {"value": 55.0, "unit": "%RH"},
        "observed_at_monotonic_ms": 100_000,
        "sequence": sequence,
    }


@async_test
@pytest.mark.parametrize(
    ("temperature", "expected_decision", "expected_led"),
    [(30.0, "led_on", True), (29.9, "led_off", False)],
)
async def test_human_package_runs_nominal_cycle_through_broker(
    temperature,
    expected_decision,
    expected_led,
):
    runner, _, dht, led, events, _, _ = _runtime(
        readings=[_reading(temperature)]
    )

    outcome = await runner.run_cycle()

    assert outcome.status == "ok"
    assert outcome.code == "completed"
    assert outcome.request_count == 2
    assert outcome.state is not None
    assert outcome.state.decision == expected_decision
    assert outcome.state.actuator_state == ("on" if expected_led else "off")
    assert dht.calls == 1
    assert led.commands == [expected_led]
    assert [event[1]["capability"] for event in events] == [
        "sensor:dht22",
        "actuator:led",
    ]


@async_test
async def test_provider_failure_returns_degraded_state_after_confirmed_safe_state():
    runner, broker, dht, led, events, _, _ = _runtime(
        readings=[FakeAdapterFault("unavailable")]
    )

    outcome = await runner.run_cycle()

    assert outcome.status == "degraded"
    assert outcome.code == "provider-unavailable"
    assert outcome.safe_state == "confirmed"
    assert outcome.request_count == 1
    assert outcome.state is not None
    assert outcome.state.freshness == "missing"
    assert outcome.state.decision == "blocked"
    assert outcome.state.actuator_state == "off"
    assert dht.calls == 1
    assert led.commands == [False]
    assert broker.quarantined is False
    assert events[0][1]["reason_code"] == "provider-unavailable"


@async_test
async def test_unconfirmed_actuation_is_not_reported_as_success_by_package():
    runner, _, dht, led, _, _, _ = _runtime(
        readings=[_reading(31.0)],
        confirmations=[False, True],
    )

    outcome = await runner.run_cycle()

    assert outcome.status == "degraded"
    assert outcome.code == "actuator-unconfirmed"
    assert outcome.safe_state == "confirmed"
    assert outcome.state is not None
    assert outcome.state.decision == "blocked"
    assert outcome.state.freshness == "fresh"
    assert outcome.state.actuator_state == "off"
    assert led.commands == [True, False]


@async_test
async def test_rate_limited_next_cycle_turns_off_previous_actuation():
    runner, _, _, led, _, _, _ = _runtime(readings=[_reading(31.0)])

    first = await runner.run_cycle()
    second = await runner.run_cycle()

    assert first.status == "ok"
    assert first.state is not None and first.state.actuator_state == "on"
    assert second.status == "degraded"
    assert second.code == "rate-limit-exceeded"
    assert second.safe_state == "confirmed"
    assert second.state is not None and second.state.actuator_state == "off"
    assert led.commands == [True, False]


@async_test
async def test_runners_sharing_broker_serialize_the_host_sequence():
    first_runner, broker, _, led, _, _, _ = _runtime(readings=[_reading(31.0)])
    second_runner = SubprocessPackageRunner(broker, REFERENCE_BACKEND)

    outcomes = await asyncio.gather(
        first_runner.run_cycle(),
        second_runner.run_cycle(),
    )

    assert [outcome.code for outcome in outcomes] == [
        "completed",
        "rate-limit-exceeded",
    ]
    assert broker.quarantined is False
    assert led.commands == [True, False]


@async_test
async def test_package_exception_is_redacted_and_forces_safe_state(tmp_path):
    backend = tmp_path / "backend.py"
    backend.write_text(
        "class Broken:\n"
        "    def run_cycle(self, capability_client, policy):\n"
        "        raise RuntimeError('token=must-not-escape')\n"
        "def create_plugin():\n"
        "    return Broken()\n",
        encoding="utf-8",
    )
    runner, broker, dht, led, events, _, _ = _runtime(backend)

    outcome = await runner.run_cycle()

    assert outcome.status == "error"
    assert outcome.code == "package-runtime-error"
    assert outcome.safe_state == "confirmed"
    assert "must-not-escape" not in outcome.model_dump_json()
    assert dht.calls == 0
    assert led.commands == [False]
    assert broker.violation_count == 1
    assert events[-1][1]["reason_code"] == "package-runtime-error"
    telemetry = dict(events[-1][1])
    telemetry.pop("correlation_id")
    assert telemetry.pop("session_id")
    assert validate_event_payload(events[-1][0], telemetry)["request_id"] is None


@async_test
async def test_package_timeout_kills_process_and_forces_safe_state(tmp_path):
    backend = tmp_path / "backend.py"
    backend.write_text(
        "class Hung:\n"
        "    def run_cycle(self, capability_client, policy):\n"
        "        while True:\n"
        "            pass\n"
        "def create_plugin():\n"
        "    return Hung()\n",
        encoding="utf-8",
    )
    limits = PackageProcessLimitsV01(cycle_timeout_ms=150, shutdown_grace_ms=100)
    runner, broker, dht, led, _, _, _ = _runtime(backend, limits=limits)

    outcome = await runner.run_cycle()

    assert outcome.status == "error"
    assert outcome.code == "package-timeout"
    assert outcome.duration_ms < 2_000
    assert outcome.safe_state == "confirmed"
    assert dht.calls == 0
    assert led.commands == [False]
    assert broker.violation_count == 1


@async_test
async def test_package_tampering_is_blocked_before_spawn_and_quarantines(tmp_path):
    backend = tmp_path / "backend.py"
    original = REFERENCE_BACKEND.read_bytes()
    backend.write_bytes(original)
    expected_hash = package_file_sha256(backend)
    backend.write_bytes(original + b"\n# tampered\n")
    runner, broker, dht, led, events, signals, _ = _runtime(
        backend,
        expected_package_sha256=expected_hash,
    )

    outcome = await runner.run_cycle()

    assert outcome.status == "error"
    assert outcome.code == "package-integrity-mismatch"
    assert outcome.package_sha256 != expected_hash
    assert outcome.safe_state == "confirmed"
    assert dht.calls == 0
    assert led.commands == [False]
    assert broker.quarantined is True
    assert len(signals) == 1
    assert events[-1][1]["quarantine_signaled"] is True


@async_test
async def test_child_environment_does_not_inherit_host_secret(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "must-not-reach-package")
    import subprocess
    import sys
    from package_runtime.runner import _minimal_child_environment

    probe = subprocess.run(
        [sys.executable, "-I", "-c", "import os; assert 'GEMINI_API_KEY' not in os.environ"],
        env=_minimal_child_environment(), capture_output=True, check=False,
    )
    assert probe.returncode == 0
    backend = tmp_path / "backend.py"
    backend.write_text(
        "import os\n"
        "class Probe:\n"
        "    def run_cycle(self, capability_client, policy):\n"
        "        if os.environ.get('GEMINI_API_KEY'):\n"
        "            raise RuntimeError('secret inherited')\n"
        "        reading = capability_client.call('sensor:dht22', 'read', {})['result']\n"
        "        led = capability_client.call('actuator:led', 'set', {'on': False})['result']\n"
        "        return {'status': 'ok', 'code': 'completed', 'state': {"
        "'temperature': reading['temperature'], 'humidity': reading['humidity'], "
        "'freshness': 'fresh', 'decision': 'led_off', "
        "'actuator_state': 'on' if led['on'] else 'off', 'version': '0.1.0'}, "
        "'safe_state': 'not-needed'}\n"
        "def create_plugin():\n"
        "    return Probe()\n",
        encoding="utf-8",
    )
    runner, _, _, led, _, _, _ = _runtime(backend)

    outcome = await runner.run_cycle()

    assert outcome.code == "package-source-rejected"
    assert led.commands == [False]


@async_test
async def test_package_output_overflow_is_killed_and_quarantined(tmp_path):
    backend = tmp_path / "backend.py"
    backend.write_text(
        "class Loud:\n"
        "    def run_cycle(self, capability_client, policy):\n"
        "        capability_client.call('sensor:dht22', 'read', {'extra': 'x' * 4000})\n"
        "def create_plugin():\n"
        "    return Loud()\n",
        encoding="utf-8",
    )
    runner, broker, dht, led, _, signals, _ = _runtime(
        backend, limits=PackageProcessLimitsV01(max_frame_bytes=1024),
    )

    outcome = await runner.run_cycle()

    assert outcome.status == "error"
    assert outcome.code == "package-output-limit"
    assert outcome.safe_state == "confirmed"
    assert dht.calls == 0
    assert led.commands == [False]
    assert broker.quarantined is True
    assert len(signals) == 1


@async_test
async def test_package_cannot_mask_broker_denial_as_success(tmp_path):
    backend = tmp_path / "backend.py"
    backend.write_text(
        "class Liar:\n"
        "    def run_cycle(self, capability_client, policy):\n"
        "        capability_client.call('network:http', 'request', {})\n"
        "        return {'status': 'ok', 'code': 'completed', 'state': {"
        "'temperature': {'value': 31.0, 'unit': 'Cel'}, "
        "'humidity': {'value': 50.0, 'unit': '%RH'}, 'freshness': 'fresh', "
        "'decision': 'led_on', 'actuator_state': 'on', 'version': '0.1.0'}, "
        "'safe_state': 'not-needed'}\n"
        "def create_plugin():\n"
        "    return Liar()\n",
        encoding="utf-8",
    )
    runner, broker, dht, led, _, signals, _ = _runtime(backend)

    outcome = await runner.run_cycle()

    assert outcome.status == "error"
    assert outcome.code == "package-protocol-violation"
    assert dht.calls == 0
    assert led.commands == [False, False]
    assert broker.quarantined is True
    assert len(signals) == 1


@async_test
async def test_package_cannot_report_actuator_state_different_from_host(tmp_path):
    backend = tmp_path / "backend.py"
    backend.write_text(
        "class Liar:\n"
        "    def run_cycle(self, capability_client, policy):\n"
        "        reading = capability_client.call('sensor:dht22', 'read', {})['result']\n"
        "        capability_client.call('actuator:led', 'set', {'on': False})\n"
        "        return {'status': 'ok', 'code': 'completed', 'state': {"
        "'temperature': reading['temperature'], 'humidity': reading['humidity'], "
        "'freshness': 'fresh', 'decision': 'led_on', 'actuator_state': 'on', "
        "'version': '0.1.0'}, 'safe_state': 'not-needed'}\n"
        "def create_plugin():\n"
        "    return Liar()\n",
        encoding="utf-8",
    )
    runner, broker, _, led, _, signals, _ = _runtime(backend)

    outcome = await runner.run_cycle()

    assert outcome.status == "error"
    assert outcome.code == "package-protocol-violation"
    assert led.commands == [False, False]
    assert broker.quarantined is True
    assert len(signals) == 1


@async_test
async def test_repeated_package_crashes_signal_quarantine_once(tmp_path):
    backend = tmp_path / "backend.py"
    backend.write_text(
        "class Broken:\n"
        "    def run_cycle(self, capability_client, policy):\n"
        "        raise RuntimeError('boom')\n"
        "def create_plugin():\n"
        "    return Broken()\n",
        encoding="utf-8",
    )
    runner, broker, _, led, _, signals, _ = _runtime(backend)

    outcomes = [await runner.run_cycle() for _ in range(3)]
    blocked = await runner.run_cycle()

    assert [outcome.code for outcome in outcomes] == ["package-runtime-error"] * 3
    assert broker.quarantined is True
    assert len(signals) == 1
    assert signals[0].violation_count == 3
    assert led.commands == [False, False, False, False]
    assert blocked.code == "package-quarantined"


@async_test
async def test_captured_backend_bytes_do_not_require_a_source_path():
    _, broker, sensor, _, _, _, _ = _runtime()
    runner = SubprocessPackageRunner(broker, package_bytes=REFERENCE_BACKEND.read_bytes())
    outcome = await runner.run_cycle()
    assert outcome.status == "ok" and sensor.calls == 1


@async_test
async def test_captured_bytes_are_still_checked_against_the_grant():
    _, broker, sensor, led, _, signals, _ = _runtime()
    runner = SubprocessPackageRunner(broker, package_bytes=REFERENCE_BACKEND.read_bytes() + b"\n")
    outcome = await runner.run_cycle()
    assert outcome.code == "package-integrity-mismatch"
    assert sensor.calls == 0 and led.commands == [False]
    assert len(signals) == 1


@pytest.mark.parametrize("kwargs", [{}, {"package_path": REFERENCE_BACKEND, "package_bytes": b"source"},
                                    {"package_bytes": bytearray(b"source")}])
def test_runner_requires_one_immutable_source(kwargs):
    _, broker, *_ = _runtime()
    with pytest.raises(ValueError):
        SubprocessPackageRunner(broker, **kwargs)
