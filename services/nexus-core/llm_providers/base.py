"""Contrato interno provider-agnostic do LLM.

Objetivo: o resto do Nexus (chat_service, risk, plugins) nunca deve conhecer
`google.genai` nem OpenAI-compatible. Ele consome apenas `LLMResponse` /
`ToolCall` definidos aqui.

Este módulo é a fronteira que a spike quer provar: os adapters Gemini e
OpenAI-compatible produzem a MESMA estrutura, então o fluxo
`chat_service -> llm -> risk/plugin` fica idêntico independente do provider.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Literal


@dataclass
class ToolCall:
    """Uma tool call já normalizada (nomes/args independentes do provider).

    ``id`` liga a chamada ao resultado devolvido no turno seguinte do laço
    (mensagem ``role: 'tool'``); providers sem id recebem um gerado pelo Nexus.
    """
    name: str
    args: dict[str, Any] = field(default_factory=dict)
    id: str | None = None


@dataclass
class LLMResponse:
    """Resposta normalizada de uma chamada não-streaming ou do fim de um stream."""
    text: str | None
    tool_calls: list[ToolCall] = field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0
    model: str = ""
    provider: str = ""
    finish_reason: str | None = None
    # Metadata de uso crua do provider (ex: usage_metadata do Gemini) para a
    # telemetria preservar contadores finos (cached/thinking) quando existirem.
    raw_usage: Any = None
    # Raciocínio devolvido por modelos com "thinking" (ex.: DeepSeek). Dentro do
    # mesmo turno com tools, alguns exigem que ele volte junto da chamada.
    reasoning: str | None = None

    @property
    def has_tool_calls(self) -> bool:
        return bool(self.tool_calls)


# Eventos emitidos por `stream`. Mantém paridade com o que o
# `stream_llm_response` atual já entrega ao chat_service.
StreamEvent = dict[str, Any]
# {"type": "text", "content": str}
# {"type": "reasoning", "content": str}  (só providers com raciocínio visível; quem não usa ignora)
# {"type": "complete", "response": LLMResponse}


@dataclass
class ToolSpec:
    """Tool no formato Gemini (o formato histórico dos plugins do Nexus).

    Os plugins já expõem `parameters` com tipos MAIÚSCULOS ("OBJECT",
    "STRING", ...). Guardamos esse formato como canônico porque não exige
    tocar em nenhum plugin; cada adapter converte na borda.
    """
    name: str
    description: str
    parameters: dict[str, Any]

    @classmethod
    def from_schema_dict(cls, schema: dict[str, Any]) -> "ToolSpec":
        return cls(
            name=schema["name"],
            description=schema.get("description", ""),
            parameters=schema.get("parameters") or {},
        )


class LLMProviderError(RuntimeError):
    """Erro normalizado de provider (rede, auth, rate limit, resposta inválida)."""


class LLMProvider:
    """Interface base. Adapters concretos: GeminiProvider, OpenAICompatProvider."""

    name: str = "unknown"

    def model_label(self) -> str:
        raise NotImplementedError

    async def generate(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[ToolSpec] | None = None,
        temperature: float = 0.3,
        tool_choice: Literal["auto", "none", "required"] = "auto",
        model: str | None = None,
    ) -> LLMResponse:
        """Chamada única. `messages` usa o formato Nexus:

        - ``{"role": "user" | "model", "content": str}``;
        - fala do modelo com chamadas: ``{"role": "model", "content": str,
          "tool_calls": [{"id", "name", "args"}], "reasoning": str | None}``;
        - resultado de uma chamada: ``{"role": "tool", "tool_call_id", "name",
          "content": str}``.
        """
        raise NotImplementedError

    async def stream(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[ToolSpec] | None = None,
        temperature: float = 0.3,
        tool_choice: Literal["auto", "none", "required"] = "auto",
        model: str | None = None,
    ) -> AsyncIterator[StreamEvent]:
        """Versão streaming. Emite eventos 'text' e, ao final, 'complete'."""
        raise NotImplementedError
        yield  # pragma: no cover  (torna a função um async generator para mypy/typing)
