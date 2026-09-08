"""Host-owned trial records, independent of approval evidence and application state."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
EXPERIMENT_VERSION = "v0.1-implementation-freeze"


class TrialModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class TrialEnvironment(TrialModel):
    python: str = Field(max_length=32)
    pydantic: str = Field(max_length=32)
    platform: str = Field(max_length=32)
    machine: str = Field(max_length=64)


class TrialProvenance(TrialModel):
    # Byte hashes describe planned inputs even when their contracts are invalid.
    backend_sha256: Digest | None = None
    spec_bytes_sha256: Digest | None = None
    binding_bytes_sha256: Digest | None = None
    suite_bytes_sha256: Digest | None = None
    base_spec_sha256: Digest | None = None
    effective_spec_sha256: Digest | None = None
    effective_binding_sha256: Digest | None = None
    policy_documents_sha256: Digest | None = None


class AssuranceTrialStartedData(TrialModel):
    trial_schema_version: Literal["0.1.0"] = "0.1.0"
    experiment_version: Literal["v0.1-implementation-freeze"] = EXPERIMENT_VERSION
    trial_id: str
    pair_id: str | None = None
    condition: Literal["B1", "B2"]
    operator_id: str = Field(pattern=r"^[a-z0-9@-]+$", max_length=128)
    package_id: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]*$", max_length=128)
    package_version: Literal["0.1.0"] = "0.1.0"
    code_ref: str | None = Field(default=None, pattern=r"^[a-f0-9]{40}$")
    environment: TrialEnvironment

    @field_validator("trial_id", "pair_id")
    @classmethod
    def canonical_uuid(cls, value):
        if value is not None and str(UUID(value)) != value:
            raise ValueError("trial/pair IDs must be canonical UUIDs")
        return value


class TrialStageSummary(TrialModel):
    stage: Literal["assurance", "runtime"]
    total: int = Field(ge=1)
    passed: int = Field(ge=0)
    failed: int = Field(ge=0)

    @model_validator(mode="after")
    def consistent_counts(self):
        if self.total != self.passed + self.failed:
            raise ValueError("stage counts do not add up")
        return self


class AssuranceTrialCompletedData(AssuranceTrialStartedData):
    outcome: Literal["suite_passed", "suite_failed", "contract_rejected", "input_invalid", "harness_error", "cancelled"]
    final_stage: Literal["inputs", "package", "spec", "binding", "operator", "suite", "assurance"]
    reason_code: str = Field(pattern=r"^[a-z0-9-]+$", max_length=128)
    rejection_codes: list[Annotated[str, Field(pattern=r"^[a-z0-9-]+$", max_length=128)]] = Field(default_factory=list, max_length=32)
    provenance: TrialProvenance
    duration_ms: int = Field(ge=0)
    manifest_id: str | None = None
    manifest_sha256: Digest | None = None
    run_id: str | None = None
    stage_summaries: list[TrialStageSummary] = Field(default_factory=list, max_length=2)

    @model_validator(mode="after")
    def evidence_is_separate(self):
        has_evidence = self.outcome in {"suite_passed", "suite_failed"}
        refs = (self.manifest_id, self.manifest_sha256, self.run_id)
        if has_evidence != all(ref is not None for ref in refs):
            raise ValueError("suite outcomes require actual evidence references")
        if not has_evidence and (any(ref is not None for ref in refs) or self.stage_summaries):
            raise ValueError("pre-suite outcomes cannot fabricate evidence")
        if has_evidence:
            for value in (self.manifest_id, self.run_id):
                if str(UUID(value)) != value:
                    raise ValueError("manifest/run IDs must be canonical UUIDs")
            if {item.stage for item in self.stage_summaries} != {"assurance", "runtime"}:
                raise ValueError("suite outcomes require both stage summaries")
            failed = sum(item.failed for item in self.stage_summaries)
            if (self.outcome == "suite_passed") != (failed == 0):
                raise ValueError("suite outcome must match stage summaries")
        return self
