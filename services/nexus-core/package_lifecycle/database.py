"""Explicit, transactional lifecycle migrations. No executescript implicit commit."""

from .journal import create_metadata
from .models import LifecycleError

SCHEMA_VERSION = 6
LEGACY_COLUMNS = {
    "packages": ("package_id", "package_version", "manifest", "state", "revision", "created_at", "updated_at", "last_reason"),
    "events": ("package_id", "package_version", "revision", "state", "reason", "occurred_at"),
}
C3_COLUMNS = {
    **{name: columns + ("assessment_id", "approval_id") for name, columns in LEGACY_COLUMNS.items()},
    "assessments": ("id", "package_id", "package_version", "payload", "sha256"),
    "approvals": ("id", "package_id", "package_version", "payload", "sha256"),
}
C4_COLUMNS = {**C3_COLUMNS,
    "deployments": ("package_id", "revision", "payload", "sha256"),
    "deployment_events": ("package_id", "revision", "payload", "sha256"),
    "execution_grants": ("approval_id", "violation_count"),
}
JOURNAL_COLUMNS = {**C4_COLUMNS,
    "journal_metadata": ("singleton", "repository_id", "coverage_started_at", "legacy_schema_version",
                         "package_revisions", "deployment_revisions", "sha256"),
    "lifecycle_journal": ("sequence", "event_id", "operation_id", "causation_id", "event_type", "payload", "sha256"),
    "lifecycle_exports": ("destination_id", "last_sequence", "last_event_id", "updated_at"),
}
TABLE_COLUMNS = {**JOURNAL_COLUMNS,
    "lifecycle_commands": ("caller_uid", "request_id", "request_sha256", "operation_id", "state",
                           "payload", "sha256", "created_at", "updated_at"),
}
STATES = "'draft','tested','approved','quarantined','retired'"


def validate_structure(connection, expected):
    objects = {(row[0], row[1]) for row in connection.execute(
        "SELECT name,type FROM sqlite_master WHERE type IN ('table','view','trigger')")}
    if objects != {(name, "table") for name in expected} or any(
            tuple(row[1] for row in connection.execute(f"PRAGMA table_info({table})")) != columns
            for table, columns in expected.items()):
        raise LifecycleError("database-invalid", "Invalid lifecycle database structure", unavailable=True)


def _create_state_tables(connection, suffix=""):
    connection.execute(f"""CREATE TABLE packages{suffix} (
        package_id TEXT NOT NULL, package_version TEXT NOT NULL,
        manifest TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ({STATES})),
        revision INTEGER NOT NULL CHECK(revision >= 1), created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL, last_reason TEXT NOT NULL,
        assessment_id TEXT, approval_id TEXT, PRIMARY KEY(package_id, package_version))""")
    connection.execute(f"""CREATE TABLE events{suffix} (
        package_id TEXT NOT NULL, package_version TEXT NOT NULL,
        revision INTEGER NOT NULL CHECK(revision >= 1), state TEXT NOT NULL CHECK(state IN ({STATES})),
        reason TEXT NOT NULL, occurred_at TEXT NOT NULL, assessment_id TEXT, approval_id TEXT,
        PRIMARY KEY(package_id, package_version, revision),
        FOREIGN KEY(package_id, package_version) REFERENCES packages{suffix}(package_id, package_version))""")


def _create_host_tables(connection):
    for name in ("assessments", "approvals"):
        connection.execute(f"""CREATE TABLE {name} (
            id TEXT PRIMARY KEY NOT NULL, package_id TEXT NOT NULL, package_version TEXT NOT NULL,
            payload TEXT NOT NULL, sha256 TEXT NOT NULL,
            FOREIGN KEY(package_id, package_version) REFERENCES packages(package_id, package_version))""")


def _create_execution_tables(connection):
    connection.execute("""CREATE TABLE deployments (
        package_id TEXT PRIMARY KEY NOT NULL, revision INTEGER NOT NULL CHECK(revision >= 1),
        payload TEXT NOT NULL, sha256 TEXT NOT NULL)""")
    connection.execute("""CREATE TABLE deployment_events (
        package_id TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision >= 1),
        payload TEXT NOT NULL, sha256 TEXT NOT NULL, PRIMARY KEY(package_id,revision),
        FOREIGN KEY(package_id) REFERENCES deployments(package_id))""")
    connection.execute("""CREATE TABLE execution_grants (
        approval_id TEXT PRIMARY KEY NOT NULL, violation_count INTEGER NOT NULL CHECK(violation_count >= 0),
        FOREIGN KEY(approval_id) REFERENCES approvals(id))""")


