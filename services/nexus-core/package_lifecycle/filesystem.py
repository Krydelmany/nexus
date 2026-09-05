"""Bounded descriptor-based capture and durable, same-volume publication.

Linux local filesystem only. This is not an isolation boundary against another
process with the host's UID (which can also replace the host's database/code).
"""

import errno
import os
from pathlib import Path
import stat
from contextlib import contextmanager
from collections.abc import Callable, Iterator
from itertools import islice
from uuid import uuid4

from .artifacts import MAX_BACKEND_BYTES, MAX_SPEC_BYTES, REQUIRED_FILES
from .models import LifecycleError


def check_platform() -> None:
    if (os.name != "posix" or not all(hasattr(os, name) for name in
            ("O_NOFOLLOW", "O_DIRECTORY", "O_NONBLOCK"))
            or not {os.open, os.stat, os.mkdir, os.rename} <= os.supports_dir_fd
            or not {os.listdir, os.scandir} <= os.supports_fd):
        raise LifecycleError("unsupported-platform", "Secure lifecycle filesystem primitives unavailable", unavailable=True)


@contextmanager
def directory(path: Path, *, create: bool = False) -> Iterator[int]:
    """Walk every component without following symlinks; never normalize '..'."""
    path = Path(path)
    if ".." in path.parts:
        raise LifecycleError("invalid-path", "Parent traversal is not permitted")
    parts = path.parts[1:] if path.is_absolute() else path.parts
    fd = os.open("/" if path.is_absolute() else ".", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in parts:
            if create:
                try:
                    os.mkdir(part, mode=0o700, dir_fd=fd)
                    os.fsync(fd)
                except FileExistsError:
                    pass
            next_fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        yield fd
    finally:
        os.close(fd)


def _signature(info: os.stat_result) -> tuple[int, ...]:
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
            info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _candidate_entries(fd: int) -> set[str]:
    # A third entry is already invalid; never enumerate an unbounded candidate tree.
    with os.scandir(fd) as entries:
        return {entry.name for entry in islice(entries, len(REQUIRED_FILES) + 1)}


def capture(path: Path) -> dict[str, bytes]:
    """Return immutable bytes, rejecting changes, aliases and nonregular input."""
    try:
        with directory(path) as directory_fd:
            before_dir = os.fstat(directory_fd)
            if _candidate_entries(directory_fd) != REQUIRED_FILES:
                raise LifecycleError("artifact-files-invalid", "Package requires exactly backend.py and plugin-spec.json")
            snapshot = {}
            signatures = {}
            for name, limit in (("backend.py", MAX_BACKEND_BYTES), ("plugin-spec.json", MAX_SPEC_BYTES)):
                fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory_fd)
                try:
                    before = os.fstat(fd)
                    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
                        raise LifecycleError("artifact-file-unsafe", "Package files must be regular with exactly one hard link")
                    if not 0 < before.st_size <= limit:
                        raise LifecycleError("artifact-bytes-invalid", "Package file is empty or oversized")
                    chunks = []
                    size = 0
                    while size <= limit:
                        chunk = os.read(fd, min(65_536, limit + 1 - size))
                        if not chunk:
                            break
                        chunks.append(chunk)
                        size += len(chunk)
                    signatures[name] = _signature(before)
                    if size != before.st_size or signatures[name] != _signature(os.fstat(fd)):
                        raise LifecycleError("artifact-changed", "Package changed during capture")
                    snapshot[name] = b"".join(chunks)
                finally:
                    os.close(fd)
            if (_signature(before_dir) != _signature(os.fstat(directory_fd))
                    or _candidate_entries(directory_fd) != REQUIRED_FILES
                    or any(_signature(os.stat(name, dir_fd=directory_fd, follow_symlinks=False)) != signature
                           for name, signature in signatures.items())):
                raise LifecycleError("artifact-changed", "Package changed during capture")
            return snapshot
    except OSError as exc:
        if exc.errno in (errno.ENOENT, errno.ELOOP, errno.ENOTDIR, errno.ENAMETOOLONG):
            raise LifecycleError("artifact-file-unsafe", "Package is missing or contains an unsafe path") from exc
        raise
    except ValueError as exc:
        raise LifecycleError("invalid-path", "Invalid package path") from exc


