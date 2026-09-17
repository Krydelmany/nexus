"""Catalog metadata tests; real lifecycle integration remains Linux-only."""

import asyncio
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from uuid import uuid4

import pytest

from capability_broker import ProviderRegistry
from package_lifecycle import PackageExecutionHost, PackageRepository, inspect_artifact_files
from package_lifecycle import catalog
from package_lifecycle.database import ensure_schema
from package_lifecycle.deployments import save_deployment
from package_lifecycle.execution_models import DeploymentRecord
from package_lifecycle.models import PackageRecord
from package_lifecycle.authorization import HostAssessment, HostApproval, HostProfile, make_review
from capability_broker.grants import create_active_grant
from plugin_contracts.canonical import canonical_sha256
from tests.test_assurance import artifacts, run as run_assurance

# These existing fixtures produce genuine B2 evidence and exact human approvals.
from tests.test_package_execution import approved_store, setup, activate_pair, mutate


CORE = Path(__file__).resolve().parents[1]
PACKAGE = "thermal-guardian-human"


@pytest.fixture(scope="module")
def catalog_evidence(artifacts):
    outcome = run_assurance(artifacts, package_id=PACKAGE, package_version="0.1.0")
    assert outcome.status == "passed"
    return outcome, artifacts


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
        "backend.py": (CORE / "reference_packages/thermal_guardian_human/thermal_guardian/backend.py").read_bytes(),
        "plugin-spec.json": (CORE / "contracts/thermal_guardian/0.1.0/plugin-spec.json").read_bytes(),
    }).manifest
    record = PackageRecord(manifest=manifest, state="draft", revision=1,
        created_at="2026-09-08T12:00:00+00:00", updated_at="2026-09-08T12:00:00+00:00",
        last_reason="package-staged")
    repository._save(connection, record)
    connection.commit()
    yield repository, connection, record
    connection.close()


def store_authority(metadata_store, catalog_evidence, *, approved=True):
    repository, connection, record = metadata_store
    outcome, (spec, binding, suite) = catalog_evidence
    assessment = HostAssessment(assessment_id=str(uuid4()), package_id=PACKAGE, package_version="0.1.0",
        artifact_sha256=record.manifest.artifact_sha256, created_at=record.created_at,
        profile=HostProfile(suite=suite, binding=binding), manifest=outcome.manifest,
        manifest_sha256=outcome.manifest_sha256, verification_codes=())
    repository._save_host(connection, "assessments", assessment)
    record = repository._revise(connection, record, "tested", "assurance-passed",
                                assessment_id=assessment.assessment_id)
    if approved:
        review = make_review(record, assessment, {"plugin-spec.json": spec.model_dump_json().encode()})
        approval = HostApproval(approval_id=str(uuid4()), reviewer="catalog-test-operator",
            approved_at=record.updated_at, review=review, review_sha256=canonical_sha256(review).value,
            grant=create_active_grant(package_id=PACKAGE, package_version="0.1.0",
                package_sha256=record.manifest.backend_sha256, plugin_spec=spec, provider_binding=binding))
        repository._save_host(connection, "approvals", approval)
        record = repository._revise(connection, record, "approved", "host-approved",
                                    assessment_id=assessment.assessment_id, approval_id=approval.approval_id)
    connection.commit()
    return record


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
                       "last_reason": "package-staged", "assessment": None, "review": None}],
        "deployment": None,
    }
    payload = result.model_dump_json()
    for private in (str(repository.root), "manifest", "backend.py", "approval_id", "assessment_id", "grant", "reviewer"):
        assert private not in payload
    assert not repository._ready


@pytest.mark.parametrize("state", ["tested", "approved", "quarantined", "retired"])
def test_storage_state_does_not_imply_activation(metadata_store, metadata_reader, catalog_evidence, state):
    repository, connection, record = metadata_store
    if state in {"tested", "approved"}:
        store_authority(metadata_store, catalog_evidence, approved=state == "approved")
    else:
        repository._transition(connection, record, state, "host-retired" if state == "retired" else "artifact-integrity-failed")
    connection.commit()
    result = metadata_reader(repository)
    assert result.status == "ok"
    assert result.packages[0].versions[0].state == state
    assert result.packages[0].deployment is None
    assert "private-" not in result.model_dump_json()


@pytest.mark.parametrize("table", ["assessments", "approvals"])
@pytest.mark.parametrize("damage", ["missing", "payload", "digest"])
def test_unselected_authority_corruption_is_not_a_healthy_catalog(
        metadata_store, metadata_reader, catalog_evidence, table, damage):
    repository, connection, _ = metadata_store
    store_authority(metadata_store, catalog_evidence)
    if damage == "missing":
        connection.execute(f"DELETE FROM {table}")
    else:
        column, value = ("payload", "{}") if damage == "payload" else ("sha256", "0" * 64)
        connection.execute(f"UPDATE {table} SET {column}=?", (value,))
    connection.commit()
    before = (repository.root / "lifecycle.sqlite3").read_bytes()
    result = metadata_reader(repository)
    assert result.code == "database-invalid" and result.packages == ()
    assert (repository.root / "lifecycle.sqlite3").read_bytes() == before


