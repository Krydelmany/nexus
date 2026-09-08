"""Host-owned lifecycle records. Approval is distinct from activation."""

from typing import Literal

from pydantic import Field, model_validator

from plugin_contracts.models import StrictFrozenModel
from .artifacts import PackageArtifactManifestV01
from .authorization import HostApproval, PackageReview
from .execution_models import DeploymentRecord, DeploymentEvent
from package_runtime.models import PackageCycleOutcomeV01


PackageState = Literal["draft", "tested", "approved", "quarantined", "retired"]


class PackageRecord(StrictFrozenModel):
    manifest: PackageArtifactManifestV01
    state: PackageState
    revision: int = Field(ge=1)
    created_at: str
    updated_at: str
    last_reason: str
    assessment_id: str | None = None
    approval_id: str | None = None

    @model_validator(mode="after")
    def authority_references(self):
        if self.state in {"tested", "approved"} and self.assessment_id is None:
            raise ValueError("reviewable states require evidence")
        if (self.state == "approved") != (self.approval_id is not None):
            raise ValueError("only approved state carries an approval reference")
        return self


class PackageEvent(StrictFrozenModel):
    package_id: str
    package_version: str
    revision: int = Field(ge=1)
    state: PackageState
    reason: str
    occurred_at: str
    assessment_id: str | None = None
    approval_id: str | None = None


class LifecycleResult(StrictFrozenModel):
    status: Literal["ok", "error"]
    code: str
    message: str
    record: PackageRecord | None = None
    records: tuple[PackageRecord, ...] = ()
    events: tuple[PackageEvent, ...] = ()
    orphan_ids: tuple[str, ...] = ()
    review: PackageReview | None = None
    review_sha256: str | None = None
    approval: HostApproval | None = None
    verification_codes: tuple[str, ...] = ()
    deployment: DeploymentRecord | None = None
    deployments: tuple[DeploymentRecord, ...] = ()
    deployment_events: tuple[DeploymentEvent, ...] = ()
    cycle: PackageCycleOutcomeV01 | None = None
    safe_state: Literal["not-needed", "confirmed", "failed"] = "not-needed"


class LifecycleError(Exception):
    def __init__(self, code: str, message: str, *, unavailable: bool = False):
        super().__init__(message)
        self.code = code
        self.message = message
        self.unavailable = unavailable
