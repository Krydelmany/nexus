"""Host-owned C3 evidence and review records; none activates a package."""

from datetime import datetime, timezone
from pathlib import Path
import tempfile
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, field_validator

from assurance import parse_assurance_suite
from assurance.evidence import verify_evidence_manifest
from assurance.models import AssuranceSuiteV01, EvidenceManifestV01
from capability_broker.models import ActiveGrantV01
from plugin_contracts.canonical import canonical_sha256
from plugin_contracts.models import PluginSpecV02, ProviderBindingV01, StrictFrozenModel
from plugin_contracts.validation import parse_plugin_spec, parse_provider_binding


Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Identifier = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9._-]*$", max_length=128)]
DEFAULT_HOST_PROFILE = Path(__file__).resolve().parents[1] / "contracts/thermal_guardian/0.1.0"


def now():
    return datetime.now(timezone.utc).isoformat()


class HostProfile(StrictFrozenModel):
    suite: AssuranceSuiteV01
    binding: ProviderBindingV01


class HostAssessment(StrictFrozenModel):
    schema_version: Literal["0.1.0"] = "0.1.0"
    assessment_id: str
    package_id: Identifier
    package_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    artifact_sha256: Digest
    created_at: str
    profile: HostProfile
    manifest: EvidenceManifestV01
    # Obtained directly from the host runner, never from candidate files or an API upload.
    manifest_sha256: Digest
    verification_codes: tuple[str, ...]

    @field_validator("assessment_id")
    @classmethod
    def canonical_id(cls, value):
        if str(UUID(value)) != value:
            raise ValueError("expected canonical UUID")
        return value


class PackageReview(StrictFrozenModel):
    schema_version: Literal["0.1.0"] = "0.1.0"
    package_id: Identifier
    package_version: str
    package_revision: int = Field(ge=1)
    artifact_sha256: Digest
    backend_sha256: Digest
    assessment_id: str
    manifest_sha256: Digest
    profile_sha256: Digest
    plugin_spec: PluginSpecV02
    profile: HostProfile


class HostApproval(StrictFrozenModel):
    schema_version: Literal["0.1.0"] = "0.1.0"
    approval_id: str
    reviewer: Identifier
    approved_at: str
    review_sha256: Digest
    review: PackageReview
    grant: ActiveGrantV01

    @field_validator("approval_id")
    @classmethod
    def canonical_id(cls, value):
        return HostAssessment.canonical_id(value)


def _read_host(path):
    with path.open("rb") as stream:
        raw = stream.read(1_048_577)
    if len(raw) > 1_048_576:
        raise ValueError("host document too large")
    return raw


def load_profile(root, spec):
    """The root is configured by the host, not accepted from a candidate request."""
    binding = parse_provider_binding(_read_host(root / "bindings/fake.json"), spec)
    suite = parse_assurance_suite(_read_host(root / "assurance-suite.json"), spec)
    if binding.status != "ok" or suite.status != "ok":
        raise ValueError("invalid host assurance profile")
    return HostProfile(suite=suite.suite, binding=binding.binding)


def parse_snapshot_spec(snapshot):
    parsed = parse_plugin_spec(snapshot["plugin-spec.json"])
    if parsed.status != "ok":
        raise ValueError("invalid stored spec")
    return parsed.spec


def evidence_codes(assessment, artifact, snapshot):
    """Verify exact captured bytes, not a mutable path checked earlier."""
    spec = parse_snapshot_spec(snapshot)
    with tempfile.TemporaryDirectory(prefix="nexus-evidence-") as directory:
        backend = Path(directory) / "backend.py"
        backend.write_bytes(snapshot["backend.py"])
        result = verify_evidence_manifest(
            assessment.manifest, package_path=backend, plugin_spec=spec,
            provider_binding=assessment.profile.binding, suite=assessment.profile.suite,
            expected_manifest_sha256=assessment.manifest_sha256,
        )
    codes = {issue.code for issue in result.issues}
    manifest = assessment.manifest
    if ((manifest.package_id, manifest.package_version) != (artifact.package_id, artifact.package_version)
            or assessment.artifact_sha256 != artifact.artifact_sha256
            or manifest.package_sha256 != artifact.backend_sha256):
        codes.add("evidence-package-mismatch")
    if (manifest.suite_id, manifest.suite_version, manifest.runner_version, manifest.seed,
            manifest.virtual_clock_start_ms) != (
            assessment.profile.suite.suite_id, assessment.profile.suite.suite_version,
            assessment.profile.suite.runner_version, assessment.profile.suite.seed,
            assessment.profile.suite.virtual_clock_start_ms):
        codes.add("evidence-suite-mismatch")
    return tuple(sorted(codes))


def make_review(record, assessment, snapshot):
    artifact = record.manifest
    return PackageReview(
        package_id=artifact.package_id, package_version=artifact.package_version,
        package_revision=record.revision, artifact_sha256=artifact.artifact_sha256,
        backend_sha256=artifact.backend_sha256, assessment_id=assessment.assessment_id,
        manifest_sha256=assessment.manifest_sha256,
        profile_sha256=canonical_sha256(assessment.profile).value,
        plugin_spec=parse_snapshot_spec(snapshot), profile=assessment.profile,
    )