@pytest.mark.parametrize("damage", ["artifact", "manifest-digest", "review-digest", "revision", "grant-package"])
def test_rehashed_but_inconsistent_authority_is_rejected(
        metadata_store, metadata_reader, catalog_evidence, damage):
    repository, connection, _ = metadata_store
    record = store_authority(metadata_store, catalog_evidence)
    table = "assessments" if damage in {"artifact", "manifest-digest"} else "approvals"
    key = record.assessment_id if table == "assessments" else record.approval_id
    stored = repository._host_record(connection, table, key)
    if damage == "artifact":
        stored = stored.model_copy(update={"artifact_sha256": "0" * 64})
    elif damage == "manifest-digest":
        stored = stored.model_copy(update={"manifest_sha256": "0" * 64})
    elif damage == "review-digest":
        stored = stored.model_copy(update={"review_sha256": "0" * 64})
    elif damage == "revision":
        review = stored.review.model_copy(update={"package_revision": 1})
        stored = stored.model_copy(update={"review": review, "review_sha256": canonical_sha256(review).value})
    else:
        stored = stored.model_copy(update={"grant": stored.grant.model_copy(update={"package_id": "another-package"})})
    connection.execute(f"UPDATE {table} SET payload=?,sha256=? WHERE id=?",
        (stored.model_dump_json(), canonical_sha256(stored).value, key))
    connection.commit()
    result = metadata_reader(repository)
    assert result.code == "database-invalid" and result.packages == ()


def test_approved_observation_never_revalidates_or_executes_files(
        metadata_store, metadata_reader, catalog_evidence, monkeypatch):
    repository, _, _ = metadata_store
    store_authority(metadata_store, catalog_evidence)
    def forbidden(*args, **kwargs):
        pytest.fail("Catalog observation entered an effectful path")
    for method in ("open", "_verify", "_verify_authority", "_reconcile"):
        monkeypatch.setattr(repository, method, forbidden)
    from package_lifecycle import authorization
    monkeypatch.setattr(authorization, "evidence_codes", forbidden)
    monkeypatch.setattr(authorization, "load_profile", forbidden)
    result = metadata_reader(repository)
    assert result.status == "ok" and result.packages[0].versions[0].state == "approved"
    assert "catalog-test-operator" not in result.model_dump_json()


def test_approved_catalog_exposes_only_allowlisted_review(metadata_store, metadata_reader, catalog_evidence):
    repository, _, _ = metadata_store
    store_authority(metadata_store, catalog_evidence)
    version = metadata_reader(repository).packages[0].versions[0]
    assert version.review is not None
    assert version.review.exposed_actions == ()
    assert version.review.policy.safe_state_on is False
    assert {item.capability for item in version.review.capabilities} == {"sensor:dht22", "actuator:led"}
    payload = version.review.model_dump_json()
    for private in (str(repository.root), "approval_id", "assessment_id", "grant", "reviewer", "path"):
        assert private not in payload


def test_rejected_evidence_is_history_not_database_corruption(
        metadata_store, metadata_reader, catalog_evidence):
    repository, connection, _ = metadata_store
    record = store_authority(metadata_store, catalog_evidence, approved=False)
    assessment = repository._host_record(connection, "assessments", record.assessment_id)
    evidence = assessment.manifest.model_copy(update={"package_id": "wrong-candidate"})
    rejected = assessment.model_copy(update={"manifest": evidence,
        "manifest_sha256": canonical_sha256(evidence).value,
        "verification_codes": ("evidence-package-mismatch",)})
    connection.execute("UPDATE assessments SET payload=?,sha256=? WHERE id=?",
        (rejected.model_dump_json(), canonical_sha256(rejected).value, record.assessment_id))
    repository._revise(connection, record, "draft", "assurance-failed", assessment_id=record.assessment_id)
    connection.commit()
    result = metadata_reader(repository)
    assert result.status == "ok"
    assert result.packages[0].versions[0].state == "draft"


@pytest.mark.parametrize("damage", ["package", "binding", "suite", "verification-codes"])
def test_tested_state_requires_consistent_evidence(
        metadata_store, metadata_reader, catalog_evidence, damage):
    repository, connection, _ = metadata_store
    record = store_authority(metadata_store, catalog_evidence, approved=False)
    assessment = repository._host_record(connection, "assessments", record.assessment_id)
    evidence = assessment.manifest
    if damage == "verification-codes":
        assessment = assessment.model_copy(update={"verification_codes": ("suite-mismatch",)})
    else:
        changes = {"package": {"package_id": "wrong-candidate"},
                   "binding": {"provider_binding_sha256": "0" * 64},
                   "suite": {"suite_sha256": "0" * 64}}
        evidence = evidence.model_copy(update=changes[damage])
        assessment = assessment.model_copy(update={"manifest": evidence,
            "manifest_sha256": canonical_sha256(evidence).value})
    connection.execute("UPDATE assessments SET payload=?,sha256=? WHERE id=?",
        (assessment.model_dump_json(), canonical_sha256(assessment).value, record.assessment_id))
    connection.commit()
    result = metadata_reader(repository)
    assert result.code == "database-invalid" and result.packages == ()


@pytest.mark.parametrize("state", ["disabled", "recovering"])
def test_pending_selection_is_visible_without_recovery(metadata_store, metadata_reader, state):
    repository, connection, _ = metadata_store
    pending = state == "recovering"
    save_deployment(connection, DeploymentRecord(package_id=PACKAGE, state=state, revision=1,
        pending_session=str(uuid4()) if pending else None,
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
    # Model a freshly empty repository, not orphaned durable history.
    connection.execute("DELETE FROM lifecycle_journal")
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
