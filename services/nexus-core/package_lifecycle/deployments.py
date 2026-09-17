"""Atomic deployment slots and append-only snapshots in the repository transaction."""

from plugin_contracts.canonical import canonical_sha256
from .execution_models import DeploymentRecord, DeploymentEvent
from .models import LifecycleError
from .journal import append_deployment_event


def _decode(row, model):
    try:
        if len(row["payload"]) > 65_536:
            raise ValueError("oversized deployment record")
        result = model.model_validate_json(row["payload"])
        deployment = result.deployment if isinstance(result, DeploymentEvent) else result
        if (canonical_sha256(result).value != row["sha256"]
                or deployment.package_id != row["package_id"] or deployment.revision != row["revision"]):
            raise ValueError("deployment identity or digest mismatch")
        return result
    except ValueError as exc:
        raise LifecycleError("database-invalid", "Invalid deployment record", unavailable=True) from exc


def find_deployment(connection, package_id):
    row = connection.execute("SELECT * FROM deployments WHERE package_id=?", (package_id,)).fetchone()
    return None if row is None else _decode(row, DeploymentRecord)


def deployment_history(connection, package_id):
    return tuple(_decode(row, DeploymentEvent) for row in connection.execute(
        "SELECT * FROM deployment_events WHERE package_id=? ORDER BY revision", (package_id,)))


def save_deployment(connection, deployment, *, signal_ids=(), cycle_code=None,
                    cycle_status=None, cycle_approval_id=None, violation_count=None,
                    operation_id=None, event_target=None):
    event = DeploymentEvent(deployment=deployment, signal_ids=tuple(signal_ids), cycle_code=cycle_code,
                            cycle_approval_id=cycle_approval_id, violation_count=violation_count)
    connection.execute("""INSERT INTO deployments VALUES (?,?,?,?) ON CONFLICT(package_id)
        DO UPDATE SET revision=excluded.revision,payload=excluded.payload,sha256=excluded.sha256""",
        (deployment.package_id, deployment.revision, deployment.model_dump_json(), canonical_sha256(deployment).value))
    connection.execute("INSERT INTO deployment_events VALUES (?,?,?,?)",
        (deployment.package_id, deployment.revision, event.model_dump_json(), canonical_sha256(event).value))
    append_deployment_event(connection, deployment,
        operation_id=operation_id or deployment.pending_session,
        event_target=event_target, signal_ids=signal_ids, cycle_code=cycle_code,
        cycle_status=cycle_status, violation_count=violation_count)


def validate_deployments(connection, repository):
    for row in connection.execute("SELECT * FROM deployments").fetchall():
        deployment = _decode(row, DeploymentRecord)
        events = deployment_history(connection, deployment.package_id)
        if (len(events) != deployment.revision or events[-1].deployment != deployment
                or any(event.deployment.revision != index for index, event in enumerate(events, 1))):
            raise LifecycleError("database-invalid", "Deployment journal does not match slots", unavailable=True)
        for event in events:
            if event.cycle_approval_id is not None:
                count = connection.execute("SELECT violation_count FROM execution_grants WHERE approval_id=?",
                                           (event.cycle_approval_id,)).fetchone()
                if count is None or count[0] < event.violation_count:
                    raise LifecycleError("database-invalid", "Runtime counter lost an audited observation", unavailable=True)
        for target in (deployment.active, deployment.previous):
            if target is None:
                continue
            try:
                record = repository._find(connection, deployment.package_id, target.package_version)
            except LifecycleError as exc:
                raise LifecycleError("database-invalid", "Deployment refers to a missing package", unavailable=True) from exc
            approval = repository._host_record(connection, "approvals", target.approval_id)
            if (record.manifest.artifact_sha256 != target.artifact_sha256
                    or (approval.review.package_id, approval.review.package_version, approval.review.artifact_sha256)
                    != (deployment.package_id, target.package_version, target.artifact_sha256)):
                raise LifecycleError("database-invalid", "Deployment target does not match its approval", unavailable=True)
    for row in connection.execute("SELECT * FROM execution_grants"):
        if not isinstance(row["violation_count"], int) or row["violation_count"] < 0:
            raise LifecycleError("database-invalid", "Invalid persisted violation count", unavailable=True)


def violation_count(connection, approval_id):
    row = connection.execute("SELECT violation_count FROM execution_grants WHERE approval_id=?", (approval_id,)).fetchone()
    return 0 if row is None else row[0]


def save_violations(connection, approval_id, count):
    connection.execute("""INSERT INTO execution_grants VALUES (?,?) ON CONFLICT(approval_id)
        DO UPDATE SET violation_count=MAX(violation_count,excluded.violation_count)""", (approval_id, count))
