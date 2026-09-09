"""C5 journal foundation: classification, causation and monotonicity."""

import asyncio
import json
import os
import sqlite3

import pytest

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
        assert len(package_events) >= 2
        victim = package_events[-1]
        duplicate_revision = package_events[-2].data["package_revision"]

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

    second = export_lifecycle_journal(repository, destination)
    assert second.status == "ok"
    assert second.exported == len(events) - first.cursor - len(missing)
    assert second.deduplicated == len(missing)
    assert second.backlog == 0 and second.cursor == len(events)
    lines = destination.read_bytes().splitlines()
    assert len(lines) == len(events) == len({line for line in lines})
    assert json.loads(lines[0])["sequence"] == 1
