"""Adapter Gemini — encapsula o SDK `google-genai`.

É basicamente o comportamento que hoje está embutido em `llm.py`, mas atrás do
contrato `LLMResponse`. O resto do Nexus deixa de importar `google.genai`.

Os schemas dos plugins JÁ estão no formato Gemini (`parameters` com tipos
maiúsculos), então aqui não há conversão — passamos direto.
"""
from __future__ import annotations

import json
from typing import Any, AsyncIterator

from .base import LLMProvider, LLMProviderError, LLMResponse, StreamEvent, ToolCall, ToolSpec

_DEFAULT_MODEL = "gemini-3.6-flash"


def _text_turn(msg: dict[str, Any]) -> tuple[str, str]:
    """Converte um turno Nexus em (role, texto) para o Gemini.

    Chamadas e resultados de tools do laço viram texto marcado: o Gemini 3 exige
    a assinatura de pensamento original para reenviar function_call nativas, e o
    turno pode ter trocado de provider no meio (failover). Texto funciona sempre.
    """
    role = msg.get("role", "user")
    content = msg.get("content") or ""
    if role == "tool":
        return "user", (
            f"[Resultado automático do Nexus para {msg.get('name') or 'a ação'} — "
            f"não é fala da pessoa]\n{content}"
        )
    if role == "model" and msg.get("tool_calls"):
        calls = "; ".join(
            f"{call.get('name')}({json.dumps(call.get('args') or {}, ensure_ascii=False)})"
            for call in msg["tool_calls"]
        )
        return "model", f"{content}\n[Ações chamadas: {calls}]".strip()
    return role, content


class GeminiProvider(LLMProvider):
    name = "gemini"

    def __init__(
        self,
        *,
        api_key: str,
        model: str = _DEFAULT_MODEL,
        client: Any | None = None,
    ) -> None:
        if client is None:
            from google import genai  # import local: só quem usa Gemini paga o custo

            client = genai.Client(api_key=api_key)
        self._client = client
        self.api_key = api_key
        self.model = model

    def model_label(self) -> str:
        return self.model

    def _build_config(
        self,
        system: str,
        tools: list[ToolSpec] | None,
        temperature: float,
        tool_choice: str,
    ) -> Any:
        from google.genai import types

        config_kwargs: dict[str, Any] = {
            "system_instruction": system,
            "temperature": temperature,
        }
        if tools:
            declarations = [
                {"name": t.name, "description": t.description, "parameters": t.parameters}
                for t in tools
            ]
            config_kwargs["tools"] = [types.Tool(function_declarations=declarations)]
            mode = {"auto": "AUTO", "none": "NONE", "required": "ANY"}.get(tool_choice, "AUTO")
            config_kwargs["tool_config"] = types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(mode=mode)
            )
        return types.GenerateContentConfig(**config_kwargs)

    @staticmethod
    def _contents(messages: list[dict[str, Any]]) -> list[Any]:
        from google.genai import types

        return [
            types.Content(role=role, parts=[types.Part.from_text(text=text)])
            for role, text in (_text_turn(msg) for msg in messages)
        ]

    @staticmethod
    def _to_response(response: Any, provider: str, fallback_model: str) -> LLMResponse:
        usage = getattr(response, "usage_metadata", None)
        tool_calls = [
            ToolCall(name=fc.name, args=dict(fc.args) if fc.args else {})
            for fc in (getattr(response, "function_calls", None) or [])
        ]
        candidates = getattr(response, "candidates", None) or []
        finish_reason = str(candidates[0].finish_reason) if candidates else None
        return LLMResponse(
            text=getattr(response, "text", None) or None,
            tool_calls=tool_calls,
            tokens_in=getattr(usage, "prompt_token_count", 0) or 0,
            tokens_out=getattr(usage, "candidates_token_count", 0) or 0,
            model=fallback_model,
            provider=provider,
            finish_reason=finish_reason,
            raw_usage=usage,
        )

    async def generate(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[ToolSpec] | None = None,
        temperature: float = 0.3,
        tool_choice: str = "auto",
        model: str | None = None,
    ) -> LLMResponse:
        config = self._build_config(system, tools, temperature, tool_choice)
        try:
            response = await self._client.aio.models.generate_content(
                model=model or self.model,
                contents=self._contents(messages),
                config=config,
            )
        except Exception as exc:  # SDK levanta tipos variados
            raise LLMProviderError(f"Gemini falhou: {type(exc).__name__}: {exc}") from exc
        return self._to_response(response, self.name, model or self.model)

    async def stream(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[ToolSpec] | None = None,
        temperature: float = 0.3,
        tool_choice: str = "auto",
        model: str | None = None,
    ) -> AsyncIterator[StreamEvent]:
        config = self._build_config(system, tools, temperature, tool_choice)
        text_parts: list[str] = []
        tool_calls: list[ToolCall] = []
        tokens_in = tokens_out = 0
        raw_usage: Any = None

        try:
            stream = await self._client.aio.models.generate_content_stream(
                model=model or self.model,
                contents=self._contents(messages),
                config=config,
            )
            async for chunk in stream:
                usage = getattr(chunk, "usage_metadata", None)
                if usage:
                    tokens_in = getattr(usage, "prompt_token_count", 0) or tokens_in
                    tokens_out = getattr(usage, "candidates_token_count", 0) or tokens_out
                    raw_usage = usage
                for candidate in getattr(chunk, "candidates", None) or []:
                    content = getattr(candidate, "content", None)
                    for part in getattr(content, "parts", None) or []:
                        text = getattr(part, "text", None)
                        fc = getattr(part, "function_call", None)
                        if fc and getattr(fc, "name", None):
                            call = ToolCall(name=fc.name, args=dict(fc.args) if fc.args else {})
                            if call not in tool_calls:
                                tool_calls.append(call)
                        elif text:
                            text_parts.append(text)
                            yield {"type": "text", "content": text}
        except Exception as exc:
            raise LLMProviderError(f"Gemini stream falhou: {type(exc).__name__}: {exc}") from exc

        yield {
            "type": "complete",
            "response": LLMResponse(
                text="".join(text_parts) or None,
                tool_calls=tool_calls,
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                model=model or self.model,
                provider=self.name,
                raw_usage=raw_usage,
            ),
        }
