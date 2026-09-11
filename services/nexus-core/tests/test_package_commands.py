"""A2.1 durable command identities without runtime effects."""

from concurrent.futures import ThreadPoolExecutor
import sqlite3
import sys
from uuid import uuid4

import pytest
from pydantic import ValidationError

from package_lifecycle import LifecycleCommandRequest, LifecycleCommandStore, PackageRepository
from package_lifecycle import commands as command_module
from package_lifecycle.commands import (find_command_by_operation, interrupt_commands,
                                        transition_command, validate_commands)
from package_lifecycle.database import (JOURNAL_COLUMNS, SCHEMA_VERSION, TABLE_COLUMNS,
                                        _create_execution_tables, _create_host_tables,
                                        _create_journal_tables, _create_state_tables,
                                        ensure_schema, validate_structure)
from package_lifecycle.models import LifecycleError
from package_lifecycle.repository import _error


DIGEST = "a" * 64


class MemoryRepository:
    def __init__(self):
        self.connection = sqlite3.connect(":memory:", isolation_level=None)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("BEGIN IMMEDIATE")
        ensure_schema(self.connection, new=True, migrate=False, checkpoint=lambda _: None,
                      validate_legacy=lambda _: None)
        self.connection.commit()

    def _run(self, action, **kwargs):
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            result = action(self.connection)
            self.connection.commit()
            return result
        except BaseException:
            self.connection.rollback()
            raise


def request(*, request_id=None, command="activate", revision=0, package_id="thermal-guardian-human"):
    target = {} if command == "deactivate" else {
        "target_version": "0.1.0", "target_approval_id": str(uuid4()),
        "target_artifact_sha256": DIGEST,
    }
    return LifecycleCommandRequest(request_id=request_id or str(uuid4()), command=command,
        package_id=package_id, expected_deployment_revision=revision, **target)


@pytest.mark.parametrize("command", ["activate", "deactivate", "rollback"])
def test_exact_request_is_deduplicated_without_runtime_effect(command):
    repository = MemoryRepository()
    store = LifecycleCommandStore(repository)
    value = request(command=command)
    first = store.accept(value, caller_uid=1000)
    duplicate = store.accept(value, caller_uid=1000)
    found = store.get(value.request_id, caller_uid=1000)
    assert first.code == "command-accepted"
    assert duplicate.code == "command-already-accepted"
    assert found.receipt == first.receipt == duplicate.receipt
    assert found.receipt.state == "accepted" and found.receipt.result is None
    assert repository.connection.execute("SELECT COUNT(*) FROM lifecycle_commands").fetchone()[0] == 1


def test_same_id_with_different_bytes_is_a_conflict():
    store = LifecycleCommandStore(MemoryRepository())
    request_id = str(uuid4())
    original = request(request_id=request_id, revision=3)
    changed = request(request_id=request_id, revision=4)
    accepted = store.accept(original, caller_uid=1000)
    conflict = store.accept(changed, caller_uid=1000)
    assert accepted.status == "ok"
    assert conflict.code == "command-request-conflict"
    assert conflict.receipt == accepted.receipt


def test_request_identity_is_scoped_by_authenticated_uid():
    store = LifecycleCommandStore(MemoryRepository())
    value = request()
    first = store.accept(value, caller_uid=1000)
    second = store.accept(value, caller_uid=1001)
    assert first.receipt.operation_id != second.receipt.operation_id
    assert store.get(value.request_id, caller_uid=1002).code == "command-not-found"


def test_pending_capacity_is_global_and_duplicate_remains_queryable(monkeypatch):
    repository = MemoryRepository()
    store = LifecycleCommandStore(repository)
    monkeypatch.setattr(command_module, "MAX_PENDING_COMMANDS", 1)
    existing = request()
    assert store.accept(existing, caller_uid=1000).status == "ok"
    assert store.accept(existing, caller_uid=1000).code == "command-already-accepted"
    assert store.accept(request(), caller_uid=1000).code == "command-capacity-exhausted"


@pytest.mark.parametrize("changes", [
    {"request_id": "not-a-uuid"},
    {"command": "deactivate", "target_version": "0.1.0"},
    {"command": "activate", "target_version": None},
    {"command": "rollback", "target_approval_id": None},
])
def test_command_contract_rejects_ambiguous_targets(changes):
    base = {"request_id": str(uuid4()), "command": "activate", "package_id": "thermal-guardian-human",
            "expected_deployment_revision": 0, "target_version": "0.1.0",
            "target_approval_id": str(uuid4()), "target_artifact_sha256": DIGEST}
    base.update(changes)
    with pytest.raises(ValidationError):
        LifecycleCommandRequest(**base)


@pytest.mark.parametrize("caller_uid", [-1, True, 1 << 32])
def test_invalid_caller_identity_is_rejected(caller_uid):
    result = LifecycleCommandStore(MemoryRepository()).accept(request(), caller_uid=caller_uid)
    assert result.code == "command-request-invalid"


