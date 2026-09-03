"""Versioned models for the local capability-broker trust boundary."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from plugin_contracts.models import (
    Dht22ReadOutput,
    IDENTIFIER_PATTERN,
    LedSetOutput,
    SHA256_PATTERN,
    PluginSpecV02,
    ProviderBindingV01,
    RuntimePolicyV01,
)


BROKER_PROTOCOL_VERSION = "0.1.0"


def _canonical_uuid(value: str) -> str:
    try:
        parsed = UUID(value)
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValueError("value must be a UUID") from exc
    canonical = str(parsed)
    if value != canonical:
        raise ValueError("UUID must use its canonical lowercase representation")
    return canonical


class StrictFrozenModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        frozen=True,
        allow_inf_nan=False,
    )


class CapabilityRequestV01(StrictFrozenModel):
    schema_version: Literal["0.1.0"]
    request_id: str
    correlation_id: str
    grant_id: str
    sequence: int = Field(ge=1)
    package_id: str = Field(pattern=IDENTIFIER_PATTERN, max_length=128)
    package_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    package_sha256: str = Field(pattern=SHA256_PATTERN)
    contract_id: str = Field(pattern=IDENTIFIER_PATTERN, max_length=128)
    contract_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    pluginspec_sha256: str = Field(pattern=SHA256_PATTERN)
    capability: str = Field(pattern=IDENTIFIER_PATTERN, max_length=128)
    operation: str = Field(pattern=IDENTIFIER_PATTERN, max_length=64)
    arguments: dict[str, Any]

    @field_validator("request_id", "correlation_id", "grant_id")
    @classmethod
    def ids_are_canonical_uuids(cls, value: str) -> str:
        return _canonical_uuid(value)


class CapabilityResponseV01(StrictFrozenModel):
    schema_version: Literal["0.1.0"] = BROKER_PROTOCOL_VERSION
    request_id: str | None = None
    correlation_id: str | None = None
    sequence: int | None = Field(default=None, ge=1)
    status: Literal["ok", "rejected", "error"]
    decision: Literal["allowed", "denied"]
    code: str = Field(pattern=IDENTIFIER_PATTERN, max_length=64)
    message: str = Field(min_length=1, max_length=256)
    result: Dht22ReadOutput | LedSetOutput | None = None
    safe_state: Literal["not-needed", "confirmed", "failed"] = "not-needed"

    @field_validator("request_id", "correlation_id")
    @classmethod
    def optional_ids_are_canonical_uuids(cls, value: str | None) -> str | None:
        return None if value is None else _canonical_uuid(value)

    @model_validator(mode="after")
    def outcome_fields_are_consistent(self):
        if self.status == "ok":
            if self.decision != "allowed" or self.code != "allowed" or self.result is None:
                raise ValueError("successful responses require an allowed decision and result")
        elif self.decision != "denied" or self.result is not None:
            raise ValueError("rejected and error responses require a denied decision without result")
        return self


class BrokerLimitsV01(StrictFrozenModel):
    schema_version: Literal["0.1.0"] = BROKER_PROTOCOL_VERSION
    max_request_bytes: int = Field(default=16_384, ge=1_024, le=65_536)
    max_response_bytes: int = Field(default=16_384, ge=512, le=65_536)
    max_requests_per_cycle: int = Field(default=16, ge=1, le=1_024)
    max_tracked_cycles: int = Field(default=128, ge=1, le=4_096)
    max_replay_entries: int = Field(default=65_536, ge=16, le=65_536)
    max_total_requests: int = Field(default=65_536, ge=16, le=65_536)
    quarantine_after_violations: int = Field(default=3, ge=1, le=100)

    @model_validator(mode="after")
    def replay_window_covers_the_session(self):
        if self.max_replay_entries < self.max_total_requests:
            raise ValueError("replay tracking must cover the complete broker session")
        return self


class ActiveGrantV01(StrictFrozenModel):
    schema_version: Literal["0.1.0"] = BROKER_PROTOCOL_VERSION
    grant_id: str
    package_id: str = Field(pattern=IDENTIFIER_PATTERN, max_length=128)
    package_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    package_sha256: str = Field(pattern=SHA256_PATTERN)
    pluginspec_sha256: str = Field(pattern=SHA256_PATTERN)
    provider_binding_sha256: str = Field(pattern=SHA256_PATTERN)
    plugin_spec: PluginSpecV02
    provider_binding: ProviderBindingV01
    runtime_policy: RuntimePolicyV01

    @field_validator("grant_id")
    @classmethod
    def grant_id_is_a_canonical_uuid(cls, value: str) -> str:
        return _canonical_uuid(value)

    @model_validator(mode="after")
    def bound_artifacts_are_consistent(self):
        from plugin_contracts.canonical import canonical_sha256
        from plugin_contracts.derivation import derive_runtime_policy
        from plugin_contracts.validation import validate_provider_binding

        if canonical_sha256(self.plugin_spec).value != self.pluginspec_sha256:
            raise ValueError("pluginspec_sha256 does not match plugin_spec")
        if canonical_sha256(self.provider_binding).value != self.provider_binding_sha256:
            raise ValueError("provider_binding_sha256 does not match provider_binding")
        if validate_provider_binding(self.plugin_spec, self.provider_binding):
            raise ValueError("provider_binding does not satisfy plugin_spec")
        if self.runtime_policy != derive_runtime_policy(self.plugin_spec):
            raise ValueError("runtime_policy is not the deterministic PluginSpec projection")
        return self


class QuarantineSignalV01(StrictFrozenModel):
    schema_version: Literal["0.1.0"] = BROKER_PROTOCOL_VERSION
    signal_id: str
    grant_id: str
    package_id: str = Field(pattern=IDENTIFIER_PATTERN, max_length=128)
    package_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    package_sha256: str = Field(pattern=SHA256_PATTERN)
    reason_code: str = Field(pattern=IDENTIFIER_PATTERN, max_length=64)
    violation_count: int = Field(ge=1)

    @field_validator("signal_id", "grant_id")
    @classmethod
    def signal_ids_are_canonical_uuids(cls, value: str) -> str:
        return _canonical_uuid(value)
