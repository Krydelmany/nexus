"""Repeatable JSONL export of committed lifecycle journal events."""

from __future__ import annotations

from datetime import datetime, timezone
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
from .lease import execution_lease
from .models import LifecycleError
from .repository import _ok


#: Historical alias; the journal and its JSONL projection share one bound.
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
    return hashlib.sha256(os.fsencode(Path(os.path.realpath(path)).absolute())).hexdigest()


def _resolve_destination(path: Path) -> Path:
    """Resolve symlinked parents so inside-root checks cannot be bypassed."""
    return Path(os.path.realpath(path)).absolute()


def _read_destination(path: Path):
    if not path.exists():
        return {}, 0
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise LifecycleError("export-destination-invalid", "Lifecycle export must be a regular non-symlink file")
    events = {}
    duplicates = 0
    with path.open("rb") as stream:
        for line_number, raw in enumerate(stream, 1):
            if not raw.endswith(b"\n"):
                raise LifecycleError("export-destination-truncated", "Lifecycle export contains a partial line")
            if len(raw) > MAX_EXPORT_LINE_BYTES:
                raise LifecycleError("export-destination-invalid", "Lifecycle export line exceeds its size limit")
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
                if events[key][0] != digest:
                    raise LifecycleError("export-event-conflict", "Lifecycle export reuses an event ID with different content")
                duplicates += 1
            else:
                events[key] = (digest, event, line_number)
    return events, duplicates


def _append_destination(path: Path, payloads: list[str]):
    if not path.parent.is_dir():
        raise LifecycleError("export-destination-invalid", "Lifecycle export parent directory does not exist")
    existed = path.exists()
    flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(path, flags, 0o600)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise LifecycleError("export-destination-invalid", "Lifecycle export must be a regular file")
        for payload in payloads:
            encoded = payload.encode("utf-8") + b"\n"
            view = memoryview(encoded)
            while view:
                written = os.write(descriptor, view)
                if written <= 0:
                    raise OSError("short lifecycle export write")
                view = view[written:]
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    if not existed:
        directory = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory)
        finally:
            os.close(directory)


def export_lifecycle_journal(repository, destination: Path | str, *, batch_size: int = 100):
    """Export one bounded committed batch and advance its cursor after fsync."""
    if type(batch_size) is not int or not 1 <= batch_size <= 1_000:
        return _error("export-batch-invalid", "Lifecycle export batch must be between 1 and 1000")
    raw = Path(destination).absolute()
    if raw.is_symlink():
        return _error("export-destination-invalid", "Lifecycle export must be a regular non-symlink file")
    path = _resolve_destination(raw)
    try:
        path.relative_to(Path(os.path.realpath(repository.root)).absolute())
    except ValueError:
        pass
    else:
        return _error("export-destination-invalid", "Lifecycle export must be outside the repository authority root")
    destination_id = _destination_id(path)
    captured = {}
    try:
        with execution_lease(repository.root, exclusive=True) as lease:
            def read(connection):
                events = validate_journal(connection)
                row = connection.execute(
                    "SELECT * FROM lifecycle_exports WHERE destination_id=?", (destination_id,),
                ).fetchone()
                cursor = 0 if row is None else row["last_sequence"]
                captured.update(events=events, cursor=cursor,
                                batch=events[cursor:cursor + batch_size])
                return _ok("journal-export-ready", "Committed lifecycle events selected")

            result = repository._run(read, _lease=lease)
            if result.status != "ok":
                return _error(result.code, result.message)

            by_id, existing_duplicates = _read_destination(path)
            journal_by_id = {str(event.event_id): event for event in captured["events"]}
            for event_id, (digest, event, _) in by_id.items():
                authoritative = journal_by_id.get(event_id)
                if authoritative is None or canonical_sha256(authoritative).value != digest:
                    raise LifecycleError("export-event-conflict", "Lifecycle export does not match the authority journal")
            for event in captured["events"][:captured["cursor"]]:
                if str(event.event_id) not in by_id:
                    raise LifecycleError("export-cursor-invalid", "Lifecycle export is missing an event behind its cursor")

            to_write = [event.model_dump_json() for event in captured["batch"]
                        if str(event.event_id) not in by_id]
            deduplicated = len(captured["batch"]) - len(to_write)
            if to_write:
                _append_destination(path, to_write)

            cursor = captured["cursor"]
            last_event_id = None
            if captured["batch"]:
                cursor = captured["batch"][-1].sequence
                last_event_id = str(captured["batch"][-1].event_id)

                def confirm(connection):
                    events = validate_journal(connection)
                    if cursor > len(events) or str(events[cursor - 1].event_id) != last_event_id:
                        raise LifecycleError("export-journal-changed", "Lifecycle journal changed before export confirmation")
                    connection.execute("""INSERT INTO lifecycle_exports VALUES (?,?,?,?)
                        ON CONFLICT(destination_id) DO UPDATE SET
                        last_sequence=excluded.last_sequence,last_event_id=excluded.last_event_id,
                        updated_at=excluded.updated_at""",
                        (destination_id, cursor, last_event_id, datetime.now(timezone.utc).isoformat()))
                    return _ok("journal-export-confirmed", "Lifecycle export cursor confirmed")

                confirmed = repository._run(confirm, _lease=lease)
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
    except OSError:
        return _error("export-write-failed", "Lifecycle export destination could not be persisted",
                      cursor=captured.get("cursor", 0),
                      backlog=max(0, len(captured.get("events", ())) - captured.get("cursor", 0)))
