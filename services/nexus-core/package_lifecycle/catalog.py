"""Read-only projection of persisted state, never an execution authorization."""

import sqlite3
from typing import Literal

from pydantic import Field

from capability_broker.grants import create_active_grant
from plugin_contracts.canonical import canonical_sha256
from plugin_contracts.models import StrictFrozenModel
from .authorization import Identifier
from .database import SCHEMA_VERSION, TABLE_COLUMNS, validate_structure
from .deployments import find_deployment, validate_deployments
from .filesystem import check_platform, validate_database_paths
from .models import LifecycleError, PackageState
from .journal import validate_journal


class CatalogAssessment(StrictFrozenModel):
    status: Literal["passed", "failed"]
    created_at: str
    verification_codes: tuple[str, ...]


class CatalogVersion(StrictFrozenModel):
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    state: PackageState
    assessment: CatalogAssessment | None = None
    revision: int = Field(ge=1)
    last_reason: str = Field(pattern=r"^[a-z0-9-]{1,64}$")


class CatalogDeployment(StrictFrozenModel):
    state: Literal["active", "degraded", "disabled", "recovering"]
    revision: int = Field(ge=1)
    active_version: str | None
    previous_version: str | None
    last_reason: str = Field(pattern=r"^[a-z0-9-]{1,64}$")


class CatalogPackage(StrictFrozenModel):
    package_id: Identifier
    versions: tuple[CatalogVersion, ...]
    deployment: CatalogDeployment | None


class CatalogResult(StrictFrozenModel):
    status: Literal["ok", "error"]
    code: str
    message: str
    # Process readiness only; neither provider liveness nor permission to execute.
    host_availability: Literal["not-observed", "ready", "unavailable"] = "not-observed"
    packages: tuple[CatalogPackage, ...] = ()


def _validate_authority(connection, repository, record):
    """Check stored relationships, not current files, providers or host profile."""
    if record.assessment_id is None:
        return
    artifact = record.manifest
    assessment = repository._host_record(connection, "assessments", record.assessment_id)
    evidence = assessment.manifest
    if ((assessment.package_id, assessment.package_version, assessment.artifact_sha256)
            != (artifact.package_id, artifact.package_version, artifact.artifact_sha256)
            or assessment.manifest_sha256 != canonical_sha256(evidence).value):
        raise LifecycleError("database-invalid", "Stored evidence does not match package metadata")
    # A rejected assessment is legitimate history, not database corruption. Only
    # states claiming eligibility require its observed contract to have passed.
    if record.state in {"tested", "approved"} and (
            assessment.verification_codes or evidence.status != "passed"
            or evidence.condition != "B2" or evidence.policy_origin != "derived"
            or (evidence.package_id, evidence.package_version, evidence.package_sha256)
            != (artifact.package_id, artifact.package_version, artifact.backend_sha256)
            or evidence.provider_binding_sha256 != canonical_sha256(assessment.profile.binding).value
            or evidence.suite_sha256 != canonical_sha256(assessment.profile.suite).value):
        raise LifecycleError("database-invalid", "Stored package state requires eligible host evidence")
    if record.approval_id is None:
        return
    approval = repository._host_record(connection, "approvals", record.approval_id)
    review = approval.review
    if ((review.package_id, review.package_version, review.artifact_sha256, review.backend_sha256)
            != (artifact.package_id, artifact.package_version, artifact.artifact_sha256, artifact.backend_sha256)
            or review.package_revision != record.revision - 1
            or review.assessment_id != assessment.assessment_id
            or review.manifest_sha256 != assessment.manifest_sha256
            or review.profile != assessment.profile
            or review.profile_sha256 != canonical_sha256(assessment.profile).value
            or approval.review_sha256 != canonical_sha256(review).value
            or evidence.pluginspec_sha256 != canonical_sha256(review.plugin_spec).value):
        raise LifecycleError("database-invalid", "Stored approval does not match its review and evidence")
    expected = create_active_grant(package_id=artifact.package_id, package_version=artifact.package_version,
        package_sha256=artifact.backend_sha256, plugin_spec=review.plugin_spec,
        provider_binding=review.profile.binding, grant_id=approval.grant.grant_id)
    if approval.grant != expected:
        raise LifecycleError("database-invalid", "Stored grant does not match the approved review")


