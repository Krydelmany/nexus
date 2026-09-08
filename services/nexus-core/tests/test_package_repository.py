import errno
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest

from package_lifecycle import PackageRepository, inspect_artifact_files
from package_lifecycle import filesystem
from package_lifecycle.artifacts import MAX_BACKEND_BYTES, MAX_SPEC_BYTES
from package_lifecycle.models import PackageRecord


CORE = Path(__file__).resolve().parents[1]
IDENTITY = ("thermal-guardian-human", "0.1.0")


@pytest.fixture
def source(tmp_path):
    candidate = tmp_path / "candidate"
    candidate.mkdir()
    (candidate / "backend.py").write_bytes(
        (CORE / "reference_packages/thermal_guardian_human/thermal_guardian/backend.py").read_bytes())
    (candidate / "plugin-spec.json").write_bytes(
        (CORE / "contracts/thermal_guardian/0.1.0/plugin-spec.json").read_bytes())
    return candidate


@pytest.fixture
def repository(tmp_path):
    repository = PackageRepository(tmp_path / "store")
    assert repository.open().status == "ok"
    return repository


def stage(repository, source, version="0.1.0"):
    return repository.stage(source, package_id=IDENTITY[0], package_version=version)


def artifact(repository, record):
    return repository.root / "artifacts" / record.manifest.artifact_sha256


def replace_backend(repository, record, data=b"modified"):
    path = artifact(repository, record) / "backend.py"
    path.chmod(0o600)
    path.write_bytes(data)


def test_human_package_roundtrip_exact_bytes_and_journal(repository, source):
    result = stage(repository, source)
    assert result.status == "ok", result
    assert result.record.state == "draft"
    snapshot = {name: (source / name).read_bytes() for name in filesystem.REQUIRED_FILES}
    assert result.record.manifest == inspect_artifact_files(
        package_id=IDENTITY[0], package_version=IDENTITY[1], files=snapshot).manifest
    assert filesystem.capture(artifact(repository, result.record)) == snapshot
    assert (artifact(repository, result.record) / "backend.py").stat().st_mode & 0o222 == 0
    reopened = PackageRepository(repository.root)
    assert reopened.open().records == (result.record,)
    assert reopened.get(*IDENTITY).record == result.record
    assert reopened.verify(*IDENTITY).status == "ok"
    assert len(reopened.history(*IDENTITY).events) == 1
    assert reopened.list().records == (result.record,)
    assert str(repository.root) not in result.model_dump_json()


def test_idempotence_version_conflict_and_no_execution(repository, source, tmp_path):
    sentinel = tmp_path / "executed"
    (source / "backend.py").write_text(f"raise RuntimeError('never import'); open({str(sentinel)!r}, 'w').write('unsafe')")
    first = stage(repository, source)
    assert first.status == "ok"
    assert stage(repository, source).record == first.record
    (source / "backend.py").write_bytes(b"different")
    assert stage(repository, source).code == "package-version-conflict"
    assert repository.get(*IDENTITY).record == first.record
    assert len(repository.history(*IDENTITY).events) == 1
    assert stage(repository, source, "0.1.1").status == "ok"
    assert len(repository.list().records) == 2
    assert not sentinel.exists()


@pytest.mark.parametrize("damage", ["modified", "missing", "extra", "symlink"])
def test_damage_quarantines_once_and_never_self_heals(repository, source, damage):
    record = stage(repository, source).record
    target = artifact(repository, record) / "backend.py"
    original = target.read_bytes()
    if damage == "modified":
        replace_backend(repository, record)
    elif damage == "missing":
        target.unlink()
    elif damage == "extra":
        (target.parent / "approval.json").write_text("{}")
    else:
        target.unlink()
        target.symlink_to(source / "backend.py")
    reopened = PackageRepository(repository.root)
    recovered = reopened.open().records[0]
    assert (recovered.state, recovered.revision) == ("quarantined", 2)
    assert reopened.verify(*IDENTITY).code == "artifact-integrity-failed"
    assert reopened.reconcile().records == (recovered,)
    if damage == "extra":
        (target.parent / "approval.json").unlink()
    else:
        target.unlink(missing_ok=True)
        target.write_bytes(original)
    assert reopened.verify(*IDENTITY).record == recovered
    assert stage(reopened, source).record == recovered
    assert len(reopened.history(*IDENTITY).events) == 2


