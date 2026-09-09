"""Repeatable JSONL export of committed lifecycle journal events."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import errno
import hashlib
import json
import os
from pathlib import Path
import stat
from typing import Literal

from pydantic import Field, ValidationError

from plugin_contracts.canonical import canonical_sha256
from plugin_contracts.models import StrictFrozenModel
from telemetry_schema import LifecycleEventData, TelemetryEnvelope, validate_event_payload

from .journal import MAX_JOURNAL_EVENT_BYTES, validate_journal
from .filesystem import check_platform, directory
from .lease import execution_lease
from .models import LifecycleError
from .repository import _ok


# Includes the terminating LF, as in the persisted journal limit.
MAX_EXPORT_LINE_BYTES = MAX_JOURNAL_EVENT_BYTES


class LifecycleExportResult(StrictFrozenModel):
    status: Literal["ok", "error"]
    code: str
    message: str
    exported: int = Field(ge=0)
    deduplicated: int = Field(ge=0)
    cursor: int = Field(ge=0)
    backlog: int = Field(ge=0)
    last_event_id: str | None = None


def _error(code, message, *, cursor=0, backlog=0):
    return LifecycleExportResult(status="error", code=code, message=message,
                                 exported=0, deduplicated=0, cursor=cursor,
                                 backlog=backlog)


def _destination_id(path: Path) -> str:
    return hashlib.sha256(os.fsencode(path.absolute())).hexdigest()


def _check_destination(path, parent_fd, descriptor):
    info = os.fstat(descriptor)
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or info.st_uid != os.getuid() or info.st_mode & 0o077):
        raise LifecycleError("export-destination-invalid", "Export file must be private, host-owned and singly linked")
    named = os.stat(path.name, dir_fd=parent_fd, follow_symlinks=False)
    with directory(path.parent) as current_parent:
        original, current = os.fstat(parent_fd), os.fstat(current_parent)
        if (original.st_dev, original.st_ino) != (current.st_dev, current.st_ino):
            raise LifecycleError("export-destination-changed", "Export parent changed during the operation")
    if (named.st_dev, named.st_ino) != (info.st_dev, info.st_ino):
        raise LifecycleError("export-destination-changed", "Export file changed during the operation")


@contextmanager
def _locked_destination(path):
    import fcntl

    with directory(path.parent) as parent_fd:
        parent = os.fstat(parent_fd)
        if parent.st_uid != os.getuid() or parent.st_mode & 0o022:
            raise LifecycleError("export-destination-invalid", "Export parent must be controlled by the host user")
        descriptor = os.open(path.name, os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
                             0o600, dir_fd=parent_fd)
        try:
            _check_destination(path, parent_fd, descriptor)
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise LifecycleError("export-destination-busy", "Another exporter owns this destination") from exc
            yield parent_fd, descriptor
        finally:
            os.close(descriptor)


def _read_destination(descriptor):
    events = {}
    duplicates = 0
    with os.fdopen(os.dup(descriptor), "rb") as stream:
        stream.seek(0)
        while raw := stream.readline(MAX_EXPORT_LINE_BYTES + 1):
            if len(raw) > MAX_EXPORT_LINE_BYTES:
                raise LifecycleError("export-destination-invalid", "Lifecycle export line exceeds its size limit")
            if not raw.endswith(b"\n"):
                raise LifecycleError("export-destination-truncated", "Lifecycle export contains a partial line")
            try:
                event = TelemetryEnvelope.model_validate_json(raw[:-1])
                hydrated = LifecycleEventData.model_validate_json(
                    json.dumps(event.data, separators=(",", ":"))
                ).model_dump(mode="python")
                if event.data != validate_event_payload(event.type, hydrated):
                    raise ValueError("event payload is not canonical")
                digest = canonical_sha256(event).value
            except (ValueError, ValidationError) as exc:
                raise LifecycleError("export-destination-invalid", "Lifecycle export contains an invalid event") from exc
            key = str(event.event_id)
            if key in events:
                if events[key] != digest:
                    raise LifecycleError("export-event-conflict", "Lifecycle export reuses an event ID with different content")
                duplicates += 1
            else:
                events[key] = digest
    return events, duplicates


def _append_destination(descriptor, parent_fd, payloads: list[str]):
    for payload in payloads:
        encoded = payload.encode("utf-8") + b"\n"
        if len(encoded) > MAX_EXPORT_LINE_BYTES:
            raise LifecycleError("export-destination-invalid", "Lifecycle export line exceeds its size limit")
        view = memoryview(encoded)
        while view:
            written = os.write(descriptor, view)
            if written <= 0:
                raise OSError("short lifecycle export write")
            view = view[written:]
    # Retry may find complete bytes from an earlier failed fsync. Deduplication
    # proves identity, not durability; always sync both file and directory.
    os.fsync(descriptor)
    os.fsync(parent_fd)


def export_lifecycle_journal(repository, destination: Path | str, *, batch_size: int = 100):
    """Bound writes per call; full history validation still scales with history."""
    if type(batch_size) is not int or not 1 <= batch_size <= 1_000:
        return _error("export-batch-invalid", "Lifecycle export batch must be between 1 and 1000")
    captured = {}
    try:
        check_platform()
        path = Path(destination).absolute()
        if ".." in path.parts:
            raise LifecycleError("export-destination-invalid", "Parent traversal is not permitted")
        if path.is_relative_to(repository.root):
            raise LifecycleError("export-destination-invalid", "Export must be outside the repository authority root")
        destination_id = _destination_id(path)
        # Lock order: destination then short repository lease. File I/O never
        # holds the execution lease, but same-destination exports stay serialized.
        with _locked_destination(path) as (parent_fd, descriptor):
            def read(connection):
                events = validate_journal(connection)
                row = connection.execute(
                    "SELECT * FROM lifecycle_exports WHERE destination_id=?", (destination_id,),
                ).fetchone()
                cursor = 0 if row is None else row["last_sequence"]
                captured.update(events=events, cursor=cursor,
                                batch=events[cursor:cursor + batch_size])
                return _ok("journal-export-ready", "Committed lifecycle events selected")

            with execution_lease(repository.root, exclusive=True) as lease:
                result = repository._run(read, _lease=lease)
            if result.status != "ok":
                return _error(result.code, result.message)

            signature = os.fstat(descriptor)
            by_id, existing_duplicates = _read_destination(descriptor)
            current = os.fstat(descriptor)
            if (signature.st_size, signature.st_mtime_ns, signature.st_ctime_ns) != (
                    current.st_size, current.st_mtime_ns, current.st_ctime_ns):
                raise LifecycleError("export-destination-changed", "Export file changed during validation")
            journal_by_id = {str(event.event_id): event for event in captured["events"]}
            for event_id, digest in by_id.items():
                authoritative = journal_by_id.get(event_id)
                if authoritative is None or canonical_sha256(authoritative).value != digest:
                    raise LifecycleError("export-event-conflict", "Lifecycle export does not match the authority journal")
            for event in captured["events"][:captured["cursor"]]:
                if str(event.event_id) not in by_id:
                    raise LifecycleError("export-cursor-invalid", "Lifecycle export is missing an event behind its cursor")

            to_write = [event.model_dump_json() for event in captured["batch"]
                        if str(event.event_id) not in by_id]
            deduplicated = len(captured["batch"]) - len(to_write)
            _check_destination(path, parent_fd, descriptor)
            _append_destination(descriptor, parent_fd, to_write)
            repository._checkpoint("export-file-synced")
            _check_destination(path, parent_fd, descriptor)

            cursor = captured["cursor"]
            last_event_id = str(captured["events"][cursor - 1].event_id) if cursor else None
            if captured["batch"]:
                cursor = captured["batch"][-1].sequence
                last_event_id = str(captured["batch"][-1].event_id)

                def confirm(connection):
                    events = validate_journal(connection)
                    if cursor > len(events) or events[:cursor] != captured["events"][:cursor]:
                        raise LifecycleError("export-journal-changed", "Lifecycle journal changed before export confirmation")
                    row = connection.execute("SELECT last_sequence FROM lifecycle_exports WHERE destination_id=?",
                                             (destination_id,)).fetchone()
                    if (row[0] if row else 0) != captured["cursor"]:
                        raise LifecycleError("export-cursor-changed", "Export cursor changed during the operation")
                    connection.execute("""INSERT INTO lifecycle_exports VALUES (?,?,?,?)
                        ON CONFLICT(destination_id) DO UPDATE SET
                        last_sequence=excluded.last_sequence,last_event_id=excluded.last_event_id,
                        updated_at=excluded.updated_at""",
                        (destination_id, cursor, last_event_id, datetime.now(timezone.utc).isoformat()))
                    return _ok("journal-export-confirmed", "Lifecycle export cursor confirmed")

                with execution_lease(repository.root, exclusive=True) as lease:
                    confirmed = repository._run(confirm, _lease=lease, transaction="export-confirm")
                if confirmed.status != "ok":
                    return _error(confirmed.code, confirmed.message, cursor=captured["cursor"],
                                  backlog=len(captured["events"]) - captured["cursor"])

            return LifecycleExportResult(
                status="ok", code="journal-exported", message="Committed lifecycle journal exported",
                exported=len(to_write), deduplicated=deduplicated + existing_duplicates,
                cursor=cursor, backlog=len(captured["events"]) - cursor,
                last_event_id=last_event_id,
            )
    except LifecycleError as exc:
        return _error(exc.code, exc.message, cursor=captured.get("cursor", 0),
                      backlog=max(0, len(captured.get("events", ())) - captured.get("cursor", 0)))
    except (OSError, ValueError) as exc:
        unsafe = isinstance(exc, ValueError) or getattr(exc, "errno", None) in (errno.ELOOP, errno.ENOTDIR, errno.ENOENT)
        return _error("export-destination-invalid" if unsafe else "export-write-failed",
                      "Lifecycle export destination could not be safely persisted",
                      cursor=captured.get("cursor", 0),
                      backlog=max(0, len(captured.get("events", ())) - captured.get("cursor", 0)))
