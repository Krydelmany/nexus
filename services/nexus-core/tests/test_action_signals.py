"""Host signals (ActionSpec v0.2): the media widget wakes a plugin, and the LED flash limit."""

import asyncio
import copy
import hashlib
import json
from pathlib import Path

import pytest

import action_routes
from action_packages import ActionSpecV01, ActionSpecV02, parse_action_spec
from action_packages.conformance import run_conformance
from action_packages.host import ActionHost, FakeLed, load_action_package
from action_packages.registry import ActionRegistry
from agent_link import OFFLINE_MEDIA_TITLE
from plugins.media_control.plugin import IDLE_TITLE


FOCUS_LIGHT = Path(__file__).resolve().parents[1] / "reference_packages/focus_light_human"

MEDIA_LIGHT_SPEC = {
    "schema_version": "action-spec/0.2.0",
    "identity": {"plugin_id": "media-light", "plugin_version": "0.1.0", "title": "Luz da mídia"},
    "backend": {"runtime": "python", "entrypoint": "plugin.backend:create_plugin"},
    "capabilities": [{"capability": "actuator:led", "operation": "set"}],
    "exposed_actions": [],
    "listens_to": ["media"],
    "state_fields": [{"name": "paused", "type": "boolean"}],
    "limits": {
        "min_action_interval_ms": 500,
        "max_led_on_ms": 14_400_000,
        "event_timeout_ms": 2000,
        "min_wake_ms": 500,
        "max_wake_ms": 1000,
    },
    "safe_state": {"capability": "actuator:led", "operation": "set", "arguments": {"on": False}},
    "ui": {"widget": "action-panel", "show_state": ["paused"]},
}

# "LED on while the media is paused, until it plays again."
MEDIA_LIGHT = b'''
def handle_event(client, event, state):
    if event["type"] != "media":
        return {"status": "error", "message": "unexpected event"}
    paused = event["status"] == "paused"
    response = client.call("actuator:led", "set", {"on": paused})
    if response.get("status") != "ok":
        return {"status": "error", "message": "led did not confirm"}
    return {"status": "ok", "state": {"paused": paused}, "wake_after_ms": None}


def create_plugin():
    return handle_event
'''


class Clock:
    def __init__(self):
        self.now = 1_000.0

    def __call__(self):
        return self.now


def run(coro):
    return asyncio.run(coro)


def _parse(value: dict):
    return parse_action_spec(json.dumps(value).encode("utf-8"))


def _media_spec() -> ActionSpecV02:
    parsed = _parse(MEDIA_LIGHT_SPEC)
    assert parsed.status == "ok", parsed
    return parsed.spec


def _media_host(source: bytes = MEDIA_LIGHT, led: FakeLed | None = None):
    clock = Clock()
    led = led or FakeLed()
    host = ActionHost(_media_spec(), source, hashlib.sha256(source).hexdigest(), led, clock=clock)
    return host, led, clock


def _focus_host():
    spec, source, sha256 = load_action_package(FOCUS_LIGHT)
    return ActionHost(spec, source, sha256, FakeLed(), clock=Clock())


# ── contract ────────────────────────────────────────────────────────────────


def test_v02_spec_may_listen_to_media_without_buttons():
    spec = _media_spec()

    assert isinstance(spec, ActionSpecV02)
    assert spec.event_sources() == ("media",)


def test_v01_spec_keeps_its_shape_and_listens_to_nothing():
    parsed = parse_action_spec((FOCUS_LIGHT / "plugin-spec.json").read_bytes())

    assert type(parsed.spec) is ActionSpecV01
    assert parsed.spec.event_sources() == ()
    assert b"listens_to" not in parsed.canonical


def test_unknown_signal_is_rejected_not_invented():
    spec = copy.deepcopy(MEDIA_LIGHT_SPEC)
    spec["listens_to"] = ["camera"]

    result = _parse(spec)

    assert [(issue.code, issue.json_pointer) for issue in result.issues] == [("unknown-event-source", "/listens_to/0")]


