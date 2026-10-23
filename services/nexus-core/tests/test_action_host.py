import asyncio
import hashlib
from pathlib import Path

import pytest

from action_packages.host import ActionHost, FakeLed, load_action_package


PACKAGE_DIR = Path(__file__).resolve().parents[1] / "reference_packages/focus_light_human"


class Clock:
    def __init__(self):
        self.now = 1_000.0

    def __call__(self):
        return self.now


def _host(source: bytes | None = None, led: FakeLed | None = None):
    spec, human_source, _ = load_action_package(PACKAGE_DIR)
    source = human_source if source is None else source
    clock = Clock()
    led = led or FakeLed()
    host = ActionHost(spec, source, hashlib.sha256(source).hexdigest(), led, clock=clock)
    return host, led, clock


def run(coro):
    return asyncio.run(coro)


def test_start_turns_the_led_on_and_counts_down():
    async def scenario():
        host, led, clock = _host()
        result = await host.dispatch_action("start_focus", {"minutes": 25})
        assert result["state"] == {"active": True, "remaining_s": 1500, "blinks_left": 0}
        assert led.on is True
        assert result["circuit"] == {"kind": "fake", "pin": "GPIO17", "board_pin": 11, "led_on": True}

        clock.now += 1.0
        assert await host.wake_if_due() is True
        assert host.state["remaining_s"] == 1499

    run(scenario())


def test_end_of_focus_blinks_three_times_then_stays_off():
    async def scenario():
        host, led, clock = _host()
        await host.dispatch_action("start_focus", {"minutes": 1})
        clock.now += 60.0
        await host.wake_if_due()
        while host.state["blinks_left"]:
            clock.now += 0.5
            assert await host.wake_if_due() is True
        clock.now += 5.0
        assert await host.wake_if_due() is False
        assert led.history == [True, False, True, False, True, False, True, False]
        assert host.fault is None

    run(scenario())


def test_stop_turns_the_led_off():
    async def scenario():
        host, led, clock = _host()
        await host.dispatch_action("start_focus", {})
        clock.now += 1.0
        result = await host.dispatch_action("stop_focus")
        assert led.on is False
        assert result["state"]["active"] is False

    run(scenario())


def test_rapid_presses_are_rate_limited_by_the_host():
    async def scenario():
        host, led, clock = _host()
        await host.dispatch_action("start_focus", {"minutes": 5})
        clock.now += 0.1
        result = await host.dispatch_action("stop_focus")
        assert result["code"] == "rate-limited"
        assert led.on is True

    run(scenario())


@pytest.mark.parametrize("params", [{"minutes": 0}, {"minutes": 90}, {"minutes": "5"}, {"gpio": 18}])
def test_params_outside_the_contract_never_reach_the_plugin(params):
    async def scenario():
        host, led, _ = _host()
        result = await host.dispatch_action("start_focus", params)
        assert result["code"] == "invalid-params"
        assert led.history == []

    run(scenario())


def test_unknown_action_is_rejected():
    async def scenario():
        host, led, _ = _host()
        assert (await host.dispatch_action("self_destruct"))["code"] == "unknown-action"
        assert led.history == []

    run(scenario())


def test_watchdog_turns_off_a_led_left_on_too_long():
    async def scenario():
        host, led, clock = _host()
        await host.dispatch_action("start_focus", {"minutes": 60})
        clock.now += 3_661.0
        assert await host.check_watchdog() is True
        assert led.on is False
        assert host.fault == "led-on-too-long"

    run(scenario())


def test_unconfirmed_led_faults_and_marks_the_circuit_unknown():
    async def scenario():
        host, led, _ = _host(led=FakeLed(fail=True))
        await host.dispatch_action("start_focus", {})
        assert host.fault == "led-unconfirmed"
        assert host.snapshot()["circuit"]["led_on"] is None

    run(scenario())


BAD_BACKENDS = {
    "capability-denied": b'''
def handle_event(client, event, state):
    client.call("actuator:relay", "set", {"on": True})
    return {"status": "ok", "state": state, "wake_after_ms": None}

def create_plugin():
    return handle_event
''',
    "invalid-arguments": b'''
def handle_event(client, event, state):
    client.call("actuator:led", "set", {"on": True, "pin": 18})
    return {"status": "ok", "state": state, "wake_after_ms": None}

def create_plugin():
    return handle_event
''',
    "invalid-state": b'''
def handle_event(client, event, state):
    client.call("actuator:led", "set", {"on": True})
    return {"status": "ok", "state": {"active": True, "remaining_s": 999999, "blinks_left": 0}, "wake_after_ms": 1000}

def create_plugin():
    return handle_event
''',
    "too-many-requests": b'''
def handle_event(client, event, state):
    count = 0
    while count < 50:
        client.call("actuator:led", "set", {"on": count % 2 == 0})
        count += 1
    return {"status": "ok", "state": state, "wake_after_ms": None}

def create_plugin():
    return handle_event
''',
    "plugin-crashed": b'''
def handle_event(client, event, state):
    client.call("actuator:led", "set", {"on": True})
    raise RuntimeError("boom")

def create_plugin():
    return handle_event
''',
    "package-source-rejected": b'''
import os

def create_plugin():
    return None
''',
    "plugin-timeout": b'''
def handle_event(client, event, state):
    client.call("actuator:led", "set", {"on": True})
    while True:
        pass

def create_plugin():
    return handle_event
''',
}


@pytest.mark.parametrize("expected_fault", sorted(BAD_BACKENDS))
def test_misbehaving_plugin_ends_in_safe_state(expected_fault):
    async def scenario():
        host, led, clock = _host(BAD_BACKENDS[expected_fault])
        await host.dispatch_action("start_focus", {"minutes": 5})
        assert host.fault == expected_fault
        assert led.on is False
        assert host.state == {"active": False, "remaining_s": 0, "blinks_left": 0}

        clock.now += 1.0
        assert (await host.dispatch_action("start_focus"))["code"] == "plugin-faulted"
        reset = await host.reset()
        assert reset["fault"] is None

    run(scenario())


def test_bytes_that_differ_from_the_approved_hash_are_refused():
    spec, source, _ = load_action_package(PACKAGE_DIR)
    with pytest.raises(ValueError):
        ActionHost(spec, source + b"\n", hashlib.sha256(source).hexdigest(), FakeLed())


def test_registry_shutdown_turns_a_lit_led_off():
    """O LED físico fica no último nível quando o Core para; o desligamento apaga."""
    from action_packages.registry import ActionRegistry

    async def scenario():
        host, led, _ = _host()
        sent = []

        async def broadcast(snapshot):
            sent.append(snapshot)

        registry = ActionRegistry({"focus-light": host}, broadcast, {"focus-light": led})
        await host.dispatch_action("start_focus", {"minutes": 25})
        lit = led.history[-1]
        await registry.shutdown()
        return lit, led, host, sent

    lit, led, host, sent = run(scenario())

    assert lit is True
    assert led.history[-1] is False
    assert host.snapshot()["circuit"]["led_on"] is False
    assert sent == []  # o Socket.IO já está fechando: nada é transmitido