@pytest.mark.parametrize("column", [
    "payload", "sha256", "request_sha256", "operation_id", "state", "created_at", "updated_at",
])
def test_corrupt_receipt_fails_closed(column):
    repository = MemoryRepository()
    store = LifecycleCommandStore(repository)
    value = request()
    assert store.accept(value, caller_uid=1000).status == "ok"
    replacement = ("{}" if column == "payload" else "running" if column == "state"
                   else "2026-01-01T00:00:00+00:00" if column in {"created_at", "updated_at"} else "tampered")
    repository.connection.execute(f"UPDATE lifecycle_commands SET {column}=?", (replacement,))
    with pytest.raises(LifecycleError, match="Invalid persisted lifecycle command"):
        store.get(value.request_id, caller_uid=1000)


def test_non_text_receipt_fails_closed():
    repository = MemoryRepository()
    store = LifecycleCommandStore(repository)
    value = request()
    assert store.accept(value, caller_uid=1000).status == "ok"
    repository.connection.execute("UPDATE lifecycle_commands SET payload=?", (b"{}",))
    with pytest.raises(LifecycleError, match="Invalid persisted lifecycle command"):
        store.get(value.request_id, caller_uid=1000)


def test_schema_four_requires_explicit_additive_migration():
    connection = sqlite3.connect(":memory:", isolation_level=None)
    connection.row_factory = sqlite3.Row
    connection.execute("BEGIN IMMEDIATE")
    _create_state_tables(connection)
    _create_host_tables(connection)
    _create_execution_tables(connection)
    _create_journal_tables(connection, legacy_schema_version=None)
    connection.execute("PRAGMA user_version=4")
    connection.execute("INSERT INTO lifecycle_exports VALUES ('file:test',0,NULL,'2026-09-11T00:00:00+00:00')")
    connection.commit()
    validate_structure(connection, JOURNAL_COLUMNS)
    before = {table: connection.execute(f"SELECT * FROM {table}").fetchall()
              for table in JOURNAL_COLUMNS}

    connection.execute("BEGIN IMMEDIATE")
    with pytest.raises(LifecycleError, match="Explicit command storage migration required"):
        ensure_schema(connection, new=False, migrate=False, checkpoint=lambda _: None,
                      validate_legacy=lambda _: None)
    connection.rollback()

    connection.execute("BEGIN IMMEDIATE")
    ensure_schema(connection, new=False, migrate=True, checkpoint=lambda _: None,
                  validate_legacy=lambda _: None)
    connection.commit()
    assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION == 5
    validate_structure(connection, TABLE_COLUMNS)
    assert {table: connection.execute(f"SELECT * FROM {table}").fetchall()
            for table in JOURNAL_COLUMNS} == before
    assert connection.execute("SELECT COUNT(*) FROM lifecycle_commands").fetchone()[0] == 0


def test_schema_four_migration_failure_rolls_back_additive_table():
    connection = sqlite3.connect(":memory:", isolation_level=None)
    connection.row_factory = sqlite3.Row
    connection.execute("BEGIN IMMEDIATE")
    _create_state_tables(connection)
    _create_host_tables(connection)
    _create_execution_tables(connection)
    _create_journal_tables(connection, legacy_schema_version=None)
    connection.execute("PRAGMA user_version=4")
    connection.commit()

    def fail(point):
        if point == "migration-copied":
            raise RuntimeError("simulated crash")

    connection.execute("BEGIN IMMEDIATE")
    with pytest.raises(RuntimeError):
        ensure_schema(connection, new=False, migrate=True, checkpoint=fail,
                      validate_legacy=lambda _: None)
    connection.rollback()
    assert connection.execute("PRAGMA user_version").fetchone()[0] == 4
    validate_structure(connection, JOURNAL_COLUMNS)


def test_command_transitions_are_cas_and_terminal_results_are_immutable():
    repository = MemoryRepository()
    store = LifecycleCommandStore(repository)
    accepted = store.accept(request(), caller_uid=1000).receipt
    repository.connection.execute("BEGIN IMMEDIATE")
    running = transition_command(repository.connection, accepted, "running")
    repository.connection.commit()
    result = _error("activation-stale", "Expected deployment revision changed")
    repository.connection.execute("BEGIN IMMEDIATE")
    completed = transition_command(repository.connection, running, "completed", result=result)
    repository.connection.commit()
    assert completed.result == result
    assert store.get(completed.request.request_id, caller_uid=1000).receipt == completed
    assert store.by_operation(completed.operation_id).receipt == completed
    with pytest.raises(LifecycleError, match="transition is not permitted"):
        transition_command(repository.connection, completed, "interrupted", result=result)
    with pytest.raises(LifecycleError, match="changed before transition"):
        transition_command(repository.connection, accepted, "running")


