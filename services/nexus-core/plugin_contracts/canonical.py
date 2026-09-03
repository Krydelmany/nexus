"""Canonical JSON profile used by the local PluginSpec experiment.

``nexus-canonical-json-v1`` is intentionally narrower than RFC 8785. It only
accepts values used by the governed contract and rejects floats so Python and a
future TypeScript implementation cannot disagree about number rendering.
"""

from __future__ import annotations

import hashlib
import json
import unicodedata
from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import BaseModel

from .models import CanonicalHash


CANONICALIZATION_PROFILE = "nexus-canonical-json-v1"
MAX_SAFE_INTEGER = (1 << 53) - 1


class CanonicalizationError(ValueError):
    pass


def _normalize(value: Any, *, path: str = "") -> Any:
    if isinstance(value, BaseModel):
        value = value.model_dump(mode="json")
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        if not -MAX_SAFE_INTEGER <= value <= MAX_SAFE_INTEGER:
            raise CanonicalizationError(f"integer is outside the interoperable safe range at {path or '/'}")
        return value
    if isinstance(value, float):
        raise CanonicalizationError(f"floating point value is not allowed at {path or '/'}")
    if isinstance(value, str):
        normalized = unicodedata.normalize("NFC", value)
        if any(0xD800 <= ord(character) <= 0xDFFF for character in normalized):
            raise CanonicalizationError(f"Unicode surrogate is not allowed at {path or '/'}")
        return normalized
    if isinstance(value, Mapping):
        normalized: dict[str, Any] = {}
        for raw_key, item in value.items():
            if not isinstance(raw_key, str):
                raise CanonicalizationError(f"object key is not a string at {path or '/'}")
            key = unicodedata.normalize("NFC", raw_key)
            if any(0xD800 <= ord(character) <= 0xDFFF for character in key):
                raise CanonicalizationError(f"Unicode surrogate is not allowed at {path or '/'}")
            if not key.isascii():
                raise CanonicalizationError(f"object key is not ASCII at {path or '/'}")
            if key in normalized:
                raise CanonicalizationError(f"object key collides after normalization at {path or '/'}")
            child_path = f"{path}/{key}" if path else f"/{key}"
            normalized[key] = _normalize(item, path=child_path)
        return normalized
    if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        return [_normalize(item, path=f"{path}/{index}") for index, item in enumerate(value)]
    raise CanonicalizationError(f"unsupported value {type(value).__name__} at {path or '/'}")


def canonical_bytes(value: BaseModel | Mapping[str, Any]) -> bytes:
    normalized = _normalize(value)
    if not isinstance(normalized, dict):
        raise CanonicalizationError("canonical document root must be an object")
    try:
        text = json.dumps(
            normalized,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )
    except (TypeError, ValueError) as exc:
        raise CanonicalizationError(str(exc)) from exc
    return text.encode("utf-8")


def canonical_sha256(value: BaseModel | Mapping[str, Any]) -> CanonicalHash:
    digest = hashlib.sha256(canonical_bytes(value)).hexdigest()
    return CanonicalHash(value=digest)
