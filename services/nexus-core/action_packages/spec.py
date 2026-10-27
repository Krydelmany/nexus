"""ActionSpec: the contract of a plugin triggered by widget buttons.

The spec says what the plugin may do (capabilities), which buttons it offers
(exposed actions), what state it keeps and which limits the host enforces. The
physical pin is never here: the host binds ``actuator:led`` to its own GPIO.

v0.2 adds ``listens_to``: host signals that also wake the plugin, such as the
media widget being paused. v0.1 specs keep their bytes and hashes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import Field, ValidationError, field_validator, model_validator

from plugin_contracts.canonical import CanonicalizationError, canonical_bytes, canonical_sha256
from plugin_contracts.models import (
    IDENTIFIER_PATTERN,
    CanonicalHash,
    ContractIssue,
    StrictFrozenModel,
)
from plugin_contracts.validation import _issue, _parse_json_object, _validation_issues


ACTION_SPEC_SCHEMA_VERSION = "action-spec/0.1.0"
ACTION_SPEC_V02_SCHEMA_VERSION = "action-spec/0.2.0"

# Capabilities this host knows how to broker. A spec asking for anything else
# is rejected instead of inventing a new capability.
KNOWN_CAPABILITIES: frozenset[tuple[str, str]] = frozenset({
    ("actuator:led", "set"),
})

# Signals the host can deliver, with every status each one may carry. The
# plugin gets only the sources its spec lists, and only the status: never the
# track title or the artist. A source name is also the event ``type`` the
# plugin receives, so it must never be "action" or "wake".
EVENT_SOURCES: dict[str, tuple[str, ...]] = {
    "media": ("playing", "paused", "none"),
}

# Host ceilings. A spec may be stricter, never looser.
MIN_ACTION_INTERVAL_FLOOR_MS = 200
MAX_LED_ON_CEILING_MS = 4 * 60 * 60 * 1000
MAX_EVENT_TIMEOUT_MS = 5_000
MIN_WAKE_FLOOR_MS = 250
MAX_WAKE_CEILING_MS = 60_000
MAX_INTEGER_PARAM = 86_400

NAME_PATTERN = r"^[a-z][a-z0-9_]{0,31}$"
Name = Annotated[str, Field(pattern=NAME_PATTERN)]
Label = Annotated[str, Field(min_length=1, max_length=40)]


def _array_as_tuple(value):
    # Strict mode only accepts tuples; JSON documents carry arrays.
    if not isinstance(value, list):
        raise ValueError("value must be an array")
    return tuple(value)


class Identity(StrictFrozenModel):
    plugin_id: str = Field(pattern=IDENTIFIER_PATTERN, max_length=64)
    plugin_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    title: Label


class Backend(StrictFrozenModel):
    runtime: Literal["python"]
    entrypoint: Literal["plugin.backend:create_plugin"]


class CapabilityUse(StrictFrozenModel):
    capability: str = Field(pattern=IDENTIFIER_PATTERN, max_length=64)
    operation: str = Field(pattern=IDENTIFIER_PATTERN, max_length=64)


class IntegerParam(StrictFrozenModel):
    name: Name
    type: Literal["integer"]
    min: int = Field(ge=0, le=MAX_INTEGER_PARAM)
    max: int = Field(ge=0, le=MAX_INTEGER_PARAM)
    default: int

    @model_validator(mode="after")
    def default_inside_range(self):
        if self.min > self.max:
            raise ValueError("min must not exceed max")
        if not self.min <= self.default <= self.max:
            raise ValueError("default must be inside min..max")
        return self


class BooleanParam(StrictFrozenModel):
    name: Name
    type: Literal["boolean"]
    default: bool


ActionParam = Annotated[IntegerParam | BooleanParam, Field(discriminator="type")]


class ExposedAction(StrictFrozenModel):
    action_id: Name
    label: Label
    params: tuple[ActionParam, ...] = Field(max_length=4)

    _params_from_array = field_validator("params", mode="before")(_array_as_tuple)

    @model_validator(mode="after")
    def param_names_unique(self):
        names = [param.name for param in self.params]
        if len(names) != len(set(names)):
            raise ValueError("param names must be unique")
        return self


class IntegerField(StrictFrozenModel):
    name: Name
    type: Literal["integer"]
    min: int = Field(ge=0, le=MAX_INTEGER_PARAM)
    max: int = Field(ge=0, le=MAX_INTEGER_PARAM)

    @model_validator(mode="after")
    def range_increases(self):
        if self.min > self.max:
            raise ValueError("min must not exceed max")
        return self


class BooleanField(StrictFrozenModel):
    name: Name
    type: Literal["boolean"]


StateField = Annotated[IntegerField | BooleanField, Field(discriminator="type")]


class Limits(StrictFrozenModel):
    min_action_interval_ms: int = Field(ge=MIN_ACTION_INTERVAL_FLOOR_MS)
    max_led_on_ms: int = Field(gt=0, le=MAX_LED_ON_CEILING_MS)
    event_timeout_ms: int = Field(gt=0, le=MAX_EVENT_TIMEOUT_MS)
    min_wake_ms: int = Field(ge=MIN_WAKE_FLOOR_MS)
    max_wake_ms: int = Field(le=MAX_WAKE_CEILING_MS)

    @model_validator(mode="after")
    def wake_range_increases(self):
        if self.min_wake_ms > self.max_wake_ms:
            raise ValueError("min_wake_ms must not exceed max_wake_ms")
        return self


class LedOffArguments(StrictFrozenModel):
    on: Literal[False]


class SafeState(StrictFrozenModel):
    capability: Literal["actuator:led"]
    operation: Literal["set"]
    arguments: LedOffArguments


class Ui(StrictFrozenModel):
    widget: Literal["action-panel"]
    show_state: tuple[Name, ...] = Field(max_length=4)

    _show_state_from_array = field_validator("show_state", mode="before")(_array_as_tuple)


class ActionSpecV01(StrictFrozenModel):
    schema_version: Literal["action-spec/0.1.0"]
    identity: Identity
    backend: Backend
    capabilities: tuple[CapabilityUse, ...] = Field(min_length=1, max_length=4)
    exposed_actions: tuple[ExposedAction, ...] = Field(min_length=1, max_length=4)
    state_fields: tuple[StateField, ...] = Field(max_length=8)
    limits: Limits
    safe_state: SafeState
    ui: Ui

    _arrays_as_tuples = field_validator(
        "capabilities", "exposed_actions", "state_fields", mode="before"
    )(_array_as_tuple)

    @model_validator(mode="after")
    def names_are_unique_and_referenced(self):
        pairs = [(use.capability, use.operation) for use in self.capabilities]
        if len(pairs) != len(set(pairs)):
            raise ValueError("capabilities must be unique")
        action_ids = [action.action_id for action in self.exposed_actions]
        if len(action_ids) != len(set(action_ids)):
            raise ValueError("action ids must be unique")
        field_names = [field.name for field in self.state_fields]
        if len(field_names) != len(set(field_names)):
            raise ValueError("state field names must be unique")
        if any(name not in field_names for name in self.ui.show_state):
            raise ValueError("ui.show_state must name declared state fields")
        if (self.safe_state.capability, self.safe_state.operation) not in pairs:
            raise ValueError("safe_state must use a declared capability")
        return self

    def event_sources(self) -> tuple[str, ...]:
        return ()


class ActionSpecV02(ActionSpecV01):
    schema_version: Literal["action-spec/0.2.0"]
    # A plugin that only reacts to a signal ("LED on while the media is paused")
    # needs no button.
    exposed_actions: tuple[ExposedAction, ...] = Field(max_length=4)
    listens_to: tuple[Name, ...] = Field(max_length=4)

    _listens_to_from_array = field_validator("listens_to", mode="before")(_array_as_tuple)

    @model_validator(mode="after")
    def has_an_input(self):
        if len(self.listens_to) != len(set(self.listens_to)):
            raise ValueError("listens_to must be unique")
        if not self.exposed_actions and not self.listens_to:
            raise ValueError("a plugin needs at least one exposed action or one source in listens_to")
        return self

    def event_sources(self) -> tuple[str, ...]:
        return self.listens_to


SPEC_MODELS: dict[str, type[ActionSpecV01]] = {
    ACTION_SPEC_SCHEMA_VERSION: ActionSpecV01,
    ACTION_SPEC_V02_SCHEMA_VERSION: ActionSpecV02,
}


@dataclass(frozen=True)
class ActionSpecValidationSuccess:
    status: Literal["ok"]
    spec: ActionSpecV01
    input_sha256: str
    spec_sha256: CanonicalHash
    canonical: bytes


@dataclass(frozen=True)
class ActionSpecValidationFailure:
    status: Literal["error"]
    input_sha256: str
    issues: tuple[ContractIssue, ...]


ActionSpecValidationResult = ActionSpecValidationSuccess | ActionSpecValidationFailure


def _host_issues(spec: ActionSpecV01) -> tuple[ContractIssue, ...]:
    issues = []
    for index, use in enumerate(spec.capabilities):
        if (use.capability, use.operation) not in KNOWN_CAPABILITIES:
            issues.append(_issue(
                "unknown-capability",
                "this host has no curated adapter for the requested capability",
                f"/capabilities/{index}",
            ))
    for index, source in enumerate(spec.event_sources()):
        if source not in EVENT_SOURCES:
            issues.append(_issue(
                "unknown-event-source",
                "this host has no signal with that name",
                f"/listens_to/{index}",
            ))
    return tuple(issues)


def parse_action_spec(raw: bytes) -> ActionSpecValidationResult:
    value, input_hash, parse_issues = _parse_json_object(raw, root_name="ActionSpec")
    if parse_issues:
        return ActionSpecValidationFailure("error", input_hash, parse_issues)
    assert value is not None
    version = value.get("schema_version")
    model = SPEC_MODELS.get(version) if isinstance(version, str) else None
    if model is None:
        return ActionSpecValidationFailure("error", input_hash, (
            _issue(
                "unsupported-schema-version",
                f"supported ActionSpec schema versions are {', '.join(SPEC_MODELS)}",
                "/schema_version",
            ),
        ))
    try:
        spec = model.model_validate(value, strict=True)
        canonical = canonical_bytes(spec)
    except ValidationError as exc:
        return ActionSpecValidationFailure("error", input_hash, _validation_issues(exc))
    except CanonicalizationError as exc:
        return ActionSpecValidationFailure(
            "error", input_hash, (_issue("canonicalization-error", str(exc)),)
        )
    host_issues = _host_issues(spec)
    if host_issues:
        return ActionSpecValidationFailure("error", input_hash, host_issues)
    return ActionSpecValidationSuccess(
        "ok", spec, input_hash, canonical_sha256(spec), canonical
    )
