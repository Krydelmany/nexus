"""Host-owned deployment state, separate from immutable package approval."""

from typing import Literal

from pydantic import Field, model_validator

from plugin_contracts.models import StrictFrozenModel
from .authorization import Digest, Identifier


class ExecutionTarget(StrictFrozenModel):
    package_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    artifact_sha256: Digest
    approval_id: str


class DeploymentRecord(StrictFrozenModel):
    package_id: Identifier
    revision: int = Field(ge=1)
    state: Literal["active", "degraded", "disabled", "recovering"]
    active: ExecutionTarget | None = None
    previous: ExecutionTarget | None = None
    pending_session: str | None = None
    pending_action: Literal["activation", "cycle", "rollback", "deactivation", "recovery"] | None = None
    safe_state: Literal["not-needed", "confirmed", "failed"] = "not-needed"
    last_reason: str = Field(pattern=r"^[a-z0-9-]{1,64}$")
    updated_at: str

    @model_validator(mode="after")
    def consistent_slots(self):
        if (self.pending_session is None) != (self.pending_action is None):
            raise ValueError("pending session and action must agree")
        if (self.state == "recovering") != (self.pending_session is not None):
            raise ValueError("pending operations must be visibly recovering")
        if self.state in {"active", "degraded"} and self.active is None:
            raise ValueError("running states require a selected target")
        if self.state == "disabled" and self.active is not None:
            raise ValueError("disabled deployments cannot select a target")
        if self.active is not None and self.active == self.previous:
            raise ValueError("rollback cannot refer to the active target")
        return self


class DeploymentEvent(StrictFrozenModel):
    deployment: DeploymentRecord
    signal_ids: tuple[str, ...] = ()
    cycle_code: str | None = None
    cycle_approval_id: str | None = None
    violation_count: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def consistent_observation(self):
        if (self.cycle_approval_id is None) != (self.violation_count is None):
            raise ValueError("cycle authority and count must agree")
        return self