def project_catalog(connection, repository) -> tuple[CatalogPackage, ...]:
    """Validate one caller-owned SQLite read snapshot and allowlist public fields."""
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if version != SCHEMA_VERSION:
        code = "database-migration-required" if version in (1, 2, 3) else "database-schema-unsupported"
        raise LifecycleError(code, "Catalog requires the current lifecycle schema")
    validate_structure(connection, TABLE_COLUMNS)
    if (connection.execute("PRAGMA quick_check").fetchone()[0] != "ok"
            or connection.execute("PRAGMA foreign_key_check").fetchone() is not None):
        raise LifecycleError("database-invalid", "Lifecycle database integrity check failed")
    repository._validate_history(connection)
    validate_deployments(connection, repository)
    validate_journal(connection)
    for table in ("assessments", "approvals"):
        for row in connection.execute(f"SELECT id FROM {table}"):
            repository._host_record(connection, table, row[0])
    grouped = {}
    for row in connection.execute("SELECT * FROM packages ORDER BY package_id,package_version"):
        record = repository._record(row)
        _validate_authority(connection, repository, record)
        assessment = (repository._host_record(connection, "assessments", record.assessment_id)
                      if record.assessment_id is not None else None)
        grouped.setdefault(record.manifest.package_id, []).append(CatalogVersion(
            version=record.manifest.package_version, state=record.state,
            revision=record.revision, last_reason=record.last_reason,
            assessment=None if assessment is None else CatalogAssessment(
                status=assessment.manifest.status, created_at=assessment.created_at,
                verification_codes=assessment.verification_codes)))
    packages = []
    for package_id, versions in grouped.items():
        deployment = find_deployment(connection, package_id)
        packages.append(CatalogPackage(package_id=package_id, versions=tuple(versions),
            deployment=None if deployment is None else CatalogDeployment(
                state=deployment.state, revision=deployment.revision,
                active_version=deployment.active.package_version if deployment.active else None,
                previous_version=deployment.previous.package_version if deployment.previous else None,
                last_reason=deployment.last_reason)))
    if connection.execute("SELECT 1 FROM deployments WHERE package_id NOT IN (SELECT package_id FROM packages)").fetchone():
        raise LifecycleError("database-invalid", "Deployment refers to a missing package")
    return tuple(packages)


def read_catalog(repository, *, host_available: bool | None = None) -> CatalogResult:
    """No open/reconcile, leases, artifact capture, migrations or adapter effects.

    A hot journal requiring recovery is an error in mode=ro, not permission for
    this observer to repair the database. The execution host owns recovery.
    """
    availability = "not-observed" if host_available is None else "ready" if host_available else "unavailable"
    connection = None
    try:
        check_platform()
        database = repository.root / "lifecycle.sqlite3"
        if not database.exists():
            raise LifecycleError("database-missing", "Repository database is missing")
        validate_database_paths(repository.root)
        connection = sqlite3.connect(database.as_uri() + "?mode=ro", uri=True,
                                     timeout=1.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only=ON")
        connection.execute("BEGIN")
        packages = project_catalog(connection, repository)
        return CatalogResult(status="ok", code="catalog-read", host_availability=availability,
            message="Persisted metadata only; every execution still requires host revalidation", packages=packages)
    except LifecycleError as exc:
        code, message = exc.code, exc.message
    except sqlite3.Error as exc:
        primary = getattr(exc, "sqlite_errorcode", 0) & 0xFF
        busy = primary in (5, 6) or "locked" in str(exc).lower()
        code = "database-busy" if busy else "database-error"
        message = "Catalog snapshot unavailable; recovery must be performed explicitly by the host"
    except (OSError, ValueError):
        code, message = "catalog-invalid", "Catalog metadata or storage is invalid"
    finally:
        if connection is not None:
            connection.close()
    return CatalogResult(status="error", code=code, message=message, host_availability=availability)
