"""Catalog metadata tests; real lifecycle integration remains Linux-only."""

import asyncio
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest

from capability_broker import ProviderRegistry
from package_lifecycle import PackageExecutionHost, PackageRepository, inspect_artifact_files
from package_lifecycle import catalog
from package_lifecycle.database import ensure_schema
from package_lifecycle.deployments import save_deployment
from package_lifecycle.execution_models import DeploymentRecord
from package_lifecycle.models import PackageRecord

# These existing fixtures produce genuine B2 evidence and exact human approvals.
from tests.test_package_execution import approved_store, setup, activate_pair, mutate


CORE = Path(__file__).resolve().parents[1]
PACKAGE = "thermal-guardian-human"


@pytest.fixture
def metadata_store(tmp_path):
    root = tmp_path / "store"
    root.mkdir(mode=0o700)
    repository = PackageRepository(root)
    connection = sqlite3.connect(root / "lifecycle.sqlite3")
    connection.row_factory = sqlite3.Row
    ensure_schema(connection, new=True, migrate=False, checkpoint=lambda _: None,
                  validate_legacy=lambda _: None)
    manifest = inspect_artifact_files(package_id=PACKAGE, package_version="0.1.0", files={
        "backend.py": b"raise RuntimeError('catalog must not execute candidates')",
        "plugin-spec.json": (CORE / "contracts/thermal_guardian/0.1.0/plugin-spec.json").read_bytes(),
    }).manifest
    record = PackageRecord(manifest=manifest, state="draft", revision=1,
        created_at="2026-09-08T12:00:00+00:00", updated_at="2026-09-08T12:00:00+00:00",
        last_reason="package-staged")
    repository._save(connection, record)
    connection.commit()
    yield repository, connection, record
    connection.close()


@pytest.fixture
def metadata_reader(monkeypatch):
    # Only the POSIX filesystem boundary is replaced for portable SQLite unit
    # tests. Linux lifecycle/CLI integration below runs without these replacements.
    monkeypatch.setattr(catalog, "check_platform", lambda: None)
    monkeypatch.setattr(catalog, "validate_database_paths", lambda root: None)
    return catalog.read_catalog


def test_snapshot_contains_only_allowlisted_metadata(metadata_store, metadata_reader):
    repository, _, _ = metadata_store
    result = metadata_reader(repository)
    assert result.status == "ok"
    assert result.host_availability == "not-observed"
    assert json.loads(result.packages[0].model_dump_json()) == {
        "package_id": PACKAGE,
        "versions": [{"version": "0.1.0", "state": "draft", "revision": 1,
                      "last_reason": "package-staged"}],
        "deployment": None,
    }
    payload = result.model_dump_json()
    for private in (str(repository.root), "manifest", "backend.py", "approval_id", "assessment_id", "grant", "reviewer"):
        assert private not in payload
    assert not repository._ready


@pytest.mark.parametrize("state", ["tested", "approved", "quarantined", "retired"])
def test_storage_state_does_not_imply_activation(metadata_store, metadata_reader, state):
    repository, connection, record = metadata_store
    # Synthetic metadata tests the projection, not the C3 authorization gate.
    if state in {"tested", "approved"}:
        record = repository._revise(connection, record, "tested", "assurance-passed", assessment_id="private-evidence")
        if state == "approved":
            repository._revise(connection, record, state, "host-approved",
                               assessment_id="private-evidence", approval_id="private-approval")
    else:
        repository._transition(connection, record, state, "host-retired" if state == "retired" else "artifact-integrity-failed")
    connection.commit()
    result = metadata_reader(repository)
    assert result.status == "ok"
    assert result.packages[0].versions[0].state == state
    assert result.packages[0].deployment is None
    assert "private-" not in result.model_dump_json()


@pytest.mark.parametrize("state", ["disabled", "recovering"])
def test_pending_selection_is_visible_without_recovery(metadata_store, metadata_reader, state):
    repository, connection, _ = metadata_store
    pending = state == "recovering"
    save_deployment(connection, DeploymentRecord(package_id=PACKAGE, state=state, revision=1,
        pending_session="private-session" if pending else None,
        pending_action="activation" if pending else None, last_reason="activation-started" if pending else "deployment-disabled",
        updated_at="2026-09-08T12:00:00+00:00"))
    connection.commit()
    result = metadata_reader(repository)
    assert result.status == "ok"
    assert result.packages[0].deployment.state == state
    assert result.packages[0].deployment.active_version is None
    assert "private-session" not in result.model_dump_json()


def test_reads_do_not_write_reconcile_or_change_host_flags(metadata_store, metadata_reader, monkeypatch):
    repository, _, _ = metadata_store
    def forbidden(*args, **kwargs):
        pytest.fail("Catalog must not enter a mutating host/repository path")
    for method in ("open", "_run", "_connect", "_reconcile", "_verify"):
        monkeypatch.setattr(repository, method, forbidden)
    before = {path.name: path.read_bytes() for path in repository.root.iterdir()}
    host = PackageExecutionHost(repository, ProviderRegistry())
    monkeypatch.setattr(host, "status", forbidden)
    monkeypatch.setattr(host, "_operate", forbidden)
    assert host.catalog().host_availability == "unavailable"
    host._ready = repository._ready = True
    assert host.catalog().host_availability == "ready"
    assert host.catalog() == host.catalog()
    assert host._ready and repository._ready
    assert {path.name: path.read_bytes() for path in repository.root.iterdir()} == before