@pytest.mark.parametrize(
    "mutate",
    [
        lambda spec: spec.update(listens_to=[]),
        lambda spec: spec.update(listens_to=["media", "media"]),
        lambda spec: spec.pop("listens_to"),
    ],
)
def test_v02_needs_one_input_and_no_repeated_signal(mutate):
    spec = copy.deepcopy(MEDIA_LIGHT_SPEC)
    mutate(spec)

    assert _parse(spec).status == "error"


def test_a_schema_version_that_is_not_text_is_refused_cleanly():
    spec = copy.deepcopy(MEDIA_LIGHT_SPEC)
    spec["schema_version"] = ["action-spec/0.2.0"]

    assert [issue.code for issue in _parse(spec).issues] == ["unsupported-schema-version"]


def test_v01_cannot_listen_to_signals():
    spec = json.loads((FOCUS_LIGHT / "plugin-spec.json").read_bytes())
    spec["listens_to"] = ["media"]

    assert _parse(spec).status == "error"


# ── host ────────────────────────────────────────────────────────────────────


def test_paused_media_turns_the_led_on_until_it_plays_again():
    async def scenario():
        host, led, _ = _media_host()
        paused = await host.dispatch_event("media", "paused")
        assert paused["state"] == {"paused": True}
        assert led.on is True
        assert paused["trace"][0] == {"step": "trigger", "kind": "media", "detail": "paused"}

        await host.dispatch_event("media", "playing")
        assert led.on is False
        await host.dispatch_event("media", "paused")
        await host.dispatch_event("media", "none")
        assert led.history == [True, False, True, False]
        assert host.fault is None

    run(scenario())


def test_the_plugin_receives_only_the_status():
    async def scenario():
        host, _, _ = _media_host()
        seen = []

        async def exchange(event):
            seen.append(event)
            return {"status": "ok", "state": {"paused": False}, "wake_after_ms": None}

        host._exchange = exchange
        await host.dispatch_event("media", "paused")
        return seen

    assert run(scenario()) == [{"type": "media", "status": "paused"}]


def test_signals_outside_the_contract_never_reach_the_plugin():
    async def scenario():
        host, led, _ = _media_host()
        invalid = await host.dispatch_event("media", "rewinding")
        not_listening = await _focus_host().dispatch_event("media", "paused")
        return invalid, not_listening, led

    invalid, not_listening, led = run(scenario())

    assert invalid["code"] == "invalid-status"
    assert not_listening["code"] == "unknown-source"
    assert led.history == []


def test_a_led_flashing_faster_than_three_times_a_second_is_stopped():
    """Fixed host rule: no spec or code can make the LED strobe."""
    strobe = b'''
def handle_event(client, event, state):
    client.call("actuator:led", "set", {"on": True})
    client.call("actuator:led", "set", {"on": False})
    client.call("actuator:led", "set", {"on": True})
    client.call("actuator:led", "set", {"on": False})
    return {"status": "ok", "state": state, "wake_after_ms": None}


def create_plugin():
    return handle_event
'''

    async def scenario():
        host, led, clock = _media_host(strobe)
        await host.dispatch_event("media", "paused")
        assert host.fault is None  # 4 changes in a second are allowed
        clock.now += 0.5
        await host.dispatch_event("media", "playing")
        return host, led

    host, led = run(scenario())

    assert host.fault == "led-flashing-too-fast"
    assert led.history == [True, False, True, False, True, False, False]
    assert led.on is False


def test_focus_light_blinking_stays_under_the_flash_limit():
    async def scenario():
        spec, source, sha256 = load_action_package(FOCUS_LIGHT)
        clock = Clock()
        host = ActionHost(spec, source, sha256, FakeLed(), clock=clock)
        await host.dispatch_action("start_focus", {"minutes": 1})
        clock.now += 60.0
        await host.wake_if_due()
        while host.state["blinks_left"]:
            clock.now += 0.5
            await host.wake_if_due()
        return host

    assert run(scenario()).fault is None


# ── registry ────────────────────────────────────────────────────────────────


def _registry(status: dict, *hosts: tuple[str, ActionHost], led=None):
    sent = []

    async def broadcast(snapshot):
        sent.append(snapshot)

    def read():
        if isinstance(status["media"], Exception):
            raise status["media"]
        return status["media"]

    # Passing the LED keeps a new version on the same FakeLed (never a real pin).
    registry = ActionRegistry(dict(hosts), broadcast, led, sources={"media": read})
    return registry, sent


