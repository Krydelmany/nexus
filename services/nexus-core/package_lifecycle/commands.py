"""Durable identities for local administrative commands.

This module records and retrieves requests but deliberately performs no runtime
effects. Execution and terminal results belong to the resident owner.
"""

from datetime import datetime, timezone
import json
from pathlib import Path
import re
from typing import Literal
from uuid import UUID, uuid4

from pydantic import Field, ValidationError, field_validator, model_validator

from plugin_contracts.canonical import canonical_sha256
from plugin_contracts.models import StrictFrozenModel

from .models import LifecycleError, LifecycleResult


COMMAND_SCHEMA_VERSION = "0.1.0"
MAX_PENDING_COMMANDS = 128
MAX_COMMAND_BYTES = 16_384
_UUID_PATTERN = r"^[a-f0-9]{8}-[a-f0-9]{4}-[1-8][a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$"
_IDENTIFIER_PATTERN = r"^[a-z][a-z0-9]*(?:[-_.][a-z0-9]+)*$"
_VERSION_PATTERN = r"^\d+\.\d+\.\d+$"
_DIGEST_PATTERN = r"^[a-f0-9]{64}$"


def _valid_uuid(value):
    try:
        return str(UUID(value)) == value
    except (ValueError, TypeError):
        return False


class LifecycleCommandRequest(StrictFrozenModel):
    schema_version: Literal["0.1.0"] = COMMAND_SCHEMA_VERSION
    request_id: str = Field(pattern=_UUID_PATTERN)
    command: Literal["activate", "deactivate", "rollback"]
    package_id: str = Field(pattern=_IDENTIFIER_PATTERN, max_length=128)
    expected_deployment_revision: int = Field(ge=0, le=(1 << 53) - 1)
    target_version: str | None = Field(default=None, pattern=_VERSION_PATTERN, max_length=32)
    target_approval_id: str | None = Field(default=None, pattern=_UUID_PATTERN)
    target_artifact_sha256: str | None = Field(default=None, pattern=_DIGEST_PATTERN)

    @model_validator(mode="after")
    def command_fields(self):
        if not _valid_uuid(self.request_id):
            raise ValueError("request_id must be a canonical UUID")
        target = (self.target_version, self.target_approval_id, self.target_artifact_sha256)
        if self.command in {"activate", "rollback"} and any(value is None for value in target):
            raise ValueError("activate and rollback require an exact approved target")
        if self.command == "deactivate" and any(value is not None for value in target):
            raise ValueError("deactivate does not accept a target")
        if self.target_approval_id is not None and not _valid_uuid(self.target_approval_id):
            raise ValueError("target_approval_id must be a canonical UUID")
        return self


class LifecycleAdminRequest(StrictFrozenModel):
    """Versioned, human-only preparation requests; never a plugin/LLM tool."""

    schema_version: Literal["0.2.0"] = "0.2.0"
    request_id: str = Field(pattern=_UUID_PATTERN)
    command: Literal["stage", "assess", "approve", "retire"]
    package_id: str = Field(pattern=_IDENTIFIER_PATTERN, max_length=128)
    target_version: str = Field(pattern=_VERSION_PATTERN, max_length=32)
    expected_package_revision: int = Field(ge=0, le=(1 << 53) - 1)
    source_path: str | None = Field(default=None, max_length=1024)
    source_artifact_sha256: str | None = Field(default=None, pattern=_DIGEST_PATTERN)
    reviewer: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9._-]{0,127}$")
    review_sha256: str | None = Field(default=None, pattern=_DIGEST_PATTERN)

    @model_validator(mode="after")
    def exact_fields(self):
        if not _valid_uuid(self.request_id):
            raise ValueError("request_id must be a canonical UUID")
        source = (self.source_path, self.source_artifact_sha256)
        approval = (self.reviewer, self.review_sha256)
        if self.command == "stage":
            if (self.expected_package_revision != 0 or any(value is None for value in source)
                    or any(value is not None for value in approval)):
                raise ValueError("stage requires an absent version, source and exact artifact digest")
            path = Path(self.source_path)
            if not path.is_absolute() or ".." in path.parts or str(path) != self.source_path:
                raise ValueError("stage source must be a canonical absolute path")
        elif self.command == "approve":
            if (self.expected_package_revision == 0 or any(value is None for value in approval)
                    or any(value is not None for value in source)):
                raise ValueError("approve requires a tested revision and exact human review")
        elif (self.expected_package_revision == 0 or any(value is not None for value in (*source, *approval))):
            raise ValueError("assess/retire require only an existing exact version revision")
        return self