def prepare_root(root: Path) -> None:
    with directory(root, create=True) as fd:
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise LifecycleError("unsafe-repository", "Repository must be private to the host user", unavailable=True)
        for name in ("staging", "artifacts", "orphans"):
            try:
                os.mkdir(name, mode=0o700, dir_fd=fd)
            except FileExistsError:
                pass
            with directory(root / name) as child:
                child_info = os.fstat(child)
                if child_info.st_uid != os.getuid() or child_info.st_mode & 0o077:
                    raise LifecycleError("unsafe-repository", "Repository directories must be private", unavailable=True)
                if child_info.st_dev != info.st_dev:
                    raise LifecycleError("unsupported-filesystem", "Repository directories must share one filesystem", unavailable=True)
        os.fsync(fd)


def validate_database_paths(root: Path) -> None:
    with directory(root) as fd:
        for name in ("lifecycle.sqlite3", "lifecycle.sqlite3-journal", "lifecycle.sqlite3-wal", "lifecycle.sqlite3-shm"):
            try:
                info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                continue
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid():
                raise LifecycleError("unsafe-database", "Unsafe database file", unavailable=True)


def publish(root: Path, digest: str, snapshot: dict[str, bytes], checkpoint: Callable[[str], None]) -> None:
    """Caller holds the SQLite writer lock through publication and metadata commit."""
    token = uuid4().hex
    staging_path = root / "staging" / token
    with directory(root / "staging") as staging_fd:
        os.mkdir(token, mode=0o700, dir_fd=staging_fd)
        with directory(staging_path) as fd:
            for name, data in snapshot.items():
                file_fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
                try:
                    remaining = memoryview(data)
                    while remaining:
                        written = os.write(file_fd, remaining)
                        if written == 0:
                            raise OSError(errno.EIO, "Short write")
                        remaining = remaining[written:]
                    checkpoint("after-write")
                    os.fchmod(file_fd, 0o400)
                    os.fsync(file_fd)
                finally:
                    os.close(file_fd)
            os.fsync(fd)
        os.fsync(staging_fd)
        checkpoint("after-sync")
        try:
            valid = capture(staging_path) == snapshot
        except LifecycleError:
            valid = False
        if not valid:
            raise LifecycleError("staging-integrity-failed", "Staged bytes do not match snapshot", unavailable=True)
        with directory(root / "artifacts") as artifact_fd:
            # Unexpected destinations are preserved by reconcile, never overwritten.
            if digest in os.listdir(artifact_fd):
                raise LifecycleError("publication-conflict", "Unregistered artifact requires reconciliation", unavailable=True)
            os.rename(token, digest, src_dir_fd=staging_fd, dst_dir_fd=artifact_fd)
            os.fsync(artifact_fd)
            os.fsync(staging_fd)
        checkpoint("after-publish")


def preserve_orphans(root: Path, referenced: set[str]) -> tuple[str, ...]:
    with directory(root / "orphans") as orphan_fd:
        for area in ("staging", "artifacts"):
            with directory(root / area) as source_fd:
                for name in sorted(os.listdir(source_fd)):
                    if area == "artifacts" and name in referenced:
                        continue
                    # Rename the entry itself, including unsafe symlinks, without opening it.
                    token = f"{area}-{uuid4().hex}"
                    os.rename(name, token, src_dir_fd=source_fd, dst_dir_fd=orphan_fd)
                    os.fsync(orphan_fd)
                    os.fsync(source_fd)
        return tuple(sorted(os.listdir(orphan_fd)))
