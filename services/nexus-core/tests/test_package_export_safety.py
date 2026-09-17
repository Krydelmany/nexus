"""Descriptor safety and crash/durability regressions for lifecycle export."""

import os
import sqlite3
import stat
import subprocess
import sys

import pytest

from package_lifecycle import export as export_module
from package_lifecycle import export_lifecycle_journal
from package_lifecycle.models import LifecycleError
from tests.test_package_execution import approved_store, setup  # noqa: F401
from tests.test_package_export import CORE, populate, destination_for, journal


def test_export_rejects_oversize_line_before_unbounded_read(tmp_path, monkeypatch):
    destination = tmp_path / "oversize.jsonl"
    destination.write_bytes(b"x" * (export_module.MAX_EXPORT_LINE_BYTES + 100))
    real_fdopen = os.fdopen

    class BoundedReader:
        def __init__(self, stream):
            self.stream = stream
        def __enter__(self):
            return self
        def __exit__(self, *args):
            self.stream.close()
        def seek(self, *args):
            return self.stream.seek(*args)
        def readline(self, size=-1):
            assert size == export_module.MAX_EXPORT_LINE_BYTES + 1
            return self.stream.readline(size)

    monkeypatch.setattr(os, "fdopen", lambda *args, **kwargs: BoundedReader(real_fdopen(*args, **kwargs)))
    with destination.open("rb") as stream:
        with pytest.raises(LifecycleError) as error:
            export_module._read_destination(stream.fileno())
    assert error.value.code == "export-destination-invalid"


def cursor(repository):
    with sqlite3.connect(repository.root / "lifecycle.sqlite3") as connection:
        return connection.execute("SELECT last_sequence FROM lifecycle_exports").fetchall()


@pytest.mark.parametrize("fail_directory", [False, True])
def test_failed_fsync_retry_syncs_deduplicated_bytes_before_cursor(setup, tmp_path, monkeypatch, fail_directory):
    repository, *_ = populate(setup)
    destination = destination_for(tmp_path)
    real_sync = os.fsync
    syncs = []

    def injected_sync(fd):
        is_directory = stat.S_ISDIR(os.fstat(fd).st_mode)
        syncs.append(is_directory)
        if is_directory == fail_directory:
            raise OSError("injected export sync failure")
        real_sync(fd)

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", injected_sync)
        first = export_lifecycle_journal(repository, destination)
        assert first.code == "export-write-failed" and cursor(repository) == []
        assert destination.stat().st_size > 0
        before = destination.read_bytes()
        second = export_lifecycle_journal(repository, destination)
        assert second.code == "export-write-failed" and cursor(repository) == []
        assert destination.read_bytes() == before
    syncs.clear()

    def observed_sync(fd):
        assert cursor(repository) == []
        syncs.append(stat.S_ISDIR(os.fstat(fd).st_mode))
        real_sync(fd)

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", observed_sync)
        recovered = export_lifecycle_journal(repository, destination)
    assert recovered.status == "ok" and recovered.exported == 0
    assert recovered.deduplicated == len(journal(repository))
    assert syncs == [False, True]
    assert cursor(repository) == [(recovered.cursor,)]


def test_short_writes_are_completed(setup, tmp_path, monkeypatch):
    repository, *_ = populate(setup)
    destination = destination_for(tmp_path)
    real_write = os.write
    monkeypatch.setattr(os, "write", lambda fd, data: real_write(fd, data[:37]))
    result = export_lifecycle_journal(repository, destination)
    assert result.status == "ok"
    assert destination.read_bytes().splitlines() == [event.model_dump_json().encode() for event in journal(repository)]


def test_partial_write_is_detected_and_cursor_not_advanced(setup, tmp_path, monkeypatch):
    repository, *_ = populate(setup)
    destination = destination_for(tmp_path)
    real_write = os.write
    calls = 0

    def partial(fd, data):
        nonlocal calls
        calls += 1
        if calls == 1:
            return real_write(fd, data[:31])
        raise OSError("injected disk full")

    with monkeypatch.context() as patch:
        patch.setattr(os, "write", partial)
        assert export_lifecycle_journal(repository, destination).code == "export-write-failed"
    assert cursor(repository) == []
    before = destination.read_bytes()
    assert export_lifecycle_journal(repository, destination).code == "export-destination-truncated"
    assert destination.read_bytes() == before and cursor(repository) == []


@pytest.mark.parametrize("point", ["export-file-synced", "before-export-confirm-commit", "after-export-confirm-commit"])
def test_export_process_crash_recovers_without_duplicates(setup, tmp_path, point):
    repository, *_ = populate(setup)
    destination = destination_for(tmp_path)
    program = """
import os, sys
from pathlib import Path
from package_lifecycle import PackageRepository, export_lifecycle_journal
root, destination, point = sys.argv[1:]
repository = PackageRepository(Path(root), _checkpoint=lambda name: os._exit(73) if name == point else None)
assert repository.open().status == 'ok'
export_lifecycle_journal(repository, destination)
"""
    process = subprocess.run([sys.executable, "-c", program, str(repository.root), str(destination), point],
                             cwd=CORE, capture_output=True, timeout=30)
    assert process.returncode == 73, process.stderr
    before = destination.read_bytes()
    result = export_lifecycle_journal(repository, destination)
    assert result.status == "ok" and result.exported == 0 and result.backlog == 0
    assert destination.read_bytes() == before


def test_destination_io_does_not_own_execution_lease(setup, tmp_path, monkeypatch):
    from package_lifecycle.lease import execution_lease

    repository, *_ = populate(setup)
    destination = destination_for(tmp_path)
    original = export_module._append_destination

    def observed_append(*args):
        with execution_lease(repository.root, exclusive=True):
            pass  # Former long lease would raise lifecycle-busy here.
        competing = export_lifecycle_journal(repository, destination)
        assert competing.code == "export-destination-busy"
        return original(*args)

    monkeypatch.setattr(export_module, "_append_destination", observed_append)
    assert export_lifecycle_journal(repository, destination).status == "ok"


def test_replaced_destination_is_not_written_or_confirmed(setup, tmp_path, monkeypatch):
    repository, *_ = populate(setup)
    destination = destination_for(tmp_path)
    original = export_module._read_destination

    def replace_after_read(fd):
        result = original(fd)
        destination.rename(destination.with_suffix(".old"))
        destination.write_bytes(b"replacement")
        return result

    monkeypatch.setattr(export_module, "_read_destination", replace_after_read)
    result = export_lifecycle_journal(repository, destination)
    assert result.status == "error" and cursor(repository) == []
    assert destination.read_bytes() == b"replacement"


@pytest.mark.parametrize("mode", [0o644, 0o666])
def test_existing_destination_must_be_private(setup, tmp_path, mode):
    repository, *_ = populate(setup)
    destination = destination_for(tmp_path)
    destination.touch(mode=mode)
    destination.chmod(mode)
    result = export_lifecycle_journal(repository, destination)
    assert result.code == "export-destination-invalid"
    assert destination.read_bytes() == b"" and cursor(repository) == []
