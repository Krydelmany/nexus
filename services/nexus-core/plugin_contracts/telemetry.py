"""Audited facade around the otherwise pure PluginSpec parser."""

from __future__ import annotations

from typing import Literal

from metrics import log_event

from .validation import PluginSpecValidationSuccess, parse_plugin_spec


EXPERIMENT_VERSION = "0.1.0"


def validate_plugin_spec_with_telemetry(
    raw: bytes,
    *,
    condition: Literal["B1", "B2"] = "B2",
    package_id: str | None = None,
    package_version: str | None = None,
):
    if condition not in {"B1", "B2"}:
        raise ValueError("B3 telemetry requires a verified ArtifactIntegrityBinding")
    result = parse_plugin_spec(raw)
    origin: Literal["independent", "derived"] = {
        "B1": "independent",
        "B2": "derived",
    }[condition]
    common = {
        "condition": condition,
        "policy_origin": origin,
        "experiment_version": EXPERIMENT_VERSION,
        "input_sha256": result.input_sha256,
        "package_id": package_id,
        "package_version": package_version,
    }
    if isinstance(result, PluginSpecValidationSuccess):
        log_event(
            "pluginspec_validated",
            **common,
            pluginspec_schema_version=result.spec.schema_version,
            plugin_id=result.spec.identity.plugin_id,
            plugin_version=result.spec.identity.plugin_version,
            canonicalization_profile=result.pluginspec_sha256.profile,
            pluginspec_sha256=result.pluginspec_sha256.value,
        )
    else:
        log_event(
            "pluginspec_rejected",
            **common,
            errors=[issue.model_dump(mode="json") for issue in result.issues],
        )
    return result
