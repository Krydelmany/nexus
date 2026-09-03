"""Deterministic JSON Schema export for capability-broker protocol v0.1."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel

from .models import CapabilityRequestV01, CapabilityResponseV01


JSON_SCHEMA_DIALECT = "https://json-schema.org/draft/2020-12/schema"
SCHEMA_ROOT = (
    Path(__file__).resolve().parents[1]
    / "contracts"
    / "capability_broker"
    / "0.1.0"
    / "schemas"
)

SCHEMA_MODELS: dict[str, tuple[str, type[BaseModel]]] = {
    "capability-request.schema.json": (
        "urn:nexus:schema:capability-request:0.1.0",
        CapabilityRequestV01,
    ),
    "capability-response.schema.json": (
        "urn:nexus:schema:capability-response:0.1.0",
        CapabilityResponseV01,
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
    expected = rendered_schemas()
    mismatches = [
        filename
        for filename, content in expected.items()
        if not (root / filename).is_file()
        or (root / filename).read_text(encoding="utf-8") != content
    ]
    unexpected = (
        {path.name for path in root.glob("*.schema.json")} - set(expected)
        if root.exists()
        else set()
    )
    return sorted([*mismatches, *unexpected])