def _create_journal_tables(connection, *, legacy_schema_version):
    connection.execute("""CREATE TABLE journal_metadata (
        singleton INTEGER PRIMARY KEY NOT NULL CHECK(singleton=1), repository_id TEXT UNIQUE NOT NULL,
        coverage_started_at TEXT NOT NULL, legacy_schema_version INTEGER,
        package_revisions TEXT NOT NULL, deployment_revisions TEXT NOT NULL, sha256 TEXT NOT NULL)""")
    connection.execute("""CREATE TABLE lifecycle_journal (
        sequence INTEGER PRIMARY KEY NOT NULL CHECK(sequence >= 1), event_id TEXT UNIQUE NOT NULL,
        operation_id TEXT NOT NULL, causation_id TEXT, event_type TEXT NOT NULL,
        payload TEXT NOT NULL, sha256 TEXT NOT NULL)""")
    connection.execute("""CREATE TABLE lifecycle_exports (
        destination_id TEXT PRIMARY KEY NOT NULL, last_sequence INTEGER NOT NULL CHECK(last_sequence >= 0),
        last_event_id TEXT, updated_at TEXT NOT NULL)""")
    create_metadata(connection, legacy_schema_version=legacy_schema_version)


def _create_command_table(connection):
    connection.execute("""CREATE TABLE lifecycle_commands (
        caller_uid INTEGER NOT NULL CHECK(caller_uid >= 0 AND caller_uid <= 4294967295),
        request_id TEXT NOT NULL, request_sha256 TEXT NOT NULL, operation_id TEXT UNIQUE NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('accepted','running','completed','interrupted')),
        payload TEXT NOT NULL, sha256 TEXT NOT NULL,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL, PRIMARY KEY(caller_uid,request_id))""")


def ensure_schema(connection, *, new, migrate, checkpoint, validate_legacy):
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if new:
        _create_state_tables(connection)
        _create_host_tables(connection)
        _create_execution_tables(connection)
        _create_journal_tables(connection, legacy_schema_version=None)
        _create_command_table(connection)
        connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
    elif version == 1:
        validate_structure(connection, LEGACY_COLUMNS)
        if not migrate:
            raise LifecycleError("database-migration-required", "Explicit lifecycle migration required", unavailable=True)
        validate_legacy(connection)
        _create_state_tables(connection, "_c3")
        for table in ("packages", "events"):
            columns = ",".join(LEGACY_COLUMNS[table])
            connection.execute(f"INSERT INTO {table}_c3 ({columns}) SELECT {columns} FROM {table}")
        checkpoint("migration-copied")
        connection.execute("DROP TABLE events")
        connection.execute("DROP TABLE packages")
        connection.execute("ALTER TABLE packages_c3 RENAME TO packages")
        connection.execute("ALTER TABLE events_c3 RENAME TO events")
        _create_host_tables(connection)
        _create_execution_tables(connection)
        _create_journal_tables(connection, legacy_schema_version=1)
        _create_command_table(connection)
        connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
        checkpoint("migration-ready")
    elif version == 2:
        validate_structure(connection, C3_COLUMNS)
        if not migrate:
            raise LifecycleError("database-migration-required", "Explicit C3 to C4 migration required", unavailable=True)
        _create_execution_tables(connection)
        _create_journal_tables(connection, legacy_schema_version=2)
        _create_command_table(connection)
        checkpoint("migration-copied")
        connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
        checkpoint("migration-ready")
    elif version == 3:
        validate_structure(connection, C4_COLUMNS)
        if not migrate:
            raise LifecycleError("database-migration-required", "Explicit C4 to C5 migration required", unavailable=True)
        _create_journal_tables(connection, legacy_schema_version=3)
        _create_command_table(connection)
        checkpoint("migration-copied")
        connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
        checkpoint("migration-ready")
    elif version == 4:
        validate_structure(connection, JOURNAL_COLUMNS)
        if not migrate:
            raise LifecycleError("database-migration-required", "Explicit command storage migration required", unavailable=True)
        _create_command_table(connection)
        checkpoint("migration-copied")
        connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
        checkpoint("migration-ready")
    elif version == 5:
        validate_structure(connection, TABLE_COLUMNS)
        if not migrate:
            raise LifecycleError("database-migration-required", "Explicit assessment command migration required", unavailable=True)
        # No payload rewrite: existing receipt and authority hashes stay unchanged.
        # Version 6 permits assessment intents to back running admin commands.
        from .commands import validate_commands
        from .deployments import find_deployment
        pending = {find_deployment(connection, row[0]).pending_session for row in
                   connection.execute("SELECT package_id FROM deployments")}
        validate_commands(connection, pending_sessions=pending, assessment_intents=False)
        checkpoint("migration-copied")
        connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
        checkpoint("migration-ready")
    elif version != SCHEMA_VERSION:
        raise LifecycleError("database-schema-unsupported", "Unknown lifecycle database schema", unavailable=True)
    validate_structure(connection, TABLE_COLUMNS)
