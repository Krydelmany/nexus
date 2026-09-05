"""Fail-closed parser for the host-owned assurance suite."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import ValidationError

from plugin_contracts.canonical import CanonicalizationError, canonical_bytes, canonical_sha256
from plugin_contracts.models import CanonicalHash, ContractIssue, PluginSpecV02

from .models import ASSURANCE_SUITE_VERSION, AssuranceSuiteV01


MAX_ASSURANCE_DOCUMENT_BYTES = 1_048_576
MAX_ASSURANCE_ISSUES = 50


@dataclass(frozen=True)
class AssuranceSuiteValidationSuccess:
    status: Literal["ok"]
    suite: AssuranceSuiteV01
    input_sha256: str
    suite_sha256: CanonicalHash
    canonical: bytes


@dataclass(frozen=True)
class AssuranceSuiteValidationFailure:
    status: Literal["error"]
    input_sha256: str
    issues: tuple[ContractIssue, ...]


AssuranceSuiteValidationResult = (
    AssuranceSuiteValidationSuccess | AssuranceSuiteValidationFailure
)


def _issue(code: str, message: str, pointer: str = "") -> ContractIssue:
    return ContractIssue(
        code=code,
        message=message[:512],
        json_pointer=pointer[:512],
    )


def _without_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate-key")
        result[key] = value
    return result


def _reject_non_finite(value: str):
    raise ArithmeticError("non-finite-number")


def _pointer(location: tuple[Any, ...]) -> str:
    if not location:
        return ""
    return "/" + "/".join(
        str(item).replace("~", "~0").replace("/", "~1")
        for item in location
    )


def _validation_issues(exc: ValidationError) -> tuple[ContractIssue, ...]:
    raw = exc.errors(include_url=False, include_context=False, include_input=False)
    visible = raw[:MAX_ASSURANCE_ISSUES]
    issues = []
    for error in visible:
        location = tuple(error.get("loc", ()))
        if error["type"] == "extra_forbidden" and location:
            location = (*location[:-1], "*")
        issues.append(_issue("validation-error", error["msg"], _pointer(location)))
    return tuple(issues)


def parse_assurance_suite(
    raw: bytes,
    plugin_spec: PluginSpecV02,
) -> AssuranceSuiteValidationResult:
    if not isinstance(raw, bytes):
        raise TypeError("assurance suite input must be bytes")
    input_sha256 = hashlib.sha256(raw).hexdigest()
    if len(raw) > MAX_ASSURANCE_DOCUMENT_BYTES:
        return AssuranceSuiteValidationFailure(
            status="error",
            input_sha256=input_sha256,
            issues=(_issue("document-too-large", "assurance suite exceeds 1048576 bytes"),),
        )
    try:
        decoded = raw.decode("utf-8", errors="strict")
        value = json.loads(
            decoded,
            object_pairs_hook=_without_duplicates,
            parse_constant=_reject_non_finite,
        )
    except UnicodeDecodeError:
        issues = (_issue("invalid-utf8", "assurance suite is not valid UTF-8"),)
    except ArithmeticError:
        issues = (_issue("non-finite-number", "assurance suite contains a non-finite number"),)
    except ValueError as exc:
        code = "duplicate-key" if str(exc) == "duplicate-key" else "invalid-json"
        issues = (_issue(code, "assurance suite cannot be decoded safely"),)
    except RecursionError:
        issues = (_issue("invalid-json", "assurance suite cannot be decoded safely"),)
    else:
        if not isinstance(value, dict):
            issues = (_issue("validation-error", "assurance suite root must be an object"),)
        elif value.get("schema_version") != ASSURANCE_SUITE_VERSION:
            issues = (_issue(
                "unsupported-schema-version",
                f"supported assurance suite version is {ASSURANCE_SUITE_VERSION}",
                "/schema_version",
            ),)
        else:
            try:
                suite = AssuranceSuiteV01.model_validate(value, strict=True)
                canonical = canonical_bytes(suite)
            except ValidationError as exc:
                issues = _validation_issues(exc)
            except CanonicalizationError as exc:
                issues = (_issue("canonicalization-error", str(exc)),)
            else:
                contract_matches = (
                    suite.contract_id == plugin_spec.identity.plugin_id
                    and suite.contract_version == plugin_spec.identity.plugin_version
                    and suite.oracle_contract_version
                    == plugin_spec.assurance.oracle_contract_version
                    and set(plugin_spec.assurance.required_scenario_families).issubset(
                        scenario.family for scenario in suite.scenarios
                    )
                )
                if contract_matches:
                    return AssuranceSuiteValidationSuccess(
                        status="ok",
                        suite=suite,
                        input_sha256=input_sha256,
                        suite_sha256=canonical_sha256(suite),
                        canonical=canonical,
                    )
                issues = (_issue(
                    "contract-mismatch",
                    "assurance suite does not match the validated PluginSpec",
                ),)
    return AssuranceSuiteValidationFailure(
        status="error",
        input_sha256=input_sha256,
        issues=issues,
    )