def test_retirement_is_terminal_preserves_bytes_and_history(repository, source):
    first = stage(repository, source).record
    retired = repository.retire(*IDENTITY).record
    assert (retired.state, retired.revision) == ("retired", 2)
    assert repository.retire(*IDENTITY).record == retired
    assert stage(repository, source).record == retired
    replace_backend(repository, first)
    assert repository.verify(*IDENTITY).record == retired
    assert repository.reconcile().records == (retired,)
    assert artifact(repository, first).exists()
    assert [event.state for event in repository.history(*IDENTITY).events] == ["draft", "retired"]


def test_quarantined_can_be_retired_but_no_public_activation(repository, source):
    record = stage(repository, source).record
    replace_backend(repository, record)
    assert repository.verify(*IDENTITY).record.state == "quarantined"
    assert repository.retire(*IDENTITY).record.revision == 3
    assert not hasattr(repository, "activate") and not hasattr(repository, "set_state")
    with pytest.raises(ValueError):
        PackageRecord.model_validate({**record.model_dump(), "state": "active"})


@pytest.mark.parametrize("kind", ["file-symlink", "dir-symlink", "ancestor-symlink", "hardlink", "fifo", "directory", "extra", "empty", "large-backend", "large-spec", "traversal", "missing", "nul"])
def test_unsafe_sources_fail_without_storage_or_execution(repository, source, tmp_path, kind):
    backend = source / "backend.py"
    if kind in ("file-symlink", "hardlink", "fifo", "directory"):
        backend.unlink()
        if kind == "file-symlink":
            backend.symlink_to(source / "plugin-spec.json")
        elif kind == "hardlink":
            os.link(source / "plugin-spec.json", backend)
        elif kind == "fifo":
            os.mkfifo(backend)
        else:
            backend.mkdir()
    elif kind in ("dir-symlink", "ancestor-symlink"):
        alias = tmp_path / "alias"
        alias.symlink_to(source if kind == "dir-symlink" else tmp_path, target_is_directory=True)
        source = alias if kind == "dir-symlink" else alias / "candidate"
    elif kind == "extra":
        (source / "host-manifest.json").write_text("{}")
    elif kind == "empty":
        backend.write_bytes(b"")
    elif kind == "large-backend":
        backend.write_bytes(b"x" * (MAX_BACKEND_BYTES + 1))
    elif kind == "large-spec":
        (source / "plugin-spec.json").write_bytes(b"x" * (MAX_SPEC_BYTES + 1))
    elif kind == "traversal":
        source = source / ".." / "candidate"
    elif kind == "missing":
        source = source / "absent"
    else:
        source = Path("invalid\0path")
    assert stage(repository, source).status == "error"
    assert repository.list().records == ()
    assert not list((repository.root / "staging").iterdir())


def test_change_during_read_is_rejected(repository, source, monkeypatch):
    original_read = os.read
    changed = False

    def changing_read(fd, size):
        nonlocal changed
        data = original_read(fd, size)
        if not changed:
            changed = True
            with (source / "backend.py").open("ab") as stream:
                stream.write(b"# changed")
        return data

    monkeypatch.setattr(os, "read", changing_read)
    assert stage(repository, source).code == "artifact-changed"
    assert repository.list().records == ()


