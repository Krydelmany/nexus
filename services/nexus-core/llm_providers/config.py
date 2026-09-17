"""Fábrica de provider a partir de variáveis de ambiente.

Mantém a seleção fora do código: trocar Gemini <-> OpenCode Go/Zen é só `.env`.

Variáveis:
    NEXUS_LLM_PROVIDER          gemini | opencode_go | openai_compatible  (default: gemini)
    NEXUS_LLM_MODEL             id do modelo (ex: deepseek-v4.1-flash, gemini-3.6-flash)
    NEXUS_LLM_BASE_URL          base do endpoint OpenAI-compatible (só p/ openai_compatible)
    NEXUS_LLM_API_KEY           chave genérica do openai_compatible
    OPENCODE_GO_API_KEY         chave do OpenCode Go
    NEXUS_LLM_SESSION_ID        header x-opencode-session (Go pede sessão estável)
    NEXUS_LLM_USER_AGENT        user agent dedicado (Go pede não usar o do SDK)

Fallback de provider (via llm.py):
    NEXUS_LLM_FALLBACK_PROVIDER        gemini | opencode_go | openai_compatible
    NEXUS_LLM_FALLBACK_PROVIDER_MODEL  modelo do fallback (vazio = default do provider)
    NEXUS_LLM_FALLBACK_PROVIDER_API_KEY / _BASE_URL  overrides opcionais
"""
from __future__ import annotations

import os
from uuid import uuid4

from .base import LLMProvider
from .gemini import GeminiProvider
from .openai_compat import OpenAICompatProvider

_GEMINI = "gemini"
_OPENCODE_GO = "opencode_go"
_OPENAI_COMPAT = "openai_compatible"

_OPENCODE_GO_BASE_URL = "https://opencode.ai/zen/go/v1"
_OPENCODE_GO_DEFAULT_MODEL = "deepseek-v4.1-flash"

# O Go recusa requisição sem `x-opencode-session` (erro MissingSessionID).
# Sessão estável pelo tempo de vida do processo: NEXUS_LLM_SESSION_ID sobrepõe.
_PROCESS_SESSION_ID = f"nexus-core-{uuid4().hex[:16]}"


def _first_env(*names: str) -> str | None:
    for name in names:
        value = os.getenv(name)
        if value:
            return value
    return None


def resolve_api_key(provider: str) -> str | None:
    """Chave do provider. Go prioriza a própria chave; os demais a genérica."""
    if provider == _GEMINI:
        return _first_env("GEMINI_API_KEY", "NEXUS_LLM_API_KEY")
    if provider == _OPENCODE_GO:
        return _first_env("OPENCODE_GO_API_KEY", "OPENCODE_ZEN_API_KEY", "ZEN_API_KEY", "NEXUS_LLM_API_KEY")
    return _first_env("NEXUS_LLM_API_KEY", "OPENCODE_GO_API_KEY", "OPENCODE_ZEN_API_KEY", "ZEN_API_KEY")


def normalize_provider_name(raw: str | None, default: str = _GEMINI) -> str:
    name = (raw or default).strip().lower()
    if name in {_OPENCODE_GO, "opencode", "zen"}:
        return _OPENCODE_GO
    if name in {_OPENAI_COMPAT, "openai", "deepseek"}:
        return _OPENAI_COMPAT
    if name == _GEMINI:
        return _GEMINI
    return default


def get_provider(
    provider_name: str | None = None,
    *,
    model: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
) -> LLMProvider:
    """Instancia o provider configurado. Argumentos sobrepõem o ambiente.

    Cada provider resolve a própria chave/base: o `openai_compatible` usa as
    variáveis genéricas, o `opencode_go` usa as do Go. Assim um fallback Go não
    herda por engano a base/key de um primário openai_compatible (e vice-versa).
    """
    provider = normalize_provider_name(provider_name or os.getenv("NEXUS_LLM_PROVIDER"))
    key = api_key or resolve_api_key(provider)

    if provider == _GEMINI:
        return GeminiProvider(
            api_key=key or "",
            model=model or os.getenv("NEXUS_LLM_MODEL") or "gemini-3.8-flash",
        )

    if not key:
        raise RuntimeError(
            f"Provider '{provider}' requer uma API key "
            f"(defina NEXUS_LLM_API_KEY ou OPENCODE_GO_API_KEY)."
        )

    if provider == _OPENCODE_GO:
        resolved_base = base_url or _OPENCODE_GO_BASE_URL
        resolved_model = model or os.getenv("NEXUS_LLM_MODEL") or _OPENCODE_GO_DEFAULT_MODEL
    else:
        resolved_base = base_url or os.getenv("NEXUS_LLM_BASE_URL") or _OPENCODE_GO_BASE_URL
        resolved_model = model or os.getenv("NEXUS_LLM_MODEL") or _OPENCODE_GO_DEFAULT_MODEL

    session_id = os.getenv("NEXUS_LLM_SESSION_ID") or (
        _PROCESS_SESSION_ID if "opencode.ai" in resolved_base else None
    )
    return OpenAICompatProvider(
        model=resolved_model,
        api_key=key,
        base_url=resolved_base,
        session_id=session_id,
        user_agent=os.getenv("NEXUS_LLM_USER_AGENT") or "nexus-core/0.1",
    )
