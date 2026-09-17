"""C5 journal foundation: classification, causation and monotonicity."""

import asyncio
import json
import os
import sqlite3

import pytest

import package_lifecycle.journal as journal_module
from package_lifecycle.execution_models import DeploymentRecord, ExecutionTarget
from package_lifecycle.journal import (
    MAX_JOURNAL_EVENT_BYTES,
    _deployment_event_type,
    journal_events,
    validate_journal,
)
from package_lifecycle.models import LifecycleError
from plugin_contracts.canonical import canonical_sha256
from telemetry_schema import TelemetryEnvelope

from tests.test_package_execution import PACKAGE, approved_store, setup, activate_pair  # noqa: F401
from tests.test_package_catalog import metadata_store  # noqa: F401
from tests.test_package_catalog import metadata_store  # noqa: F401


def _deployment(**overrides):
    target = ExecutionTarget(
        package_version="0.1.1",
        artifact_sha256="a" * 64,
        approval_id="00000000-0000-0000-0000-000000000000",
    )
    record = {
        "package_id": PACKAGE,
        "revision": 3,
        "state": "recovering",
        "active": target,
        "previous": None,
        "pending_session": "11111111-1111-1111-1111-111111111111",
        "pending_action": "cycle",
        "safe_state": "not-needed",
        "last_reason": "cycle-started",
        "updated_at": "2026-09-09T00:00:00+00:00",
    }
    record.update(overrides)
    return DeploymentRecord(**record)


def test_operation_intent_stays_an_intent():
    assert _deployment_event_type(_deployment(), None) == "package_operation_started"


def test_failed_safe_state_is_a_result_not_an_intent():
    failed = _deployment(safe_state="failed", last_reason="safe-state-unconfirmed")
    assert _deployment_event_type(failed, None) == "package_safe_state_failed"


def test_journal_and_export_share_one_size_bound():
    from package_lifecycle.export import MAX_EXPORT_LINE_BYTES

    assert MAX_EXPORT_LINE_BYTES == MAX_JOURNAL_EVENT_BYTES == 131_072


def test_journal_size_limit_counts_utf8_jsonl_bytes(metadata_store, monkeypatch):
    repository, connection, record = metadata_store
    monkeypatch.setattr(journal_module, "MAX_JOURNAL_EVENT_BYTES", 1)
    with pytest.raises(LifecycleError) as excinfo:
        repository._revise(connection, record, "quarantined", "artifact-integrity-failed")
    assert excinfo.value.code == "journal-event-too-large"

    monkeypatch.setattr(journal_module, "MAX_JOURNAL_EVENT_BYTES", MAX_JOURNAL_EVENT_BYTES)
    row = connection.execute("SELECT * FROM lifecycle_journal WHERE sequence=1").fetchone()
    event = TelemetryEnvelope.model_validate_json(row["payload"])
    oversized = event.model_copy(update={"data": {**event.data, "package_id": "é" * 70_000}})
    payload = oversized.model_dump_json()
    assert len(payload) < MAX_JOURNAL_EVENT_BYTES < len((payload + "\n").encode("utf-8"))
    connection.execute("UPDATE lifecycle_journal SET payload=?,sha256=? WHERE sequence=1",
                       (payload, canonical_sha256(oversized).value))
    with pytest.raises(LifecycleError) as excinfo:
        journal_events(connection)
    assert excinfo.value.code == "database-invalid"


@pytest.mark.skipif(os.name != "posix", reason="Lifecycle journal integration requires Linux primitives")
def test_failed_safe_state_journal_entry_is_a_result(setup, monkeypatch):
    from tests.test_package_execution import install_fault

    repository, host, _sensor, led, _clock = setup
    install_fault(monkeypatch, critical=True)

    async def scenario():
        await activate_pair(host)
        led._failure = ConnectionError("private provider failure")
        failed = await host.run_cycle(PACKAGE)
        assert failed.code == "safe-state-unconfirmed"
        with sqlite3.connect(repository.root / "lifecycle.sqlite3") as connection:
            connection.row_factory = sqlite3.Row
            events = validate_journal(connection)
        terminal = events[-1]
        assert terminal.type == "package_safe_state_failed"
        assert terminal.data["phase"] == "result"
        assert terminal.data["reason_code"] == "safe-state-unconfirmed"
        assert terminal.data["safe_state"] == "failed"

    asyncio.run(scenario())


def _rewrite_event(repository, sequence, mutate):
    database = repository.root / "lifecycle.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.row_factory = sqlite3.Row
        row = connection.execute(
            "SELECT * FROM lifecycle_journal WHERE sequence=?", (sequence,)
        ).fetchone()
        event = TelemetryEnvelope.model_validate_json(row["payload"])
        event = mutate(event) or event
        payload = event.model_dump_json()
        connection.execute(
            "UPDATE lifecycle_journal SET event_id=?,operation_id=?,causation_id=?,"
            "event_type=?,payload=?,sha256=? WHERE sequence=?",
            (
                str(event.event_id), str(event.correlation_id),
                str(event.causation_id) if event.causation_id else None,
                event.type, payload, canonical_sha256(event).value, sequence,
            ),
        )
        connection.commit()


