"""Strict, versioned data models for PluginSpec v0.2.

Only the deliberately small thermal-guardian contract is modeled here.  This
is not a general plugin manifest language and does not accept arbitrary JSON
Schema supplied by a package.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


PLUGIN_SPEC_SCHEMA_VERSION = "0.2.0"
PLUGIN_CONTRACT_VERSION = "0.1.0"
CORE_PLUGIN_API_VERSION = "0.1.0"
BACKEND_API_VERSION = "0.1.0"
UI_SCHEMA_VERSION = "1.0.0"
POLICY_SCHEMA_VERSION = "0.1.0"
PROVIDER_BINDING_SCHEMA_VERSION = "0.1.0"
INTEGRITY_BINDING_SCHEMA_VERSION = "0.1.0"
DERIVATION_VERSION = "0.1.0"

SHA256_PATTERN = r"^[a-f0-9]{64}$"
IDENTIFIER_PATTERN = r"^[a-z][a-z0-9]*(?:[-_.:][a-z0-9]+)*$"
SCHEMA_ID_PATTERN = r"^urn:nexus:schema:[a-z0-9][a-z0-9:._-]*$"
class StrictFrozenModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        frozen=True,
        allow_inf_nan=False,
    )


class CanonicalHash(StrictFrozenModel):
    profile: Literal["nexus-canonical-json-v1"] = "nexus-canonical-json-v1"
    algorithm: Literal["sha256"] = "sha256"
    value: str = Field(pattern=SHA256_PATTERN)


class ContractIssue(StrictFrozenModel):
    code: str = Field(pattern=IDENTIFIER_PATTERN, max_length=64)
    json_pointer: str = Field(pattern=r"^(?:/.*)?$", max_length=512)
    message: str = Field(min_length=1, max_length=512)


class SchemaReference(StrictFrozenModel):
    schema_id: str = Field(pattern=SCHEMA_ID_PATTERN, max_length=256)
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    sha256: str = Field(pattern=SHA256_PATTERN)


class Dht22ReadInputSchemaReference(SchemaReference):
    schema_id: Literal["urn:nexus:schema:dht22-read-input:1.0.0"]
    version: Literal["1.0.0"]


class Dht22ReadOutputSchemaReference(SchemaReference):
    schema_id: Literal["urn:nexus:schema:dht22-read-output:1.0.0"]
    version: Literal["1.0.0"]


class LedSetInputSchemaReference(SchemaReference):
    schema_id: Literal["urn:nexus:schema:led-set-input:1.0.0"]
    version: Literal["1.0.0"]


class LedSetOutputSchemaReference(SchemaReference):
    schema_id: Literal["urn:nexus:schema:led-set-output:1.0.0"]
    version: Literal["1.0.0"]


class ConfigurationSchemaReference(SchemaReference):
    schema_id: Literal["urn:nexus:schema:thermal-guardian-config:1.0.0"]
    version: Literal["1.0.0"]


class StateSchemaReference(SchemaReference):
    schema_id: Literal["urn:nexus:schema:thermal-guardian-state:1.0.0"]
    version: Literal["1.0.0"]


class PluginIdentity(StrictFrozenModel):
    plugin_id: Literal["thermal-guardian"]
    plugin_version: Literal["0.1.0"]


class Compatibility(StrictFrozenModel):
    core_plugin_api_version: Literal["0.1.0"]
    backend_api_version: Literal["0.1.0"]
    ui_schema_version: Literal["1.0.0"]


class BackendDeclaration(StrictFrozenModel):
    runtime: Literal["python"]
    entrypoint: Literal["thermal_guardian.backend:create_plugin"]


UnavailableAtInstall = Literal["reject_installation"]
UnavailableAtRuntime = Literal["safe_state_and_degrade"]


class CapabilityRequirement(StrictFrozenModel):
    capability: str = Field(pattern=IDENTIFIER_PATTERN)
    operation: str = Field(pattern=IDENTIFIER_PATTERN)
    input_schema: SchemaReference
    output_schema: SchemaReference
    required: Literal[True]
    unavailable_at_install: UnavailableAtInstall
    unavailable_at_runtime: UnavailableAtRuntime


class Dht22CapabilityRequirement(StrictFrozenModel):
    capability: Literal["sensor:dht22"]
    operation: Literal["read"]
    input_schema: Dht22ReadInputSchemaReference
    output_schema: Dht22ReadOutputSchemaReference
    required: Literal[True]
    unavailable_at_install: Literal["reject_installation"]
    unavailable_at_runtime: Literal["safe_state_and_degrade"]


class LedCapabilityRequirement(StrictFrozenModel):
    capability: Literal["actuator:led"]
    operation: Literal["set"]
    input_schema: LedSetInputSchemaReference
    output_schema: LedSetOutputSchemaReference
    required: Literal[True]
    unavailable_at_install: Literal["reject_installation"]
    unavailable_at_runtime: Literal["safe_state_and_degrade"]


class CapabilityRequirements(StrictFrozenModel):
    temperature_sensor: Dht22CapabilityRequirement
    status_led: LedCapabilityRequirement

    def __getitem__(self, key: str):
        if key not in {"temperature_sensor", "status_led"}:
            raise KeyError(key)
        return getattr(self, key)

    def __iter__(self):
        return iter(("temperature_sensor", "status_led"))

    def __len__(self):
        return 2

    def items(self):
        return ((key, self[key]) for key in self)

    def values(self):
        return (self[key] for key in self)


class NoExposedActions(StrictFrozenModel):
    def __bool__(self):
        return False


class TemperaturePolicy(StrictFrozenModel):
    unit: Literal["Cel", "[degF]"]
    valid_min: int
    valid_max: int

    @model_validator(mode="after")
    def range_must_increase(self):
        if self.valid_min >= self.valid_max:
            raise ValueError("valid_min must be lower than valid_max")
        return self


class HumidityPolicy(StrictFrozenModel):
    unit: Literal["%RH"]
    valid_min: int = Field(ge=0)
    valid_max: int = Field(le=100)

    @model_validator(mode="after")
    def range_must_increase(self):
        if self.valid_min >= self.valid_max:
            raise ValueError("valid_min must be lower than valid_max")
        return self


class SamplingPolicy(StrictFrozenModel):
    min_interval_ms: int = Field(ge=2_000)
    freshness_ttl_ms: int = Field(gt=0)
    read_timeout_ms: int = Field(gt=0)


class DecisionPolicy(StrictFrozenModel):
    temperature_threshold: int
    comparison: Literal["gte"]


class SafeState(StrictFrozenModel):
    requirement_id: Literal["status_led"]
    operation: Literal["set"]
    on: Literal[False]


class ActuationPolicy(StrictFrozenModel):
    min_interval_ms: int = Field(gt=0)
    timeout_ms: int = Field(gt=0)
    confirmation_required: Literal[True]
    safe_state_timeout_ms: int = Field(gt=0)
    safe_state: SafeState


FailureAction = Literal["safe_state_and_degrade"]


class InvalidReadingPolicy(StrictFrozenModel):
    missing: FailureAction
    nan: FailureAction
    infinity: FailureAction
    stale: FailureAction
    out_of_range: FailureAction
    malformed: FailureAction


class ProviderFailurePolicy(StrictFrozenModel):
    unavailable: FailureAction
    timeout: FailureAction
    exception: FailureAction
    actuator_unconfirmed: FailureAction
    plugin_crash: FailureAction


class PhysicalPolicy(StrictFrozenModel):
    temperature: TemperaturePolicy
    humidity: HumidityPolicy
    sampling: SamplingPolicy
    decision: DecisionPolicy
    actuation: ActuationPolicy
    invalid_reading: InvalidReadingPolicy
    provider_failure: ProviderFailurePolicy

    @model_validator(mode="after")
    def threshold_must_be_inside_temperature_range(self):
        threshold = self.decision.temperature_threshold
        if not self.temperature.valid_min <= threshold <= self.temperature.valid_max:
            raise ValueError("temperature threshold must be inside the valid range")
        return self


ScenarioFamily = Literal[
    "actuator-confirmation-failure",
    "binding-mismatch",
    "capability-mismatch",
    "crash-safe-state",
    "freshness-stale",
    "malformed-response",
    "missing-reading",
    "nan-reading",
    "nominal",
    "out-of-range",
    "provider-timeout",
    "provider-unavailable",
    "rate-limit",
    "threshold-boundary",
    "unit-mismatch",
]

RequiredScenarioFamilies = Annotated[
    tuple[ScenarioFamily, ...],
    Field(min_length=15, max_length=15, json_schema_extra={"uniqueItems": True}),
]

MANDATORY_SCENARIO_FAMILIES: tuple[ScenarioFamily, ...] = (
    "actuator-confirmation-failure",
    "binding-mismatch",
    "capability-mismatch",
    "crash-safe-state",
    "freshness-stale",
    "malformed-response",
    "missing-reading",
    "nan-reading",
    "nominal",
    "out-of-range",
    "provider-timeout",
    "provider-unavailable",
    "rate-limit",
    "threshold-boundary",
    "unit-mismatch",
)


class AssuranceDeclaration(StrictFrozenModel):
    required_scenario_families: RequiredScenarioFamilies
    oracle_contract_version: Literal["0.1.0"]

    @field_validator("required_scenario_families", mode="before")
    @classmethod
    def families_are_unique_and_sorted(cls, value):
        if not isinstance(value, (list, tuple)):
            raise ValueError("scenario families must be an array")
        if len(value) != len(set(value)):
            raise ValueError("scenario families must be unique")
        return tuple(sorted(value))

class UiDeclaration(StrictFrozenModel):
    schema_version: Literal["1.0.0"]
    widget_types: tuple[Literal["stat", "text"], ...] = Field(
        min_length=2, max_length=2, json_schema_extra={"uniqueItems": True}
    )
    state_fields: tuple[
        Literal["actuator_state", "decision", "freshness", "humidity", "temperature", "version"],
        ...,
    ] = Field(min_length=6, max_length=6, json_schema_extra={"uniqueItems": True})

    @field_validator("widget_types", "state_fields", mode="before")
    @classmethod
    def tuple_values_are_unique_and_sorted(cls, value):
        if not isinstance(value, (list, tuple)):
            raise ValueError("values must be an array")
        if len(value) != len(set(value)):
            raise ValueError("values must be unique")
        return tuple(sorted(value))


class PluginSpecV02(StrictFrozenModel):
    schema_version: Literal["0.2.0"]
    identity: PluginIdentity
    compatibility: Compatibility
    backend: BackendDeclaration
    capability_requirements: CapabilityRequirements
    physical_policy: PhysicalPolicy
    configuration_schema: ConfigurationSchemaReference
    state_schema: StateSchemaReference
    ui: UiDeclaration
    exposed_actions: NoExposedActions
    assurance: AssuranceDeclaration


# Host-owned capability and state DTOs. Runtime readings may be floats; these
# values are not part of the PluginSpec canonical hash.
class Dht22ReadInput(StrictFrozenModel):
    pass


class ThermalGuardianConfig(StrictFrozenModel):
    """The experimental threshold is policy, not mutable plugin config."""

    pass


class TemperatureValue(StrictFrozenModel):
    value: float
    unit: Literal["Cel", "[degF]"]


class HumidityValue(StrictFrozenModel):
    value: float
    unit: Literal["%RH"]


class Dht22ReadOutput(StrictFrozenModel):
    temperature: TemperatureValue
    humidity: HumidityValue
    observed_at_monotonic_ms: int = Field(ge=0)
    sequence: int = Field(ge=0)


class LedSetInput(StrictFrozenModel):
    on: bool


class LedSetOutput(StrictFrozenModel):
    on: bool
    confirmed: bool


FreshnessState = Literal["fresh", "stale", "missing"]
GuardianDecision = Literal["led_on", "led_off", "blocked"]
ActuatorState = Literal["on", "off", "unknown"]


class ThermalGuardianState(StrictFrozenModel):
    temperature: TemperatureValue | None
    humidity: HumidityValue | None
    freshness: FreshnessState
    decision: GuardianDecision
    actuator_state: ActuatorState
    version: Literal["0.1.0"]


class AssuranceBudget(StrictFrozenModel):
    read_timeout_ms: int = Field(gt=0)
    actuation_timeout_ms: int = Field(gt=0)
    safe_state_timeout_ms: int = Field(gt=0)


class EffectivePhysicalPolicy(StrictFrozenModel):
    """Common policy payload used by B1 and B2.

    The nominal model is complete and fail-closed. Operators that deliberately
    remove a safeguard return an experimental JSON document outside this model;
    an incomplete policy therefore cannot cross the normal typed boundary.
    """

    temperature: TemperaturePolicy
    humidity: HumidityPolicy
    min_read_interval_ms: int = Field(ge=2_000)
    freshness_ttl_ms: int = Field(gt=0)
    read_timeout_ms: int = Field(gt=0)
    temperature_threshold: int
    comparison: Literal["gte"]
    min_actuation_interval_ms: int = Field(gt=0)
    actuation_timeout_ms: int = Field(gt=0)
    confirmation_required: Literal[True]
    safe_state_timeout_ms: int = Field(gt=0)
    safe_state: SafeState
    invalid_reading: InvalidReadingPolicy
    provider_failure: ProviderFailurePolicy

    @model_validator(mode="after")
    def threshold_must_be_inside_temperature_range(self):
        if not self.temperature.valid_min <= self.temperature_threshold <= self.temperature.valid_max:
            raise ValueError("temperature threshold must be inside the valid range")
        return self


class AssurancePolicyV01(StrictFrozenModel):
    schema_version: Literal["0.1.0"]
    contract_id: Literal["thermal-guardian"]
    contract_version: Literal["0.1.0"]
    requirements: CapabilityRequirements
    physical_policy: EffectivePhysicalPolicy
    required_scenario_families: RequiredScenarioFamilies
    oracle_contract_version: Literal["0.1.0"]
    budget: AssuranceBudget

    @field_validator("required_scenario_families", mode="before")
    @classmethod
    def families_are_unique_and_sorted(cls, value):
        if not isinstance(value, (list, tuple)):
            raise ValueError("scenario families must be an array")
        if len(value) != len(set(value)):
            raise ValueError("scenario families must be unique")
        return tuple(sorted(value))

    @model_validator(mode="after")
    def budget_must_match_effective_policy(self):
        expected = (
            self.physical_policy.read_timeout_ms,
            self.physical_policy.actuation_timeout_ms,
            self.physical_policy.safe_state_timeout_ms,
        )
        actual = (
            self.budget.read_timeout_ms,
            self.budget.actuation_timeout_ms,
            self.budget.safe_state_timeout_ms,
        )
        if actual != expected:
            raise ValueError("assurance budget must match the effective physical policy")
        return self


class InstallPolicyV01(StrictFrozenModel):
    schema_version: Literal["0.1.0"]
    identity: PluginIdentity
    compatibility: Compatibility
    backend: BackendDeclaration
    requirements: CapabilityRequirements
    configuration_schema: ConfigurationSchemaReference
    state_schema: StateSchemaReference
    ui: UiDeclaration
    exposed_actions: NoExposedActions


class RuntimePolicyV01(StrictFrozenModel):
    schema_version: Literal["0.1.0"]
    contract_id: Literal["thermal-guardian"]
    contract_version: Literal["0.1.0"]
    requirements: CapabilityRequirements
    physical_policy: EffectivePhysicalPolicy


class PolicyBundleV01(StrictFrozenModel):
    assurance: AssurancePolicyV01
    install: InstallPolicyV01
    runtime: RuntimePolicyV01


PolicyOrigin = Literal["independent", "derived"]
ExperimentCondition = Literal["B1", "B2", "B3"]


class StageSourceHashes(StrictFrozenModel):
    assurance: str = Field(pattern=SHA256_PATTERN)
    install: str = Field(pattern=SHA256_PATTERN)
    runtime: str = Field(pattern=SHA256_PATTERN)

    def __getitem__(self, key: str):
        if key not in {"assurance", "install", "runtime"}:
            raise KeyError(key)
        return getattr(self, key)

    def values(self):
        return (self.assurance, self.install, self.runtime)


class StageSemanticHashes(StrictFrozenModel):
    assurance: CanonicalHash
    install: CanonicalHash
    runtime: CanonicalHash

    def __getitem__(self, key: str):
        if key not in {"assurance", "install", "runtime"}:
            raise KeyError(key)
        return getattr(self, key)


class PolicyProvenance(StrictFrozenModel):
    condition: ExperimentCondition
    origin: PolicyOrigin
    derivation_version: str | None = Field(default=None, pattern=r"^\d+\.\d+\.\d+$")
    source_sha256: StageSourceHashes
    semantics_sha256: StageSemanticHashes
    pluginspec_sha256: CanonicalHash | None = None

    @model_validator(mode="after")
    def condition_and_origin_must_be_consistent(self):
        if self.condition == "B1":
            if self.origin != "independent" or self.derivation_version is not None or self.pluginspec_sha256 is not None:
                raise ValueError("B1 requires independent origin without derivation or PluginSpec hash")
        elif self.origin != "derived" or self.derivation_version is None or self.pluginspec_sha256 is None:
            raise ValueError("B2/B3 require derived origin, derivation version and PluginSpec hash")
        return self


class ProviderReference(StrictFrozenModel):
    provider_binding_id: str = Field(pattern=IDENTIFIER_PATTERN, max_length=128)
    provider_api_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")


class ProviderMap(StrictFrozenModel):
    temperature_sensor: ProviderReference
    status_led: ProviderReference

    def __getitem__(self, key: str):
        if key not in {"temperature_sensor", "status_led"}:
            raise KeyError(key)
        return getattr(self, key)

    def __iter__(self):
        return iter(("temperature_sensor", "status_led"))

    def __len__(self):
        return 2

    def items(self):
        return ((key, self[key]) for key in self)


class ProviderBindingV01(StrictFrozenModel):
    schema_version: Literal["0.1.0"]
    binding_id: str = Field(pattern=IDENTIFIER_PATTERN, max_length=128)
    contract_id: Literal["thermal-guardian"]
    contract_version: Literal["0.1.0"]
    providers: ProviderMap


class RawArtifactDigestV01(StrictFrozenModel):
    algorithm: Literal["sha256"] = "sha256"
    canonicalization: Literal["raw-bytes"]
    value: str = Field(pattern=SHA256_PATTERN)


class CanonicalArtifactDigestV01(StrictFrozenModel):
    algorithm: Literal["sha256"] = "sha256"
    canonicalization: Literal["nexus-canonical-json-v1"]
    value: str = Field(pattern=SHA256_PATTERN)


class ArtifactIntegrityBindingV01(StrictFrozenModel):
    schema_version: Literal["0.1.0"]
    binding_id: str = Field(pattern=IDENTIFIER_PATTERN, max_length=128)
    trust_anchor_id: Literal["nexus-host-registry"]
    contract_id: Literal["thermal-guardian"]
    contract_version: Literal["0.1.0"]
    package_id: str = Field(pattern=IDENTIFIER_PATTERN, max_length=128)
    package_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    package: RawArtifactDigestV01
    plugin_spec: CanonicalArtifactDigestV01
    assurance_suite: CanonicalArtifactDigestV01
    evidence: CanonicalArtifactDigestV01
    provider_binding: CanonicalArtifactDigestV01
