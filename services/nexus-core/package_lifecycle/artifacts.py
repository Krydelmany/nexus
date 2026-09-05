"""Exact-byte inventory for the deliberately small thermal-guardian package.

The suite, provider binding, evidence and approval are host-owned records, not
candidate-selected files. This module neither installs nor imports a backend.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from typing import Literal

from pydantic import Field, ValidationError, field_validator, model_validator

from plugin_contracts.canonical import canonical_sha256
from plugin_contracts.models import ContractIssue, SHA256_PATTERN, StrictFrozenModel
from plugin_contracts.validation import parse_plugin_spec


ARTIFACT_SCHEMA_VERSION = "0.1.0"
MAX_BACKEND_BYTES = 262_144
MAX_SPEC_BYTES = 1_048_576
REQUIRED_FILES = frozenset({"backend.py", "plugin-spec.json"})


class ArtifactFileV01(StrictFrozenModel):
    path: Literal["backend.py", "plugin-spec.json"]
    size_bytes: int = Field(gt=0, le=MAX_SPEC_BYTES)
    sha256: str = Field(pattern=SHA256_PATTERN)

    @model_validator(mode="after")
    def backend_respects_runtime_limit(self):
        if self.path == "backend.py" and self.size_bytes > MAX_BACKEND_BYTES:
            raise ValueError("backend exceeds runtime artifact limit")
        return self


class PackageArtifactManifestV01(StrictFrozenModel):
    schema_version: Literal["0.1.0"] = ARTIFACT_SCHEMA_VERSION
    package_id: str = Field(pattern=r"^[a-z][a-z0-9]*(?:[-_.][a-z0-9]+)*$", max_length=128)
    package_version: str = Field(pattern=r"^\d+\.\d+\.\d+$", max_length=32)
    contract_id: Literal["thermal-guardian"]
    contract_version: Literal["0.1.0"]
    files: tuple[ArtifactFileV01, ...] = Field(min_length=2, max_length=2)
    backend_sha256: str = Field(pattern=SHA256_PATTERN)
    pluginspec_sha256: str = Field(pattern=SHA256_PATTERN)
    artifact_sha256: str = Field(pattern=SHA256_PATTERN)

    @field_validator("files", mode="before")
    @classmethod
    def normalize_inventory(cls, value):
        if not isinstance(value, (tuple, list)):
            raise ValueError("files must be an array")
        return tuple(value)

    @model_validator(mode="after")
    def inventory_is_consistent(self):
        paths = [entry.path for entry in self.files]
        if paths != sorted(REQUIRED_FILES):
            raise ValueError("inventory must contain each required file once in sorted order")
        if self.backend_sha256 != self.files[0].sha256:
            raise ValueError("backend digest does not match inventory")
        expected = canonical_sha256(self.model_dump(mode="json", exclude={"artifact_sha256"})).value
        if self.artifact_sha256 != expected:
            raise ValueError("artifact digest does not match canonical inventory")
        return self


class ArtifactInspectionV01(StrictFrozenModel):
    status: Literal["ok", "error"]
    message: str = Field(min_length=1, max_length=256)
    manifest: PackageArtifactManifestV01 | None = None
    issues: tuple[ContractIssue, ...] = ()

    @model_validator(mode="after")
    def outcome_is_consistent(self):
        if self.status == "ok" and (self.manifest is None or self.issues):
            raise ValueError("successful inspection requires a manifest without issues")
        if self.status == "error" and (self.manifest is not None or not self.issues):
            raise ValueError("failed inspection requires issues without a manifest")
        return self


def _failure(code: str, message: str) -> ArtifactInspectionV01:
    return ArtifactInspectionV01(
        status="error", message=message,
        issues=(ContractIssue(code=code, message=message, json_pointer=""),),
    )


def inspect_artifact_files(
    *, package_id: str, package_version: str, files: Mapping[str, bytes],
) -> ArtifactInspectionV01:
    """Build a host-calculated manifest from an already captured byte snapshot.

    The caller of the future staging layer must reject filesystem symlinks and
    capture bounded regular files. This pure function takes no filesystem paths.
    Inspection does not establish evidence, approval, grants or activation.
    """
    if not isinstance(files, Mapping) or set(files) != REQUIRED_FILES:
        return _failure("artifact-files-invalid", "Package requires exactly backend.py and plugin-spec.json")
    snapshot = dict(files)
    for name, limit in (("backend.py", MAX_BACKEND_BYTES), ("plugin-spec.json", MAX_SPEC_BYTES)):
        source = snapshot[name]
        if not isinstance(source, bytes) or not 0 < len(source) <= limit:
            return _failure("artifact-bytes-invalid", "Package file is empty, oversized or not bytes")
    parsed = parse_plugin_spec(snapshot["plugin-spec.json"])
    if parsed.status != "ok":
        return ArtifactInspectionV01(status="error", message="Package PluginSpec is invalid", issues=parsed.issues)
    inventory = [
        ArtifactFileV01(path=name, size_bytes=len(snapshot[name]), sha256=hashlib.sha256(snapshot[name]).hexdigest())
        for name in sorted(REQUIRED_FILES)
    ]
    document = {
        "schema_version": ARTIFACT_SCHEMA_VERSION,
        "package_id": package_id,
        "package_version": package_version,
        "contract_id": parsed.spec.identity.plugin_id,
        "contract_version": parsed.spec.identity.plugin_version,
        "files": [entry.model_dump(mode="json") for entry in inventory],
        "backend_sha256": inventory[0].sha256,
        "pluginspec_sha256": parsed.pluginspec_sha256.value,
    }
    try:
        manifest = PackageArtifactManifestV01.model_validate(
            {**document, "artifact_sha256": canonical_sha256(document).value}, strict=True,
        )
    except (ValueError, ValidationError):
        return _failure("artifact-identity-invalid", "Package identity or inventory is invalid")
    return ArtifactInspectionV01(status="ok", message="Package inventory validated; installation not authorized", manifest=manifest)