def test_connection_is_read_only_and_uses_one_snapshot(metadata_store, metadata_reader, monkeypatch):
    repository, _, _ = metadata_store
    original = catalog.project_catalog
    def inspect_connection(connection, repository):
        assert connection.in_transaction
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            connection.execute("DELETE FROM packages")
        return original(connection, repository)
    monkeypatch.setattr(catalog, "project_catalog", inspect_connection)
    assert metadata_reader(repository).status == "ok"


@pytest.mark.parametrize("version,code", [(1, "database-migration-required"), (2, "database-migration-required"), (99, "database-schema-unsupported")])
def test_catalog_does_not_migrate(metadata_store, metadata_reader, version, code):
    repository, connection, _ = metadata_store
    connection.execute(f"PRAGMA user_version={version}")
    before = (repository.root / "lifecycle.sqlite3").read_bytes()
    result = metadata_reader(repository)
    assert result.code == code and result.packages == ()
    assert (repository.root / "lifecycle.sqlite3").read_bytes() == before


def test_missing_catalog_does_not_create_a_repository(tmp_path, metadata_reader):
    repository = PackageRepository(tmp_path / "absent")
    assert metadata_reader(repository).code == "database-missing"
    assert not repository.root.exists()


def test_empty_catalog_is_not_a_storage_failure(metadata_store, metadata_reader):
    repository, connection, _ = metadata_store
    connection.execute("DELETE FROM events")
    connection.execute("DELETE FROM packages")
    connection.commit()
    result = metadata_reader(repository)
    assert result.status == "ok" and result.packages == ()


@pytest.mark.skipif(os.name == "posix", reason="Checks the unsupported platform boundary")
def test_catalog_keeps_linux_filesystem_boundary(tmp_path):
    repository = PackageRepository(tmp_path / "absent")
    assert catalog.read_catalog(repository).code == "unsupported-platform"
    assert not repository.root.exists()


def test_corrupt_journal_returns_no_partial_metadata(metadata_store, metadata_reader):
    repository, connection, _ = metadata_store
    connection.execute("UPDATE events SET reason='corrupted'")
    connection.commit()
    result = metadata_reader(repository)
    assert result.code == "database-invalid" and result.packages == ()


def test_busy_database_does_not_trigger_recovery(metadata_store, metadata_reader):
    repository, connection, _ = metadata_store
    connection.execute("BEGIN EXCLUSIVE")
    try:
        result = metadata_reader(repository)
        assert result.code == "database-busy" and result.packages == ()
    finally:
        connection.rollback()


def test_storage_exception_does_not_expose_internal_path(metadata_store, metadata_reader, monkeypatch):
    repository, _, _ = metadata_store
    def unavailable(*args, **kwargs):
        raise OSError(f"private path: {repository.root}")
    monkeypatch.setattr(catalog.sqlite3, "connect", unavailable)
    result = metadata_reader(repository)
    assert result.status == "error" and result.packages == ()
    assert str(repository.root) not in result.model_dump_json()


@pytest.mark.skipif(os.name != "posix", reason="C4 requires Linux filesystem primitives and flock")
def test_real_host_catalog_does_not_quarantine_or_actuate(setup):
    repository, host, sensor, led, _ = setup
    async def scenario():
        await activate_pair(host)
        before = host.catalog()
        assert before.status == "ok"
        selected = before.packages[0].deployment
        assert selected.active_version == "0.1.1" and selected.previous_version == "0.1.0"
        assert selected.state == "active"
        mutate(repository)
        commands = list(led.commands)
        assert host.catalog() == before  # Metadata observation is not byte revalidation.
        assert led.commands == commands and sensor.calls == 0
        assert repository.get(PACKAGE, "0.1.1").record.state == "approved"
        await host.status()  # Explicit reconciliation, unlike catalog, has effects.
        after = host.catalog()
        assert after.packages[0].deployment.active_version == "0.1.0"
        assert after.packages[0].versions[1].state == "quarantined"
    asyncio.run(scenario())


@pytest.mark.skipif(os.name != "posix", reason="Catalog filesystem boundary uses Linux primitives")
def test_catalog_cli_reads_without_opening_repository(metadata_store):
    repository, _, _ = metadata_store
    before = {path.name: path.read_bytes() for path in repository.root.iterdir()}
    process = subprocess.run([sys.executable, str(CORE / "scripts/manage_package_lifecycle.py"),
        "--root", str(repository.root), "catalog"], capture_output=True, text=True, timeout=30)
    assert process.returncode == 0, process.stderr + process.stdout
    assert json.loads(process.stdout)["host_availability"] == "not-observed"
    assert {path.name: path.read_bytes() for path in repository.root.iterdir()} == before