@pytest.mark.parametrize("point", ["after-write", "after-sync", "after-publish", "before-commit"])
def test_failures_preserve_orphans_without_partial_records(repository, source, point):
    def fail(name):
        if name == point:
            raise OSError(errno.ENOSPC, "secret internal path")
    repository._checkpoint = fail
    result = stage(repository, source)
    assert result.code == "storage-full"
    assert "secret" not in result.model_dump_json()
    assert repository.retire(*IDENTITY).code == "repository-unavailable"
    reopened = PackageRepository(repository.root)
    recovered = reopened.open()
    assert recovered.status == "ok"
    assert recovered.records == ()
    assert len(recovered.orphan_ids) == 1
    assert reopened.reconcile() == recovered
    assert stage(reopened, source).status == "ok"
    assert reopened.reconcile().orphan_ids == recovered.orphan_ids


@pytest.mark.parametrize("operation", ["write", "fsync", "rename"])
def test_real_filesystem_errors_fail_closed(repository, source, monkeypatch, operation):
    def fail(*args, **kwargs):
        raise OSError(errno.EIO, "private path")
    with monkeypatch.context() as patch:
        patch.setattr(os, operation, fail)
        result = stage(repository, source)
    assert result.code == "storage-error"
    assert repository.list().code == "repository-unavailable"
    reopened = PackageRepository(repository.root)
    assert reopened.open().records == ()


@pytest.mark.parametrize("point", ["after-write", "after-sync", "after-publish", "before-commit", "after-commit"])
def test_abrupt_process_exit_recovers_sqlite_and_artifacts(repository, source, point):
    program = """
import os, sys
from pathlib import Path
from package_lifecycle import PackageRepository
root, source, point = sys.argv[1:]
repository = PackageRepository(Path(root))
assert repository.open().status == 'ok'
repository._checkpoint = lambda name: os._exit(73) if name == point else None
repository.stage(Path(source), package_id='thermal-guardian-human', package_version='0.1.0')
"""
    completed = subprocess.run([sys.executable, "-c", program, str(repository.root), str(source), point],
                               cwd=CORE, capture_output=True, timeout=15)
    assert completed.returncode == 73, completed.stderr
    reopened = PackageRepository(repository.root)
    recovered = reopened.open()
    assert recovered.status == "ok", recovered
    if point == "after-commit":
        assert len(recovered.records) == 1
        assert reopened.verify(*IDENTITY).status == "ok"
        assert recovered.orphan_ids == ()
    else:
        assert recovered.records == ()
        assert len(recovered.orphan_ids) == 1
    assert reopened.reconcile() == recovered


def test_concurrent_writers_are_idempotent(repository, source):
    writers = [PackageRepository(repository.root) for _ in range(4)]
    for writer in writers:
        assert writer.open().status == "ok"
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda writer: stage(writer, source), writers))
    assert all(result.status == "ok" for result in results), results
    assert len({result.record for result in results}) == 1
    assert len(repository.history(*IDENTITY).events) == 1
    assert repository.reconcile().orphan_ids == ()


def test_database_busy_blocks_until_explicit_reopen(repository, source):
    with sqlite3.connect(repository.root / "lifecycle.sqlite3", isolation_level=None) as blocker:
        blocker.execute("BEGIN IMMEDIATE")
        assert stage(repository, source).code == "database-busy"
        blocker.rollback()
    assert stage(repository, source).code == "repository-unavailable"
    assert repository.open().status == "ok"
    assert stage(repository, source).status == "ok"


@pytest.mark.parametrize("damage", ["garbage", "empty", "schema", "missing-table", "journal", "manifest"])
def test_invalid_database_is_not_recreated(repository, source, damage):
    stage(repository, source)
    database = repository.root / "lifecycle.sqlite3"
    if damage in ("garbage", "empty"):
        database.write_bytes(b"not sqlite" if damage == "garbage" else b"")
    else:
        with sqlite3.connect(database) as connection:
            if damage == "schema":
                connection.execute("PRAGMA user_version=99")
            elif damage == "missing-table":
                connection.execute("DROP TABLE events")
            elif damage == "journal":
                connection.execute("DELETE FROM events")
            else:
                connection.execute("UPDATE packages SET manifest='{}'")
    before = database.read_bytes()
    reopened = PackageRepository(repository.root)
    result = reopened.open()
    assert result.status == "error"
    assert reopened.retire(*IDENTITY).code == "repository-unavailable"
    assert database.read_bytes() == before
    assert len(list((repository.root / "artifacts").iterdir())) == 1


