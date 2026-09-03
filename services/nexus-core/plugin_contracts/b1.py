"""Loader for the independent B1 control artifacts.

This module must never import the B2 derivators.  Its three inputs are loaded
and hashed separately so a change in PluginSpec cannot update B1 implicitly.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .canonical import canonical_sha256
from .models import (
    AssurancePolicyV01,
    InstallPolicyV01,
    PolicyBundleV01,
    PolicyProvenance,
    RuntimePolicyV01,
)


class IndependentPolicyLoadError(ValueError):
    pass


def _reject_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise IndependentPolicyLoadError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def _reject_constant(value: str):
    raise IndependentPolicyLoadError(f"non-finite JSON number: {value}")


def _load(path: Path, model_type):
    raw = path.read_bytes()
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_reject_duplicates,
            parse_constant=_reject_constant,
        )
        model = model_type.model_validate(value, strict=True)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise IndependentPolicyLoadError(f"invalid independent policy {path.name}: {exc}") from exc
    return model, hashlib.sha256(raw).hexdigest()


def load_b1_bundle(
    assurance_path: Path,
    install_path: Path,
    runtime_path: Path,
) -> tuple[PolicyBundleV01, PolicyProvenance]:
    assurance, assurance_source = _load(assurance_path, AssurancePolicyV01)
    install, install_source = _load(install_path, InstallPolicyV01)
    runtime, runtime_source = _load(runtime_path, RuntimePolicyV01)
    bundle = PolicyBundleV01(assurance=assurance, install=install, runtime=runtime)
    provenance = PolicyProvenance(
        condition="B1",
        origin="independent",
        source_sha256={
            "assurance": assurance_source,
            "install": install_source,
            "runtime": runtime_source,
        },
        semantics_sha256={
            "assurance": canonical_sha256(assurance),
            "install": canonical_sha256(install),
            "runtime": canonical_sha256(runtime),
        },
    )
    return bundle, provenance