def parse_command_request(value):
    if isinstance(value, dict) and value.get("schema_version") == "0.2.0":
        return LifecycleAdminRequest.model_validate(value)
    return LifecycleCommandRequest.model_validate(value)


class LifecycleCommandReceipt(StrictFrozenModel):
    schema_version: Literal["0.1.0"] = COMMAND_SCHEMA_VERSION
    caller_uid: int = Field(ge=0, le=(1 << 32) - 1)
    request: LifecycleCommandRequest | LifecycleAdminRequest
    request_sha256: str = Field(pattern=_DIGEST_PATTERN)
    operation_id: str = Field(pattern=_UUID_PATTERN)
    state: Literal["accepted", "running", "completed", "interrupted"] = "accepted"
    result: LifecycleResult | None = None
    created_at: str
    updated_at: str

    @field_validator("created_at", "updated_at")
    @classmethod
    def utc_timestamp(cls, value):
        try:
            parsed = datetime.fromisoformat(value)
        except (TypeError, ValueError):
            raise ValueError("command timestamps must be ISO 8601") from None
        if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed) or parsed.isoformat() != value:
            raise ValueError("command timestamps must be canonical UTC")
        return value

    @model_validator(mode="after")
    def integrity_fields(self):
        if canonical_sha256(self.request).value != self.request_sha256:
            raise ValueError("request digest mismatch")
        if not _valid_uuid(self.operation_id):
            raise ValueError("operation_id must be a canonical UUID")
        if (self.state in {"accepted", "running"}) != (self.result is None):
            raise ValueError("only terminal command receipts carry a result")
        if self.state == "interrupted" and self.result is not None and self.result.status != "error":
            raise ValueError("interrupted commands require an error result")
        if self.state == "accepted" and self.created_at != self.updated_at:
            raise ValueError("newly accepted command timestamps must match")
        return self


class LifecycleCommandResult(StrictFrozenModel):
    status: Literal["ok", "error"]
    code: str = Field(pattern=r"^[a-z0-9-]{1,64}$")
    message: str = Field(max_length=512)
    receipt: LifecycleCommandReceipt | None = None


def _ok(code, message, *, receipt=None):
    return LifecycleCommandResult(status="ok", code=code, message=message, receipt=receipt)


def _error(code, message, *, receipt=None):
    return LifecycleCommandResult(status="error", code=code, message=message, receipt=receipt)


def command_response(receipt):
    """Return execution semantics, not merely successful receipt lookup."""
    if receipt.state in {"completed", "interrupted"}:
        return LifecycleCommandResult(status=receipt.result.status, code=receipt.result.code,
                                      message=receipt.result.message, receipt=receipt)
    return LifecycleCommandResult(status="ok",
        code="command-accepted" if receipt.state == "accepted" else "command-running",
        message="Command is durably accepted" if receipt.state == "accepted" else "Command execution is in progress",
        receipt=receipt)


