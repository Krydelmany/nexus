"""Explicit C3/C4 upgrades preserve authority, selections and pending recovery."""

import asyncio
import hashlib
import shutil
import sqlite3
import subprocess
import sys

import pytest

from package_lifecycle import PackageRepository
from package_lifecycle.database import C3_COLUMNS, C4_COLUMNS
from package_lifecycle.journal import read_metadata
from .test_package_execution import approved_store, CORE, PACKAGE, V1, V2, activate_pair, runtime


@pytest.fixture
def c3(tmp_path, approved_store):
    root = tmp_path / "c3"
    shutil.copytree(approved_store, root)
    with sqlite3.connect(root / "lifecycle.sqlite3") as conn:
        # These four tables have exactly the published C3 definitions and real approvals.
        # Remove every post-C3 table, not merely the database version number.
        for table in ("lifecycle_exports", "lifecycle_journal", "journal_metadata",
                       "deployment_events", "deployments", "execution_grants", "lifecycle_commands"):
            conn.execute(f"DROP TABLE {table}")
        conn.execute("PRAGMA user_version=2")
        before = {table: conn.execute(f"SELECT * FROM {table}").fetchall() for table in C3_COLUMNS}
    return root, before


def test_explicit_c3_migration_preserves_all_host_authority(c3):
    root, before = c3
    database = root / "lifecycle.sqlite3"
    original = hashlib.sha256(database.read_bytes()).hexdigest()
    repository = PackageRepository(root)
    assert repository.open().code == "database-migration-required"
    assert hashlib.sha256(database.read_bytes()).hexdigest() == original
    result = repository.open(migrate=True)
    assert result.status == "ok", result
    assert repository.get(PACKAGE, V1).record.state == "approved"
    assert repository.open(migrate=True).status == "ok"
    with sqlite3.connect(database) as conn:
        assert {table: conn.execute(f"SELECT * FROM {table}").fetchall() for table in C3_COLUMNS} == before
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 6
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        assert conn.execute("SELECT * FROM deployments").fetchall() == []


@pytest.mark.parametrize("point,version", [
    ("migration-copied", 2), ("migration-ready", 2),
    ("before-migration-commit", 2), ("after-migration-commit", 6),
])
def test_c3_upgrade_process_exit_is_atomic(c3, point, version):
    root, before = c3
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
    with sqlite3.connect(root / "lifecycle.sqlite3") as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == version
        assert {table: conn.execute(f"SELECT * FROM {table}").fetchall() for table in C3_COLUMNS} == before
    assert PackageRepository(root).open(migrate=True).status == "ok"


@pytest.mark.parametrize("damage", ["approval", "journal", "extra-table"])
def test_invalid_c3_authority_rolls_back_migration_without_data_loss(c3, damage):
    root, _ = c3
    database = root / "lifecycle.sqlite3"
    with sqlite3.connect(database) as conn:
        if damage == "approval":
            conn.execute("UPDATE approvals SET payload='{}'")
        elif damage == "journal":
            conn.execute("DELETE FROM events WHERE revision=2")
        else:
            conn.execute("CREATE TABLE unexpected (id TEXT)")
    before = database.read_bytes()
    assert PackageRepository(root).open(migrate=True).code == "database-invalid"
    assert database.read_bytes() == before


@pytest.fixture
def c4(tmp_path, approved_store):
    root = tmp_path / "c4"
    shutil.copytree(approved_store, root)
    with sqlite3.connect(root / "lifecycle.sqlite3") as conn:
        for table in ("lifecycle_exports", "lifecycle_journal", "journal_metadata", "lifecycle_commands"):
            conn.execute(f"DROP TABLE {table}")
        conn.execute("PRAGMA user_version=3")
        before = {table: conn.execute(f"SELECT * FROM {table}").fetchall() for table in C4_COLUMNS}
    return root, before


@pytest.fixture(params=["active", "recovering"])
def c4_deployment(tmp_path, approved_store, request):
    """Real C4 execution authority, captured before the additive C5 tables vanish."""
    root = tmp_path / f"c4-{request.param}"
    shutil.copytree(approved_store, root)
    database = root / "lifecycle.sqlite3"
    repository = PackageRepository(root)
    assert repository.open().status == "ok"
    host, *_ = runtime(repository)

    async def prepare():
        await activate_pair(host)
        if request.param == "recovering":
            from package_lifecycle.lease import execution_lease
            with execution_lease(root, exclusive=True) as lease:
                host._begin(lease, PACKAGE, "cycle")

    asyncio.run(prepare())
    with sqlite3.connect(database) as conn:
        for table in ("lifecycle_exports", "lifecycle_journal", "journal_metadata", "lifecycle_commands"):
            conn.execute(f"DROP TABLE {table}")
        conn.execute("PRAGMA user_version=3")
        before = {table: conn.execute(f"SELECT * FROM {table}").fetchall() for table in C4_COLUMNS}
    return root, before, request.param


