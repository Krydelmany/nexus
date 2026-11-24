"""Contratos versionados da telemetria acadêmica do Nexus.

O writer usa estes modelos para garantir que cada linha nova tenha um envelope
estável. Os payloads acadêmicos centrais são estritos; eventos operacionais já
existentes usam o payload transitório ``OperationalData`` até serem promovidos
para modelos próprios sem quebrar a observabilidade durante o cutover.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from assurance_trial_schema import AssuranceTrialStartedData, AssuranceTrialCompletedData


SCHEMA_VERSION = "1.0.0"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class AssuranceScenarioStartedData(StrictModel):
    run_id: str = Field(pattern=r"^[a-f0-9-]{36}$")
    condition: Literal["B1", "B2"]
    stage: Literal["assurance", "runtime"]
    scenario_id: str = Field(min_length=1, max_length=128)
    scenario_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class AssuranceScenarioCompletedData(StrictModel):
    run_id: str = Field(pattern=r"^[a-f0-9-]{36}$")
    condition: Literal["B1", "B2"]
    stage: Literal["assurance", "runtime"]
    scenario_id: str = Field(min_length=1, max_length=128)
    status: Literal["passed", "failed"]
    duration_ms: int = Field(ge=0)
    violation_count: int = Field(ge=0)
    differences: int = Field(ge=0)
    output_bytes: int = Field(ge=0)
    child_cpu_ms: int | None = Field(ge=0)
    child_peak_memory_bytes: int | None = Field(ge=0)
    resource_measurement: Literal["unavailable", "sampled-linux-proc"]

    @model_validator(mode="after")
    def status_matches_differences(self):
        if (self.status == "passed") != (self.differences == 0):
            raise ValueError("scenario status does not match differences")
        return self


class EvidenceManifestData(StrictModel):
    run_id: str = Field(pattern=r"^[a-f0-9-]{36}$")
    condition: Literal["B1", "B2"]
    status: Literal["passed", "failed"]
    manifest_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    duration_ms: int = Field(ge=0)
    total: int = Field(ge=1)
    failed: int = Field(ge=0)

    @model_validator(mode="after")
    def summary_matches_status(self):
        if self.failed > self.total or (self.status == "passed") != (self.failed == 0):
            raise ValueError("manifest summary does not match status")
        return self


class EvidenceManifestEmittedData(EvidenceManifestData):
    status: Literal["passed"]


class EvidenceManifestRejectedData(EvidenceManifestData):
    status: Literal["failed"]


class OperationalData(BaseModel):
    """Payload transitório para eventos operacionais já existentes.

    O envelope continua validado e só nomes do catálogo ativo são aceitos. A
    promoção gradual evita que a troca de arquivo silencie produtores que ainda
    não pertencem à taxonomia acadêmica desta issue.
    """

    model_config = ConfigDict(extra="allow", strict=True)


class DataQuality(StrictModel):
    unknown_fields: list[str] = Field(default_factory=list)
    not_applicable_fields: list[str] = Field(default_factory=list)
    ambiguous: bool = False


class MigrationProvenance(StrictModel):
    input_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    line_number: int = Field(ge=1)
    migrator_version: str = Field(min_length=1)
    legacy_type: str = Field(min_length=1)


class TokenUsage(StrictModel):
    input_tokens: int | None = Field(default=None, ge=0)
    cached_input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    thinking_tokens: int | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)


class CostEstimate(StrictModel):
    status: Literal["estimated", "unknown"]
    currency: Literal["USD"] = "USD"
    amount: float | None = Field(default=None, ge=0)
    pricing_version: str | None = None
    pricing_basis: Literal["official_list_price"] = "official_list_price"
    pricing_mode: Literal["standard_paid"] = "standard_paid"


class HtmlValidation(StrictModel):
    name: Literal["html_lint", "dead_command_check", "autocritique"]
    outcome: Literal["passed", "warning", "skipped", "error"]
    findings: list[str] = Field(default_factory=list)


class HtmlWidgetGeneratedData(StrictModel):
    candidate_id: UUID
    route: Literal["create", "update", "skin"]
    widget_type: str = Field(min_length=1)
    generation_kind: Literal["llm", "tool_payload"]
    model: str | None = None
    prompt_version: str | None = None
    tokens: TokenUsage
    cost: CostEstimate
    duration_ms: int = Field(ge=0)
    artifact_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    artifact_bytes: int = Field(ge=0)
    validations: list[HtmlValidation]
    generation_attempts: int = Field(ge=0)

    @model_validator(mode="after")
    def llm_generation_requires_model_context(self):
        if self.generation_kind == "llm" and (not self.model or not self.prompt_version):
            raise ValueError("LLM generation requires model and prompt_version")
        return self


class SandboxViolation(StrictModel):
    code: str = Field(min_length=1)
    message: str = Field(min_length=1)
    line: int | None = Field(default=None, ge=1)
    column: int | None = Field(default=None, ge=0)


class SandboxBudget(StrictModel):
    timeout_ms: int | None = Field(default=None, ge=0)
    max_memory_bytes: int | None = Field(default=None, ge=0)


class SandboxVerdictData(StrictModel):
    candidate_id: UUID
    sandbox_run_id: UUID
    stage: Literal["static_ast", "restricted_python", "isolated_runtime"]
    outcome: Literal["passed", "rejected", "timeout", "error"]
    is_terminal: bool
    policy_version: str = Field(min_length=1)
    policy_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    duration_ms: int = Field(ge=0)
    budget: SandboxBudget
    violations: list[SandboxViolation] = Field(default_factory=list)
    artifact_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class WidgetDecisionData(StrictModel):
    proposal_id: UUID
    decision: Literal["approved", "rejected"]
    route: str = Field(min_length=1)
    widget_types: list[str] = Field(default_factory=list)
    plugin_namespaces: list[str] = Field(default_factory=list)
    requested_operations: list[str] = Field(min_length=1)
    risk_level: Literal["low", "medium", "high", "critical"]
    candidate_ids: list[UUID] = Field(default_factory=list)
    capabilities: list[str] | None = None
    package_id: str | None = None
    package_version: str | None = None
    package_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    agent_id: str | None = None
    provider_id: str | None = None
    binding_id: str | None = None
    reason_code: str | None = None
    decision_latency_ms: int = Field(ge=0)
    operator_id: str | None = Field(default=None, min_length=1, max_length=128)


class LayoutRenderE2EData(StrictModel):
    trace_id: str = Field(min_length=1, max_length=64)
    t_server_emit_ms: float = Field(ge=0)
    t_server_ack_ms: float = Field(ge=0)
    e2e_render_ms: float = Field(ge=0)
    operation: str | None = Field(default=None, max_length=64)
    widget_count: int | None = Field(default=None, ge=0)
    device_sid: str | None = Field(default=None, max_length=128)


class PluginSpecValidationErrorData(StrictModel):
    code: str = Field(min_length=1, max_length=64)
    json_pointer: str = Field(pattern=r"^(?:/(?:[^~/]|~[01])*)*$", max_length=512)
    message: str = Field(min_length=1, max_length=512)


class _PluginSpecEventData(StrictModel):
    condition: Literal["B1", "B2", "B3"]
    policy_origin: Literal["independent", "derived"]
    integrity_status: Literal["verified", "mismatch"] | None = None
    experiment_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    pluginspec_schema_version: str | None = Field(default=None, pattern=r"^\d+\.\d+\.\d+$")
    plugin_id: str | None = Field(default=None, min_length=1, max_length=128)
    plugin_version: str | None = Field(default=None, pattern=r"^\d+\.\d+\.\d+$")
    package_id: str | None = Field(default=None, min_length=1, max_length=128)
    package_version: str | None = Field(default=None, pattern=r"^\d+\.\d+\.\d+$")
    input_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")

    @model_validator(mode="after")
    def condition_must_match_policy_origin(self):
        expected_origin = {"B1": "independent", "B2": "derived", "B3": "derived"}[self.condition]
        if self.policy_origin != expected_origin:
            raise ValueError(f"{self.condition} requires policy_origin='{expected_origin}'")
        if self.condition == "B3" and self.integrity_status is None:
            raise ValueError("B3 requires an explicit integrity_status")
        if self.condition != "B3" and self.integrity_status is not None:
            raise ValueError("integrity_status is exclusive to B3")
        return self


class PluginSpecValidatedData(_PluginSpecEventData):
    pluginspec_schema_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    plugin_id: str = Field(min_length=1, max_length=128)
    plugin_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    canonicalization_profile: Literal["nexus-canonical-json-v1"]
    pluginspec_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")

    @model_validator(mode="after")
    def validated_b3_requires_verified_integrity(self):
        if self.condition == "B3" and self.integrity_status != "verified":
            raise ValueError("validated B3 PluginSpec requires verified integrity")
        return self


class PluginSpecRejectedData(_PluginSpecEventData):
    pluginspec_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    errors: list[PluginSpecValidationErrorData] = Field(min_length=1, max_length=50)


class CapabilityRequestDecidedData(StrictModel):
    request_id: UUID | None
    grant_id: UUID
    sequence: int | None = Field(default=None, ge=1)
    package_id: str = Field(min_length=1, max_length=128)
    package_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    package_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    contract_id: str = Field(min_length=1, max_length=128)
    contract_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    pluginspec_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    provider_binding_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    request_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    capability: str | None = Field(default=None, max_length=128)
    operation: str | None = Field(default=None, max_length=64)
    provider_binding_id: str | None = Field(default=None, max_length=128)
    decision: Literal["allowed", "denied"]
    result_status: Literal["ok", "rejected", "error", "cancelled"]
    reason_code: str = Field(min_length=1, max_length=64)
    safe_state: Literal["not-needed", "confirmed", "failed"]
    quarantine_signaled: bool
    violation_count: int = Field(ge=0)
    request_bytes: int = Field(ge=0)
    response_bytes: int = Field(ge=0, le=65_536)
    duration_ms: int = Field(ge=0)

    @model_validator(mode="after")
    def decision_matches_result(self):
        if self.result_status == "ok" and self.decision != "allowed":
            raise ValueError("successful capability requests require decision='allowed'")
        if self.result_status != "ok" and self.decision != "denied":
            raise ValueError("failed capability requests require decision='denied'")
        if self.request_id is None and (self.sequence is not None or self.capability is not None):
            raise ValueError("unparsed requests cannot contain parsed request fields")
        if self.request_id is not None and (
            self.sequence is None or self.capability is None or self.operation is None
        ):
            raise ValueError("parsed requests require sequence, capability and operation")
        return self


class LifecycleEventData(StrictModel):
    """Durable lifecycle fact exported from the SQLite authority journal."""

    repository_id: UUID
    domain: Literal["package", "deployment"]
    phase: Literal["intent", "transition", "result"]
    operation_id: UUID
    package_id: str = Field(min_length=1, max_length=128)
    package_version: str | None = Field(default=None, pattern=r"^\d+\.\d+\.\d+$")
    package_revision: int | None = Field(default=None, ge=1)
    deployment_revision: int | None = Field(default=None, ge=1)
    state: str = Field(min_length=1, max_length=32)
    reason_code: str = Field(pattern=r"^[a-z0-9-]{1,64}$")
    pending_action: str | None = Field(default=None, pattern=r"^[a-z0-9-]{1,64}$")
    active_version: str | None = Field(default=None, pattern=r"^\d+\.\d+\.\d+$")
    previous_version: str | None = Field(default=None, pattern=r"^\d+\.\d+\.\d+$")
    artifact_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    backend_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    pluginspec_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    assessment_id: str | None = Field(default=None, min_length=1, max_length=128)
    approval_id: str | None = Field(default=None, min_length=1, max_length=128)
    grant_id: UUID | None = None
    safe_state: Literal["not-needed", "confirmed", "failed"] = "not-needed"
    cycle_status: Literal["ok", "degraded", "error"] | None = None
    cycle_code: str | None = Field(default=None, pattern=r"^[a-z0-9-]{1,64}$")
    signal_ids: list[UUID] = Field(default_factory=list)
    violation_count: int | None = Field(default=None, ge=0)
    observation_scope: Literal["host-state", "adapter-ack"] = "host-state"

    @model_validator(mode="after")
    def references_match_domain(self):
        if self.domain == "package":
            if self.package_version is None or self.package_revision is None:
                raise ValueError("package events require version and package revision")
            if self.deployment_revision is not None or self.pending_action not in {None, "assessment"}:
                raise ValueError("package events cannot carry deployment fields")
        else:
            if self.deployment_revision is None or self.package_revision is not None:
                raise ValueError("deployment events require only a deployment revision")
        if (self.cycle_status is None) != (self.cycle_code is None):
            raise ValueError("cycle status and code must agree")
        if self.phase == "intent" and self.pending_action is None:
            raise ValueError("intent events require a pending action")
        if self.phase != "intent" and self.pending_action is not None:
            raise ValueError("only intent events carry a pending action")
        return self


class TelemetryEnvelope(StrictModel):
    schema_version: Literal["1.0.0"] = SCHEMA_VERSION
    event_id: UUID
    type: str = Field(min_length=1)
    source: str = Field(pattern=r"^nexus-core(?:\.[a-zA-Z0-9_]+)*$")
    occurred_at: datetime
    observed_at: datetime | None
    process_run_id: UUID
    sequence: int = Field(ge=1)
    correlation_id: UUID | None
    causation_id: UUID | None = None
    session_id: str | None = None
    data: dict[str, Any]
    data_quality: DataQuality | None = None
    migration: MigrationProvenance | None = None

    @field_validator("occurred_at", "observed_at")
    @classmethod
    def timestamp_must_be_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return value
        if value.tzinfo is None or value.utcoffset() != timedelta(0):
            raise ValueError("timestamp must be timezone-aware UTC")
        return value

    @model_validator(mode="after")
    def live_events_require_observation_and_correlation(self):
        if self.migration is None and (self.observed_at is None or self.correlation_id is None):
            raise ValueError("live events require observed_at and correlation_id")
        return self


_OPERATIONAL_EVENT_TYPES = frozenset({
    "agent_connected",
    "agent_disconnected",
    "api_health",
    "app_open",
    "chat_fullscreen_creation_conflict",
    "chat_geometry_repair_completed",
    "chat_geometry_repair_failed",
    "chat_geometry_repair_started",
    "chat_intent_cancelled",
    "chat_intent_confirmed",
    "chat_intent_invalid",
    "chat_intent_pending",
    "chat_intent_revised",
    "dynamic_plugin_generated",
    "dynamic_plugin_tick",
    "html_autocritique",
    "html_dead_commands",
    "html_generation",
    "html_generation_skipped",
    "html_lint",
    "layout_applied",
    "layout_apply_conflict",
    "layout_apply_failed",
    "layout_change",
    "layout_transaction_rollback",
    "llm_call",
    "llm_circuit_skip",
    "llm_retry",
    "llm_selection_recovery",
    "macro_run",
    "remote_command_completed",
    "remote_command_rejected",
    "remote_command_timeout",
    "tick_cycle",
    "tick_plugin_failed",
    "tool_coverage_default_applied",
    "tool_coverage_repair_completed",
    "tool_coverage_repair_failed",
    "tool_coverage_repair_started",
    "tool_execution_failed",
    "tool_execution_skipped",
    "user_action",
    "user_profile_switched",
    "webhook_call",
    "widget_intent",
})


ACTIVE_EVENT_MODELS: dict[str, type[BaseModel]] = {
    "assurance_trial_started": AssuranceTrialStartedData,
    "assurance_trial_completed": AssuranceTrialCompletedData,
    **{event_type: OperationalData for event_type in _OPERATIONAL_EVENT_TYPES},
    "html_widget_generated": HtmlWidgetGeneratedData,
    "sandbox_verdict": SandboxVerdictData,
    "widget_approved": WidgetDecisionData,
    "widget_rejected": WidgetDecisionData,
    "pluginspec_validated": PluginSpecValidatedData,
    "pluginspec_rejected": PluginSpecRejectedData,
    "capability_request_decided": CapabilityRequestDecidedData,
    "package_staged": LifecycleEventData,
    "package_assessment_started": LifecycleEventData,
    "package_assessed": LifecycleEventData,
    "package_approved": LifecycleEventData,
    "package_retired": LifecycleEventData,
    "package_operation_started": LifecycleEventData,
    "package_activated": LifecycleEventData,
    "package_cycle_completed": LifecycleEventData,
    "package_degraded": LifecycleEventData,
    "package_quarantined": LifecycleEventData,
    "package_rolled_back": LifecycleEventData,
    "package_disabled": LifecycleEventData,
    "package_recovered": LifecycleEventData,
    "package_safe_state_failed": LifecycleEventData,
    "assurance_scenario_started": AssuranceScenarioStartedData,
    "assurance_scenario_completed": AssuranceScenarioCompletedData,
    "evidence_manifest_emitted": EvidenceManifestEmittedData,
    "evidence_manifest_rejected": EvidenceManifestRejectedData,
    "layout_render_e2e": LayoutRenderE2EData,
}

# Tipos reservados para #23–#31. Eles fazem parte do catálogo/documentação, mas
# não podem ser emitidos até que sua issue forneça o producer e o payload estrito.
PLANNED_EVENT_TYPES = frozenset({
    "plugin_synthesis_started",
    "plugin_synthesis_completed",
    "plugin_synthesis_failed",
    "package_reviewed",
    "package_rejected",
    "package_installed",
    "agent_reconnected",
    "telemetry_stale",
    "telemetry_recovered",
})


class TelemetryValidationError(ValueError):
    """Evento inválido ou ainda não ativado no catálogo."""


def validate_event_payload(event_type: str, data: dict[str, Any]) -> dict[str, Any]:
    model = ACTIVE_EVENT_MODELS.get(event_type)
    if model is None:
        if event_type in PLANNED_EVENT_TYPES:
            raise TelemetryValidationError(
                f"event type '{event_type}' is planned but has no active producer"
            )
        raise TelemetryValidationError(f"event type '{event_type}' is not registered")
    try:
        return model.model_validate(data).model_dump(mode="json")
    except Exception as exc:  # Pydantic's public ValidationError is intentionally wrapped.
        raise TelemetryValidationError(f"invalid payload for '{event_type}': {exc}") from exc


def catalog_snapshot() -> dict[str, dict[str, str]]:
    """Representação estável, própria para documentação e testes de catálogo."""
    active = {
        event_type: {
            "status": "active",
            "schema_version": SCHEMA_VERSION,
            "model": model.__name__,
        }
        for event_type, model in sorted(ACTIVE_EVENT_MODELS.items())
    }
    planned = {
        event_type: {
            "status": "planned",
            "schema_version": SCHEMA_VERSION,
            "model": "unassigned",
        }
        for event_type in sorted(PLANNED_EVENT_TYPES)
    }
    return {**active, **planned}