def _parse_receipt(row):
    try:
        payload = row["payload"]
        if not isinstance(payload, str):
            raise ValueError("receipt payload is not text")
        if len(payload.encode("utf-8")) > MAX_COMMAND_BYTES:
            raise ValueError("oversized receipt")
        receipt = LifecycleCommandReceipt.model_validate_json(payload)
        if (receipt.caller_uid != row["caller_uid"]
                or receipt.request.request_id != row["request_id"]
                or receipt.request_sha256 != row["request_sha256"]
                or receipt.operation_id != row["operation_id"]
                or receipt.state != row["state"]
                or receipt.created_at != row["created_at"]
                or receipt.updated_at != row["updated_at"]
                or canonical_sha256(receipt).value != row["sha256"]):
            raise ValueError("receipt identity or digest mismatch")
        return receipt
    except (TypeError, UnicodeEncodeError, ValidationError, ValueError) as exc:
        raise LifecycleError("database-invalid", "Invalid persisted lifecycle command", unavailable=True) from exc


def validate_commands(connection, *, pending_sessions=None, assessment_intents=True):
    for row in connection.execute("SELECT * FROM lifecycle_commands ORDER BY caller_uid,request_id"):
        receipt = _parse_receipt(row)
        if (pending_sessions is not None and receipt.state == "running"
                and receipt.operation_id not in pending_sessions):
            request = receipt.request
            if assessment_intents and isinstance(request, LifecycleAdminRequest) and request.command == "assess":
                intents = connection.execute(
                    "SELECT payload FROM lifecycle_journal WHERE operation_id=? AND event_type=?",
                    (receipt.operation_id, "package_assessment_started")).fetchall()
                if len(intents) == 1:
                    data = json.loads(intents[0]["payload"])["data"]
                    if (data["package_id"], data["package_version"], data["package_revision"]) == (
                            request.package_id, request.target_version, request.expected_package_revision + 1):
                        continue
            raise LifecycleError("database-invalid", "Running command has no deployment intent", unavailable=True)


def find_command(connection, caller_uid, request_id):
    row = connection.execute(
        "SELECT * FROM lifecycle_commands WHERE caller_uid=? AND request_id=?",
        (caller_uid, request_id)).fetchone()
    return None if row is None else _parse_receipt(row)


def find_command_by_operation(connection, operation_id):
    row = connection.execute(
        "SELECT * FROM lifecycle_commands WHERE operation_id=?", (operation_id,)).fetchone()
    return None if row is None else _parse_receipt(row)


def transition_command(connection, receipt, state, *, result=None):
    """CAS one receipt inside the caller's authoritative transaction."""
    if type(receipt) is not LifecycleCommandReceipt:
        raise LifecycleError("command-receipt-invalid", "Stored command receipt is required")
    allowed = {
        "accepted": {"running", "completed", "interrupted"},
        "running": {"completed", "interrupted"},
    }
    if state not in allowed.get(receipt.state, set()):
        raise LifecycleError("command-state-invalid", "Command receipt transition is not permitted")
    current = find_command(connection, receipt.caller_uid, receipt.request.request_id)
    if current != receipt:
        raise LifecycleError("command-receipt-stale", "Command receipt changed before transition")
    updated = receipt.model_copy(update={"state": state, "result": result,
        "updated_at": datetime.now(timezone.utc).isoformat()})
    # Revalidate model_copy output before signing or storing it.
    updated = LifecycleCommandReceipt.model_validate_json(updated.model_dump_json())
    payload = updated.model_dump_json()
    if len(payload.encode("utf-8")) > MAX_COMMAND_BYTES:
        raise LifecycleError("command-result-too-large", "Command result exceeds the storage budget")
    cursor = connection.execute("""UPDATE lifecycle_commands
        SET state=?,payload=?,sha256=?,updated_at=?
        WHERE caller_uid=? AND request_id=? AND state=? AND sha256=?""",
        (updated.state, payload, canonical_sha256(updated).value, updated.updated_at,
         receipt.caller_uid, receipt.request.request_id, receipt.state,
         canonical_sha256(receipt).value))
    if cursor.rowcount != 1:
        raise LifecycleError("command-receipt-stale", "Command receipt changed before commit")
    return updated


