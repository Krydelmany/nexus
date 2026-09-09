"""Durable lifecycle facts stored atomically with authoritative transitions."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
import json
from typing import Literal
from uuid import UUID, uuid4

from pydantic import Field, ValidationError

from plugin_contracts.canonical import canonical_sha256
from plugin_contracts.models import StrictFrozenModel
from telemetry_schema import LifecycleEventData, TelemetryEnvelope, validate_event_payload

from .artifacts import PackageArtifactManifestV01
from .authorization import HostApproval
from .models import LifecycleError, PackageRecord


_PROCESS_RUN_ID = uuid4()
_operation_id: ContextVar[UUID | None] = ContextVar("lifecycle_operation_id", default=None)

#: Shared bound for one persisted/exported journal line, enforced on write,
#: read validation and JSONL export alike.
MAX_JOURNAL_EVENT_BYTES = 131_072


class JournalMetadata(StrictFrozenModel):
    repository_id: UUID
    coverage_started_at: str
    legacy_schema_version: int | None = Field(default=None, ge=1, le=3)
    package_revisions: dict[str, int]
    deployment_revisions: dict[str, int]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _coerce_uuid(value: UUID | str) -> UUID:
    parsed = value if isinstance(value, UUID) else UUID(value)
    if str(parsed) != str(value):
        raise ValueError("identifier must use canonical UUID form")
    return parsed


@contextmanager
def operation_context(operation_id: UUID | str | None = None):
    resolved = _coerce_uuid(operation_id) if operation_id is not None else uuid4()
    token = _operation_id.set(resolved)
    try:
        yield resolved
    finally:
        _operation_id.reset(token)


def current_operation_id() -> UUID:
    operation_id = _operation_id.get()
    return operation_id or uuid4()


def create_metadata(connection, *, legacy_schema_version: int | None) -> JournalMetadata:
    packages = {
        f"{row[0]}@{row[1]}": row[2]
        for row in connection.execute("SELECT package_id,package_version,revision FROM packages")
    }
    deployments = {
        row[0]: row[1]
        for row in connection.execute("SELECT package_id,revision FROM deployments")
    }
    metadata = JournalMetadata(
        repository_id=uuid4(),
        coverage_started_at=_utc_now().isoformat(),
        legacy_schema_version=legacy_schema_version,
        package_revisions=packages,
        deployment_revisions=deployments,
    )
    connection.execute(
        "INSERT INTO journal_metadata VALUES (1,?,?,?,?,?,?)",
        (
            str(metadata.repository_id), metadata.coverage_started_at,
            metadata.legacy_schema_version,
            metadata.model_dump_json(include={"package_revisions"}),
            metadata.model_dump_json(include={"deployment_revisions"}),
            canonical_sha256(metadata).value,
        ),
    )
    return metadata


def read_metadata(connection) -> JournalMetadata:
    row = connection.execute("SELECT * FROM journal_metadata WHERE singleton=1").fetchone()
    try:
        if row is None or connection.execute("SELECT COUNT(*) FROM journal_metadata").fetchone()[0] != 1:
            raise ValueError("missing journal metadata")
        package_revisions = json.loads(row["package_revisions"])["package_revisions"]
        deployment_revisions = json.loads(row["deployment_revisions"])["deployment_revisions"]
        metadata = JournalMetadata.model_validate({
            "repository_id": UUID(row["repository_id"]),
            "coverage_started_at": row["coverage_started_at"],
            "legacy_schema_version": row["legacy_schema_version"],
            "package_revisions": package_revisions,
            "deployment_revisions": deployment_revisions,
        })
        if canonical_sha256(metadata).value != row["sha256"]:
            raise ValueError("journal metadata digest mismatch")
        return metadata
    except (ValueError, TypeError, ValidationError, KeyError) as exc:
        raise LifecycleError("database-invalid", "Invalid lifecycle journal metadata", unavailable=True) from exc


_PACKAGE_EVENTS = {
    "package-staged": "package_staged",
    "assurance-started": "package_assessment_started",
    "host-approved": "package_approved",
    "host-retired": "package_retired",
}


def _package_event_type(record: PackageRecord) -> str:
    if record.state == "quarantined":
        return "package_quarantined"
    return _PACKAGE_EVENTS.get(record.last_reason, "package_assessed")


def append_package_event(connection, record: PackageRecord) -> TelemetryEnvelope:
    manifest = record.manifest
    return _append(connection, _package_event_type(record), LifecycleEventData(
        repository_id=read_metadata(connection).repository_id,
        domain="package",
        phase="intent" if record.last_reason == "assurance-started" else "transition",
        operation_id=current_operation_id(),
        package_id=manifest.package_id,
        package_version=manifest.package_version,
        package_revision=record.revision,
        state=record.state,
        reason_code=record.last_reason,
        pending_action="assessment" if record.last_reason == "assurance-started" else None,
        artifact_sha256=manifest.artifact_sha256,
        backend_sha256=manifest.backend_sha256,
        pluginspec_sha256=manifest.pluginspec_sha256,
        assessment_id=record.assessment_id,
        approval_id=record.approval_id,
        grant_id=_grant_id(connection, record.approval_id),
    ))


def _grant_id(connection, approval_id: str | None) -> UUID | None:
    if approval_id is None:
        return None
    row = connection.execute("SELECT payload FROM approvals WHERE id=?", (approval_id,)).fetchone()
    try:
        if row is None:
            raise ValueError("approval missing")
        return UUID(HostApproval.model_validate_json(row["payload"]).grant.grant_id)
    except (ValueError, ValidationError) as exc:
        raise LifecycleError("database-invalid", "Invalid journal approval reference", unavailable=True) from exc


def _target_identity(connection, package_id, target):
    if target is None:
        return {}
    row = connection.execute(
        "SELECT manifest FROM packages WHERE package_id=? AND package_version=?",
        (package_id, target.package_version),
    ).fetchone()
    try:
        if row is None:
            raise ValueError("target package missing")
        manifest = PackageArtifactManifestV01.model_validate_json(row["manifest"])
    except (ValueError, ValidationError) as exc:
        raise LifecycleError("database-invalid", "Invalid journal target reference", unavailable=True) from exc
    return {
        "package_version": target.package_version,
        "artifact_sha256": manifest.artifact_sha256,
        "backend_sha256": manifest.backend_sha256,
        "pluginspec_sha256": manifest.pluginspec_sha256,
        "approval_id": target.approval_id,
        "grant_id": _grant_id(connection, target.approval_id),
    }


def _deployment_event_type(deployment, cycle_code):
    if deployment.last_reason == "safe-state-unconfirmed":
        return "package_safe_state_failed"
    if deployment.pending_session is not None:
        return "package_operation_started"
    if deployment.last_reason == "deployment-activated":
        return "package_activated"
    if deployment.last_reason == "cycle-completed":
        return "package_cycle_completed" if deployment.state == "active" else "package_degraded"
    if deployment.last_reason == "deployment-rolled-back":
        return "package_rolled_back"
    if deployment.last_reason == "deployment-recovered":
        return "package_recovered"
    if deployment.state == "degraded":
        return "package_degraded"
    if deployment.state == "disabled":
        return "package_disabled"
    return "package_cycle_completed" if cycle_code else "package_recovered"


def append_deployment_event(
    connection,
    deployment,
    *,
    operation_id: UUID | str,
    event_target=None,
    signal_ids=(),
    cycle_code=None,
    cycle_status=None,
    violation_count=None,
):
    operation_id = _coerce_uuid(operation_id) if operation_id is not None else current_operation_id()
    target = event_target or deployment.active or deployment.previous
    identity = _target_identity(connection, deployment.package_id, target)
    # A safe-state failure is a result of the safety attempt, but the operation
    # itself stays pending in the deployment record (state recovering). The schema
    # reserves pending_action for intent events, so this result links back to its
    # intent via operation_id/causation_id instead of repeating the pending action.
    failed_safety = deployment.last_reason == "safe-state-unconfirmed"
    return _append(connection, _deployment_event_type(deployment, cycle_code), LifecycleEventData(
        repository_id=read_metadata(connection).repository_id,
        domain="deployment",
        phase="result" if deployment.pending_session is None or failed_safety else "intent",
        operation_id=operation_id,
        package_id=deployment.package_id,
        deployment_revision=deployment.revision,
        state=deployment.state,
        reason_code=deployment.last_reason,
        pending_action=None if failed_safety else deployment.pending_action,
        active_version=deployment.active.package_version if deployment.active else None,
        previous_version=deployment.previous.package_version if deployment.previous else None,
        safe_state=deployment.safe_state,
        cycle_status=cycle_status,
        cycle_code=cycle_code,
        signal_ids=[UUID(value) for value in signal_ids],
        violation_count=violation_count,
        observation_scope="adapter-ack" if deployment.safe_state != "not-needed" else "host-state",
        **identity,
    ))


def _append(connection, event_type: str, data: LifecycleEventData) -> TelemetryEnvelope:
    sequence = connection.execute("SELECT COALESCE(MAX(sequence),0)+1 FROM lifecycle_journal").fetchone()[0]
    first = connection.execute(
        "SELECT event_id FROM lifecycle_journal WHERE operation_id=? ORDER BY sequence LIMIT 1",
        (str(data.operation_id),),
    ).fetchone()
    occurred_at = _utc_now()
    envelope = TelemetryEnvelope(
        event_id=uuid4(),
        type=event_type,
        source="nexus-core.package_lifecycle",
        occurred_at=occurred_at,
        observed_at=occurred_at,
        process_run_id=_PROCESS_RUN_ID,
        sequence=sequence,
        correlation_id=data.operation_id,
        causation_id=UUID(first[0]) if first else None,
        session_id=str(data.operation_id) if data.domain == "deployment" else None,
        data=validate_event_payload(event_type, data.model_dump(mode="python")),
    )
    payload = envelope.model_dump_json()
    if len(payload) > MAX_JOURNAL_EVENT_BYTES:
        raise LifecycleError("journal-event-too-large", "Lifecycle journal event exceeds its size limit", unavailable=True)
    connection.execute(
        "INSERT INTO lifecycle_journal VALUES (?,?,?,?,?,?,?)",
        (sequence, str(envelope.event_id), str(data.operation_id),
         str(envelope.causation_id) if envelope.causation_id else None,
         event_type, payload, canonical_sha256(envelope).value),
    )
    return envelope


def journal_events(connection) -> tuple[TelemetryEnvelope, ...]:
    events = []
    for row in connection.execute("SELECT * FROM lifecycle_journal ORDER BY sequence"):
        try:
            if len(row["payload"]) > MAX_JOURNAL_EVENT_BYTES:
                raise ValueError("oversized journal event")
            event = TelemetryEnvelope.model_validate_json(row["payload"])
            hydrated = LifecycleEventData.model_validate_json(
                json.dumps(event.data, separators=(",", ":"))
            )
            validated = validate_event_payload(event.type, hydrated.model_dump(mode="python"))
            if (
                event.sequence != row["sequence"]
                or str(event.event_id) != row["event_id"]
                or str(event.correlation_id) != row["operation_id"]
                or (str(event.causation_id) if event.causation_id else None) != row["causation_id"]
                or event.type != row["event_type"]
                or event.data != validated
                or canonical_sha256(event).value != row["sha256"]
            ):
                raise ValueError("journal identity or digest mismatch")
            events.append(event)
        except (ValueError, ValidationError) as exc:
            raise LifecycleError("database-invalid", "Invalid lifecycle journal event", unavailable=True) from exc
    if any(event.sequence != index for index, event in enumerate(events, 1)):
        raise LifecycleError("database-invalid", "Lifecycle journal sequence is incomplete", unavailable=True)
    return tuple(events)


def validate_journal(connection):
    metadata = read_metadata(connection)
    events = journal_events(connection)
    operations: dict[str, list] = {}
    for event in events:
        operations.setdefault(str(event.correlation_id), []).append(event)
    for operation_id, grouped in operations.items():
        first_id = str(grouped[0].event_id)
        if grouped[0].causation_id is not None:
            raise LifecycleError("database-invalid", "Lifecycle journal operation must start without causation", unavailable=True)
        for event in grouped[1:]:
            if event.causation_id is None or str(event.causation_id) != first_id:
                raise LifecycleError("database-invalid", "Lifecycle journal causation must reference its operation", unavailable=True)
    package_revisions: dict[tuple, int] = {}
    deployment_revisions: dict[tuple, int] = {}
    for event in events:
        data = event.data
        if data["reason_code"] == "safe-state-unconfirmed" and (
                event.type != "package_safe_state_failed" or data["safe_state"] != "failed"):
            raise LifecycleError("database-invalid", "Lifecycle journal misclassifies a safe-state failure", unavailable=True)
        if data["domain"] == "package":
            key = (data["package_id"], data["package_version"])
            if data["package_revision"] is None or data["package_revision"] <= package_revisions.get(key, 0):
                raise LifecycleError("database-invalid", "Lifecycle journal package revision is not monotonic", unavailable=True)
            package_revisions[key] = data["package_revision"]
        else:
            key = (data["package_id"],)
            if data["deployment_revision"] is None or data["deployment_revision"] <= deployment_revisions.get(key, 0):
                raise LifecycleError("database-invalid", "Lifecycle journal deployment revision is not monotonic", unavailable=True)
            deployment_revisions[key] = data["deployment_revision"]
    journal_package = {(event.data["package_id"], event.data["package_version"], event.data["package_revision"])
                       for event in events if event.data["domain"] == "package"}
    journal_deployment = {(event.data["package_id"], event.data["deployment_revision"])
                          for event in events if event.data["domain"] == "deployment"}
    for row in connection.execute("SELECT package_id,package_version,revision FROM events"):
        baseline = metadata.package_revisions.get(f"{row[0]}@{row[1]}", 0)
        if row[2] > baseline and (row[0], row[1], row[2]) not in journal_package:
            raise LifecycleError("database-invalid", "Package transition is missing from lifecycle journal", unavailable=True)
    for row in connection.execute("SELECT package_id,revision FROM deployment_events"):
        baseline = metadata.deployment_revisions.get(row[0], 0)
        if row[1] > baseline and (row[0], row[1]) not in journal_deployment:
            raise LifecycleError("database-invalid", "Deployment transition is missing from lifecycle journal", unavailable=True)
    for row in connection.execute("SELECT * FROM lifecycle_exports"):
        last_sequence = row["last_sequence"]
        if type(last_sequence) is not int or not 0 <= last_sequence <= len(events):
            raise LifecycleError("database-invalid", "Lifecycle export cursor is invalid", unavailable=True)
        expected = None if last_sequence == 0 else str(events[last_sequence - 1].event_id)
        if row["last_event_id"] != expected:
            raise LifecycleError("database-invalid", "Lifecycle export cursor does not match its event", unavailable=True)
    return events
