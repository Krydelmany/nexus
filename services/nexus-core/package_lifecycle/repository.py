"""Recoverable local storage and host-owned C3 authorization records."""

from collections.abc import Callable
from contextlib import ExitStack
from datetime import datetime, timezone
import errno
from pathlib import Path
import sqlite3

from pydantic import ValidationError
from capability_broker.grants import create_active_grant
from plugin_contracts.canonical import canonical_sha256

from .artifacts import PackageArtifactManifestV01, inspect_artifact_files
from .authorization import DEFAULT_HOST_PROFILE, HostAssessment, HostApproval, evidence_codes, load_profile, make_review, parse_snapshot_spec
from .database import SCHEMA_VERSION, ensure_schema
from .filesystem import capture, check_platform, prepare_root, preserve_orphans, publish, validate_database_paths
from .models import LifecycleError, LifecycleResult, PackageEvent, PackageRecord, PackageState
from .lease import execution_lease, validate_lease
from .deployments import find_deployment, validate_deployments
from .journal import append_package_event, operation_context, validate_journal
from .commands import validate_commands


DEFAULT_ROOT = Path(__file__).resolve().parents[1] / "generated_plugins"
TRANSITIONS = {
    ("draft", "draft"), ("draft", "tested"), ("tested", "tested"), ("tested", "draft"),
    ("tested", "approved"), ("approved", "tested"), ("approved", "draft"),
    *((state, target) for state in ("draft", "tested", "approved") for target in ("quarantined", "retired")),
    ("quarantined", "retired"),
}


def _ok(code: str, message: str, **kwargs) -> LifecycleResult:
    return LifecycleResult(status="ok", code=code, message=message, **kwargs)


def _error(code: str, message: str, **kwargs) -> LifecycleResult:
    return LifecycleResult(status="error", code=code, message=message, **kwargs)