def test_registry_hands_each_media_change_to_listening_plugins_only():
    async def scenario():
        media_host, led, _ = _media_host()
        focus = _focus_host()
        status = {"media": "playing"}
        registry, sent = _registry(status, ("media-light", media_host), ("focus-light", focus))

        await registry.poll_sources()  # first reading is delivered
        await registry.poll_sources()  # unchanged: nothing new
        status["media"] = "paused"
        await registry.poll_sources()
        return led, focus, sent

    led, focus, sent = run(scenario())

    assert led.history == [False, True]
    assert focus.event_seq == 0
    assert [snapshot["plugin_id"] for snapshot in sent] == ["media-light", "media-light"]


def test_a_new_version_and_a_reset_start_from_the_current_status():
    async def scenario():
        host, led, _ = _media_host()
        status = {"media": "paused"}
        registry, _ = _registry(status, ("media-light", host), led=led)
        await registry.poll_sources()
        assert led.on is True

        installed = await registry.install(_media_spec(), MEDIA_LIGHT, hashlib.sha256(MEDIA_LIGHT).hexdigest())
        assert installed["state"] == {"paused": True}

        new_host = registry.get("media-light")
        new_host.fault = "plugin-crashed"
        status["media"] = "playing"
        await registry.poll_sources()
        assert new_host.event_seq == 1  # a stopped plugin keeps its fault trace
        reset = await registry.reset("media-light")
        return reset

    reset = run(scenario())

    assert reset["fault"] is None
    assert reset["state"] == {"paused": False}


def test_a_broken_reader_does_not_stop_the_registry():
    async def scenario():
        host, led, _ = _media_host()
        registry, _ = _registry({"media": RuntimeError("layout went away")}, ("media-light", host))
        await registry.poll_sources()
        return led

    assert run(scenario()).history == []


# ── media status from the screen ────────────────────────────────────────────


def _layout(**media):
    return {"widgets": [{"id": "clock-1", "type": "clock"}, {"id": "media_player_main", "type": "media_player", **media}]}


@pytest.mark.parametrize(
    ("layout", "expected"),
    [
        (None, "none"),
        ({"widgets": [{"id": "clock-1", "type": "clock"}]}, "none"),
        (_layout(title=IDLE_TITLE, playing=False), "none"),
        (_layout(title=OFFLINE_MEDIA_TITLE, playing=False), "none"),
        (_layout(title="Song", playing=True), "playing"),
        (_layout(title="Song", playing=False), "paused"),
    ],
)
def test_media_status_reads_only_play_state_from_the_widget(layout, expected):
    assert action_routes.media_status(layout) == expected


# ── conformance ─────────────────────────────────────────────────────────────


SUITE = {
    "suite_version": "media-light-conformance/test",
    "scenarios": [
        {
            "scenario_id": "pause-lights-play-clears",
            "steps": [
                {"signal": "media", "status": "paused"},
                {"expect": {"led_on": True, "state": {"paused": True}}},
                {"signal": "media", "status": "playing"},
                {"expect": {"led_on": False, "state": {"paused": False}}},
            ],
        },
        {
            "scenario_id": "pc-disconnected-turns-off",
            "steps": [
                {"signal": "media", "status": "paused"},
                {"advance_ms": 1000},
                {"signal": "media", "status": "none"},
                {"expect": {"led_on": False}},
            ],
        },
    ],
}


def test_conformance_suites_can_send_media_signals():
    result = run(run_conformance(_media_spec(), MEDIA_LIGHT, SUITE))

    assert result["status"] == "passed"
    assert result["summary"] == {"total": 2, "passed": 2, "failed": 0}


def test_conformance_failure_names_the_signals_that_led_there():
    lit_when_no_media = MEDIA_LIGHT.replace(b'event["status"] == "paused"', b'event["status"] != "playing"')

    result = run(run_conformance(_media_spec(), lit_when_no_media, SUITE))

    assert result["status"] == "failed"
    failure = result["failures"][0]
    assert failure["scenario_id"] == "pc-disconnected-turns-off"
    assert failure["after"] == ["media paused", "advance 1000 ms", "media none"]
    assert failure["differences"] == [{"field": "led_on", "expected": False, "actual": True}]
