"""Exercise real schema-1 tables, including interrupted transactional upgrades."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest

from package_lifecycle import PackageRepository


CORE = Path(__file__).resolve().parents[1]


@pytest.fixture
def legacy(tmp_path):
    source = tmp_path / "candidate"
    source.mkdir()
    (source / "backend.py").write_bytes((CORE / "reference_packages/thermal_guardian_human/thermal_guardian/backend.py").read_bytes())
    (source / "plugin-spec.json").write_bytes((CORE / "contracts/thermal_guardian/0.1.0/plugin-spec.json").read_bytes())
    repository = PackageRepository(tmp_path / "store")
    assert repository.open().status == "ok"
    for version in ("0.1.0", "0.1.1"):
        assert repository.stage(source, package_id="thermal-guardian-human", package_version=version).status == "ok"
    assert repository.retire("thermal-guardian-human", "0.1.1").status == "ok"
    records = repository.list().records
    database = repository.root / "lifecycle.sqlite3"
    with sqlite3.connect(database) as connection:
        packages = connection.execute("SELECT package_id,package_version,manifest,state,revision,created_at,updated_at,last_reason FROM packages").fetchall()
        events = connection.execute("SELECT package_id,package_version,revision,state,reason,occurred_at FROM events").fetchall()
    database.unlink()
    # Exact C2 schema, not a schema-2 database with only its version number changed.
    with sqlite3.connect(database) as connection:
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
        connection.executemany("INSERT INTO packages VALUES (?,?,?,?,?,?,?,?)", packages)
        connection.executemany("INSERT INTO events VALUES (?,?,?,?,?,?)", events)
        connection.execute("PRAGMA user_version=1")
    return repository.root, records, packages, events


def test_upgrade_requires_explicit_request_and_preserves_records(legacy):
    root, records, packages, events = legacy
    database = root / "lifecycle.sqlite3"
    before = hashlib.sha256(database.read_bytes()).hexdigest()
    repository = PackageRepository(root)
    assert repository.open().code == "database-migration-required"
    assert hashlib.sha256(database.read_bytes()).hexdigest() == before
    assert repository.list().code == "repository-unavailable"
    migrated = repository.open(migrate=True)
    assert migrated.status == "ok", migrated
    assert migrated.records == records
    assert repository.open(migrate=True).records == records
    with sqlite3.connect(database) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 5
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert connection.execute("SELECT package_id,package_version,manifest,state,revision,created_at,updated_at,last_reason FROM packages").fetchall() == packages
        assert connection.execute("SELECT package_id,package_version,revision,state,reason,occurred_at FROM events").fetchall() == events
        assert connection.execute("SELECT count(*) FROM approvals").fetchone()[0] == 0
    for record in records:
        assert repository.verify(record.manifest.package_id, record.manifest.package_version).status == "ok"


@pytest.mark.parametrize("damage", ["version", "missing-table", "journal"])
def test_invalid_legacy_database_is_not_migrated_or_recreated(legacy, damage):
    root, *_ = legacy
    database = root / "lifecycle.sqlite3"
    with sqlite3.connect(database) as connection:
        if damage == "version":
            connection.execute("PRAGMA user_version=99")
        elif damage == "missing-table":
            connection.execute("DROP TABLE events")
        else:
            connection.execute("DELETE FROM events")
    before = database.read_bytes()
    result = PackageRepository(root).open(migrate=True)
    assert result.status == "error"
    assert database.read_bytes() == before


@pytest.mark.parametrize("point,version", [
    ("migration-copied", 1), ("migration-ready", 1),
    ("before-migration-commit", 1), ("after-migration-commit", 5),
])
def test_abrupt_process_exit_recovers_the_whole_schema(legacy, point, version):
    root, records, *_ = legacy
    program = """
import os, sys
from pathlib import Path
from package_lifecycle import PackageRepository
root, point = sys.argv[1:]
repository = PackageRepository(Path(root), _checkpoint=lambda name: os._exit(73) if name == point else None)
repository.open(migrate=True)
"""
    result = subprocess.run([sys.executable, "-c", program, str(root), point],
                            cwd=CORE, capture_output=True, timeout=30)
    assert result.returncode == 73, result.stderr
    with sqlite3.connect(root / "lifecycle.sqlite3") as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == version
        assert connection.execute("PRAGMA quick_check").fetchone()[0] == "ok"
    repository = PackageRepository(root)
    assert repository.open(migrate=True).records == records


def test_failed_commit_rolls_back_schema_and_data(legacy, monkeypatch):
    root, records, *_ = legacy
    connect = sqlite3.connect
    class FailingCommit(sqlite3.Connection):
        def commit(self):
            raise sqlite3.OperationalError("private disk error")
    with monkeypatch.context() as patch:
        patch.setattr(sqlite3, "connect", lambda *a, **kw: connect(*a, **kw, factory=FailingCommit))
        assert PackageRepository(root).open(migrate=True).code == "database-error"
    with sqlite3.connect(root / "lifecycle.sqlite3") as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 1
        assert {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")} == {"packages", "events"}
    assert PackageRepository(root).open(migrate=True).records == records


def test_concurrent_migrations_are_idempotent(legacy):
    root, records, *_ = legacy
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: PackageRepository(root).open(migrate=True), range(2)))
    assert all(result.status == "ok" for result in results), results
    assert all(result.records == records for result in results)


def test_cli_exposes_migration_as_a_distinct_command(legacy):
    root, *_ = legacy
    base = [sys.executable, str(CORE / "scripts/manage_package_lifecycle.py"), "--root", str(root)]
    blocked = subprocess.run(base + ["list"], capture_output=True, text=True, timeout=15)
    assert blocked.returncode == 1 and "database-migration-required" in blocked.stdout
    migrated = subprocess.run(base + ["migrate"], capture_output=True, text=True, timeout=15)
    assert migrated.returncode == 0, migrated.stdout + migrated.stderr
    assert subprocess.run(base + ["list"], capture_output=True, timeout=15).returncode == 0
