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
from .authorization import HostApproval, HostAssessment
from .execution_models import DeploymentEvent
from .models import LifecycleError, PackageRecord


_PROCESS_RUN_ID = uuid4()
_operation_id: ContextVar[UUID | None] = ContextVar("lifecycle_operation_id", default=None)

#: Shared bound for one persisted/exported JSONL line, including its one trailing
#: LF byte.  The SQLite payload itself deliberately has no trailing newline.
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
    if _journal_event_bytes(payload) > MAX_JOURNAL_EVENT_BYTES:
        raise LifecycleError("journal-event-too-large", "Lifecycle journal event exceeds its size limit", unavailable=True)
    connection.execute(
        "INSERT INTO lifecycle_journal VALUES (?,?,?,?,?,?,?)",
        (sequence, str(envelope.event_id), str(data.operation_id),
         str(envelope.causation_id) if envelope.causation_id else None,
         event_type, payload, canonical_sha256(envelope).value),
    )
    return envelope


def _journal_event_bytes(payload: str) -> int:
    """Return UTF-8 bytes for the JSONL representation stored without its LF."""
    return len((payload + "\n").encode("utf-8"))


def journal_events(connection) -> tuple[TelemetryEnvelope, ...]:
    events = []
    for row in connection.execute("SELECT * FROM lifecycle_journal ORDER BY sequence"):
        try:
            if _journal_event_bytes(row["payload"]) > MAX_JOURNAL_EVENT_BYTES:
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
    package_authority = {}
    package_manifests = {}
    for row in connection.execute("SELECT * FROM packages"):
        try:
            package_manifests[(row["package_id"], row["package_version"])] = (
                PackageArtifactManifestV01.model_validate_json(row["manifest"]))
        except ValidationError as exc:
            raise LifecycleError("database-invalid", "Invalid package identity in lifecycle journal", unavailable=True) from exc
    for row in connection.execute("SELECT * FROM events"):
        package_authority[(row["package_id"], row["package_version"], row["revision"])] = row

    deployment_authority = {}
    for row in connection.execute("SELECT * FROM deployment_events"):
        try:
            authority = DeploymentEvent.model_validate_json(row["payload"])
            if (canonical_sha256(authority).value != row["sha256"]
                    or authority.deployment.package_id != row["package_id"]
                    or authority.deployment.revision != row["revision"]):
                raise ValueError("deployment authority digest mismatch")
            deployment_authority[(row["package_id"], row["revision"])] = authority
        except (ValueError, ValidationError) as exc:
            raise LifecycleError("database-invalid", "Invalid deployment authority in lifecycle journal", unavailable=True) from exc

    def host_reference(table, record_id, package_id, package_version):
        row = connection.execute(f"SELECT * FROM {table} WHERE id=?", (record_id,)).fetchone()
        model = HostAssessment if table == "assessments" else HostApproval
        try:
            if row is None:
                raise ValueError("missing host reference")
            reference = model.model_validate_json(row["payload"])
            identity = reference if table == "assessments" else reference.review
            identifier = reference.assessment_id if table == "assessments" else reference.approval_id
            if (canonical_sha256(reference).value != row["sha256"] or identifier != record_id
                    or (identity.package_id, identity.package_version) != (row["package_id"], row["package_version"])
                    or (identity.package_id, identity.package_version) != (package_id, package_version)):
                raise ValueError("host reference mismatch")
            return reference
        except (ValueError, ValidationError) as exc:
            raise LifecycleError("database-invalid", "Invalid lifecycle journal host reference", unavailable=True) from exc

    def validate_identity(data):
        if data["package_version"] is None:
            if any(data[name] is not None for name in (
                    "artifact_sha256", "backend_sha256", "pluginspec_sha256", "assessment_id", "approval_id", "grant_id")):
                raise LifecycleError("database-invalid", "Lifecycle journal has incomplete package identity", unavailable=True)
            return
        manifest = package_manifests.get((data["package_id"], data["package_version"]))
        if manifest is None or (data["artifact_sha256"], data["backend_sha256"], data["pluginspec_sha256"]) != (
                manifest.artifact_sha256, manifest.backend_sha256, manifest.pluginspec_sha256):
            raise LifecycleError("database-invalid", "Lifecycle journal package identity does not match authority", unavailable=True)
        if data["assessment_id"] is not None:
            assessment = host_reference("assessments", data["assessment_id"], data["package_id"], data["package_version"])
            if assessment.artifact_sha256 != manifest.artifact_sha256:
                raise LifecycleError("database-invalid", "Lifecycle journal assessment does not match artifact", unavailable=True)
        if data["approval_id"] is not None:
            approval = host_reference("approvals", data["approval_id"], data["package_id"], data["package_version"])
            if (approval.review.artifact_sha256, approval.review.backend_sha256) != (
                    manifest.artifact_sha256, manifest.backend_sha256):
                raise LifecycleError("database-invalid", "Lifecycle journal approval does not match artifact", unavailable=True)
            if data["grant_id"] != approval.grant.grant_id:
                raise LifecycleError("database-invalid", "Lifecycle journal grant does not match approval", unavailable=True)
        elif data["grant_id"] is not None:
            raise LifecycleError("database-invalid", "Lifecycle journal grant has no approval", unavailable=True)

    journal_package = set()
    journal_deployment = set()
    package_revisions: dict[tuple[str, str], int] = {}
    deployment_revisions: dict[str, int] = {}
    for event in events:
        data = event.data
        if (data["repository_id"] != str(metadata.repository_id)
                or data["operation_id"] != str(event.correlation_id)):
            raise LifecycleError("database-invalid", "Lifecycle journal envelope does not match its data", unavailable=True)
        if data["domain"] == "deployment":
            if event.session_id != str(data["operation_id"]):
                raise LifecycleError("database-invalid", "Lifecycle journal deployment session is invalid", unavailable=True)
        elif event.session_id is not None:
            raise LifecycleError("database-invalid", "Lifecycle journal package event has a session", unavailable=True)
        validate_identity(data)
        if data["domain"] == "package":
            key = (data["package_id"], data["package_version"])
            authority = package_authority.get((*key, data["package_revision"]))
            if authority is None or (data["state"], data["reason_code"], data["assessment_id"], data["approval_id"]) != (
                    authority["state"], authority["reason"], authority["assessment_id"], authority["approval_id"]):
                raise LifecycleError("database-invalid", "Lifecycle journal package transition does not match authority", unavailable=True)
            expected_type = ("package_quarantined" if authority["state"] == "quarantined"
                             else _PACKAGE_EVENTS.get(authority["reason"], "package_assessed"))
            assessing = authority["reason"] == "assurance-started"
            if (event.type != expected_type or data["phase"] != ("intent" if assessing else "transition")
                    or data["pending_action"] != ("assessment" if assessing else None)):
                raise LifecycleError("database-invalid", "Lifecycle journal package classification does not match authority", unavailable=True)
            revision = data["package_revision"]
            if revision <= package_revisions.get(key, 0):
                raise LifecycleError("database-invalid", "Lifecycle journal package revision is not monotonic", unavailable=True)
            package_revisions[key] = revision
            journal_package.add((*key, revision))
        else:
            key = (data["package_id"],)
            authority = deployment_authority.get((key[0], data["deployment_revision"]))
            if authority is None:
                raise LifecycleError("database-invalid", "Lifecycle journal deployment transition is missing authority", unavailable=True)
            deployment = authority.deployment
            previous = deployment_authority.get((key[0], deployment.revision - 1))
            session = deployment.pending_session
            if session is None and previous is not None:
                session = previous.deployment.pending_session
            if session is not None and data["operation_id"] != session:
                raise LifecycleError("database-invalid", "Lifecycle journal operation does not match persisted session", unavailable=True)
            legacy_safety = (deployment.last_reason == "safe-state-unconfirmed" and event.type == "package_operation_started"
                             and data["phase"] == "intent" and data["pending_action"] == deployment.pending_action)
            current_safety = (deployment.last_reason == "safe-state-unconfirmed" and event.type == "package_safe_state_failed"
                              and data["phase"] == "result" and data["pending_action"] is None)
            if deployment.last_reason == "safe-state-unconfirmed":
                if not (deployment.safe_state == "failed" and data["safe_state"] == "failed" and (legacy_safety or current_safety)):
                    raise LifecycleError("database-invalid", "Lifecycle journal misclassifies a safe-state failure", unavailable=True)
            elif (event.type != _deployment_event_type(deployment, authority.cycle_code)
                  or data["phase"] != ("intent" if deployment.pending_session is not None else "result")
                  or data["pending_action"] != deployment.pending_action):
                raise LifecycleError("database-invalid", "Lifecycle journal deployment classification does not match authority", unavailable=True)
            if (data["state"], data["reason_code"], data["active_version"], data["previous_version"], data["safe_state"],
                    tuple(str(value) for value in data["signal_ids"]), data["cycle_code"], data["violation_count"],
                    data["observation_scope"]) != (
                    deployment.state, deployment.last_reason,
                    deployment.active.package_version if deployment.active else None,
                    deployment.previous.package_version if deployment.previous else None,
                    deployment.safe_state, authority.signal_ids, authority.cycle_code, authority.violation_count,
                    "adapter-ack" if deployment.safe_state != "not-needed" else "host-state"):
                raise LifecycleError("database-invalid", "Lifecycle journal deployment transition does not match authority", unavailable=True)
            revision = data["deployment_revision"]
            if revision <= deployment_revisions.get(key[0], 0):
                raise LifecycleError("database-invalid", "Lifecycle journal deployment revision is not monotonic", unavailable=True)
            deployment_revisions[key[0]] = revision
            journal_deployment.add((key[0], revision))
    expected_package = set()
    for key in package_authority:
        baseline = metadata.package_revisions.get(f"{key[0]}@{key[1]}", 0)
        if key[2] > baseline:
            expected_package.add(key)
    expected_deployment = set()
    for key in deployment_authority:
        if key[1] > metadata.deployment_revisions.get(key[0], 0):
            expected_deployment.add(key)
    if journal_package != expected_package or journal_deployment != expected_deployment:
        raise LifecycleError("database-invalid", "Lifecycle journal coverage does not match authority", unavailable=True)
    for key, baseline in metadata.package_revisions.items():
        try:
            package_id, package_version = key.rsplit("@", 1)
        except ValueError as exc:
            raise LifecycleError("database-invalid", "Lifecycle journal package baseline is impossible", unavailable=True) from exc
        revisions = [revision for identifier, version, revision in package_authority if (identifier, version) == (package_id, package_version)]
        if not revisions or baseline < 0 or baseline > max(revisions):
            raise LifecycleError("database-invalid", "Lifecycle journal package baseline is impossible", unavailable=True)
    for package_id, baseline in metadata.deployment_revisions.items():
        revisions = [revision for identifier, revision in deployment_authority if identifier == package_id]
        if not revisions or baseline < 0 or baseline > max(revisions):
            raise LifecycleError("database-invalid", "Lifecycle journal deployment baseline is impossible", unavailable=True)
    for row in connection.execute("SELECT * FROM lifecycle_exports"):
        last_sequence = row["last_sequence"]
        if type(last_sequence) is not int or not 0 <= last_sequence <= len(events):
            raise LifecycleError("database-invalid", "Lifecycle export cursor is invalid", unavailable=True)
        expected = None if last_sequence == 0 else str(events[last_sequence - 1].event_id)
        if row["last_event_id"] != expected:
            raise LifecycleError("database-invalid", "Lifecycle export cursor does not match its event", unavailable=True)
    return events
