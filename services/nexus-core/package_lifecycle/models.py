"""Host-owned C2 records. A stored draft confers no execution authority."""

from typing import Literal

from pydantic import Field

from plugin_contracts.models import StrictFrozenModel
from .artifacts import PackageArtifactManifestV01


PackageState = Literal["draft", "quarantined", "retired"]


class PackageRecord(StrictFrozenModel):
    manifest: PackageArtifactManifestV01
    state: PackageState
    revision: int = Field(ge=1)
    created_at: str
    updated_at: str
    last_reason: str


class PackageEvent(StrictFrozenModel):
    package_id: str
    package_version: str
    revision: int = Field(ge=1)
    state: PackageState
    reason: str
    occurred_at: str


class LifecycleResult(StrictFrozenModel):
    status: Literal["ok", "error"]
    code: str
    message: str
    record: PackageRecord | None = None
    records: tuple[PackageRecord, ...] = ()
    events: tuple[PackageEvent, ...] = ()
    orphan_ids: tuple[str, ...] = ()


class LifecycleError(Exception):
    def __init__(self, code: str, message: str, *, unavailable: bool = False):
        super().__init__(message)
        self.code = code
        self.message = message
        self.unavailable = unavailable
