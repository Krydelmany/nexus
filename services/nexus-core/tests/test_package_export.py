"""C5 journal export: repeatable JSONL outside the repository authority root."""

import asyncio
import json
from pathlib import Path
import sqlite3
import stat
import subprocess
import sys
from uuid import uuid4

from package_lifecycle import PackageRepository, export_lifecycle_journal
from package_lifecycle.journal import journal_events

from tests.test_package_execution import PACKAGE, approved_store, setup, activate_pair  # noqa: F401

CORE = Path(__file__).resolve().parents[1]


def journal(repository):
    with sqlite3.connect(repository.root / "lifecycle.sqlite3") as connection:
        connection.row_factory = sqlite3.Row
        return journal_events(connection)


def populate(setup, cycles=2):
    repository, host, sensor, led, clock = setup

    async def scenario():
        await activate_pair(host)
        for _ in range(cycles):
            assert (await host.run_cycle(PACKAGE)).status == "ok"
            clock.seconds += 3
    asyncio.run(scenario())
    return repository, host, clock


def drain(repository, destination, *, batch_size=100, limit=64):
    results = []
    for _ in range(limit):
        result = export_lifecycle_journal(repository, destination, batch_size=batch_size)
        assert result.status == "ok", result
        results.append(result)
        if result.backlog == 0:
            return results
    raise AssertionError("export did not drain the journal")


def destination_for(tmp_path, name="journal.jsonl"):
    destination = tmp_path / "exports" / name
    destination.parent.mkdir()
    return destination


def test_export_streams_journal_in_bounded_batches(setup, tmp_path):
    repository, *_ = populate(setup)
    destination = destination_for(tmp_path)
    events = journal(repository)
    assert len(events) > 3

    results = drain(repository, destination, batch_size=3)
    assert sum(result.exported for result in results) == len(events)
    assert all(left.cursor < right.cursor for left, right in zip(results, results[1:]))
    assert all(result.last_event_id == str(events[result.cursor - 1].event_id) for result in results)
    assert results[-1].backlog == 0 and results[-1].cursor == len(events)
    assert destination.read_bytes().splitlines(keepends=True) == [
        event.model_dump_json().encode() + b"\n" for event in events]
    assert stat.S_IMODE(destination.stat().st_mode) == 0o600


def test_export_appends_only_new_events_after_draining(setup, tmp_path):
    repository, host, clock = populate(setup)
    destination = destination_for(tmp_path)
    drain(repository, destination)
    before = destination.read_bytes()

    async def more():
        clock.seconds += 3
        assert (await host.run_cycle(PACKAGE)).status == "ok"
    asyncio.run(more())

    events = journal(repository)
    results = drain(repository, destination)
    assert sum(result.exported for result in results) == len(events) - len(before.splitlines())
    assert destination.read_bytes().startswith(before)
    assert len(destination.read_bytes().splitlines()) == len(events)


def test_export_recovers_a_lost_cursor_without_duplicating_lines(setup, tmp_path):
    populate(setup)
    repository, *_ = setup
    destination = destination_for(tmp_path)
    drain(repository, destination)
    before = destination.read_bytes()
    events = journal(repository)
    with sqlite3.connect(repository.root / "lifecycle.sqlite3") as connection:
        connection.execute("DELETE FROM lifecycle_exports")
        connection.commit()

    result = export_lifecycle_journal(repository, destination)
    assert result.status == "ok" and result.exported == 0
    assert result.deduplicated == len(events) and result.cursor == len(events)
    assert destination.read_bytes() == before


def test_export_rejects_repository_internal_destination(setup, tmp_path):
    populate(setup)
    repository, *_ = setup
    inside = repository.root / "exports" / "journal.jsonl"
    inside.parent.mkdir()

    result = export_lifecycle_journal(repository, inside)
    assert result.status == "error" and result.code == "export-destination-invalid"
    assert not inside.exists()


def test_export_validates_batch_size(setup, tmp_path):
    repository, *_ = setup
    destination = destination_for(tmp_path)
    for batch_size in (0, 1001):
        result = export_lifecycle_journal(repository, destination, batch_size=batch_size)
        assert result.status == "error" and result.code == "export-batch-invalid"
    assert not destination.exists()


def test_export_rejects_symlink_destination(setup, tmp_path):
    populate(setup)
    repository, *_ = setup
    target = tmp_path / "real.jsonl"
    target.touch()
    destination = tmp_path / "linked.jsonl"
    destination.symlink_to(target)

    result = export_lifecycle_journal(repository, destination)
    assert result.status == "error" and result.code == "export-destination-invalid"
    assert target.read_bytes() == b""


def test_export_detects_tampered_destination_event(setup, tmp_path):
    populate(setup)
    repository, *_ = setup
    destination = destination_for(tmp_path)
    drain(repository, destination)
    lines = destination.read_text().splitlines()
    event = json.loads(lines[0])
    event["occurred_at"] = "2020-01-01T00:00:00+00:00"
    lines[0] = json.dumps(event, separators=(",", ":"))
    destination.write_text("\n".join(lines) + "\n")

    result = export_lifecycle_journal(repository, destination)
    assert result.status == "error" and result.code == "export-event-conflict"