@pytest.mark.skipif(os.name != "posix", reason="Lifecycle journal integration requires Linux primitives")
def test_forked_causation_is_rejected(setup):
    repository, host, *_ = setup

    async def scenario():
        await activate_pair(host)
        assert (await host.run_cycle(PACKAGE)).status == "ok"
    asyncio.run(scenario())

    with sqlite3.connect(repository.root / "lifecycle.sqlite3") as connection:
        connection.row_factory = sqlite3.Row
        events = journal_events(connection)
        assert len(events) >= 2
        victim = next(event for event in events if event.causation_id is not None)
        other = next(event for event in events if str(event.event_id) != str(victim.causation_id))

    def fork(event):
        if str(event.event_id) == str(victim.event_id):
            return event.model_copy(update={"causation_id": other.event_id})
        return event

    _rewrite_event(repository, victim.sequence, fork)
    with sqlite3.connect(repository.root / "lifecycle.sqlite3") as connection:
        connection.row_factory = sqlite3.Row
        with pytest.raises(LifecycleError) as excinfo:
            validate_journal(connection)
        assert excinfo.value.code == "database-invalid"


@pytest.mark.skipif(os.name != "posix", reason="Lifecycle journal integration requires Linux primitives")
def test_repeated_revision_is_rejected(setup):
    repository, host, *_ = setup

    async def scenario():
        await activate_pair(host)
        assert (await host.run_cycle(PACKAGE)).status == "ok"
    asyncio.run(scenario())

    with sqlite3.connect(repository.root / "lifecycle.sqlite3") as connection:
        connection.row_factory = sqlite3.Row
        events = journal_events(connection)
        package_events = [event for event in events if event.data["domain"] == "package"]
        victim = next(event for event in reversed(package_events)
                      if any(other.data["package_id"] == event.data["package_id"]
                             and other.data["package_version"] == event.data["package_version"]
                             and other.sequence < event.sequence for other in package_events))
        duplicate_revision = next(other.data["package_revision"] for other in reversed(package_events)
                                  if (other.data["package_id"], other.data["package_version"]) ==
                                  (victim.data["package_id"], victim.data["package_version"])
                                  and other.sequence < victim.sequence)

    def rewind(event):
        if str(event.event_id) == str(victim.event_id):
            return event.model_copy(update={"data": {**event.data, "package_revision": duplicate_revision}})
        return event

    _rewrite_event(repository, victim.sequence, rewind)
    with sqlite3.connect(repository.root / "lifecycle.sqlite3") as connection:
        connection.row_factory = sqlite3.Row
        with pytest.raises(LifecycleError) as excinfo:
            validate_journal(connection)
        assert excinfo.value.code == "database-invalid"


@pytest.mark.skipif(os.name != "posix", reason="Lifecycle journal integration requires Linux primitives")
def test_mid_batch_crash_recovers_without_duplicate_lines(setup, tmp_path):
    import asyncio as _asyncio

    from package_lifecycle import export_lifecycle_journal

    repository, host, _sensor, _led, clock = setup

    async def scenario():
        await activate_pair(host)
        for _ in range(3):
            assert (await host.run_cycle(PACKAGE)).status == "ok"
            clock.seconds += 3
    _asyncio.run(scenario())

    destination = tmp_path / "exports" / "journal.jsonl"
    destination.parent.mkdir()
    first = export_lifecycle_journal(repository, destination, batch_size=3)
    assert first.status == "ok" and first.backlog > 0

    with sqlite3.connect(repository.root / "lifecycle.sqlite3") as connection:
        connection.row_factory = sqlite3.Row
        events = journal_events(connection)
    # Simulate a crash after the file fsync but before the cursor confirm:
    # the next batch is on disk while the persisted cursor still points at `first`.
    missing = [event.model_dump_json() for event in events[first.cursor : first.cursor + 3]]
    with destination.open("a", encoding="utf-8") as stream:
        stream.write("\n".join(missing) + "\n")
        stream.flush()
        os.fsync(stream.fileno())

    second = export_lifecycle_journal(repository, destination)
    assert second.status == "ok"
    assert second.exported == len(events) - first.cursor - len(missing)
    assert second.deduplicated == len(missing)
    assert second.backlog == 0 and second.cursor == len(events)
    lines = destination.read_bytes().splitlines()
    assert len(lines) == len(events) == len({line for line in lines})
    assert json.loads(lines[0])["sequence"] == 1


