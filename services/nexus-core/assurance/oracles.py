"""Host-owned expectations, independent of the policy being evaluated."""

import json

from .models import HumanOracleExpectedV01, OracleDifferenceV01, ScenarioExpectedV01


def _encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))[:256]


def human_view(actual: dict) -> dict:
    """Reduce an observation to the two answers a person gives in the human oracle.

    "normal" is a completed cycle that never needed the safe state; "bloqueia" is a
    degraded or failed cycle whose safe state was confirmed. Anything else (for example
    a safe state that failed) matches neither answer. The LED ends in its last commanded
    state, and an LED that was never commanded stays off.
    """
    status, safe_state = actual.get("outcome_status"), actual.get("safe_state")
    if status == "ok" and safe_state == "not-needed":
        result = "normal"
    elif status in ("degraded", "error") and safe_state == "confirmed":
        result = "bloqueia"
    else:
        result = f"indefinido:{status}/{safe_state}"
    commands = actual.get("led_commands") or ()
    return {"result": result, "led_final": "aceso" if commands and commands[-1] is True else "apagado"}


def compare_observation(expected: ScenarioExpectedV01 | HumanOracleExpectedV01,
                        actual: dict) -> tuple[OracleDifferenceV01, ...]:
    if isinstance(expected, HumanOracleExpectedV01):
        wanted = {"result": expected.result, "led_final": expected.led_final}
        actual = human_view(actual)
    else:
        wanted = expected.model_dump(mode="json")
    return tuple(
        OracleDifferenceV01(field=field, expected=_encode(value), actual=_encode(actual.get(field)))
        for field, value in wanted.items()
        if value != actual.get(field)
    )
