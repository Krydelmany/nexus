"""Estimativa reproduzível de custo para telemetria Gemini.

Não consulta faturamento nem tenta representar uma cobrança real. A tabela fixa
abaixo usa preços públicos do Gemini Developer API, modo Standard/Paid, revisados
em 2026-09-17. Todo evento carrega a versão da tabela para que análises futuras
possam recalcular ou excluir estimativas quando necessário.
"""
from __future__ import annotations

from datetime import date
from typing import Any


PRICING_VERSION = "gemini-standard-paid-2026-09-17"


def usage_from_metadata(usage: Any) -> dict[str, int | None]:
    """Extrai somente contadores disponibilizados pelo SDK Google GenAI."""
    if usage is None:
        return {
            "input_tokens": None,
            "cached_input_tokens": None,
            "output_tokens": None,
            "thinking_tokens": None,
            "total_tokens": None,
        }

    def count(name: str) -> int | None:
        value = getattr(usage, name, None)
        return value if isinstance(value, int) and value >= 0 else None

    return {
        "input_tokens": count("prompt_token_count"),
        "cached_input_tokens": count("cached_content_token_count"),
        "output_tokens": count("candidates_token_count"),
        "thinking_tokens": count("thoughts_token_count"),
        "total_tokens": count("total_token_count"),
    }


def _rates_per_million(model: str, input_tokens: int, as_of: date) -> tuple[float, float, float] | None:
    """Retorna input, cache e output em USD por milhão de tokens."""
    if model in {"gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.6-flash"}:
        # 3.8 Flash entra no mesmo tier do 3.6/3.7 (estimativa; revisar se a
        # tabela oficial do 3.8 divergir).
        if as_of <= date(2026, 12, 31):
            return (0.75, 0.075, 3.75)
        return (1.50, 0.15, 7.50)
    if model == "gemini-3.5-flash":
        return (1.50, 0.15, 9.00)
    if model == "gemini-3.1-pro-preview":
        return (2.00, 0.20, 12.00) if input_tokens <= 200_000 else (4.00, 0.40, 18.00)
    if model == "gemini-3.1-flash-lite-preview":
        return (0.25, 0.025, 1.50)
    if model == "gemini-2.5-pro":
        return (1.25, 0.125, 10.00) if input_tokens <= 200_000 else (2.50, 0.25, 15.00)
    if model == "gemini-2.5-flash":
        return (0.30, 0.03, 2.50)
    return None


def estimate_standard_paid_cost(
    model: str | None,
    tokens: dict[str, int | None],
    *,
    as_of: date | None = None,
) -> dict[str, str | float | None]:
    """Calcula custo de lista com tokens brutos, ou declara-o desconhecido.

    ``thinking_tokens`` é somado ao output porque o preço oficial de saída inclui
    pensamento. Tokens de ferramentas não são somados separadamente, pois o SDK
    já os contabiliza no prompt/output correspondente.
    """
    input_tokens = tokens.get("input_tokens")
    output_tokens = tokens.get("output_tokens")
    if not model or input_tokens is None or output_tokens is None:
        return {
            "status": "unknown",
            "amount": None,
            "pricing_version": PRICING_VERSION,
        }

    rates = _rates_per_million(model, input_tokens, as_of or date.today())
    if rates is None:
        return {
            "status": "unknown",
            "amount": None,
            "pricing_version": PRICING_VERSION,
        }

    input_rate, cache_rate, output_rate = rates
    cached = min(tokens.get("cached_input_tokens") or 0, input_tokens)
    thinking = tokens.get("thinking_tokens") or 0
    amount = (
        ((input_tokens - cached) * input_rate)
        + (cached * cache_rate)
        + ((output_tokens + thinking) * output_rate)
    ) / 1_000_000
    return {
        "status": "estimated",
        "amount": round(amount, 12),
        "pricing_version": PRICING_VERSION,
    }
