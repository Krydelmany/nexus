"""Conversão de schemas de tool: formato Gemini -> JSON Schema (OpenAI).

Os plugins do Nexus declaram `parameters` com o enum de tipos do protobuf do
Gemini em MAIÚSCULO ("OBJECT", "STRING", "ARRAY", "INTEGER", "NUMBER",
"BOOLEAN"). Endpoints OpenAI-compatible esperam JSON Schema com tipos em
minúsculo. A conversão é recursiva (properties/items) e conservadora: só
transforma o que conhece, o resto passa intacto.
"""
from __future__ import annotations

from typing import Any

# Enum Type do Gemini -> JSON Schema
_GEMINI_TYPE_MAP: dict[str, str] = {
    "OBJECT": "object",
    "STRING": "string",
    "INTEGER": "integer",
    "NUMBER": "number",
    "BOOLEAN": "boolean",
    "ARRAY": "array",
    "NULL": "null",
}

# Chaves cujo valor é, ele mesmo, um schema.
_SCHEMA_KEYS = ("items", "additionalProperties", "not")

# Chaves cujo valor é um dict de schemas (mapa nome -> schema).
_SCHEMA_MAP_KEYS = ("properties", "patternProperties", "$defs", "definitions")

# Chaves cujo valor é uma lista de schemas.
_SCHEMA_LIST_KEYS = ("anyOf", "allOf", "oneOf", "prefixItems")


def gemini_schema_to_json_schema(schema: Any) -> Any:
    """Converte recursivamente um schema no estilo Gemini para JSON Schema.

    Aceita dict/list arbitrários; qualquer coisa que não seja dict/list é
    devolvida como veio (inclusive os schemas já em minúsculo, que são
    idempotentes).
    """
    if isinstance(schema, list):
        return [gemini_schema_to_json_schema(item) for item in schema]
    if not isinstance(schema, dict):
        return schema

    out: dict[str, Any] = {}
    for key, value in schema.items():
        if key == "type" and isinstance(value, str):
            out[key] = _GEMINI_TYPE_MAP.get(value.upper(), value.lower())
            continue

        # `nullable` é Gemini; JSON Schema expressa via type: [T, "null"].
        if key == "nullable":
            if value is True:
                current = out.get("type")
                if isinstance(current, str):
                    out["type"] = [current, "null"]
                elif isinstance(current, list) and "null" not in current:
                    out["type"] = [*current, "null"]
            continue

        if key in _SCHEMA_KEYS:
            out[key] = gemini_schema_to_json_schema(value)
        elif key in _SCHEMA_MAP_KEYS and isinstance(value, dict):
            out[key] = {k: gemini_schema_to_json_schema(v) for k, v in value.items()}
        elif key in _SCHEMA_LIST_KEYS and isinstance(value, list):
            out[key] = [gemini_schema_to_json_schema(v) for v in value]
        else:
            out[key] = value

    return out


def to_openai_tools(tools: list[Any]) -> list[dict[str, Any]]:
    """Embala ToolSpec (ou dict estilo Gemini) no formato `tools` do OpenAI."""
    wrapped: list[dict[str, Any]] = []
    for tool in tools:
        if isinstance(tool, dict):
            name = tool["name"]
            description = tool.get("description", "")
            parameters = tool.get("parameters") or {}
        else:
            name = tool.name
            description = tool.description
            parameters = tool.parameters
        wrapped.append({
            "type": "function",
            "function": {
                "name": name,
                "description": description,
                "parameters": gemini_schema_to_json_schema(parameters)
                or {"type": "object", "properties": {}},
            },
        })
    return wrapped
