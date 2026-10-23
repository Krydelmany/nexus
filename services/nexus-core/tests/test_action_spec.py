import copy
import json
from pathlib import Path

import pytest

from action_packages import parse_action_spec


SPEC_PATH = (
    Path(__file__).resolve().parents[1]
    / "reference_packages/focus_light_human/plugin-spec.json"
)


def _spec() -> dict:
    return json.loads(SPEC_PATH.read_bytes())


def _parse(value: dict):
    return parse_action_spec(json.dumps(value).encode("utf-8"))


def test_focus_light_spec_is_accepted():
    result = parse_action_spec(SPEC_PATH.read_bytes())

    assert result.status == "ok"
    assert result.spec.identity.plugin_id == "focus-light"
    assert [a.action_id for a in result.spec.exposed_actions] == ["start_focus", "stop_focus"]


def test_hash_ignores_formatting():
    pretty = parse_action_spec(SPEC_PATH.read_bytes())
    compact = _parse(_spec())

    assert pretty.spec_sha256 == compact.spec_sha256


def test_unknown_capability_is_rejected_not_invented():
    spec = _spec()
    spec["capabilities"].append({"capability": "actuator:relay", "operation": "set"})

    result = _parse(spec)

    assert result.status == "error"
    assert [issue.code for issue in result.issues] == ["unknown-capability"]


def test_extra_field_like_a_pin_is_rejected():
    spec = _spec()
    spec["capabilities"][0]["gpio"] = 18

    assert _parse(spec).status == "error"


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("limits", "min_action_interval_ms"), 10),
        (("limits", "max_led_on_ms"), 24 * 60 * 60 * 1000),
        (("limits", "event_timeout_ms"), 60_000),
        (("limits", "min_wake_ms"), 1),
    ],
)
def test_limits_looser_than_the_host_are_rejected(path, value):
    spec = _spec()
    spec[path[0]][path[1]] = value

    assert _parse(spec).status == "error"


def test_safe_state_cannot_turn_the_led_on():
    spec = _spec()
    spec["safe_state"]["arguments"]["on"] = True

    assert _parse(spec).status == "error"


def test_default_outside_range_is_rejected():
    spec = _spec()
    spec["exposed_actions"][0]["params"][0]["default"] = 90

    assert _parse(spec).status == "error"


@pytest.mark.parametrize(
    "mutate",
    [
        lambda s: s["exposed_actions"].append(copy.deepcopy(s["exposed_actions"][0])),
        lambda s: s["ui"]["show_state"].append("unknown_field"),
        lambda s: s["exposed_actions"].clear(),
    ],
    ids=["duplicate-action", "ui-unknown-field", "no-actions"],
)
def test_inconsistent_specs_are_rejected(mutate):
    spec = _spec()
    mutate(spec)

    assert _parse(spec).status == "error"


def test_wrong_schema_version_is_rejected():
    spec = _spec()
    spec["schema_version"] = "0.2.0"

    result = _parse(spec)

    assert [issue.code for issue in result.issues] == ["unsupported-schema-version"]