def test_export_detects_foreign_destination_event(setup, tmp_path):
    populate(setup)
    repository, *_ = setup
    destination = destination_for(tmp_path)
    drain(repository, destination)
    lines = destination.read_text().splitlines()
    event = json.loads(lines[-1])
    event["event_id"] = str(uuid4())
    destination.write_text("\n".join(lines + [json.dumps(event, separators=(",", ":"))]) + "\n")

    result = export_lifecycle_journal(repository, destination)
    assert result.status == "error" and result.code == "export-event-conflict"


def test_export_requires_events_behind_its_cursor(setup, tmp_path):
    populate(setup)
    repository, *_ = setup
    destination = destination_for(tmp_path)
    drain(repository, destination)
    lines = destination.read_text().splitlines()
    destination.write_text("\n".join(lines[1:]) + "\n")

    result = export_lifecycle_journal(repository, destination)
    assert result.status == "error" and result.code == "export-cursor-invalid"


def test_export_rejects_truncated_line(setup, tmp_path):
    populate(setup)
    repository, *_ = setup
    destination = destination_for(tmp_path)
    drain(repository, destination)
    destination.write_bytes(destination.read_bytes()[:-1])

    result = export_lifecycle_journal(repository, destination)
    assert result.status == "error" and result.code == "export-destination-truncated"


def test_export_cursor_survives_repository_reopen(setup, tmp_path):
    populate(setup)
    repository, *_ = setup
    destination = destination_for(tmp_path)
    drain(repository, destination)
    before = destination.read_bytes()

    reopened = PackageRepository(repository.root, host_profile_root=tmp_path / "host-profile")
    assert reopened.open().status == "ok"
    result = export_lifecycle_journal(reopened, destination)
    assert result.status == "ok" and result.exported == 0 and result.backlog == 0
    assert destination.read_bytes() == before


def test_export_cli_writes_journal_outside_repository_root(setup, tmp_path):
    populate(setup)
    repository, *_ = setup
    destination = tmp_path / "cli" / "journal.jsonl"
    destination.parent.mkdir()
    process = subprocess.run([sys.executable, str(CORE / "scripts/manage_package_lifecycle.py"),
        "--root", str(repository.root), "export", "--destination", str(destination)],
        capture_output=True, text=True, timeout=60)
    assert process.returncode == 0, process.stderr + process.stdout
    payload = json.loads(process.stdout)
    assert payload["status"] == "ok" and payload["exported"] > 0 and payload["backlog"] == 0
    events = journal(repository)
    assert destination.read_bytes().splitlines() == [
        event.model_dump_json().encode() for event in events]

import os as _os
import pytest as _pytest


@_pytest.mark.parametrize("batch_size", [0, -1, 1001, "3", 3.0, True, None])
def test_export_validates_batch_size_types(tmp_path, batch_size):
    from types import SimpleNamespace

    repository = SimpleNamespace(root=tmp_path / "store")
    result = export_lifecycle_journal(repository, tmp_path / "journal.jsonl", batch_size=batch_size)
    assert result.status == "error" and result.code == "export-batch-invalid"
    assert not (tmp_path / "journal.jsonl").exists()


@_pytest.mark.skipif(_os.name != "posix", reason="Hardlink and symlink destination checks require Linux primitives")
def test_export_rejects_hardlink_destination(setup, tmp_path):
    populate(setup)
    repository, *_ = setup
    destination = destination_for(tmp_path)
    drain(repository, destination)
    before = destination.read_bytes()
    alias = tmp_path / "exports" / "alias.jsonl"
    _os.link(destination, alias)

    try:
        result = export_lifecycle_journal(repository, destination)
        assert result.status == "error" and result.code == "export-destination-invalid"
    finally:
        _os.unlink(alias)
    assert destination.read_bytes() == before


@_pytest.mark.skipif(_os.name != "posix", reason="Hardlink and symlink destination checks require Linux primitives")
def test_export_rejects_destination_resolving_inside_repository_root(setup, tmp_path):
    # Appears outside the root but resolves inside: an unresolved relative_to
    # check would have missed it and written authority-adjacent data.
    populate(setup)
    repository, *_ = setup
    inside = repository.root / "exports"
    inside.mkdir(exist_ok=True)
    link = tmp_path / "linked"
    link.symlink_to(inside, target_is_directory=True)
    destination = link / "journal.jsonl"

    try:
        result = export_lifecycle_journal(repository, destination)
        assert result.status == "error" and result.code == "export-destination-invalid"
    finally:
        if destination.exists() and not destination.is_symlink():
            destination.unlink()
        link.unlink()
    assert not (inside / "journal.jsonl").exists()


@_pytest.mark.skipif(_os.name != "posix", reason="Hardlink and symlink destination checks require Linux primitives")
def test_export_rejects_fifo_destination(setup, tmp_path):
    populate(setup)
    repository, *_ = setup
    destination = tmp_path / "exports" / "pipe.jsonl"
    destination.parent.mkdir(exist_ok=True)
    _os.mkfifo(destination)

    try:
        result = export_lifecycle_journal(repository, destination)
        assert result.status == "error" and result.code == "export-destination-invalid"
    finally:
        destination.unlink()
