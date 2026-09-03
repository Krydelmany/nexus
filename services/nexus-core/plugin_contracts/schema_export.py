"""Deterministic JSON Schema export for the versioned contract artifacts."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel

from .models import (
    ArtifactIntegrityBindingV01,
    AssurancePolicyV01,
    Dht22ReadInput,
    Dht22ReadOutput,
    InstallPolicyV01,
    LedSetInput,
    LedSetOutput,
    PluginSpecV02,
    ProviderBindingV01,
    RuntimePolicyV01,
    ThermalGuardianConfig,
    ThermalGuardianState,
)


JSON_SCHEMA_DIALECT = "https://json-schema.org/draft/2020-12/schema"
SCHEMA_ROOT = Path(__file__).resolve().parents[1] / "contracts" / "thermal_guardian" / "0.1.0" / "schemas"

SCHEMA_MODELS: dict[str, tuple[str, type[BaseModel]]] = {
    "artifact-integrity-binding.schema.json": (
        "urn:nexus:schema:artifact-integrity-binding:0.1.0",
        ArtifactIntegrityBindingV01,
    ),
    "assurance-policy.schema.json": (
        "urn:nexus:schema:assurance-policy:0.1.0",
        AssurancePolicyV01,
    ),
    "dht22-read-input.schema.json": (
        "urn:nexus:schema:dht22-read-input:1.0.0",
        Dht22ReadInput,
    ),
    "dht22-read-output.schema.json": (
        "urn:nexus:schema:dht22-read-output:1.0.0",
        Dht22ReadOutput,
    ),
    "install-policy.schema.json": (
        "urn:nexus:schema:install-policy:0.1.0",
        InstallPolicyV01,
    ),
    "led-set-input.schema.json": (
        "urn:nexus:schema:led-set-input:1.0.0",
        LedSetInput,
    ),
    "led-set-output.schema.json": (
        "urn:nexus:schema:led-set-output:1.0.0",
        LedSetOutput,
    ),
    "plugin-spec.schema.json": (
        "urn:nexus:schema:plugin-spec:0.2.0",
        PluginSpecV02,
    ),
    "provider-binding.schema.json": (
        "urn:nexus:schema:provider-binding:0.1.0",
        ProviderBindingV01,
    ),
    "runtime-policy.schema.json": (
        "urn:nexus:schema:runtime-policy:0.1.0",
        RuntimePolicyV01,
    ),
    "thermal-guardian-config.schema.json": (
        "urn:nexus:schema:thermal-guardian-config:1.0.0",
        ThermalGuardianConfig,
    ),
    "thermal-guardian-state.schema.json": (
        "urn:nexus:schema:thermal-guardian-state:1.0.0",
        ThermalGuardianState,
    ),
}


def exported_schemas() -> dict[str, dict]:
    result = {}
    for filename, (schema_id, model) in SCHEMA_MODELS.items():
        schema = model.model_json_schema(mode="validation")
        schema["$schema"] = JSON_SCHEMA_DIALECT
        schema["$id"] = schema_id
        result[filename] = schema
    return result


def rendered_schemas() -> dict[str, str]:
    return {
        filename: json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        for filename, schema in exported_schemas().items()
    }


def write_schemas(root: Path = SCHEMA_ROOT) -> None:
    root.mkdir(parents=True, exist_ok=True)
    for filename, content in rendered_schemas().items():
        (root / filename).write_text(content, encoding="utf-8")


def check_schemas(root: Path = SCHEMA_ROOT) -> list[str]:
    mismatches = []
    expected = rendered_schemas()
    for filename, content in expected.items():
        path = root / filename
        if not path.is_file() or path.read_text(encoding="utf-8") != content:
            mismatches.append(filename)
    unexpected = {path.name for path in root.glob("*.schema.json")} - set(expected) if root.exists() else set()
    return sorted([*mismatches, *unexpected])
