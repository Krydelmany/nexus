"""Recoverable C2 repository; no approval, grants, imports or runtime integration."""

from collections.abc import Callable
from datetime import datetime, timezone
import errno
from pathlib import Path
import sqlite3

from pydantic import ValidationError

from .artifacts import PackageArtifactManifestV01, inspect_artifact_files
from .filesystem import capture, check_platform, prepare_root, preserve_orphans, publish, validate_database_paths
from .models import LifecycleError, LifecycleResult, PackageEvent, PackageRecord, PackageState


DEFAULT_ROOT = Path(__file__).resolve().parents[1] / "generated_plugins"
SCHEMA_VERSION = 1
_TABLE_COLUMNS = {
    "packages": ("package_id", "package_version", "manifest", "state", "revision", "created_at", "updated_at", "last_reason"),
    "events": ("package_id", "package_version", "revision", "state", "reason", "occurred_at"),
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

    def __init__(self, root: Path = DEFAULT_ROOT, *, _checkpoint: Callable[[str], None] | None = None):
        self.root = Path(root).absolute()
        self._ready = False
        self._checkpoint = _checkpoint or (lambda name: None)

    def _connect(self, *, initialize: bool) -> sqlite3.Connection:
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
            # A concurrent opener may already have initialized the newly created file.
            if not exists and not tables and version == 0:
                connection.execute("""CREATE TABLE packages (
                    package_id TEXT NOT NULL, package_version TEXT NOT NULL,
                    manifest TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('draft','quarantined','retired')),
                    revision INTEGER NOT NULL CHECK(revision >= 1), created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL, last_reason TEXT NOT NULL,
                    PRIMARY KEY(package_id, package_version))""")
                connection.execute("""CREATE TABLE events (
                    package_id TEXT NOT NULL, package_version TEXT NOT NULL,
                    revision INTEGER NOT NULL CHECK(revision >= 1),
                    state TEXT NOT NULL CHECK(state IN ('draft','quarantined','retired')),
                    reason TEXT NOT NULL, occurred_at TEXT NOT NULL,
                    PRIMARY KEY(package_id, package_version, revision),
                    FOREIGN KEY(package_id, package_version) REFERENCES packages(package_id, package_version))""")
                connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            else:
                if version != SCHEMA_VERSION:
                    raise LifecycleError("database-schema-unsupported", "Unknown lifecycle database schema", unavailable=True)
                if tables != set(_TABLE_COLUMNS) or any(
                        tuple(row[1] for row in connection.execute(f"PRAGMA table_info({table})")) != columns
                        for table, columns in _TABLE_COLUMNS.items()):
                    raise LifecycleError("database-invalid", "Invalid lifecycle database structure", unavailable=True)
            if (connection.execute("PRAGMA quick_check").fetchone()[0] != "ok"
                    or connection.execute("PRAGMA foreign_key_check").fetchone() is not None):
                raise LifecycleError("database-invalid", "Lifecycle database integrity check failed", unavailable=True)
            return connection
        except BaseException:
            connection.close()
            raise

    def _run(self, action: Callable[[sqlite3.Connection], LifecycleResult], *, opening: bool = False,
             staging: bool = False) -> LifecycleResult:
        if not opening and not self._ready:
            return _error("repository-unavailable", "Open and reconcile the repository before use")
        connection = None
        try:
            if opening:
                check_platform()
                self._ready = False
                prepare_root(self.root)
            connection = self._connect(initialize=opening)
            result = action(connection)
            if staging:
                self._checkpoint("before-commit")
            connection.commit()
            if staging:
                self._checkpoint("after-commit")
            if opening:
                self._ready = True
            return result
        except LifecycleError as exc:
            if exc.unavailable or opening:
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

    @staticmethod
    def _record(row: sqlite3.Row) -> PackageRecord:
        try:
            manifest = PackageArtifactManifestV01.model_validate_json(row["manifest"])
            if (manifest.package_id, manifest.package_version) != (row["package_id"], row["package_version"]):
                raise ValueError("Manifest identity mismatch")
            return PackageRecord(manifest=manifest, **{name: row[name] for name in
                ("state", "revision", "created_at", "updated_at", "last_reason")})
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
        connection.execute("""INSERT INTO packages VALUES (?,?,?,?,?,?,?,?)
            ON CONFLICT(package_id,package_version) DO UPDATE SET state=excluded.state,
            revision=excluded.revision, updated_at=excluded.updated_at, last_reason=excluded.last_reason""",
            (manifest.package_id, manifest.package_version, manifest.model_dump_json(), record.state,
             record.revision, record.created_at, record.updated_at, record.last_reason))
        connection.execute("INSERT INTO events VALUES (?,?,?,?,?,?)",
            (manifest.package_id, manifest.package_version, record.revision, record.state,
             record.last_reason, record.updated_at))

    def _transition(self, connection: sqlite3.Connection, record: PackageRecord,
                    state: PackageState, reason: str) -> PackageRecord:
        # Retired is terminal. Quarantine never silently becomes a draft again.
        if record.state == state or record.state == "retired":
            return record
        if (record.state, state) not in {("draft", "quarantined"), ("draft", "retired"), ("quarantined", "retired")}:
            raise LifecycleError("transition-invalid", "Package transition is not permitted")
        updated = record.model_copy(update={"state": state, "revision": record.revision + 1,
            "updated_at": datetime.now(timezone.utc).isoformat(), "last_reason": reason})
        self._save(connection, updated)
        return updated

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
        return _ok("integrity-verified", "Exact artifact bytes verified; no execution authority granted", record=record)

    def _reconcile(self, connection: sqlite3.Connection) -> LifecycleResult:
        records = []
        for row in connection.execute("SELECT * FROM packages ORDER BY package_id, package_version").fetchall():
            record = self._record(row)
            events = self._events(connection, record)
            if (len(events) != record.revision
                    or any(event.revision != index for index, event in enumerate(events, 1))
                    or (events[0].state, events[0].reason, events[0].occurred_at) !=
                    ("draft", "package-staged", record.created_at)
                    or any((before.state, after.state) not in {
                        ("draft", "quarantined"), ("draft", "retired"), ("quarantined", "retired")
                    } for before, after in zip(events, events[1:]))
                    or (events[-1].state, events[-1].reason, events[-1].occurred_at) !=
                    (record.state, record.last_reason, record.updated_at)):
                raise LifecycleError("database-invalid", "Package journal does not match record", unavailable=True)
            records.append(self._verify(connection, record).record)
        orphans = preserve_orphans(self.root, {record.manifest.artifact_sha256 for record in records})
        return _ok("reconciled", "Repository reconciled; blocked states are never restored automatically",
                   records=tuple(records), orphan_ids=orphans)

    def open(self) -> LifecycleResult:
        """Initialize only a new DB; validate existing schema and reconcile before use."""
        return self._run(self._reconcile, opening=True)

    def reconcile(self) -> LifecycleResult:
        return self._run(self._reconcile)

    def stage(self, source: Path, *, package_id: str, package_version: str) -> LifecycleResult:
        def action(connection):
            snapshot = capture(source)
            inspected = inspect_artifact_files(package_id=package_id, package_version=package_version, files=snapshot)
            if inspected.status != "ok":
                return _error(inspected.issues[0].code, inspected.message)
            manifest = inspected.manifest
            row = connection.execute("SELECT * FROM packages WHERE package_id=? AND package_version=?",
                                     (package_id, package_version)).fetchone()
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
        return self._run(action, staging=True)

    def get(self, package_id: str, package_version: str) -> LifecycleResult:
        return self._run(lambda connection: _ok("package-found", "Package version found",
                        record=self._find(connection, package_id, package_version)))

    def list(self) -> LifecycleResult:
        return self._run(lambda connection: _ok("packages-listed", "Stored package versions",
            records=tuple(self._record(row) for row in connection.execute("SELECT * FROM packages ORDER BY package_id,package_version"))))

    def verify(self, package_id: str, package_version: str) -> LifecycleResult:
        return self._run(lambda connection: self._verify(connection, self._find(connection, package_id, package_version)))

    def retire(self, package_id: str, package_version: str) -> LifecycleResult:
        return self._run(lambda connection: _ok("package-retired", "Package retired; bytes and journal preserved",
            record=self._transition(connection, self._find(connection, package_id, package_version), "retired", "host-retired")))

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
