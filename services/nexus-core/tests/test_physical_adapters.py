"""Physical DHT22/LED adapters behind the curated boundary.

Hardware is injected as a plain callable, so these tests are fully deterministic and
run in CI without a Raspberry Pi, a sensor or an LED. They assert the physical adapters
produce the **same contract** as the fakes — that parity is what lets the broker,
policies and #19 scenarios run unchanged on fakes and on hardware.
"""

from __future__ import annotations

import asyncio

import pytest

from capability_broker import (
    FakeDht22Adapter,
    FakeLedAdapter,
    PhysicalDht22Adapter,
    PhysicalLedAdapter,
)


def _run(coro):
    return asyncio.run(coro)


def test_dht22_adapter_matches_fake_descriptor_and_envelope():
    physical = PhysicalDht22Adapter(lambda: (23.4, 48.1))
    fake = FakeDht22Adapter()

    # Same logical contract the broker resolves binds on.
    assert physical.descriptor.capability == fake.descriptor.capability == "sensor:dht22"
    assert physical.descriptor.operations == fake.descriptor.operations == ("read",)
    assert physical.descriptor.provider_api_version == fake.descriptor.provider_api_version

    reading = _run(physical.invoke("read", {}))
    assert set(reading) == set(_run(fake.invoke("read", {})))
    assert reading["temperature"] == {"value": 23.4, "unit": "Cel"}
    assert reading["humidity"] == {"value": 48.1, "unit": "%RH"}
    assert isinstance(reading["observed_at_monotonic_ms"], int)
    assert reading["sequence"] == 1


def test_dht22_adapter_increments_sequence_and_reads_through_backend():
    calls = {"n": 0}

    def read():
        calls["n"] += 1
        return (20.0 + calls["n"], 40.0)

    adapter = PhysicalDht22Adapter(read)
    first = _run(adapter.invoke("read", {}))
    second = _run(adapter.invoke("read", {}))

    assert calls["n"] == 2
    assert first["temperature"]["value"] == 21.0
    assert second["temperature"]["value"] == 22.0
    assert first["sequence"] == 1 and second["sequence"] == 2


def test_dht22_adapter_passes_through_non_finite_values():
    # The policy layer — not the adapter — owns NaN/range handling.
    adapter = PhysicalDht22Adapter(lambda: (float("nan"), 50.0))
    reading = _run(adapter.invoke("read", {}))
    assert reading["temperature"]["value"] != reading["temperature"]["value"]  # NaN


@pytest.mark.parametrize("operation,arguments", [("set", {}), ("read", {"x": 1})])
def test_dht22_adapter_rejects_invalid_invocation(operation, arguments):
    adapter = PhysicalDht22Adapter(lambda: (25.0, 50.0))
    with pytest.raises(RuntimeError):
        _run(adapter.invoke(operation, arguments))


def test_led_adapter_matches_fake_descriptor_and_envelope():
    physical = PhysicalLedAdapter(lambda on: True)
    fake = FakeLedAdapter()

    assert physical.descriptor.capability == fake.descriptor.capability == "actuator:led"
    assert physical.descriptor.operations == fake.descriptor.operations == ("set",)

    result = _run(physical.invoke("set", {"on": True}))
    assert result == _run(fake.invoke("set", {"on": True})) == {"on": True, "confirmed": True}


def test_led_adapter_records_commands_and_reports_unconfirmed_write():
    writes: list[bool] = []

    def write(on: bool) -> bool:
        writes.append(on)
        return False  # adapter could not confirm the write

    adapter = PhysicalLedAdapter(write)
    result = _run(adapter.invoke("set", {"on": False}))

    assert writes == [False]
    assert adapter.commands == [False]
    assert result == {"on": False, "confirmed": False}


@pytest.mark.parametrize(
    "arguments",
    [{}, {"on": "yes"}, {"on": True, "extra": 1}],
)
def test_led_adapter_rejects_invalid_arguments(arguments):
    adapter = PhysicalLedAdapter(lambda on: True)
    with pytest.raises(RuntimeError):
        _run(adapter.invoke("set", arguments))


def test_adapters_do_not_import_hardware_libraries_at_module_load():
    import sys

    # None of the optional hardware backends may be required just to import the module.
    for module in ("RPi", "RPi.GPIO", "adafruit_dht", "gpiozero", "board"):
        assert module not in sys.modules
