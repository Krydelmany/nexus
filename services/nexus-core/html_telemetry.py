"""Evidência final de geração de widgets HTML.

O módulo centraliza a regra importante da #32: HTML é observado como HTML,
depois das suas próprias validações, e nunca recebe um veredito fictício do
sandbox Python.
"""
from __future__ import annotations

import hashlib
from typing import Any
from uuid import UUID, uuid4

from command_registry import find_invalid_html_commands
from html_lint import lint_html
from metrics import log_event
from telemetry_pricing import estimate_standard_paid_cost


def artifact_metadata(html: str) -> dict[str, int | str]:
    raw = html.encode("utf-8")
    return {
        "artifact_sha256": hashlib.sha256(raw).hexdigest(),
        "artifact_bytes": len(raw),
    }


def html_validations(
    html: str,
    *,
    autocritique_outcome: str = "skipped",
    autocritique_findings: list[str] | None = None,
) -> tuple[list[str], list[str], list[dict[str, Any]]]:
    """Executa as validações HTML e retorna evidência serializável."""
    lint_warnings = lint_html(html)
    dead_commands = find_invalid_html_commands(html)
    return lint_warnings, dead_commands, [
        {
            "name": "html_lint",
            "outcome": "warning" if lint_warnings else "passed",
            "findings": lint_warnings,
        },
        {
            "name": "dead_command_check",
            "outcome": "warning" if dead_commands else "passed",
            "findings": dead_commands,
        },
        {
            "name": "autocritique",
            "outcome": autocritique_outcome,
            "findings": autocritique_findings or [],
        },
    ]


def merge_generation_evidence(
    primary: dict[str, Any] | None,
    extra: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Combina geração inicial e uma eventual tentativa de auto-crítica."""
    if not primary and not extra:
        return None
    primary = primary or {}
    extra = extra or {}
    primary_tokens = primary.get("tokens") or {
        "input_tokens": primary.get("tokens_in"),
        "cached_input_tokens": None,
        "output_tokens": primary.get("tokens_out"),
        "thinking_tokens": None,
        "total_tokens": None,
    }
    extra_tokens = extra.get("tokens") or {}

    def total(key: str) -> int | None:
        values = [item for item in (primary_tokens.get(key), extra_tokens.get(key)) if item is not None]
        return sum(values) if values else None

    attempts = int(primary.get("attempts") or (1 if primary else 0)) + int(extra.get("attempts") or 0)
    return {
        "model": primary.get("model") or extra.get("model"),
        "prompt_version": primary.get("prompt_version") or extra.get("prompt_version"),
        "duration_ms": (
            int(primary.get("duration_ms") or primary.get("t_ms") or 0)
            + int(extra.get("duration_ms") or extra.get("t_ms") or 0)
        ),
        "attempts": attempts,
        "tokens": {
            "input_tokens": total("input_tokens"),
            "cached_input_tokens": total("cached_input_tokens"),
            "output_tokens": total("output_tokens"),
            "thinking_tokens": total("thinking_tokens"),
            "total_tokens": total("total_tokens"),
        },
    }


def emit_html_widget_generated(
    *,
    html: str,
    route: str,
    widget_type: str,
    generation: dict[str, Any] | None,
    validations: list[dict[str, Any]],
    candidate_id: UUID | None = None,
) -> UUID:
    """Emite o único evento acadêmico final para um artefato HTML."""
    candidate = candidate_id or uuid4()
    generation = generation or {}
    model = generation.get("model")
    prompt_version = generation.get("prompt_version")
    tokens = generation.get("tokens") or {
        "input_tokens": generation.get("tokens_in"),
        "cached_input_tokens": None,
        "output_tokens": generation.get("tokens_out"),
        "thinking_tokens": None,
        "total_tokens": None,
    }
    generation_kind = "llm" if model and prompt_version else "tool_payload"
    cost = estimate_standard_paid_cost(model, tokens)
    log_event(
        "html_widget_generated",
        candidate_id=candidate,
        route=route,
        widget_type=widget_type,
        generation_kind=generation_kind,
        model=model,
        prompt_version=prompt_version,
        tokens=tokens,
        cost=cost,
        duration_ms=int(generation.get("duration_ms") or generation.get("t_ms") or 0),
        generation_attempts=int(generation.get("attempts") or (1 if generation_kind == "llm" else 0)),
        validations=validations,
        **artifact_metadata(html),
    )
    return candidate