class PackageRepository:
    """Open/reconcile before use. Each operation holds one short-lived writer lock.

    Independent instances/processes serialize capture, publication and recovery via
    BEGIN IMMEDIATE. After infrastructure failure, call open() again explicitly.
    `_checkpoint` is a host test seam, never a candidate-supplied callback.
    """

    def __init__(self, root: Path = DEFAULT_ROOT, *, host_profile_root: Path = DEFAULT_HOST_PROFILE,
                 _checkpoint: Callable[[str], None] | None = None):
        self.root = Path(root).absolute()
        self._ready = False
        self._checkpoint = _checkpoint or (lambda name: None)
        self.host_profile_root = Path(host_profile_root)

    def _connect(self, *, initialize: bool, migrate: bool = False) -> sqlite3.Connection:
        validate_database_paths(self.root)
        database_path = self.root / "lifecycle.sqlite3"
        exists = database_path.exists()
        if not exists and not initialize:
            raise LifecycleError("database-missing", "Repository database is missing", unavailable=True)
        if not exists and any(any((self.root / area).iterdir()) for area in ("artifacts", "staging", "orphans")):
            raise LifecycleError("database-missing", "Nonempty repository is missing its database", unavailable=True)
        connection = sqlite3.connect(database_path.as_uri() + ("?mode=rwc" if initialize else "?mode=rw"),
                                     uri=True, timeout=1.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA busy_timeout=1000")
            mode = connection.execute("PRAGMA journal_mode=DELETE").fetchone()[0]
            connection.execute("PRAGMA synchronous=EXTRA")
            connection.execute("PRAGMA foreign_keys=ON")
            if (mode != "delete" or connection.execute("PRAGMA synchronous").fetchone()[0] != 3
                    or connection.execute("PRAGMA foreign_keys").fetchone()[0] != 1):
                raise LifecycleError("database-configuration", "Required durability settings unavailable", unavailable=True)
            connection.execute("BEGIN IMMEDIATE")
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if (connection.execute("PRAGMA quick_check").fetchone()[0] != "ok"
                    or connection.execute("PRAGMA foreign_key_check").fetchone() is not None):
                raise LifecycleError("database-invalid", "Lifecycle database integrity check failed", unavailable=True)
            ensure_schema(connection, new=not exists and not tables and version == 0,
                          migrate=migrate, checkpoint=self._checkpoint,
                          validate_legacy=lambda conn: self._validate_history(conn, legacy=True))
            return connection
        except BaseException:
            connection.close()
            raise

    def _run(self, action: Callable[[sqlite3.Connection], LifecycleResult], *, opening: bool = False,
             staging: bool = False, migrate: bool = False, transaction: str | None = None,
             _lease=None, _operation_id=None) -> LifecycleResult:
        if not opening and not self._ready:
            return _error("repository-unavailable", "Open and reconcile the repository before use")
        connection = None
        locks = ExitStack()
        try:
            if opening:
                check_platform()
                if _lease is None:
                    prepare_root(self.root)
            if _lease is None:
                locks.enter_context(execution_lease(self.root))
            else:
                validate_lease(_lease, self.root)
                if opening:
                    prepare_root(self.root)
            if opening:
                self._ready = False
            connection = self._connect(initialize=opening, migrate=migrate)
            with operation_context(_operation_id):
                result = action(connection)
                if staging:
                    self._checkpoint("before-commit")
                if transaction:
                    self._checkpoint(f"before-{transaction}-commit")
                connection.commit()
            if staging:
                self._checkpoint("after-commit")
            if transaction:
                self._checkpoint(f"after-{transaction}-commit")
            if opening:
                self._ready = True
            return result
        except LifecycleError as exc:
            if exc.unavailable or (opening and exc.code != "lifecycle-busy"):
                self._ready = False
            return _error(exc.code, exc.message)
        except sqlite3.Error as exc:
            self._ready = False
            # Extended codes have the primary code in their low byte.
            primary = getattr(exc, "sqlite_errorcode", 0) & 0xFF
            # Numeric primary codes also support Python 3.10, before sqlite_errorcode.
            busy = primary in (5, 6) or "locked" in str(exc).lower()
            full = primary == 13 or "database or disk is full" in str(exc).lower()
            return _error("database-busy" if busy else "storage-full" if full else "database-error",
                          "Repository database is busy" if busy else "Repository database operation failed")
        except (OSError, ValueError) as exc:
            self._ready = False
            code = "storage-full" if isinstance(exc, OSError) and exc.errno == errno.ENOSPC else "storage-error"
            return _error(code, "Repository storage operation failed; reopen to reconcile")
        finally:
            if connection is not None:
                # close rolls back any uncommitted changes, including on abrupt test exceptions.
                connection.close()
            locks.close()

    @staticmethod
    def _record(row: sqlite3.Row) -> PackageRecord:
        try:
            manifest = PackageArtifactManifestV01.model_validate_json(row["manifest"])
            if (manifest.package_id, manifest.package_version) != (row["package_id"], row["package_version"]):
                raise ValueError("Manifest identity mismatch")
            return PackageRecord(manifest=manifest, **{name: row[name] for name in
                ("state", "revision", "created_at", "updated_at", "last_reason")},
                assessment_id=row["assessment_id"] if "assessment_id" in row.keys() else None,
                approval_id=row["approval_id"] if "approval_id" in row.keys() else None)
        except (ValidationError, ValueError) as exc:
            raise LifecycleError("database-invalid", "Invalid persisted package record", unavailable=True) from exc

    def _find(self, connection: sqlite3.Connection, package_id: str, package_version: str) -> PackageRecord:
        row = connection.execute("SELECT * FROM packages WHERE package_id=? AND package_version=?",
                                 (package_id, package_version)).fetchone()
        if row is None:
            raise LifecycleError("package-not-found", "Package version not found")
        return self._record(row)

    @staticmethod
    def _save(connection: sqlite3.Connection, record: PackageRecord) -> None:
        manifest = record.manifest
        connection.execute("""INSERT INTO packages VALUES (?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(package_id,package_version) DO UPDATE SET state=excluded.state,
            revision=excluded.revision, updated_at=excluded.updated_at, last_reason=excluded.last_reason,
            assessment_id=excluded.assessment_id, approval_id=excluded.approval_id""",
            (manifest.package_id, manifest.package_version, manifest.model_dump_json(), record.state,
             record.revision, record.created_at, record.updated_at, record.last_reason,
             record.assessment_id, record.approval_id))
        connection.execute("INSERT INTO events VALUES (?,?,?,?,?,?,?,?)",
            (manifest.package_id, manifest.package_version, record.revision, record.state,
             record.last_reason, record.updated_at, record.assessment_id, record.approval_id))
        append_package_event(connection, record)

    def _revise(self, connection, record, state, reason, *, assessment_id=None, approval_id=None):
        if (record.state, state) not in TRANSITIONS:
            raise LifecycleError("transition-invalid", "Package transition is not permitted")
        updated = PackageRecord(**{**record.model_dump(), "manifest": record.manifest,
            "state": state, "revision": record.revision + 1,
            "updated_at": datetime.now(timezone.utc).isoformat(), "last_reason": reason,
            "assessment_id": assessment_id, "approval_id": approval_id})
        self._save(connection, updated)
        return updated

    def _transition(self, connection: sqlite3.Connection, record: PackageRecord,
                    state: PackageState, reason: str) -> PackageRecord:
        # Retired is terminal. Quarantine never silently becomes a draft again.
        if record.state == state or record.state == "retired":
            return record
        if state == "retired":
            deployment = find_deployment(connection, record.manifest.package_id)
            if deployment and deployment.active and deployment.active.package_version == record.manifest.package_version:
                raise LifecycleError("package-in-use", "Deactivate the selected version before retiring it")
        return self._revise(connection, record, state, reason, assessment_id=record.assessment_id)

    @staticmethod
    def _host_record(connection, table, record_id):
        model = {"assessments": HostAssessment, "approvals": HostApproval}[table]
        row = connection.execute(f"SELECT * FROM {table} WHERE id=?", (record_id,)).fetchone()
        try:
            if row is None or len(row["payload"]) > 8_388_608:
                raise ValueError("missing or oversized host record")
            result = model.model_validate_json(row["payload"])
            identity = result if table == "assessments" else result.review
            if (canonical_sha256(result).value != row["sha256"]
                    or getattr(result, "assessment_id" if table == "assessments" else "approval_id") != record_id
                    or (identity.package_id, identity.package_version) != (row["package_id"], row["package_version"])):
                raise ValueError("host record identity or digest mismatch")
            return result
        except (ValueError, ValidationError) as exc:
            raise LifecycleError("database-invalid", "Invalid host evidence or approval record", unavailable=True) from exc

    @staticmethod
    def _save_host(connection, table, record):
        if table not in {"assessments", "approvals"}:
            raise ValueError("invalid host record table")
        identity = record if table == "assessments" else record.review
        key = record.assessment_id if table == "assessments" else record.approval_id
        payload = record.model_dump_json()
        if len(payload) > 8_388_608:
            raise LifecycleError("host-record-too-large", "Host evidence exceeds the storage budget")
        connection.execute(f"INSERT INTO {table} VALUES (?,?,?,?,?)", (key, identity.package_id,
            identity.package_version, payload, canonical_sha256(record).value))

    def _verify_authority(self, connection, record, snapshot):
        if record.assessment_id is None:
            return record
        assessment = self._host_record(connection, "assessments", record.assessment_id)
        if (assessment.package_id, assessment.package_version, assessment.artifact_sha256) != (
                record.manifest.package_id, record.manifest.package_version, record.manifest.artifact_sha256):
            raise LifecycleError("database-invalid", "Evidence does not belong to the stored artifact", unavailable=True)
        if record.state not in {"tested", "approved"}:
            return record
        codes = evidence_codes(assessment, record.manifest, snapshot)
        if assessment.verification_codes or codes:
            return self._transition(connection, record, "draft", "evidence-invalidated")
        try:
            current_profile = load_profile(self.host_profile_root, parse_snapshot_spec(snapshot))
        except ValueError as exc:
            raise LifecycleError("host-profile-invalid", "Host suite or binding is invalid", unavailable=True) from exc
        if current_profile != assessment.profile:
            return self._transition(connection, record, "draft", "host-profile-changed")
        if record.state == "approved":
            approval = self._host_record(connection, "approvals", record.approval_id)
            reviewed_record = record.model_copy(update={"revision": record.revision - 1})
            review = make_review(reviewed_record, assessment, snapshot)
            expected_grant = create_active_grant(package_id=review.package_id,
                package_version=review.package_version, package_sha256=review.backend_sha256,
                plugin_spec=review.plugin_spec, provider_binding=review.profile.binding,
                grant_id=approval.grant.grant_id)
            if (approval.review != review or approval.review_sha256 != canonical_sha256(review).value
                    or approval.grant != expected_grant):
                raise LifecycleError("database-invalid", "Approval does not match the reviewed package", unavailable=True)
        return record

    def _verify(self, connection: sqlite3.Connection, record: PackageRecord) -> LifecycleResult:
        manifest = record.manifest
        try:
            snapshot = capture(self.root / "artifacts" / manifest.artifact_sha256)
            inspection = inspect_artifact_files(package_id=manifest.package_id,
                                               package_version=manifest.package_version, files=snapshot)
            valid = inspection.status == "ok" and inspection.manifest == manifest
        except LifecycleError:
            valid = False
        # I/O errors are deliberately not interpreted as proof of artifact corruption.
        if not valid:
            record = self._transition(connection, record, "quarantined", "artifact-integrity-failed")
            return _error("artifact-integrity-failed", "Artifact is missing or modified; execution remains forbidden", record=record)
        verified = self._verify_authority(connection, record, snapshot)
        if verified != record:
            return _error(verified.last_reason, "Evidence or approval invalidated; reassessment required", record=verified)
        return _ok("integrity-verified", "Exact artifact and host records verified; activation is separate", record=record)

    def _validate_history(self, connection, *, legacy=False):
        transitions = {("draft", "quarantined"), ("draft", "retired"), ("quarantined", "retired")} if legacy else TRANSITIONS
        for row in connection.execute("SELECT * FROM packages ORDER BY package_id, package_version").fetchall():
            record = self._record(row)
            events = self._events(connection, record)
            if (len(events) != record.revision
                    or any(event.revision != index for index, event in enumerate(events, 1))
                    or (events[0].state, events[0].reason, events[0].occurred_at) !=
                    ("draft", "package-staged", record.created_at)
                    or any((before.state, after.state) not in transitions for before, after in zip(events, events[1:]))
                    or (events[-1].state, events[-1].reason, events[-1].occurred_at) !=
                    (record.state, record.last_reason, record.updated_at)
                    or (events[-1].assessment_id, events[-1].approval_id) != (record.assessment_id, record.approval_id)):
                raise LifecycleError("database-invalid", "Package journal does not match record", unavailable=True)

    def _reconcile(self, connection: sqlite3.Connection) -> LifecycleResult:
        self._validate_history(connection)
        validate_deployments(connection, self)
        validate_journal(connection)
        deployments = tuple(find_deployment(connection, row[0]) for row in
                            connection.execute("SELECT package_id FROM deployments"))
        validate_commands(connection, pending_sessions={deployment.pending_session for deployment in deployments
                                                         if deployment.pending_session is not None})
        # Even historical host records must remain parseable and match their stored digests.
        for table in ("assessments", "approvals"):
            for row in connection.execute(f"SELECT id FROM {table}").fetchall():
                self._host_record(connection, table, row["id"])
        records = []
        for row in connection.execute("SELECT * FROM packages ORDER BY package_id, package_version").fetchall():
            record = self._record(row)
            records.append(self._verify(connection, record).record)
        orphans = preserve_orphans(self.root, {record.manifest.artifact_sha256 for record in records})
        return _ok("reconciled", "Repository reconciled; blocked states are never restored automatically",
                   records=tuple(records), orphan_ids=orphans)

    def open(self, *, migrate: bool = False) -> LifecycleResult:
        """Reconcile before use; migrate old schemas only when explicitly requested."""
        return self._run(self._reconcile, opening=True, migrate=migrate,
                         transaction="migration" if migrate else None)

    def reconcile(self) -> LifecycleResult:
        return self._run(self._reconcile)

    def stage(self, source: Path, *, package_id: str, package_version: str,
              expected_artifact_sha256: str | None = None, expected_absent: bool = False,
              _operation_id: str | None = None, _lease=None) -> LifecycleResult:
        def action(connection):
            row = connection.execute("SELECT * FROM packages WHERE package_id=? AND package_version=?",
                                     (package_id, package_version)).fetchone()
            if expected_absent and row is not None:
                return _error("package-precondition-failed", "Package version already exists")
            snapshot = capture(source)
            inspected = inspect_artifact_files(package_id=package_id, package_version=package_version, files=snapshot)
            if inspected.status != "ok":
                return _error(inspected.issues[0].code, inspected.message)
            manifest = inspected.manifest
            if expected_artifact_sha256 is not None and manifest.artifact_sha256 != expected_artifact_sha256:
                return _error("artifact-changed", "Captured package bytes differ from the reviewed digest")
            if row is not None:
                existing = self._record(row)
                if existing.manifest != manifest:
                    return _error("package-version-conflict", "Package version already identifies different bytes", record=existing)
                verified = self._verify(connection, existing)
                if verified.status != "ok":
                    return verified
                return _ok("already-staged", "Exact version already stored; state unchanged", record=existing)
            publish(self.root, manifest.artifact_sha256, snapshot, self._checkpoint)
            now = datetime.now(timezone.utc).isoformat()
            record = PackageRecord(manifest=manifest, state="draft", revision=1,
                                   created_at=now, updated_at=now, last_reason="package-staged")
            self._save(connection, record)
            return _ok("package-staged", "Package stored as draft; execution not authorized", record=record)
        return self._run(action, staging=True, _operation_id=_operation_id, _lease=_lease)

    def get(self, package_id: str, package_version: str) -> LifecycleResult:
        return self._run(lambda connection: _ok("package-found", "Package version found",
                        record=self._find(connection, package_id, package_version)))

    def list(self) -> LifecycleResult:
        return self._run(lambda connection: _ok("packages-listed", "Stored package versions",
            records=tuple(self._record(row) for row in connection.execute("SELECT * FROM packages ORDER BY package_id,package_version"))))

    def verify(self, package_id: str, package_version: str) -> LifecycleResult:
        return self._run(lambda connection: self._verify(connection, self._find(connection, package_id, package_version)))

    def retire(self, package_id: str, package_version: str) -> LifecycleResult:
        return self._run(lambda connection: self._retire(connection, package_id, package_version))

    def _retire(self, connection, package_id, package_version, *, expected_revision=None):
        """Retire inside a caller-owned transaction, preserving deployment restrictions."""
        record = self._find(connection, package_id, package_version)
        if expected_revision is not None and record.revision != expected_revision:
            return _error("package-precondition-failed", "Package revision changed before retirement", record=record)
        return _ok("package-retired", "Package retired; bytes and journal preserved",
            record=self._transition(connection, record, "retired", "host-retired"))

    @staticmethod
    def _events(connection: sqlite3.Connection, record: PackageRecord) -> tuple[PackageEvent, ...]:
        try:
            return tuple(PackageEvent(**dict(row)) for row in connection.execute(
                "SELECT * FROM events WHERE package_id=? AND package_version=? ORDER BY revision",
                (record.manifest.package_id, record.manifest.package_version)))
        except ValidationError as exc:
            raise LifecycleError("database-invalid", "Invalid persisted journal entry", unavailable=True) from exc

    def history(self, package_id: str, package_version: str) -> LifecycleResult:
        return self._run(lambda connection: _ok("history-listed", "Package transition journal",
            events=self._events(connection, self._find(connection, package_id, package_version))))