def interrupt_commands(connection, *, state="accepted"):
    """Make orphaned requests terminal without ever executing them."""
    if state not in {"accepted", "running"}:
        raise ValueError("only incomplete commands can be interrupted")
    rows = connection.execute(
        "SELECT * FROM lifecycle_commands WHERE state=? ORDER BY created_at,caller_uid,request_id",
        (state,)).fetchall()
    interrupted = []
    for row in rows:
        receipt = _parse_receipt(row)
        result = LifecycleResult(status="error", code="command-interrupted",
            message="Command did not reach a confirmed terminal result")
        interrupted.append(transition_command(connection, receipt, "interrupted", result=result))
    return tuple(interrupted)


class LifecycleCommandStore:
    """Accepts and retrieves idempotent command identities without executing them."""

    def __init__(self, repository):
        self.repository = repository

    def accept(self, request, *, caller_uid, _lease=None):
        if (type(request) not in (LifecycleCommandRequest, LifecycleAdminRequest) or type(caller_uid) is not int
                or not 0 <= caller_uid <= (1 << 32) - 1):
            return _error("command-request-invalid", "A strict command request and caller UID are required")
        request_sha256 = canonical_sha256(request).value

        def action(connection):
            row = connection.execute(
                "SELECT * FROM lifecycle_commands WHERE caller_uid=? AND request_id=?",
                (caller_uid, request.request_id)).fetchone()
            if row is not None:
                receipt = _parse_receipt(row)
                if receipt.request_sha256 != request_sha256:
                    return _error("command-request-conflict",
                                  "Request ID is already bound to different command bytes", receipt=receipt)
                return _ok("command-already-accepted", "Exact command request is already stored", receipt=receipt)
            pending = connection.execute(
                "SELECT COUNT(*) FROM lifecycle_commands WHERE state IN ('accepted','running')").fetchone()[0]
            if pending >= MAX_PENDING_COMMANDS:
                return _error("command-capacity-exhausted", "Pending command capacity is exhausted")
            now = datetime.now(timezone.utc).isoformat()
            receipt = LifecycleCommandReceipt(caller_uid=caller_uid, request=request,
                request_sha256=request_sha256, operation_id=str(uuid4()), created_at=now, updated_at=now)
            payload = receipt.model_dump_json()
            if len(payload.encode("utf-8")) > MAX_COMMAND_BYTES:
                return _error("command-request-too-large", "Command request exceeds the storage budget")
            connection.execute("INSERT INTO lifecycle_commands VALUES (?,?,?,?,?,?,?,?,?)",
                (caller_uid, request.request_id, request_sha256, receipt.operation_id, receipt.state,
                 payload, canonical_sha256(receipt).value, receipt.created_at, receipt.updated_at))
            return _ok("command-accepted", "Command request stored; no runtime effect executed", receipt=receipt)

        return self.repository._run(action, transaction="command", _lease=_lease,
                                    _operation_id=None)

    def by_operation(self, operation_id, *, _lease=None):
        if type(operation_id) is not str or not _valid_uuid(operation_id):
            return _error("command-query-invalid", "Canonical operation ID is required")

        def action(connection):
            receipt = find_command_by_operation(connection, operation_id)
            if receipt is None:
                return _error("command-not-found", "Command request was not found")
            return _ok("command-found", "Command request found", receipt=receipt)

        return self.repository._run(action, _lease=_lease)

    def get(self, request_id, *, caller_uid, _lease=None):
        if (type(request_id) is not str or not re.fullmatch(_UUID_PATTERN, request_id)
                or not _valid_uuid(request_id) or type(caller_uid) is not int
                or not 0 <= caller_uid <= (1 << 32) - 1):
            return _error("command-query-invalid", "Canonical request ID and caller UID are required")

        def action(connection):
            row = connection.execute(
                "SELECT * FROM lifecycle_commands WHERE caller_uid=? AND request_id=?",
                (caller_uid, request_id)).fetchone()
            if row is None:
                return _error("command-not-found", "Command request was not found")
            return _ok("command-found", "Command request found", receipt=_parse_receipt(row))

        return self.repository._run(action, _lease=_lease)
