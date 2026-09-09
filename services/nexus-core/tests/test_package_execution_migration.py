"""C3 schema and authority records survive the explicit C4 upgrade."""

import hashlib
import shutil
import sqlite3
import subprocess
import sys

import pytest

from package_lifecycle import PackageRepository
from package_lifecycle.database import C3_COLUMNS
from .test_package_execution import approved_store, CORE, PACKAGE, V1


@pytest.fixture
def c3(tmp_path, approved_store):
    root = tmp_path / "c3"
    shutil.copytree(approved_store, root)
    with sqlite3.connect(root / "lifecycle.sqlite3") as conn:
        # These four tables have exactly the published C3 definitions and real approvals.
        # Remove the additive C4 tables, not merely the database version number.
        for table in ("lifecycle_exports", "lifecycle_journal", "journal_metadata",
                      "deployment_events", "deployments", "execution_grants"):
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
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 4
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        assert conn.execute("SELECT * FROM deployments").fetchall() == []


@pytest.mark.parametrize("point,version", [
    ("migration-copied", 2), ("migration-ready", 2),
    ("before-migration-commit", 2), ("after-migration-commit", 4),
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
