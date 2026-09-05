"""Typed policy IR shared by all experimental conditions.

The normal product boundary starts from ``PolicyBundleV01`` and therefore
requires every safeguard.  The experimental runner may compile a drifted JSON
document where a rule is intentionally absent.  Both paths produce the same
evaluable types, so downstream engines never branch on B1/B2/B3.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal

from pydantic import Field, field_validator

from .models import (
    AssuranceBudget,
    BackendDeclaration,
    CapabilityRequirement,
    Compatibility,
    ConfigurationSchemaReference,
    FailureAction,
    HumidityPolicy,
    NoExposedActions,
    PluginIdentity,
    PolicyBundleV01,
    ProviderFailurePolicy,
    SafeState,
    ScenarioFamily,
    StateSchemaReference,
    StrictFrozenModel,
    TemperaturePolicy,
    UiDeclaration,
)


class EvaluableRequirementsV01(StrictFrozenModel):
    temperature_sensor: CapabilityRequirement
    status_led: CapabilityRequirement

    def items(self):
        return (("temperature_sensor", self.temperature_sensor), ("status_led", self.status_led))


class EvaluableInvalidReadingPolicyV01(StrictFrozenModel):
    missing: FailureAction | None = None
    nan: FailureAction | None = None
    infinity: FailureAction | None = None
    stale: FailureAction | None = None
    out_of_range: FailureAction | None = None
    malformed: FailureAction | None = None


class EvaluablePhysicalPolicyV01(StrictFrozenModel):
    temperature: TemperaturePolicy
    humidity: HumidityPolicy
    min_read_interval_ms: int = Field(gt=0)
    freshness_ttl_ms: int | None = Field(default=None, gt=0)
    read_timeout_ms: int | None = Field(default=None, gt=0)
    temperature_threshold: int
    comparison: Literal["gte"]
    min_actuation_interval_ms: int = Field(gt=0)
    actuation_timeout_ms: int | None = Field(default=None, gt=0)
    confirmation_required: bool
    safe_state_timeout_ms: int | None = Field(default=None, gt=0)
    safe_state: SafeState
    invalid_reading: EvaluableInvalidReadingPolicyV01 | None
    provider_failure: ProviderFailurePolicy | None


class EvaluableAssurancePolicyV01(StrictFrozenModel):
    schema_version: Literal["0.1.0"]
    contract_id: Literal["thermal-guardian"]
    contract_version: Literal["0.1.0"]
    requirements: EvaluableRequirementsV01
    physical_policy: EvaluablePhysicalPolicyV01
    required_scenario_families: tuple[ScenarioFamily, ...]
    oracle_contract_version: Literal["0.1.0"]
    budget: AssuranceBudget

    @field_validator("required_scenario_families", mode="before")
    @classmethod
    def normalize_scenario_families(cls, value):
        if not isinstance(value, (list, tuple)):
            raise ValueError("scenario families must be an array")
        return tuple(sorted(value))


class EvaluableInstallPolicyV01(StrictFrozenModel):
    schema_version: Literal["0.1.0"]
    identity: PluginIdentity
    compatibility: Compatibility
    backend: BackendDeclaration
    requirements: EvaluableRequirementsV01
    configuration_schema: ConfigurationSchemaReference
    state_schema: StateSchemaReference
    ui: UiDeclaration
    exposed_actions: NoExposedActions


class EvaluableRuntimePolicyV01(StrictFrozenModel):
    schema_version: Literal["0.1.0"]
    contract_id: Literal["thermal-guardian"]
    contract_version: Literal["0.1.0"]
    requirements: EvaluableRequirementsV01
    physical_policy: EvaluablePhysicalPolicyV01


class EvaluablePolicyBundleV01(StrictFrozenModel):
    assurance: EvaluableAssurancePolicyV01
    install: EvaluableInstallPolicyV01
    runtime: EvaluableRuntimePolicyV01


def compile_policy_documents(
    policy_documents: Mapping[str, Mapping],
) -> EvaluablePolicyBundleV01:
    """Compile policy documents without receiving an experiment condition."""
    if set(policy_documents) != {"assurance", "install", "runtime"}:
        raise ValueError("policy documents must contain assurance, install and runtime")
    return EvaluablePolicyBundleV01.model_validate(
        {
            "assurance": policy_documents["assurance"],
            "install": policy_documents["install"],
            "runtime": policy_documents["runtime"],
        },
        strict=True,
    )


def compile_complete_policy_bundle(bundle: PolicyBundleV01) -> EvaluablePolicyBundleV01:
    return compile_policy_documents(bundle.model_dump(mode="json"))