def test_explicit_c4_migration_baselines_history_and_preserves_authority(c4):
    root, before = c4
    database = root / "lifecycle.sqlite3"
    original = hashlib.sha256(database.read_bytes()).hexdigest()
    repository = PackageRepository(root)
    assert repository.open().code == "database-migration-required"
    assert hashlib.sha256(database.read_bytes()).hexdigest() == original
    assert repository.open(migrate=True).status == "ok"
    assert repository.get(PACKAGE, V1).record.state == "approved"
    assert repository.open(migrate=True).status == "ok"
    with sqlite3.connect(database) as conn:
        assert {table: conn.execute(f"SELECT * FROM {table}").fetchall() for table in C4_COLUMNS} == before
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 6
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    with sqlite3.connect(database) as conn:
        conn.row_factory = sqlite3.Row
        metadata = read_metadata(conn)
        assert metadata.legacy_schema_version == 3
        assert metadata.package_revisions.get(f"{PACKAGE}@{V1}", 0) >= 1
        assert metadata.package_revisions.get(f"{PACKAGE}@{V2}", 0) >= 1


def test_c4_migrated_store_runs_governed_cycles(c4):
    root, _ = c4
    repository = PackageRepository(root)
    assert repository.open(migrate=True).status == "ok"
    host, sensor, led, clock = runtime(repository)

    async def scenario():
        await activate_pair(host)
        for _ in range(2):
            result = await host.run_cycle(PACKAGE)
            assert result.status == "ok", result
            clock.seconds += 3
        assert sensor.calls == 2 and all(command is False for command in led.commands)

    asyncio.run(scenario())
    with sqlite3.connect(root / "lifecycle.sqlite3") as conn:
        conn.row_factory = sqlite3.Row
        assert conn.execute("SELECT COUNT(*) FROM lifecycle_journal").fetchone()[0] > 0


def test_c4_migration_preserves_active_and_pending_execution_authority(c4_deployment):
    root, before, state = c4_deployment
    database = root / "lifecycle.sqlite3"
    repository = PackageRepository(root)
    assert repository.open(migrate=True).status == "ok"
    with sqlite3.connect(database) as conn:
        assert {table: conn.execute(f"SELECT * FROM {table}").fetchall() for table in C4_COLUMNS} == before
        conn.row_factory = sqlite3.Row
        metadata = read_metadata(conn)
        assert metadata.deployment_revisions[PACKAGE] == before["deployments"][0][1]
        assert metadata.package_revisions[f"{PACKAGE}@{V1}"] >= 1
        deployment = conn.execute("SELECT payload FROM deployments WHERE package_id=?", (PACKAGE,)).fetchone()
        assert deployment is not None and state in deployment["payload"]

    host, sensor, led, _ = runtime(repository)
    result = asyncio.run(host.open())
    assert result.status == "ok"
    selected = result.deployments[0]
    assert selected.active.package_version == (V1 if state == "recovering" else V2)
    assert selected.pending_session is None and sensor.calls == 0
    assert all(command is False for command in led.commands)


@pytest.mark.parametrize("point,version", [
    ("before-migration-commit", 3), ("after-migration-commit", 6),
])
def test_c4_execution_authority_migration_crash_is_atomic(c4_deployment, point, version):
    root, before, _ = c4_deployment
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
    with sqlite3.connect(root / "lifecycle.sqlite3") as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == version
        assert {table: conn.execute(f"SELECT * FROM {table}").fetchall() for table in C4_COLUMNS} == before


@pytest.mark.parametrize("point,version", [
    ("migration-copied", 3), ("migration-ready", 3),
    ("before-migration-commit", 3), ("after-migration-commit", 6),
])
def test_c4_upgrade_process_exit_is_atomic(c4, point, version):
    root, before = c4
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
    with sqlite3.connect(root / "lifecycle.sqlite3") as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == version
        assert {table: conn.execute(f"SELECT * FROM {table}").fetchall() for table in C4_COLUMNS} == before
    assert PackageRepository(root).open(migrate=True).status == "ok"