def test_unsafe_database_alias_is_rejected(repository, tmp_path):
    database = repository.root / "lifecycle.sqlite3"
    database.rename(tmp_path / "original.sqlite3")
    database.symlink_to(tmp_path / "original.sqlite3")
    assert PackageRepository(repository.root).open().code == "unsafe-database"


def test_io_error_does_not_mislabel_artifact_as_corrupt(repository, source, monkeypatch):
    record = stage(repository, source).record
    with monkeypatch.context() as patch:
        patch.setattr(os, "read", lambda *args: (_ for _ in ()).throw(OSError(errno.EIO, "private")))
        assert repository.verify(*IDENTITY).code == "storage-error"
    assert repository.open().records == (record,)


def test_reconcile_preserves_unknown_entries_without_following_links(repository, tmp_path):
    outside = tmp_path / "outside"
    outside.write_bytes(b"preserve me")
    (repository.root / "artifacts" / "unknown").symlink_to(outside)
    (repository.root / "staging" / "partial").mkdir()
    result = repository.reconcile()
    assert len(result.orphan_ids) == 2
    assert outside.read_bytes() == b"preserve me"
    assert any(path.is_symlink() for path in (repository.root / "orphans").iterdir())
    assert repository.reconcile() == result


def test_unsupported_platform_is_structured(tmp_path, monkeypatch):
    monkeypatch.delattr(os, "O_NOFOLLOW")
    assert PackageRepository(tmp_path / "unused").open().code == "unsupported-platform"
    assert not (tmp_path / "unused").exists()


def test_cli_roundtrip_and_errors(tmp_path, source):
    command = [sys.executable, str(CORE / "scripts/manage_package_lifecycle.py"), "--root", str(tmp_path / "cli-store")]
    identity = ["--package-id", IDENTITY[0], "--version", IDENTITY[1]]
    for args, code in ((["stage", "--source", str(source), *identity], "package-staged"),
                       (["verify", *identity], "integrity-verified"),
                       (["list"], "packages-listed"), (["retire", *identity], "package-retired"),
                       (["history", *identity], "history-listed"), (["reconcile"], "reconciled")):
        completed = subprocess.run(command + args, cwd=tmp_path, capture_output=True, text=True, timeout=15)
        assert completed.returncode == 0, completed.stderr
        assert json.loads(completed.stdout)["code"] == code
    completed = subprocess.run(command + ["get", "--package-id", "absent", "--version", "0.1.0"],
                               capture_output=True, text=True, timeout=15)
    assert completed.returncode == 1
    assert json.loads(completed.stdout)["code"] == "package-not-found"


def test_commit_failure_rolls_back_record_and_journal(repository, source, monkeypatch):
    original_connect = sqlite3.connect

    class FailingCommit(sqlite3.Connection):
        def commit(self):
            raise sqlite3.OperationalError("disk I/O error: private path")

    with monkeypatch.context() as patch:
        patch.setattr(sqlite3, "connect", lambda *args, **kwargs:
                      original_connect(*args, **kwargs, factory=FailingCommit))
        assert stage(repository, source).code == "database-error"
    reopened = PackageRepository(repository.root)
    recovered = reopened.open()
    assert recovered.records == ()
    assert len(recovered.orphan_ids) == 1
    with sqlite3.connect(repository.root / "lifecycle.sqlite3") as connection:
        assert connection.execute("SELECT count(*) FROM events").fetchone()[0] == 0


def test_retire_commit_failure_is_atomic(repository, source, monkeypatch):
    record = stage(repository, source).record
    original_save = repository._save

    def fail_after_save(connection, updated):
        original_save(connection, updated)
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(repository, "_save", fail_after_save)
    assert repository.retire(*IDENTITY).status == "error"
    reopened = PackageRepository(repository.root)
    assert reopened.open().records == (record,)
    assert len(reopened.history(*IDENTITY).events) == 1


