"""Fail-closed parsing, binding checks and optional B3 verification."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import ValidationError

from .canonical import CanonicalizationError, canonical_bytes, canonical_sha256
from .models import (
    ArtifactIntegrityBindingV01,
    CanonicalHash,
    ContractIssue,
    PLUGIN_SPEC_SCHEMA_VERSION,
    PluginSpecV02,
    ProviderBindingV01,
    SchemaReference,
)

MAX_CONTRACT_DOCUMENT_BYTES = 1_048_576
MAX_VALIDATION_ISSUES = 50


class _DuplicateKeyError(ValueError):
    pass


class _NonFiniteNumberError(ValueError):
    pass


@dataclass(frozen=True)
class PluginSpecValidationSuccess:
    status: Literal["ok"]
    spec: PluginSpecV02
    input_sha256: str
    pluginspec_sha256: CanonicalHash
    canonical: bytes


@dataclass(frozen=True)
class PluginSpecValidationFailure:
    status: Literal["error"]
    input_sha256: str
    issues: tuple[ContractIssue, ...]


PluginSpecValidationResult = PluginSpecValidationSuccess | PluginSpecValidationFailure


@dataclass(frozen=True)
class ProviderBindingValidationSuccess:
    status: Literal["ok"]
    binding: ProviderBindingV01
    input_sha256: str
    binding_sha256: CanonicalHash
    canonical: bytes


@dataclass(frozen=True)
class ProviderBindingValidationFailure:
    status: Literal["error"]
    input_sha256: str
    issues: tuple[ContractIssue, ...]


ProviderBindingValidationResult = ProviderBindingValidationSuccess | ProviderBindingValidationFailure


def _issue(code: str, message: str, json_pointer: str = "") -> ContractIssue:
    return ContractIssue(code=code, json_pointer=json_pointer[:512], message=message[:512])


def _object_without_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise _DuplicateKeyError("JSON object contains a duplicate key")
        value[key] = item
    return value


def _reject_non_finite(value: str):
    raise _NonFiniteNumberError("JSON contains a non-finite number")


def _json_pointer(location: tuple[Any, ...]) -> str:
    if not location:
        return ""
    parts = []
    for component in location:
        encoded = str(component).replace("~", "~0").replace("/", "~1")
        parts.append(encoded)
    return "/" + "/".join(parts)


def _validation_issues(exc: ValidationError) -> tuple[ContractIssue, ...]:
    issues = []
    errors = exc.errors(include_url=False, include_context=False, include_input=False)
    visible_errors = errors[: MAX_VALIDATION_ISSUES - 1] if len(errors) > MAX_VALIDATION_ISSUES else errors
    for error in visible_errors:
        location = tuple(error.get("loc", ()))
        # An unknown property name is package-controlled input. Keep the
        # structural location useful without copying that value to telemetry.
        if error["type"] == "extra_forbidden" and location:
            location = (*location[:-1], "*")
        issues.append(
            _issue(
                "validation-error",
                error["msg"],
                _json_pointer(location),
            )
        )
    if len(errors) > MAX_VALIDATION_ISSUES:
        issues.append(_issue("too-many-errors", "additional validation errors were omitted"))
    return tuple(issues)


def _parse_json_object(raw: bytes, *, root_name: str) -> tuple[dict[str, Any] | None, str, tuple[ContractIssue, ...]]:
    if not isinstance(raw, bytes):
        raise TypeError("contract input must be bytes")
    input_hash = hashlib.sha256(raw).hexdigest()
    if len(raw) > MAX_CONTRACT_DOCUMENT_BYTES:
        return None, input_hash, (_issue("document-too-large", "contract document exceeds 1048576 bytes"),)
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return None, input_hash, (_issue("invalid-utf8", "contract document is not valid UTF-8"),)
    try:
        value = json.loads(
            text,
            object_pairs_hook=_object_without_duplicates,
            parse_constant=_reject_non_finite,
        )
    except _DuplicateKeyError as exc:
        return None, input_hash, (_issue("duplicate-key", str(exc)),)
    except _NonFiniteNumberError as exc:
        return None, input_hash, (_issue("non-finite-number", str(exc)),)
    except json.JSONDecodeError as exc:
        return None, input_hash, (
            _issue("invalid-json", exc.msg, f"/line/{exc.lineno}/column/{exc.colno}"),
        )
    except (ValueError, RecursionError):
        return None, input_hash, (_issue("invalid-json", "contract document cannot be decoded"),)
    if not isinstance(value, dict):
        return None, input_hash, (_issue("validation-error", f"{root_name} root must be an object"),)
    return value, input_hash, ()


def parse_plugin_spec(raw: bytes) -> PluginSpecValidationResult:
    value, input_hash, parse_issues = _parse_json_object(raw, root_name="PluginSpec")
    if parse_issues:
        return PluginSpecValidationFailure(
            status="error", input_sha256=input_hash, issues=parse_issues
        )
    assert value is not None
    if value.get("schema_version") != PLUGIN_SPEC_SCHEMA_VERSION:
        return PluginSpecValidationFailure(
            status="error",
            input_sha256=input_hash,
            issues=(
                _issue(
                    "unsupported-schema-version",
                    f"supported PluginSpec schema version is {PLUGIN_SPEC_SCHEMA_VERSION}",
                    "/schema_version",
                ),
            ),
        )
    try:
        spec = PluginSpecV02.model_validate(value, strict=True)
        canonical = canonical_bytes(spec)
    except ValidationError as exc:
        return PluginSpecValidationFailure(
            status="error", input_sha256=input_hash, issues=_validation_issues(exc)
        )
    except CanonicalizationError as exc:
        return PluginSpecValidationFailure(
            status="error",
            input_sha256=input_hash,
            issues=(_issue("canonicalization-error", str(exc)),),
        )
    schema_issues = validate_schema_references(spec)
    if schema_issues:
        return PluginSpecValidationFailure(
            status="error", input_sha256=input_hash, issues=schema_issues
        )
    return PluginSpecValidationSuccess(
        status="ok",
        spec=spec,
        input_sha256=input_hash,
        pluginspec_sha256=canonical_sha256(spec),
        canonical=canonical,
    )


def parse_provider_binding(raw: bytes, spec: PluginSpecV02) -> ProviderBindingValidationResult:
    value, input_hash, parse_issues = _parse_json_object(raw, root_name="ProviderBinding")
    if parse_issues:
        return ProviderBindingValidationFailure(status="error", input_sha256=input_hash, issues=parse_issues)
    assert value is not None
    if value.get("schema_version") != "0.1.0":
        return ProviderBindingValidationFailure(
            status="error",
            input_sha256=input_hash,
            issues=(_issue("unsupported-schema-version", "supported ProviderBinding version is 0.1.0", "/schema_version"),),
        )
    try:
        binding = ProviderBindingV01.model_validate(value, strict=True)
        canonical = canonical_bytes(binding)
    except ValidationError as exc:
        return ProviderBindingValidationFailure(
            status="error", input_sha256=input_hash, issues=_validation_issues(exc)
        )
    except CanonicalizationError as exc:
        return ProviderBindingValidationFailure(
            status="error", input_sha256=input_hash,
            issues=(_issue("canonicalization-error", str(exc)),),
        )
    binding_issues = validate_provider_binding(spec, binding)
    if binding_issues:
        return ProviderBindingValidationFailure(
            status="error", input_sha256=input_hash, issues=binding_issues
        )
    return ProviderBindingValidationSuccess(
        status="ok",
        binding=binding,
        input_sha256=input_hash,
        binding_sha256=canonical_sha256(binding),
        canonical=canonical,
    )


def _schema_references(spec: PluginSpecV02) -> tuple[tuple[str, SchemaReference], ...]:
    references: list[tuple[str, SchemaReference]] = []
    for requirement_id, requirement in sorted(spec.capability_requirements.items()):
        references.extend((
            (f"/capability_requirements/{requirement_id}/input_schema", requirement.input_schema),
            (f"/capability_requirements/{requirement_id}/output_schema", requirement.output_schema),
        ))
    references.extend((
        ("/configuration_schema", spec.configuration_schema),
        ("/state_schema", spec.state_schema),
    ))
    return tuple(references)


def validate_schema_references(spec: PluginSpecV02) -> tuple[ContractIssue, ...]:
    """Verify schema IDs and hashes against the host-owned model registry."""
    from .schema_export import exported_schemas

    registry = {schema["$id"]: schema for schema in exported_schemas().values()}
    issues: list[ContractIssue] = []
    for pointer, reference in _schema_references(spec):
        schema = registry.get(reference.schema_id)
        if schema is None:
            issues.append(
                _issue("schema-mismatch", f"schema is not registered: {reference.schema_id}", pointer)
            )
            continue
        if not reference.schema_id.endswith(f":{reference.version}"):
            issues.append(
                _issue("schema-mismatch", "schema ID and version disagree", f"{pointer}/version")
            )
        actual_hash = canonical_sha256(schema).value
        if reference.sha256 != actual_hash:
            issues.append(
                _issue("schema-mismatch", "schema hash does not match the host registry", f"{pointer}/sha256")
            )
    return tuple(issues)


def validate_provider_binding(
    spec: PluginSpecV02,
    binding: ProviderBindingV01,
) -> tuple[ContractIssue, ...]:
    issues: list[ContractIssue] = []
    if binding.contract_id != spec.identity.plugin_id or binding.contract_version != spec.identity.plugin_version:
        issues.append(_issue("binding-mismatch", "binding targets a different plugin contract"))
    required = set(spec.capability_requirements)
    provided = set(binding.providers)
    for missing in sorted(required - provided):
        issues.append(
            _issue("binding-mismatch", f"missing provider for requirement {missing}", f"/providers/{missing}")
        )
    for extra in sorted(provided - required):
        issues.append(
            _issue("binding-mismatch", f"unknown provider requirement {extra}", f"/providers/{extra}")
        )
    return tuple(issues)


def verify_artifact_integrity(
    trusted_binding: ArtifactIntegrityBindingV01,
    *,
    package_id: str,
    package_version: str,
    package: bytes,
    plugin_spec: bytes,
    assurance_suite: bytes,
    evidence: bytes,
    provider_binding: bytes,
) -> tuple[ContractIssue, ...]:
    """Verify B3 against an expected binding loaded from the trusted host registry."""
    issues: list[ContractIssue] = []
    spec_result = parse_plugin_spec(plugin_spec)
    if isinstance(spec_result, PluginSpecValidationFailure):
        issues.append(_issue("integrity-invalid-artifact", "plugin_spec is not a valid governed artifact", "/plugin_spec"))
        return tuple(issues)
    if (
        trusted_binding.contract_id != spec_result.spec.identity.plugin_id
        or trusted_binding.contract_version != spec_result.spec.identity.plugin_version
    ):
        issues.append(
            _issue(
                "integrity-identity-mismatch",
                "PluginSpec identity does not match the trusted integrity binding",
                "/plugin_spec/identity",
            )
        )
    if (
        trusted_binding.package_id != package_id
        or trusted_binding.package_version != package_version
    ):
        issues.append(
            _issue(
                "integrity-identity-mismatch",
                "package identity does not match the trusted integrity binding",
                "/package",
            )
        )
    binding_result = parse_provider_binding(provider_binding, spec_result.spec)
    if isinstance(binding_result, ProviderBindingValidationFailure):
        issues.append(_issue("integrity-invalid-artifact", "provider_binding is not a valid governed artifact", "/provider_binding"))
    canonical_documents: dict[str, bytes] = {}
    for artifact_name, raw in (("assurance_suite", assurance_suite), ("evidence", evidence)):
        value, _, document_issues = _parse_json_object(raw, root_name=artifact_name)
        if document_issues:
            issues.append(_issue("integrity-invalid-artifact", f"{artifact_name} is not valid canonical JSON", f"/{artifact_name}"))
            continue
        try:
            canonical_documents[artifact_name] = canonical_bytes(value)
        except CanonicalizationError:
            issues.append(_issue("integrity-invalid-artifact", f"{artifact_name} is outside the canonical profile", f"/{artifact_name}"))
    if issues:
        return tuple(issues)
    assert isinstance(binding_result, ProviderBindingValidationSuccess)
    actual = {
        "package": hashlib.sha256(package).hexdigest(),
        "plugin_spec": spec_result.pluginspec_sha256.value,
        "assurance_suite": hashlib.sha256(canonical_documents["assurance_suite"]).hexdigest(),
        "evidence": hashlib.sha256(canonical_documents["evidence"]).hexdigest(),
        "provider_binding": binding_result.binding_sha256.value,
    }
    for artifact_name, digest in actual.items():
        if digest != getattr(trusted_binding, artifact_name).value:
            issues.append(
                _issue(
                    "integrity-mismatch",
                    f"{artifact_name} digest does not match the integrity binding",
                    f"/{artifact_name}/value",
                )
            )
    return tuple(issues)
