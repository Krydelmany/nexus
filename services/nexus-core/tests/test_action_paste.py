"""Code a person pastes, the media-light contract, and the one LED shared by every plugin."""

import asyncio
import hashlib
import json

import pytest

from action_packages.candidates import ActionCandidateStore
from action_packages.conformance import CONTRACTS_ROOT, load_suite, run_conformance
from action_packages.host import ActionHost, FakeLed, load_action_package
from action_packages.pasted import check_pasted
from action_packages.registry import REFERENCE_PACKAGES, ActionRegistry
from action_packages.spec import parse_action_spec


# What a person could paste for "LED on while the media is paused, until it plays again".
MEDIA_LIGHT = '''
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

# Off only for "playing": the PC disconnecting would leave the LED on.
FORGETS_NONE = MEDIA_LIGHT.replace('paused = event["status"] == "paused"',
                                   'paused = event["status"] != "playing"')

WITH_IMPORT = "import os\n" + MEDIA_LIGHT


def run(coro):
    return asyncio.run(coro)


def _media_spec():
    parsed = parse_action_spec((CONTRACTS_ROOT / "media-light" / "plugin-spec.json").read_bytes())
    assert parsed.status == "ok", parsed
    return parsed.spec


async def _no_broadcast(_snapshot):
    return None


def _checked(tmp_path, code, plugin_id="media-light"):
    store = ActionCandidateStore(tmp_path)
    run_dir = store.new_run_dir(plugin_id)
    provenance = run(check_pasted(plugin_id, code, run_dir))
    return store, provenance


# ── the media-light contract ────────────────────────────────────────────────


def test_media_light_contract_listens_to_the_media_and_has_no_button():
    spec = _media_spec()

    assert spec.listens_to == ("media",)
    assert spec.exposed_actions == ()
    assert [field.name for field in spec.state_fields] == ["paused"]


def test_media_light_suite_passes_the_example_and_names_what_a_wrong_one_misses():
    spec = _media_spec()
    suite = load_suite("media-light")

    good = run(run_conformance(spec, MEDIA_LIGHT.encode(), suite))
    wrong = run(run_conformance(spec, FORGETS_NONE.encode(), suite))

    assert good["status"] == "passed", good["failures"]
    assert wrong["status"] == "failed"
    failed = {item["scenario_id"] for item in wrong["scenarios"] if item["status"] != "passed"}
    assert failed == {"no-media-turns-led-off", "same-status-twice"}
    assert wrong["failures"][0]["after"] == ["media paused", "media none"]


def test_the_requirement_describes_the_signal_the_plugin_receives():
    text = (CONTRACTS_ROOT / "media-light" / "requirement.md").read_text(encoding="utf-8")

    assert '{"type": "media", "status": <status>}' in text
    assert all(status in text for status in ('"playing"', '"paused"', '"none"'))


# ── pasted code goes through the same gate ──────────────────────────────────


def test_pasted_code_that_passes_waits_for_a_person(tmp_path):
    store, provenance = _checked(tmp_path, MEDIA_LIGHT)

    assert provenance["status"] == "awaiting-human-review"
    assert provenance["author"] == "human"
    assert provenance["provider"] is None
    sha = hashlib.sha256(MEDIA_LIGHT.encode()).hexdigest()
    assert provenance["candidate"]["backend_sha256"] == sha
    summary = store.list()[0]
    assert summary["author"] == "human"
    assert summary["conformance"]["summary"] == {"total": 7, "passed": 7, "failed": 0}
    assert summary["tokens_in"] == 0 and summary["model"] is None
    assert store.detail(provenance["run_id"])["code"] == MEDIA_LIGHT


def test_pasted_code_with_a_forbidden_import_is_never_run(tmp_path):
    store, provenance = _checked(tmp_path, WITH_IMPORT)

    attempt = provenance["attempts"][0]
    assert provenance["status"] == "rejected-checks-failed"
    assert attempt["source_policy"] == "failed"
    assert "blocked-syntax:Import" in attempt["diagnostic"]["source_policy_violations"]
    assert "conformance" not in attempt
    assert provenance["candidate"] is None
    assert store.detail(provenance["run_id"])["attempt_log"][0]["diagnostic"] == attempt["diagnostic"]


def test_pasted_code_that_misses_a_situation_says_which(tmp_path):
    _, provenance = _checked(tmp_path, FORGETS_NONE)

    attempt = provenance["attempts"][0]
    assert provenance["status"] == "rejected-checks-failed"
    assert attempt["source_policy"] == "passed"
    failures = attempt["diagnostic"]["conformance"]["failures"]
    assert failures[0]["scenario_id"] == "no-media-turns-led-off"
    assert failures[0]["differences"][0] == {"field": "led_on", "expected": False, "actual": True}


def test_approving_pasted_code_records_a_human_author(tmp_path):
    store, provenance = _checked(tmp_path, MEDIA_LIGHT)
    sha = provenance["candidate"]["backend_sha256"]

    spec, source, approval = store.approve(provenance["run_id"], sha)

    assert approval["author"] == "human" and approval["model"] is None
    registry = ActionRegistry.from_packages(_no_broadcast, store)
    snapshot = registry.get("media-light").snapshot()
    assert snapshot["origin"]["author"] == "human"
    assert snapshot["origin"]["run_id"] == provenance["run_id"]
    assert snapshot["listens_to"] == ["media"]


def test_unknown_contract_is_refused_before_anything_is_written(tmp_path):
    from action_packages.candidates import CandidateError

    store = ActionCandidateStore(tmp_path)
    with pytest.raises(CandidateError) as error:
        store.new_run_dir("relay-bomb")

    assert error.value.code == "unknown-contract"
    assert not (tmp_path / "candidates").exists()


# ── one LED, one plugin driving it ──────────────────────────────────────────


def _two_plugins(status="paused", store=None, owner=None):
    """Focus light (reference) and media light on the same FakeLed."""
    led = FakeLed()
    focus_spec, focus_source, focus_sha = load_action_package(REFERENCE_PACKAGES[0])
    media_source = MEDIA_LIGHT.encode()
    hosts = {
        "focus-light": ActionHost(focus_spec, focus_source, focus_sha, led),
        "media-light": ActionHost(_media_spec(), media_source, hashlib.sha256(media_source).hexdigest(), led),
    }
    sent = []

    async def broadcast(snapshot):
        sent.append(snapshot)

    registry = ActionRegistry(hosts, broadcast, led, sources={"media": lambda: status},
                              owner=owner, store=store)
    return registry, led, sent


def test_only_the_first_plugin_has_the_led_at_start():
    registry, _, _ = _two_plugins()

    assert registry.owner == "focus-light"
    assert [s["owns_led"] for s in registry.snapshots()] == [True, False]


def test_a_plugin_without_the_led_runs_nothing_and_never_touches_the_pin():
    async def scenario():
        registry, led, _ = _two_plugins()
        await registry.dispatch("focus-light", "start_focus", {"minutes": 5})
        await registry.poll_sources()  # media is paused, but media-light has no LED
        press = await registry.get("media-light").dispatch_event("media", "paused")
        reset = await registry.reset("media-light")
        return led, press, reset

    led, press, reset = run(scenario())

    assert led.history == [True]  # only the focus light wrote the pin
    assert press["code"] == "led-in-use"
    assert reset["state"] == {"paused": False}


def test_activating_turns_the_previous_plugin_off_first_then_applies_the_current_status():
    async def scenario():
        registry, led, sent = _two_plugins(status="paused")
        await registry.poll_sources()
        await registry.dispatch("focus-light", "start_focus", {"minutes": 5})
        before = len(sent)
        snapshot = await registry.activate("media-light")
        pushed = [item["plugin_id"] for item in sent[before:]]
        focus = registry.get("focus-light")
        refused = await registry.dispatch("focus-light", "start_focus", {"minutes": 5})
        return registry, led, pushed, snapshot, focus, refused

    registry, led, pushed, snapshot, focus, refused = run(scenario())

    assert led.history == [True, False, True]  # focus on, focus safe state, media paused
    assert snapshot["owns_led"] is True and snapshot["state"] == {"paused": True}
    assert focus.owns_led is False and focus.state["active"] is False
    assert focus.seconds_until_wake() is None
    assert refused["code"] == "led-in-use"
    assert registry.owner == "media-light"
    assert pushed == ["focus-light", "media-light"]  # both screens learn who has the LED


def test_signals_follow_the_led_to_its_new_owner():
    async def scenario():
        status = {"media": "playing"}
        registry, led, _ = _two_plugins()
        registry._sources = {"media": lambda: status["media"]}
        await registry.poll_sources()
        await registry.activate("media-light")
        status["media"] = "paused"
        await registry.poll_sources()
        await registry.activate("focus-light")
        status["media"] = "playing"
        await registry.poll_sources()
        return led, registry.get("media-light")

    led, media = run(scenario())

    # focus safe state, media starts with "playing", paused, media safe state
    assert led.history == [False, False, True, False]
    assert media.event_seq == 3  # start, paused, release; nothing after it lost the LED


def test_the_choice_survives_a_restart(tmp_path):
    store = ActionCandidateStore(tmp_path)
    registry, _, _ = _two_plugins(store=store)
    run(registry.activate("media-light"))

    assert store.led_owner() == "media-light"
    again, _, _ = _two_plugins(store=store, owner=store.led_owner())
    assert again.owner == "media-light"
    assert json.loads((tmp_path / "led-owner.json").read_text())["plugin_id"] == "media-light"


def test_an_unknown_saved_owner_falls_back_to_the_first_plugin(tmp_path):
    (tmp_path / "led-owner.json").write_text('{"plugin_id": "../escape"}')

    assert ActionCandidateStore(tmp_path).led_owner() is None
    registry, _, _ = _two_plugins(owner="relay-bomb")
    assert registry.owner == "focus-light"


def test_installing_a_new_plugin_does_not_take_the_led():
    async def scenario():
        registry, led, _ = _two_plugins()
        await registry.dispatch("focus-light", "start_focus", {"minutes": 5})
        source = MEDIA_LIGHT.encode()
        snapshot = await registry.install(_media_spec(), source, hashlib.sha256(source).hexdigest(),
                                          {"author": "human"})
        return registry, led, snapshot

    registry, led, snapshot = run(scenario())

    assert snapshot["owns_led"] is False
    assert registry.owner == "focus-light"
    assert led.history == [True]  # the focus light is still on


def test_shutdown_turns_off_only_through_the_owner():
    async def scenario():
        registry, led, _ = _two_plugins()
        await registry.dispatch("focus-light", "start_focus", {"minutes": 5})
        await registry.shutdown()
        return led

    assert run(scenario()).history == [True, False]
