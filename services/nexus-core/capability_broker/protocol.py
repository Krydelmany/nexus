"""Bounded JSON codec for subprocess-to-broker messages."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import ValidationError

from plugin_contracts.canonical import MAX_SAFE_INTEGER
from plugin_contracts.models import ContractIssue

from .models import CapabilityRequestV01, CapabilityResponseV01


MAX_PROTOCOL_DOCUMENT_BYTES = 65_536
MAX_PROTOCOL_DEPTH = 16
MAX_PROTOCOL_ISSUES = 20


class _DuplicateKeyError(ValueError):
    pass


class _NonFiniteNumberError(ValueError):
    pass


@dataclass(frozen=True)
class RequestParseSuccess:
    status: Literal["ok"]
    request: CapabilityRequestV01
    input_sha256: str


@dataclass(frozen=True)
class RequestParseFailure:
    status: Literal["error"]
    input_sha256: str
    issues: tuple[ContractIssue, ...]


RequestParseResult = RequestParseSuccess | RequestParseFailure


def _issue(code: str, message: str, pointer: str = "") -> ContractIssue:
    return ContractIssue(code=code, message=message[:512], json_pointer=pointer[:512])


def _without_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise _DuplicateKeyError("JSON object contains a duplicate key")
        result[key] = value
    return result


def _reject_non_finite(value: str):
    raise _NonFiniteNumberError("JSON contains a non-finite number")


def _json_pointer(location: tuple[Any, ...]) -> str:
    if not location:
        return ""
    encoded = [str(item).replace("~", "~0").replace("/", "~1") for item in location]
    return "/" + "/".join(encoded)


def _validation_issues(exc: ValidationError) -> tuple[ContractIssue, ...]:
    raw_errors = exc.errors(include_url=False, include_context=False, include_input=False)
    visible = raw_errors[: MAX_PROTOCOL_ISSUES - 1] if len(raw_errors) > MAX_PROTOCOL_ISSUES else raw_errors
    issues: list[ContractIssue] = []
    for error in visible:
        location = tuple(error.get("loc", ()))
        if error["type"] == "extra_forbidden" and location:
            location = (*location[:-1], "*")
        issues.append(_issue("validation-error", error["msg"], _json_pointer(location)))
    if len(raw_errors) > MAX_PROTOCOL_ISSUES:
        issues.append(_issue("too-many-errors", "additional validation errors were omitted"))
    return tuple(issues)


def _validate_json_value(value: Any, *, depth: int = 0) -> None:
    if depth > MAX_PROTOCOL_DEPTH:
        raise ValueError("JSON document exceeds the maximum nesting depth")
    if value is None or isinstance(value, (str, bool, float)):
        if isinstance(value, str) and any(0xD800 <= ord(character) <= 0xDFFF for character in value):
            raise ValueError("JSON document contains an invalid Unicode surrogate")
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("JSON document contains a non-finite number")
        return
    if isinstance(value, int):
        if not -MAX_SAFE_INTEGER <= value <= MAX_SAFE_INTEGER:
            raise ValueError("JSON integer exceeds the interoperable safe range")
        return
    if isinstance(value, list):
        for item in value:
            _validate_json_value(item, depth=depth + 1)
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if any(0xD800 <= ord(character) <= 0xDFFF for character in key):
                raise ValueError("JSON document contains an invalid Unicode surrogate")
            _validate_json_value(item, depth=depth + 1)
        return
    raise ValueError("JSON document contains a non-JSON value")


def parse_capability_request(raw: bytes) -> RequestParseResult:
    if not isinstance(raw, bytes):
        raise TypeError("capability request input must be bytes")
    input_sha256 = hashlib.sha256(raw).hexdigest()
    if len(raw) > MAX_PROTOCOL_DOCUMENT_BYTES:
        return RequestParseFailure(
            status="error",
            input_sha256=input_sha256,
            issues=(_issue("document-too-large", "capability request exceeds 65536 bytes"),),
        )
    try:
        text = raw.decode("utf-8", errors="strict")
        value = json.loads(
            text,
            object_pairs_hook=_without_duplicates,
            parse_constant=_reject_non_finite,
        )
        _validate_json_value(value)
    except UnicodeDecodeError:
        issues = (_issue("invalid-utf8", "capability request is not valid UTF-8"),)
    except _DuplicateKeyError as exc:
        issues = (_issue("duplicate-key", str(exc)),)
    except _NonFiniteNumberError as exc:
        issues = (_issue("non-finite-number", str(exc)),)
    except json.JSONDecodeError as exc:
        issues = (_issue("invalid-json", exc.msg, f"/line/{exc.lineno}/column/{exc.colno}"),)
    except (ValueError, RecursionError):
        issues = (_issue("invalid-json", "capability request cannot be decoded safely"),)
    else:
        if not isinstance(value, dict):
            issues = (_issue("validation-error", "capability request root must be an object"),)
        else:
            try:
                request = CapabilityRequestV01.model_validate(value, strict=True)
            except ValidationError as exc:
                issues = _validation_issues(exc)
            else:
                return RequestParseSuccess(
                    status="ok", request=request, input_sha256=input_sha256
                )
    return RequestParseFailure(status="error", input_sha256=input_sha256, issues=issues)


def serialize_capability_response(response: CapabilityResponseV01) -> bytes:
    return response.model_dump_json(exclude_none=True).encode("utf-8")