def test_transition_and_caller_transaction_roll_back_together():
    repository = MemoryRepository()
    store = LifecycleCommandStore(repository)
    accepted = store.accept(request(), caller_uid=1000).receipt
    repository.connection.execute("BEGIN IMMEDIATE")
    transition_command(repository.connection, accepted, "running")
    repository.connection.rollback()
    assert store.get(accepted.request.request_id, caller_uid=1000).receipt == accepted


def test_interrupt_only_incomplete_commands():
    repository = MemoryRepository()
    store = LifecycleCommandStore(repository)
    accepted = store.accept(request(), caller_uid=1000).receipt
    running_source = store.accept(request(), caller_uid=1000).receipt
    completed_source = store.accept(request(), caller_uid=1000).receipt
    repository.connection.execute("BEGIN IMMEDIATE")
    running = transition_command(repository.connection, running_source, "running")
    transition_command(repository.connection, completed_source, "completed",
                       result=_error("command-rejected", "test"))
    interrupted_accepted = interrupt_commands(repository.connection, state="accepted")
    interrupted_running = interrupt_commands(repository.connection, state="running")
    repository.connection.commit()
    assert accepted.request.request_id in {item.request.request_id for item in interrupted_accepted}
    assert running.request.request_id in {item.request.request_id for item in interrupted_running}
    assert all(item.state == "interrupted" and item.result.status == "error"
               for item in interrupted_accepted + interrupted_running)
    assert store.get(completed_source.request.request_id, caller_uid=1000).receipt.state == "completed"


def test_operation_lookup_is_unique_and_validated():
    store = LifecycleCommandStore(MemoryRepository())
    accepted = store.accept(request(), caller_uid=1000).receipt
    assert store.by_operation(accepted.operation_id).receipt == accepted
    assert store.by_operation("not-a-uuid").code == "command-query-invalid"
    assert store.by_operation(str(uuid4())).code == "command-not-found"


def test_oversized_terminal_result_rolls_back_transition():
    repository = MemoryRepository()
    store = LifecycleCommandStore(repository)
    accepted = store.accept(request(), caller_uid=1000).receipt
    huge = _error("command-failed", "x" * 20_000)
    repository.connection.execute("BEGIN IMMEDIATE")
    with pytest.raises(LifecycleError, match="storage budget"):
        transition_command(repository.connection, accepted, "completed", result=huge)
    repository.connection.rollback()
    assert store.get(accepted.request.request_id, caller_uid=1000).receipt == accepted


def test_running_receipt_requires_matching_deployment_intent():
    repository = MemoryRepository()
    accepted = LifecycleCommandStore(repository).accept(request(), caller_uid=1000).receipt
    repository.connection.execute("BEGIN IMMEDIATE")
    running = transition_command(repository.connection, accepted, "running")
    repository.connection.commit()
    validate_commands(repository.connection, pending_sessions={running.operation_id})
    with pytest.raises(LifecycleError, match="no deployment intent"):
        validate_commands(repository.connection, pending_sessions=set())


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Repository ownership requires Linux")
def test_real_repository_persists_and_reconciles_receipt(tmp_path):
    root = tmp_path / "store"
    repository = PackageRepository(root)
    assert repository.open().status == "ok"
    value = request()
    accepted = LifecycleCommandStore(repository).accept(value, caller_uid=1000)
    assert accepted.status == "ok"
    reopened = PackageRepository(root)
    assert reopened.open().status == "ok"
    assert LifecycleCommandStore(reopened).get(value.request_id, caller_uid=1000).receipt == accepted.receipt


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Repository ownership requires Linux")
def test_concurrent_real_repositories_accept_once(tmp_path):
    root = tmp_path / "store"
    first, second = PackageRepository(root), PackageRepository(root)
    assert first.open().status == "ok"
    assert second.open().status == "ok"
    value = request()
    stores = (LifecycleCommandStore(first), LifecycleCommandStore(second))
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda store: store.accept(value, caller_uid=1000), stores))
    assert sorted(result.code for result in results) == ["command-accepted", "command-already-accepted"]
    assert results[0].receipt == results[1].receipt
    with sqlite3.connect(root / "lifecycle.sqlite3") as connection:
        assert connection.execute("SELECT COUNT(*) FROM lifecycle_commands").fetchone()[0] == 1


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Repository ownership requires Linux")
def test_reconcile_rejects_corrupt_command_receipt(tmp_path):
    root = tmp_path / "store"
    repository = PackageRepository(root)
    assert repository.open().status == "ok"
    assert LifecycleCommandStore(repository).accept(request(), caller_uid=1000).status == "ok"
    with sqlite3.connect(root / "lifecycle.sqlite3") as connection:
        connection.execute("UPDATE lifecycle_commands SET sha256=?", ("0" * 64,))
    assert PackageRepository(root).open().code == "database-invalid"