@pytest.mark.parametrize("field,value", [
    ("repository_id", "00000000-0000-0000-0000-000000000001"),
    ("operation_id", "00000000-0000-0000-0000-000000000002"),
    ("state", "retired"), ("reason_code", "host-retired"),
    ("package_version", "9.9.9"), ("artifact_sha256", "0" * 64),
    ("backend_sha256", "0" * 64), ("pluginspec_sha256", "0" * 64),
    ("approval_id", "missing-approval"), ("assessment_id", "missing-assessment"),
    ("grant_id", "00000000-0000-0000-0000-000000000003"),
])
def test_rehashed_journal_semantic_corruption_is_rejected(metadata_store, field, value):
    repository, connection, _ = metadata_store
    assert len(validate_journal(connection)) == 1
    _rewrite_event(repository, 1, lambda event: event.model_copy(update={"data": {**event.data, field: value}}))
    with pytest.raises(LifecycleError) as error:
        validate_journal(connection)
    assert error.value.code == "database-invalid"


def test_rehashed_package_event_type_is_checked(metadata_store):
    repository, connection, _ = metadata_store
    _rewrite_event(repository, 1, lambda event: event.model_copy(update={"type": "package_retired"}))
    with pytest.raises(LifecycleError) as error:
        validate_journal(connection)
    assert error.value.code == "database-invalid"


def test_journal_cannot_outlive_its_authoritative_transition(metadata_store):
    _, connection, _ = metadata_store
    connection.execute("DELETE FROM events")
    connection.execute("DELETE FROM packages")
    connection.commit()
    with pytest.raises(LifecycleError) as error:
        validate_journal(connection)
    assert error.value.code == "database-invalid"


def test_legacy_safe_state_failure_is_valid_without_rewriting(metadata_store):
    from uuid import uuid4
    from package_lifecycle.deployments import save_deployment

    repository, connection, _ = metadata_store
    operation_id = str(uuid4())
    pending = _deployment(active=None, revision=1, pending_action="activation",
                          pending_session=operation_id, last_reason="activation-started")
    save_deployment(connection, pending, operation_id=operation_id)
    failed = pending.model_copy(update={"revision": 2, "safe_state": "failed", "last_reason": "safe-state-unconfirmed"})
    save_deployment(connection, failed, operation_id=operation_id)
    connection.commit()
    current = validate_journal(connection)[-1]
    assert current.type == "package_safe_state_failed" and current.data["pending_action"] is None
    _rewrite_event(repository, current.sequence, lambda event: event.model_copy(update={
        "type": "package_operation_started",
        "data": {**event.data, "phase": "intent", "pending_action": "activation"},
    }))
    before = (repository.root / "lifecycle.sqlite3").read_bytes()
    restored = validate_journal(connection)[-1]
    assert restored.type == "package_operation_started" and restored.data["phase"] == "intent"
    assert (repository.root / "lifecycle.sqlite3").read_bytes() == before


@pytest.mark.parametrize("field,value", [
    ("active_version", "0.1.0"), ("previous_version", "0.1.0"),
    ("reason_code", "deployment-disabled"), ("safe_state", "failed"),
    ("observation_scope", "adapter-ack"),
])
def test_deployment_journal_fields_match_authority(metadata_store, field, value):
    from uuid import uuid4
    from package_lifecycle.deployments import save_deployment

    repository, connection, _ = metadata_store
    operation_id = str(uuid4())
    pending = _deployment(active=None, revision=1, pending_action="activation",
                          pending_session=operation_id, last_reason="activation-started")
    save_deployment(connection, pending, operation_id=operation_id)
    connection.commit()
    sequence = validate_journal(connection)[-1].sequence
    _rewrite_event(repository, sequence, lambda event: event.model_copy(update={"data": {**event.data, field: value}}))
    with pytest.raises(LifecycleError) as error:
        validate_journal(connection)
    assert error.value.code == "database-invalid"


@pytest.mark.parametrize("finished", [False, True])
def test_operation_identity_matches_persisted_session(metadata_store, finished):
    from uuid import uuid4
    from package_lifecycle.deployments import save_deployment

    repository, connection, _ = metadata_store
    operation_id = str(uuid4())
    pending = _deployment(active=None, revision=1, pending_action="activation",
                          pending_session=operation_id, last_reason="activation-started")
    save_deployment(connection, pending, operation_id=operation_id)
    if finished:
        result = pending.model_copy(update={"revision": 2, "state": "disabled", "pending_session": None,
            "pending_action": None, "last_reason": "deployment-disabled"})
        save_deployment(connection, result, operation_id=operation_id)
    connection.commit()
    sequence = validate_journal(connection)[-1].sequence
    impostor = uuid4()
    _rewrite_event(repository, sequence, lambda event: event.model_copy(update={
        "correlation_id": impostor, "causation_id": None, "session_id": str(impostor),
        "data": {**event.data, "operation_id": str(impostor)},
    }))
    with pytest.raises(LifecycleError) as error:
        validate_journal(connection)
    assert error.value.code == "database-invalid"
