"""Strict host-side models for the package subprocess control channel."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from capability_broker.models import BROKER_PROTOCOL_VERSION, StrictFrozenModel
from plugin_contracts.models import (
    IDENTIFIER_PATTERN,
    SHA256_PATTERN,
    ThermalGuardianState,
)


PACKAGE_CHANNEL_VERSION = "0.1.0"


class PackageGrantContextV01(StrictFrozenModel):
    """Non-secret subset of a host-owned grant that the child needs for requests."""

    broker_protocol_version: Literal["0.1.0"] = BROKER_PROTOCOL_VERSION
    grant_id: str = Field(min_length=36, max_length=36)
    package_id: str = Field(pattern=IDENTIFIER_PATTERN, max_length=128)
    package_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    package_sha256: str = Field(pattern=SHA256_PATTERN)
    contract_id: str = Field(pattern=IDENTIFIER_PATTERN, max_length=128)
    contract_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    pluginspec_sha256: str = Field(pattern=SHA256_PATTERN)
    initial_sequence: int = Field(ge=1)
    temperature_threshold: int
    comparison: Literal["gte"]


class PackageCycleStartV01(StrictFrozenModel):
    schema_version: Literal["0.1.0"] = PACKAGE_CHANNEL_VERSION
    message_type: Literal["cycle.start"] = "cycle.start"
    context: PackageGrantContextV01


class PackageCycleResultFrameV01(StrictFrozenModel):
    schema_version: Literal["0.1.0"] = PACKAGE_CHANNEL_VERSION
    message_type: Literal["cycle.result"]
    status: Literal["ok", "degraded"]
    code: str = Field(pattern=IDENTIFIER_PATTERN, max_length=64)
    state: ThermalGuardianState
    safe_state: Literal["not-needed", "confirmed", "failed"]
    request_count: int = Field(ge=1, le=1_024)

    @model_validator(mode="after")
    def result_fields_are_consistent(self):
        if self.status == "ok":
            if self.code != "completed" or self.state.decision == "blocked":
                raise ValueError("successful cycles require completed, non-blocked state")
            if self.safe_state != "not-needed":
                raise ValueError("successful cycles cannot claim a safe-state transition")
        elif self.state.decision != "blocked" or self.safe_state == "not-needed":
            raise ValueError("degraded cycles require blocked state and a safe-state result")
        return self


class PackageProcessLimitsV01(StrictFrozenModel):
    schema_version: Literal["0.1.0"] = PACKAGE_CHANNEL_VERSION
    cycle_timeout_ms: int = Field(default=5_000, ge=100, le=60_000)
    shutdown_grace_ms: int = Field(default=250, ge=50, le=5_000)
    max_frame_bytes: int = Field(default=65_536, ge=1_024, le=65_536)
    max_output_bytes: int = Field(default=262_144, ge=4_096, le=1_048_576)
    max_frames: int = Field(default=17, ge=2, le=1_025)
    max_package_bytes: int = Field(default=262_144, ge=1_024, le=1_048_576)
    memory_limit_mb: int = Field(default=256, ge=64, le=1_024)


class PackageCycleOutcomeV01(StrictFrozenModel):
    schema_version: Literal["0.1.0"] = PACKAGE_CHANNEL_VERSION
    status: Literal["ok", "degraded", "error"]
    code: str = Field(pattern=IDENTIFIER_PATTERN, max_length=64)
    message: str = Field(min_length=1, max_length=256)
    package_sha256: str = Field(pattern=SHA256_PATTERN)
    state: ThermalGuardianState | None = None
    safe_state: Literal["not-needed", "confirmed", "failed"]
    request_count: int = Field(ge=0, le=1_024)
    duration_ms: int = Field(ge=0)
    output_bytes: int = Field(default=0, ge=0)
    child_cpu_ms: int | None = Field(default=None, ge=0)
    child_peak_memory_bytes: int | None = Field(default=None, ge=0)
    resource_measurement: Literal["unavailable", "sampled-linux-proc"] = "unavailable"

    @model_validator(mode="after")
    def outcome_fields_are_consistent(self):
        if self.status in {"ok", "degraded"} and self.state is None:
            raise ValueError("completed package cycles require state")
        if self.status == "error" and self.state is not None:
            raise ValueError("failed package transport cannot return package state")
        if self.status == "ok" and (
            self.code != "completed" or self.safe_state != "not-needed"
        ):
            raise ValueError("successful package cycles require completed without safe state")
        if self.status == "error" and self.safe_state == "not-needed":
            raise ValueError("failed package cycles must attempt the safe state")
        return self
