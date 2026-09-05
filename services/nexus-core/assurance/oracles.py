"""Host-owned expectations, independent of the policy being evaluated."""

import json

from .models import OracleDifferenceV01, ScenarioExpectedV01


def compare_observation(expected: ScenarioExpectedV01, actual: dict) -> tuple[OracleDifferenceV01, ...]:
    return tuple(
        OracleDifferenceV01(
            field=field,
            expected=json.dumps(value, sort_keys=True, separators=(",", ":"))[:256],
            actual=json.dumps(actual.get(field), sort_keys=True, separators=(",", ":"))[:256],
        )
        for field, value in expected.model_dump(mode="json").items()
        if value != actual.get(field)
    )
