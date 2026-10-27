"""Action packages: plugins a person triggers from a widget (demo track).

Kept apart from ``plugin_contracts`` on purpose. The thermal-guardian contract
is frozen for the B1×B2 experiment; this track reuses the same safety pieces
(source policy, subprocess, broker) without touching its bytes or hashes.
"""

from .spec import (
    ACTION_SPEC_SCHEMA_VERSION,
    ACTION_SPEC_V02_SCHEMA_VERSION,
    ActionSpecV01,
    ActionSpecV02,
    ActionSpecValidationFailure,
    ActionSpecValidationSuccess,
    parse_action_spec,
)

__all__ = [
    "ACTION_SPEC_SCHEMA_VERSION",
    "ACTION_SPEC_V02_SCHEMA_VERSION",
    "ActionSpecV01",
    "ActionSpecV02",
    "ActionSpecValidationFailure",
    "ActionSpecValidationSuccess",
    "parse_action_spec",
]
