"""Camada provider-agnostic de LLM do Nexus (spike).

Uso previsto no `llm.py` (não feito nesta spike):

    from llm_providers import get_provider, ToolSpec
    provider = get_provider()
    resp = await provider.generate(system=prompt, messages=history, tools=specs)
    # resp.text / resp.tool_calls -> mesmo shape que o llm.py já monta hoje.
"""
from .base import (
    LLMProvider,
    LLMProviderError,
    LLMResponse,
    StreamEvent,
    ToolCall,
    ToolSpec,
)
from .config import get_provider, normalize_provider_name, resolve_api_key
from .gemini import GeminiProvider
from .openai_compat import OpenAICompatProvider
from .schema import gemini_schema_to_json_schema, to_openai_tools

__all__ = [
    "LLMProvider",
    "LLMProviderError",
    "LLMResponse",
    "StreamEvent",
    "ToolCall",
    "ToolSpec",
    "GeminiProvider",
    "OpenAICompatProvider",
    "get_provider",
    "normalize_provider_name",
    "resolve_api_key",
    "gemini_schema_to_json_schema",
    "to_openai_tools",
]