def test_staging_is_rechecked_before_publication(repository, source):
    def tamper(name):
        if name == "after-sync":
            staged = next((repository.root / "staging").iterdir()) / "backend.py"
            staged.chmod(0o600)
            staged.write_bytes(b"tampered")
    repository._checkpoint = tamper
    assert stage(repository, source).code == "staging-integrity-failed"
    assert repository.list().code == "repository-unavailable"
    recovered = PackageRepository(repository.root).open()
    assert recovered.records == () and len(recovered.orphan_ids) == 1


def test_concurrent_recovery_does_not_move_live_staging(repository, source):
    from threading import Event

    written, recover_started = Event(), Event()
    recovering = PackageRepository(repository.root)

    def pause(name):
        if name == "after-sync":
            written.set()
            assert recover_started.wait(timeout=2)

    def recover():
        assert written.wait(timeout=2)
        recover_started.set()
        return recovering.open()

    repository._checkpoint = pause
    with ThreadPoolExecutor(max_workers=2) as pool:
        staging = pool.submit(stage, repository, source)
        recovery = pool.submit(recover)
        staged, recovered = staging.result(timeout=5), recovery.result(timeout=5)
    assert staged.status == recovered.status == "ok"
    assert recovered.records == (staged.record,)
    assert recovered.orphan_ids == ()


def test_concurrent_different_bytes_cannot_overwrite_version(repository, source, tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    for name in filesystem.REQUIRED_FILES:
        (other / name).write_bytes((source / name).read_bytes() + b" ")
    second = PackageRepository(repository.root)
    assert second.open().status == "ok"
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [future.result() for future in
                   (pool.submit(stage, repository, source), pool.submit(stage, second, other))]
    assert sorted(result.code for result in results) == ["package-staged", "package-version-conflict"]
    assert len(repository.history(*IDENTITY).events) == 1
    assert repository.verify(*IDENTITY).status == "ok"


def test_missing_database_does_not_reset_existing_repository(repository, source):
    record = stage(repository, source).record
    (repository.root / "lifecycle.sqlite3").unlink()
    assert repository.list().code == "database-missing"
    assert PackageRepository(repository.root).open().code == "database-missing"
    assert artifact(repository, record).exists()
    assert not (repository.root / "lifecycle.sqlite3").exists()


@pytest.mark.parametrize("kind", ["root-symlink", "area-symlink", "public-root", "database-hardlink", "journal-symlink"])
def test_unsafe_repository_layouts_fail_closed(repository, tmp_path, kind):
    root = repository.root
    if kind == "root-symlink":
        alias = tmp_path / "alias-store"
        alias.symlink_to(root, target_is_directory=True)
        root = alias
    elif kind == "area-symlink":
        (root / "staging").rmdir()
        (root / "staging").symlink_to(tmp_path, target_is_directory=True)
    elif kind == "public-root":
        root.chmod(0o755)
    elif kind == "database-hardlink":
        os.link(root / "lifecycle.sqlite3", tmp_path / "alias.sqlite3")
    else:
        (root / "lifecycle.sqlite3-journal").symlink_to(tmp_path / "outside")
    opened = PackageRepository(root)
    assert opened.open().status == "error"
    assert opened.list().code == "repository-unavailable"


def test_invalid_identity_is_structured_and_does_not_create_artifact(repository, source):
    assert repository.stage(source, package_id="../escape", package_version="0.1.0").code == "artifact-identity-invalid"
    assert repository.list().records == ()
    assert not list((repository.root / "artifacts").iterdir())


def test_required_database_settings(repository):
    connection = repository._connect(initialize=False)
    try:
        assert connection.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
        assert connection.execute("PRAGMA synchronous").fetchone()[0] == 3
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert connection.execute("PRAGMA busy_timeout").fetchone()[0] == 1000
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 3
    finally:
        connection.close()
