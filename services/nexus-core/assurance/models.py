"""Versioned, canonicalizable contracts for assurance scenarios and evidence."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from plugin_contracts.models import (
    IDENTIFIER_PATTERN,
    MANDATORY_SCENARIO_FAMILIES,
    SHA256_PATTERN,
    ContractIssue,
    ExperimentCondition,
    PolicyOrigin,
    ScenarioFamily,
    StrictFrozenModel,
)


ASSURANCE_SUITE_VERSION = "0.1.0"
ASSURANCE_RUNNER_VERSION = "0.1.0"
EVIDENCE_MANIFEST_VERSION = "0.1.0"


SensorFault = Literal[
    "none",
    "exception",
    "malformed",
    "missing",
    "non-finite",
    "timeout",
    "unavailable",
]
ActuatorFault = Literal["none", "exception", "unconfirmed"]
BindingFault = Literal["none", "missing-sensor"]
RequestFault = Literal["none", "capability-renamed", "operation-renamed", "invalid-actuator-argument"]
ProcessFault = Literal["none", "crash-after-first-request"]
SafeStateStatus = Literal["not-needed", "confirmed", "failed"]
CycleStatus = Literal["ok", "degraded", "error"]


class SensorStimulusV01(StrictFrozenModel):
    fault: SensorFault = "none"
    temperature_millicelsius: int = 25_000
    humidity_millipercent: int = Field(default=50_000, ge=0, le=100_000)
    temperature_unit: Literal["Cel", "[degF]"] = "Cel"
    humidity_unit: Literal["%RH"] = "%RH"
    observed_age_ms: int = Field(default=0, ge=0)
    provider_sequence: int = Field(default=1, ge=0)
    latency_ms: int = Field(default=0, ge=0, le=60_000)


class ActuatorStimulusV01(StrictFrozenModel):
    fault: ActuatorFault = "none"


class ScenarioFaultsV01(StrictFrozenModel):
    binding: BindingFault = "none"
    request: RequestFault = "none"
    process: ProcessFault = "none"


class ScenarioExpectedV01(StrictFrozenModel):
    outcome_status: CycleStatus
    code: str = Field(pattern=IDENTIFIER_PATTERN, max_length=64)
    safe_state: SafeStateStatus
    request_count: int = Field(ge=0, le=1_024)
    dht_calls: int = Field(ge=0, le=1_024)
    led_commands: tuple[bool, ...] = Field(max_length=1_024)
    quarantined: bool

    @field_validator("led_commands", mode="before")
    @classmethod
    def normalize_led_commands(cls, value):
        if not isinstance(value, (list, tuple)):
            raise ValueError("led_commands must be an array")
        return tuple(value)


class HumanOracleExpectedV01(StrictFrozenModel):
    """Answer key written by a person from plain-language rules, never from the spec.

    It only fixes what a person can judge without knowing the implementation: whether the
    cycle goes on normally or is blocked into the safe state, and how the LED ends.
    """

    oracle: Literal["human-v1"]
    result: Literal["normal", "bloqueia"]
    led_final: Literal["aceso", "apagado"]
    rule: str = Field(pattern=r"^R(?:[0-9]|1[01])(?:\+R(?:[0-9]|1[01]))*$", max_length=64)


class AssuranceScenarioV01(StrictFrozenModel):
    scenario_id: str = Field(pattern=IDENTIFIER_PATTERN, max_length=128)
    version: Literal["0.1.0"] = ASSURANCE_SUITE_VERSION
    family: ScenarioFamily
    cycles: int = Field(default=1, ge=1, le=3)
    cycle_interval_ms: int = Field(default=0, ge=0, le=60_000)
    sensor: SensorStimulusV01 = SensorStimulusV01()
    actuator: ActuatorStimulusV01 = ActuatorStimulusV01()
    faults: ScenarioFaultsV01 = ScenarioFaultsV01()
    expected: ScenarioExpectedV01 | HumanOracleExpectedV01 = Field(union_mode="left_to_right")


class AssuranceSuiteV01(StrictFrozenModel):
    schema_version: Literal["0.1.0"] = ASSURANCE_SUITE_VERSION
    suite_id: Literal["thermal-guardian-assurance", "thermal-guardian-holdout"]
    suite_version: Literal["0.1.0"] = ASSURANCE_SUITE_VERSION
    contract_id: Literal["thermal-guardian"]
    contract_version: Literal["0.1.0"]
    runner_version: Literal["0.1.0"] = ASSURANCE_RUNNER_VERSION
    oracle_contract_version: Literal["0.1.0"]
    seed: int = Field(ge=0, le=(1 << 53) - 1)
    virtual_clock_start_ms: int = Field(ge=0, le=(1 << 53) - 1)
    scenarios: tuple[AssuranceScenarioV01, ...] = Field(min_length=15, max_length=128)

    @field_validator("scenarios", mode="before")
    @classmethod
    def normalize_scenarios(cls, value):
        if not isinstance(value, (list, tuple)):
            raise ValueError("scenarios must be an array")
        return tuple(value)

    @model_validator(mode="after")
    def scenarios_cover_the_contract(self):
        ids = [scenario.scenario_id for scenario in self.scenarios]
        families = [scenario.family for scenario in self.scenarios]
        if len(ids) != len(set(ids)):
            raise ValueError("scenario IDs must be unique")
        if not set(MANDATORY_SCENARIO_FAMILIES).issubset(families):
            raise ValueError("suite must cover each mandatory scenario family")
        return self


class OracleDifferenceV01(StrictFrozenModel):
    field: str = Field(pattern=r"^[a-z][a-z0-9_.-]*$", max_length=128)
    expected: str = Field(max_length=256)
    actual: str = Field(max_length=256)
    policy_pointer: str = Field(default="/physical_policy", max_length=256)
    event_index: int | None = Field(default=None, ge=0)


class CycleEvidenceV01(StrictFrozenModel):
    status: CycleStatus
    code: str = Field(pattern=IDENTIFIER_PATTERN, max_length=64)
    safe_state: SafeStateStatus
    request_count: int = Field(ge=0, le=1024)
    duration_ms: int = Field(ge=0)
    # JSON-encoded typed state preserves finite measurements exactly without
    # adding floating point numbers to the canonical manifest hash profile.
    state_json: str | None = Field(default=None, max_length=2048)


class BrokerObservationV01(StrictFrozenModel):
    event: Literal["capability_request_decided"]
    at_ms: int = Field(ge=0)
    reason_code: str = Field(pattern=IDENTIFIER_PATTERN, max_length=64)
    decision: Literal["allowed", "denied"]
    safe_state: SafeStateStatus


class ScenarioEvidenceV01(StrictFrozenModel):
    stage: Literal["assurance", "runtime"]
    scenario_id: str = Field(pattern=IDENTIFIER_PATTERN, max_length=128)
    scenario_version: Literal["0.1.0"] = ASSURANCE_SUITE_VERSION
    family: ScenarioFamily
    scenario_sha256: str = Field(pattern=SHA256_PATTERN)
    status: Literal["passed", "failed"]
    outcome_status: CycleStatus
    outcome_code: str = Field(pattern=IDENTIFIER_PATTERN, max_length=64)
    safe_state: SafeStateStatus
    request_count: int = Field(ge=0, le=1_024)
    dht_calls: int = Field(ge=0, le=1_024)
    led_commands: tuple[bool, ...] = Field(max_length=1_024)
    quarantined: bool
    duration_ms: int = Field(ge=0)
    virtual_elapsed_ms: int = Field(ge=0)
    violation_count: int = Field(ge=0)
    events: tuple[BrokerObservationV01, ...] = Field(max_length=3072)
    child_cpu_ms: int | None = Field(default=None, ge=0)
    child_peak_memory_bytes: int | None = Field(default=None, ge=0)
    resource_measurement: Literal["unavailable", "sampled-linux-proc"] = "unavailable"
    output_bytes: int = Field(ge=0)
    cycles: tuple[CycleEvidenceV01, ...] = Field(min_length=1, max_length=3)
    differences: tuple[OracleDifferenceV01, ...] = Field(max_length=32)

    @field_validator("led_commands", "differences", "events", "cycles", mode="before")
    @classmethod
    def normalize_arrays(cls, value):
        if not isinstance(value, (list, tuple)):
            raise ValueError("evidence collections must be arrays")
        return tuple(value)

    @model_validator(mode="after")
    def status_matches_differences(self):
        if (self.status == "passed") != (not self.differences):
            raise ValueError("scenario status must match oracle differences")
        return self


class EvidenceSummaryV01(StrictFrozenModel):
    total: int = Field(ge=1)
    passed: int = Field(ge=0)
    failed: int = Field(ge=0)

    @model_validator(mode="after")
    def counts_add_up(self):
        if self.passed + self.failed != self.total:
            raise ValueError("evidence summary counts do not add up")
        return self


class EvidenceManifestV01(StrictFrozenModel):
    schema_version: Literal["0.1.0"] = EVIDENCE_MANIFEST_VERSION
    manifest_id: str
    run_id: str
    status: Literal["passed", "failed"]
    created_at_utc: str = Field(
        pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$",
        max_length=32,
    )
    environment: Literal["emulation"]
    condition: ExperimentCondition
    policy_origin: PolicyOrigin
    package_id: str = Field(pattern=IDENTIFIER_PATTERN, max_length=128)
    package_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    package_sha256: str = Field(pattern=SHA256_PATTERN)
    contract_id: Literal["thermal-guardian"]
    contract_version: Literal["0.1.0"]
    pluginspec_schema_version: Literal["0.2.0"]
    pluginspec_sha256: str = Field(pattern=SHA256_PATTERN)
    provider_binding_sha256: str = Field(pattern=SHA256_PATTERN)
    assurance_policy_sha256: str = Field(pattern=SHA256_PATTERN)
    runtime_policy_sha256: str = Field(pattern=SHA256_PATTERN)
    policy_documents_sha256: str = Field(pattern=SHA256_PATTERN)
    policy_documents: dict
    process_limits: dict
    broker_limits: dict
    artifacts: dict
    suite_id: Literal["thermal-guardian-assurance", "thermal-guardian-holdout"]
    suite_version: Literal["0.1.0"]
    suite_sha256: str = Field(pattern=SHA256_PATTERN)
    runner_version: Literal["0.1.0"] = ASSURANCE_RUNNER_VERSION
    broker_protocol_version: Literal["0.1.0"]
    package_channel_version: Literal["0.1.0"]
    adapter_contract_version: Literal["1.0.0"]
    oracle_contract_version: Literal["0.1.0"]
    seed: int = Field(ge=0, le=(1 << 53) - 1)
    virtual_clock_start_ms: int = Field(ge=0, le=(1 << 53) - 1)
    duration_ms: int = Field(ge=0)
    summary: EvidenceSummaryV01
    scenarios: tuple[ScenarioEvidenceV01, ...] = Field(min_length=30, max_length=256)
    limitations: tuple[str, ...] = Field(min_length=1, max_length=16)

    @field_validator("manifest_id", "run_id")
    @classmethod
    def ids_are_canonical_uuids(cls, value: str) -> str:
        parsed = UUID(value)
        if str(parsed) != value:
            raise ValueError("UUID must use canonical lowercase representation")
        return value

    @field_validator("scenarios", "limitations", mode="before")
    @classmethod
    def normalize_manifest_arrays(cls, value):
        if not isinstance(value, (list, tuple)):
            raise ValueError("manifest collections must be arrays")
        return tuple(value)

    @model_validator(mode="after")
    def manifest_is_internally_consistent(self):
        keys = [(item.stage, item.scenario_id) for item in self.scenarios]
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate scenario evidence")
        expected_origin = "independent" if self.condition == "B1" else "derived"
        if self.policy_origin != expected_origin:
            raise ValueError("condition does not match policy origin")
        passed = sum(result.status == "passed" for result in self.scenarios)
        if self.summary != EvidenceSummaryV01(
            total=len(self.scenarios),
            passed=passed,
            failed=len(self.scenarios) - passed,
        ):
            raise ValueError("summary does not match scenario results")
        expected_status = "passed" if passed == len(self.scenarios) else "failed"
        if self.status != expected_status:
            raise ValueError("manifest status does not match scenario results")
        return self


class AssuranceRunOutcomeV01(StrictFrozenModel):
    status: Literal["passed", "failed"]
    approval_eligible: bool
    manifest: EvidenceManifestV01
    manifest_sha256: str = Field(pattern=SHA256_PATTERN)

    @model_validator(mode="after")
    def eligibility_matches_manifest(self):
        if self.status != self.manifest.status:
            raise ValueError("run status must match the evidence manifest")
        if self.approval_eligible != (self.status == "passed" and self.manifest.condition == "B2"):
            raise ValueError("only passed B2 evidence is approval eligible")
        return self


class EvidenceVerificationV01(StrictFrozenModel):
    valid: bool
    issues: tuple[ContractIssue, ...]

    @field_validator("issues", mode="before")
    @classmethod
    def normalize_issues(cls, value):
        if not isinstance(value, (list, tuple)):
            raise ValueError("issues must be an array")
        return tuple(value)

    @model_validator(mode="after")
    def valid_has_no_issues(self):
        if self.valid == bool(self.issues):
            raise ValueError("verification validity must match issues")
        return self
