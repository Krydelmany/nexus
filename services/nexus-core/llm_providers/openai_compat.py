"""Adapter OpenAI-compatible (httpx puro, sem adicionar dependência).

Funciona com OpenCode Go/Zen e qualquer gateway que fale o formato
`/v1/chat/completions` da OpenAI. Não usa o SDK `openai` — o repo já tem
`httpx`, e assim a spike não adiciona dependência nova (regra do AGENTS.md).
"""
from __future__ import annotations

import json
from typing import Any, AsyncIterator

import httpx

from .base import LLMProvider, LLMProviderError, LLMResponse, StreamEvent, ToolCall, ToolSpec
from .schema import to_openai_tools

_DEFAULT_BASE_URL = "https://opencode.ai/zen/go/v1"
_DEFAULT_TIMEOUT = 90.0


def _normalize_messages(system: str, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Nexus usa role 'model'; OpenAI usa 'assistant'. Chamadas e resultados de
    tools seguem o formato nativo (``tool_calls`` + ``role: tool``)."""
    out: list[dict[str, Any]] = []
    if system:
        out.append({"role": "system", "content": system})
    for msg in messages:
        role = msg.get("role", "user")
        if role == "tool":
            out.append({
                "role": "tool",
                "tool_call_id": msg.get("tool_call_id") or "",
                "content": msg.get("content", ""),
            })
            continue
        if role == "model":
            role = "assistant"
        entry: dict[str, Any] = {"role": role, "content": msg.get("content", "")}
        if role == "assistant" and msg.get("tool_calls"):
            entry["content"] = msg.get("content") or None
            entry["tool_calls"] = [
                {
                    "id": call.get("id") or "",
                    "type": "function",
                    "function": {
                        "name": call.get("name", ""),
                        "arguments": json.dumps(call.get("args") or {}, ensure_ascii=False),
                    },
                }
                for call in msg["tool_calls"]
            ]
            # Modelos com "thinking" (DeepSeek) pedem o raciocínio de volta dentro
            # do mesmo turno com tools; sem tools ele não deve ser reenviado.
            if msg.get("reasoning"):
                entry["reasoning_content"] = msg["reasoning"]
        out.append(entry)
    return out


def _endpoint(base_url: str) -> str:
    url = (base_url or _DEFAULT_BASE_URL).rstrip("/")
    if not url.endswith("/chat/completions"):
        url = f"{url}/chat/completions"
    return url


class OpenAICompatProvider(LLMProvider):
    """Provider para qualquer endpoint OpenAI-compatible."""

    name = "openai_compatible"

    def __init__(
        self,
        *,
        model: str,
        api_key: str,
        base_url: str = _DEFAULT_BASE_URL,
        timeout: float = _DEFAULT_TIMEOUT,
        session_id: str | None = None,
        user_agent: str = "nexus-core/0.1",
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.model = model
        self.api_key = api_key
        self.base_url = base_url
        self.timeout = timeout
        self.session_id = session_id
        self.user_agent = user_agent
        self._client = client
        self._owns_client = client is None

    def model_label(self) -> str:
        return self.model

    def _headers(self) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "User-Agent": self.user_agent,
        }
        # OpenCode Go pede um session id estável para roteamento/cache.
        if self.session_id:
            headers["x-opencode-session"] = self.session_id
        return headers

    def _client_or_raise(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self.timeout)
        return self._client

    async def aclose(self) -> None:
        if self._client is not None and self._owns_client:
            await self._client.aclose()
            self._client = None

    def _payload(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[ToolSpec] | None,
        temperature: float,
        tool_choice: str,
        stream: bool,
        model: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": model or self.model,
            "messages": _normalize_messages(system, messages),
            "temperature": temperature,
        }
        if tools:
            payload["tools"] = to_openai_tools(tools)
            payload["tool_choice"] = tool_choice
        if stream:
            payload["stream"] = True
            payload["stream_options"] = {"include_usage": True}
        return payload

    @staticmethod
    def _raise_for_status(response: httpx.Response) -> None:
        if response.is_success:
            return
        detail = response.text[:500] if response.text else ""
        raise LLMProviderError(
            f"HTTP {response.status_code} do provider OpenAI-compatible: {detail}"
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
        client = self._client_or_raise()
        payload = self._payload(
            system=system, messages=messages, tools=tools,
            temperature=temperature, tool_choice=tool_choice, stream=False,
            model=model,
        )
        try:
            response = await client.post(
                _endpoint(self.base_url), json=payload, headers=self._headers()
            )
        except httpx.HTTPError as exc:
            raise LLMProviderError(f"falha de rede: {exc}") from exc

        self._raise_for_status(response)
        try:
            data = response.json()
        except ValueError as exc:
            raise LLMProviderError("resposta não-JSON do provider") from exc

        return self._parse_completion(data)

    def _parse_completion(self, data: dict[str, Any]) -> LLMResponse:
        choices = data.get("choices") or []
        if not choices:
            raise LLMProviderError("resposta sem 'choices'")
        message = choices[0].get("message") or {}
        tool_calls = [
            ToolCall(
                name=call["function"]["name"],
                args=self._parse_args(call["function"].get("arguments")),
                id=call.get("id") or None,
            )
            for call in (message.get("tool_calls") or [])
        ]
        usage = data.get("usage") or {}
        return LLMResponse(
            text=message.get("content") or None,
            tool_calls=tool_calls,
            tokens_in=usage.get("prompt_tokens", 0) or 0,
            tokens_out=usage.get("completion_tokens", 0) or 0,
            model=data.get("model") or self.model,
            provider=self.name,
            finish_reason=choices[0].get("finish_reason"),
            raw_usage=usage or None,
            reasoning=message.get("reasoning_content") or None,
        )

    @staticmethod
    def _parse_args(raw: Any) -> dict[str, Any]:
        if not raw:
            return {}
        if isinstance(raw, dict):
            return raw
        try:
            parsed = json.loads(raw)
        except (ValueError, TypeError):
            return {}
        return parsed if isinstance(parsed, dict) else {}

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
        client = self._client_or_raise()
        payload = self._payload(
            system=system, messages=messages, tools=tools,
            temperature=temperature, tool_choice=tool_choice, stream=True,
            model=model,
        )
        text_parts: list[str] = []
        reasoning_parts: list[str] = []
        tool_acc: dict[int, dict[str, Any]] = {}
        tokens_in = tokens_out = 0
        model_used = model or self.model
        finish_reason: str | None = None
        raw_usage: Any = None

        try:
            async with client.stream(
                "POST", _endpoint(self.base_url), json=payload, headers=self._headers()
            ) as response:
                if not response.is_success:
                    body = (await response.aread()).decode("utf-8", "replace")[:500]
                    raise LLMProviderError(
                        f"HTTP {response.status_code} do provider OpenAI-compatible: {body}"
                    )
                async for line in response.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    chunk_raw = line[len("data:"):].strip()
                    if chunk_raw == "[DONE]":
                        break
                    try:
                        chunk = json.loads(chunk_raw)
                    except ValueError:
                        continue
                    model_used = chunk.get("model") or model_used
                    usage = chunk.get("usage")
                    if usage:
                        tokens_in = usage.get("prompt_tokens", tokens_in) or tokens_in
                        tokens_out = usage.get("completion_tokens", tokens_out) or tokens_out
                        raw_usage = usage
                    for choice in chunk.get("choices") or []:
                        if choice.get("finish_reason"):
                            finish_reason = choice["finish_reason"]
                        delta = choice.get("delta") or {}
                        if delta.get("reasoning_content"):
                            reasoning_parts.append(delta["reasoning_content"])
                            # Sinal de vida: modelos que "pensam" (DeepSeek) passam
                            # minutos aqui antes do primeiro texto.
                            yield {"type": "reasoning", "content": delta["reasoning_content"]}
                        content = delta.get("content")
                        if content:
                            text_parts.append(content)
                            yield {"type": "text", "content": content}
                        for call in delta.get("tool_calls") or []:
                            self._accumulate_tool_call(tool_acc, call)
        except httpx.HTTPError as exc:
            raise LLMProviderError(f"falha de rede no stream: {exc}") from exc

        tool_calls: list[ToolCall] = []
        for index in sorted(tool_acc):
            entry = tool_acc[index]
            if entry.get("name"):
                tool_calls.append(ToolCall(
                    name=entry["name"],
                    args=self._parse_args(entry["arguments"]),
                    id=entry.get("id") or None,
                ))

        yield {
            "type": "complete",
            "response": LLMResponse(
                text="".join(text_parts) or None,
                tool_calls=tool_calls,
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                model=model_used,
                provider=self.name,
                finish_reason=finish_reason,
                raw_usage=raw_usage,
                reasoning="".join(reasoning_parts) or None,
            ),
        }

    @staticmethod
    def _accumulate_tool_call(acc: dict[int, dict[str, Any]], call: dict[str, Any]) -> None:
        """OpenAI streama a tool call em deltas: nome no 1º, args fragmentados."""
        index = call.get("index", 0)
        entry = acc.setdefault(index, {"name": "", "arguments": "", "id": ""})
        if call.get("id"):
            entry["id"] = call["id"]
        function = call.get("function") or {}
        if function.get("name"):
            entry["name"] = function["name"]
        if function.get("arguments"):
            entry["arguments"] += function["arguments"]
