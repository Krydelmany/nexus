"""Testes determinísticos da spike de provider-agnostic LLM.

Não fazem chamada de rede real: usam `httpx.MockTransport`. O objetivo é provar
o contrato (normalização de tool calls, conversão de schema e streaming), que é
exatamente o ponto frágil da troca de provider.
"""
import asyncio
import json

import httpx
import pytest

from llm_providers import (
    GeminiProvider,
    LLMResponse,
    OpenAICompatProvider,
    ToolSpec,
    gemini_schema_to_json_schema,
    get_provider,
    normalize_provider_name,
    resolve_api_key,
    to_openai_tools,
)
from llm_providers.openai_compat import _endpoint


def _run(coro):
    return asyncio.run(coro)


GEMINI_STYLE_TOOLS = [
    {
        "name": "timer_create",
        "description": "Cria um timer",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "duration": {"type": "INTEGER", "description": "segundos"},
                "label": {"type": "STRING", "nullable": True},
                "tags": {"type": "ARRAY", "items": {"type": "STRING"}},
            },
            "required": ["duration"],
        },
    }
]


# ---------------------------------------------------------------------------
# schema.py
# ---------------------------------------------------------------------------

def test_schema_conversion_lowercases_types_recursively():
    converted = gemini_schema_to_json_schema(GEMINI_STYLE_TOOLS[0]["parameters"])
    assert converted["type"] == "object"
    assert converted["properties"]["duration"]["type"] == "integer"
    assert converted["properties"]["tags"]["type"] == "array"
    assert converted["properties"]["tags"]["items"]["type"] == "string"
    assert converted["required"] == ["duration"]


def test_schema_conversion_maps_nullable_to_type_union():
    converted = gemini_schema_to_json_schema({"type": "STRING", "nullable": True})
    assert converted["type"] == ["string", "null"]


def test_schema_conversion_is_idempotent():
    once = gemini_schema_to_json_schema(GEMINI_STYLE_TOOLS[0]["parameters"])
    twice = gemini_schema_to_json_schema(once)
    assert once == twice


def test_to_openai_tools_wraps_in_function_envelope():
    wrapped = to_openai_tools([ToolSpec.from_schema_dict(GEMINI_STYLE_TOOLS[0])])
    assert wrapped[0]["type"] == "function"
    assert wrapped[0]["function"]["name"] == "timer_create"
    assert wrapped[0]["function"]["parameters"]["type"] == "object"


# ---------------------------------------------------------------------------
# openai_compat.py
# ---------------------------------------------------------------------------

def _provider_with(handler) -> OpenAICompatProvider:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return OpenAICompatProvider(
        model="deepseek-v4.1-flash",
        api_key="test-key",
        base_url="https://opencode.ai/zen/go/v1",
        client=client,
    )


def test_endpoint_join_builds_chat_completions_path():
    assert _endpoint("https://opencode.ai/zen/go/v1") == "https://opencode.ai/zen/go/v1/chat/completions"
    assert _endpoint("https://x/v1/chat/completions") == "https://x/v1/chat/completions"


def test_generate_normalizes_tool_call_and_schema():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        captured["headers"] = dict(request.headers)
        return httpx.Response(200, json={
            "model": "deepseek-v4.1-flash",
            "choices": [{
                "finish_reason": "tool_calls",
                "message": {
                    "content": None,
                    "tool_calls": [{
                        "id": "call_1",
                        "type": "function",
                        "function": {"name": "timer_create", "arguments": "{\"duration\": 300}"},
                    }],
                },
            }],
            "usage": {"prompt_tokens": 1200, "completion_tokens": 42},
        })

    provider = _provider_with(handler)
    response = _run(provider.generate(
        system="sys",
        messages=[{"role": "user", "content": "cria um timer"}],
        tools=[ToolSpec.from_schema_dict(GEMINI_STYLE_TOOLS[0])],
    ))

    # schema enviado em JSON Schema (minúsculo)
    sent_params = captured["body"]["tools"][0]["function"]["parameters"]
    assert sent_params["type"] == "object"
    assert captured["body"]["tool_choice"] == "auto"
    assert captured["headers"]["authorization"] == "Bearer test-key"

    assert response.tool_calls[0].name == "timer_create"
    assert response.tool_calls[0].args == {"duration": 300}
    assert response.tokens_in == 1200
    assert response.tokens_out == 42
    assert response.provider == "openai_compatible"
    assert response.text is None


def test_generate_maps_model_role_to_assistant():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json={
            "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
            "usage": {},
        })

    provider = _provider_with(handler)
    _run(provider.generate(
        system="sys",
        messages=[
            {"role": "user", "content": "oi"},
            {"role": "model", "content": "olá"},
        ],
    ))

    roles = [m["role"] for m in captured["body"]["messages"]]
    assert roles == ["system", "user", "assistant"]


def test_stream_accumulates_text_and_fragmented_tool_args():
    sse = "\n".join([
        'data: {"model":"deepseek-v4.1-flash","choices":[{"delta":{"content":"Pensando"}}]}',
        'data: {"model":"deepseek-v4.1-flash","choices":[{"delta":{"content":"..."}}]}',
        'data: {"model":"deepseek-v4.1-flash","choices":[{"delta":{"tool_calls":[{"index":0,"function":{"name":"timer_create","arguments":"{\\"dur"}}]}}]}',
        'data: {"model":"deepseek-v4.1-flash","choices":[{"delta":{"tool_calls":[{"index":0,"function":{"arguments":"ation\\": 300}"}}]},"finish_reason":"tool_calls"}]}',
        'data: {"model":"deepseek-v4.1-flash","choices":[],"usage":{"prompt_tokens":900,"completion_tokens":30}}',
        "data: [DONE]",
        "",
    ])

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, content=sse.encode("utf-8"),
            headers={"content-type": "text/event-stream"},
        )

    provider = _provider_with(handler)

    async def collect():
        return [event async for event in provider.stream(
            system="sys",
            messages=[{"role": "user", "content": "cria um timer"}],
            tools=[ToolSpec.from_schema_dict(GEMINI_STYLE_TOOLS[0])],
        )]

    events = _run(collect())
    text = "".join(e["content"] for e in events if e["type"] == "text")
    assert text == "Pensando..."
    complete = next(e["response"] for e in events if e["type"] == "complete")
    assert complete.tool_calls[0].name == "timer_create"
    assert complete.tool_calls[0].args == {"duration": 300}
    assert complete.tokens_in == 900
    assert complete.tokens_out == 30


def test_stream_reports_reasoning_before_the_text():
    # DeepSeek "pensa" antes de escrever: o raciocínio vira evento próprio (sinal de
    # vida para os prazos e para o andamento na tela), e o texto continua só o texto.
    sse = "\n".join([
        'data: {"choices":[{"delta":{"reasoning_content":"Vou usar verde"}}]}',
        'data: {"choices":[{"delta":{"reasoning_content":" e marrom."}}]}',
        'data: {"choices":[{"delta":{"content":"<div>grama</div>"}}]}',
        "data: [DONE]",
        "",
    ])

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=sse.encode("utf-8"), headers={"content-type": "text/event-stream"})

    provider = _provider_with(handler)

    async def collect():
        return [event async for event in provider.stream(system="sys", messages=[{"role": "user", "content": "skin"}])]

    events = _run(collect())

    assert [e["type"] for e in events] == ["reasoning", "reasoning", "text", "complete"]
    complete = events[-1]["response"]
    assert complete.text == "<div>grama</div>"
    assert complete.reasoning == "Vou usar verde e marrom."


def test_stream_raises_normalized_error_on_http_failure():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "bad key"}})

    provider = _provider_with(handler)
    from llm_providers import LLMProviderError

    async def collect():
        return [event async for event in provider.stream(
            system="sys", messages=[{"role": "user", "content": "oi"}],
        )]

    with pytest.raises(LLMProviderError):
        _run(collect())


# ---------------------------------------------------------------------------
# gemini.py — paridade de contrato usando um cliente falso (sem rede)
# ---------------------------------------------------------------------------

def _fake_gemini_client(*, response=None, chunks=None):
    from types import SimpleNamespace

    async def generate_content(**kwargs):
        return response

    async def generate_content_stream(**kwargs):
        # O SDK google-genai devolve um AsyncIterator ao ser aguardado
        # (llm.py já faz `await ...generate_content_stream(...)`).
        async def _iterator():
            for chunk in (chunks or []):
                yield chunk
        return _iterator()

    models = SimpleNamespace(
        generate_content=generate_content,
        generate_content_stream=generate_content_stream,
    )
    return SimpleNamespace(aio=SimpleNamespace(models=models))


def test_gemini_generate_produces_same_contract_as_openai_compat():
    from types import SimpleNamespace

    response = SimpleNamespace(
        usage_metadata=SimpleNamespace(prompt_token_count=1000, candidates_token_count=12),
        text=None,
        function_calls=[SimpleNamespace(name="timer_create", args={"duration": 300})],
    )
    provider = GeminiProvider(api_key="k", model="gemini-3.6-flash",
                              client=_fake_gemini_client(response=response))
    result = _run(provider.generate(
        system="sys",
        messages=[{"role": "user", "content": "cria um timer"}],
        tools=[ToolSpec.from_schema_dict(GEMINI_STYLE_TOOLS[0])],
    ))
    assert result.provider == "gemini"
    assert result.tool_calls[0].name == "timer_create"
    assert result.tool_calls[0].args == {"duration": 300}
    assert (result.tokens_in, result.tokens_out) == (1000, 12)


def test_gemini_stream_emits_text_then_complete_with_tool_calls():
    from types import SimpleNamespace

    def part(text=None, fc=None):
        return SimpleNamespace(text=text, function_call=fc)

    chunks = [
        SimpleNamespace(
            candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part(text="Ok, ")]))],
            usage_metadata=None,
        ),
        SimpleNamespace(
            candidates=[SimpleNamespace(content=SimpleNamespace(parts=[
                part(fc=SimpleNamespace(name="timer_create", args={"duration": 300})),
            ]))],
            usage_metadata=SimpleNamespace(prompt_token_count=800, candidates_token_count=20),
        ),
    ]
    provider = GeminiProvider(api_key="k", model="gemini-3.6-flash",
                              client=_fake_gemini_client(chunks=chunks))

    async def collect():
        return [event async for event in provider.stream(
            system="sys", messages=[{"role": "user", "content": "cria um timer"}],
        )]

    events = _run(collect())
    assert "".join(e["content"] for e in events if e["type"] == "text") == "Ok, "
    final = next(e["response"] for e in events if e["type"] == "complete")
    assert final.tool_calls[0].name == "timer_create"
    assert final.tokens_in == 800


# ---------------------------------------------------------------------------
# config.py
# ---------------------------------------------------------------------------

def test_normalize_provider_name_aliases():
    assert normalize_provider_name("opencode_go") == "opencode_go"
    assert normalize_provider_name("zen") == "opencode_go"
    assert normalize_provider_name("deepseek") == "openai_compatible"
    assert normalize_provider_name(None) == "gemini"
    assert normalize_provider_name("lixo") == "gemini"


def test_get_provider_openai_compat_from_env(monkeypatch):
    monkeypatch.setenv("NEXUS_LLM_API_KEY", "k")
    monkeypatch.setenv("NEXUS_LLM_SESSION_ID", "sess-123")
    provider = get_provider("opencode_go")
    assert isinstance(provider, OpenAICompatProvider)
    assert provider.base_url == "https://opencode.ai/zen/go/v1"
    assert provider.session_id == "sess-123"
    assert provider._headers()["x-opencode-session"] == "sess-123"


def test_get_provider_openai_compat_defaults_session_for_opencode_go(monkeypatch):
    monkeypatch.setenv("NEXUS_LLM_API_KEY", "k")
    monkeypatch.delenv("NEXUS_LLM_SESSION_ID", raising=False)
    provider = get_provider("opencode_go")
    assert isinstance(provider, OpenAICompatProvider)
    assert provider.session_id  # Go recusa requisição sem x-opencode-session
    assert provider._headers()["x-opencode-session"] == provider.session_id


def test_get_provider_requires_key_for_openai_compat(monkeypatch):
    for var in ("NEXUS_LLM_API_KEY", "OPENCODE_GO_API_KEY", "OPENCODE_ZEN_API_KEY", "ZEN_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    with pytest.raises(RuntimeError):
        get_provider("opencode_go")


def test_get_provider_gemini_uses_gemini_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "g-key")
    provider = get_provider("gemini")
    assert isinstance(provider, GeminiProvider)
    assert provider.model == "gemini-3.8-flash"
    assert resolve_api_key("gemini") == "g-key"


# ---------------------------------------------------------------------------
# llm — seleção de provider em runtime (tela de Configurações)
# ---------------------------------------------------------------------------

def test_list_selectable_providers_reports_availability(monkeypatch):
    import llm

    monkeypatch.setattr(llm, "GEMINI_API_KEY", "g")
    for var in ("OPENCODE_GO_API_KEY", "OPENCODE_ZEN_API_KEY", "ZEN_API_KEY"):
        monkeypatch.delenv(var, raising=False)

    providers = {item["id"]: item for item in llm.list_selectable_providers()}
    assert providers["gemini"]["available"] is True
    assert providers["opencode_go"]["available"] is False
    assert providers["opencode_go"]["default_model"] == "deepseek-v4.1-flash"


def test_set_active_provider_requires_key(monkeypatch):
    import llm

    for var in ("OPENCODE_GO_API_KEY", "OPENCODE_ZEN_API_KEY", "ZEN_API_KEY", "NEXUS_LLM_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    assert llm.set_active_provider("opencode_go") is False


def test_set_active_provider_rejects_unknown(monkeypatch):
    import llm

    assert llm.set_active_provider("nonsense") is False


def test_set_active_provider_switches_provider_and_resets_model(monkeypatch):
    import llm

    monkeypatch.setenv("OPENCODE_GO_API_KEY", "k")
    monkeypatch.setattr(llm, "_PROVIDER_NAME", "gemini")
    monkeypatch.setattr(llm, "_provider", None)
    monkeypatch.setattr(llm, "_current_model", "gemini-3.6-flash")

    assert llm.set_active_provider("opencode_go") is True
    assert llm.get_active_provider_name() == "opencode_go"
    assert llm.get_current_model() == "deepseek-v4.1-flash"
    assert "deepseek-v4.1-flash" in llm.get_available_models()


# ---------------------------------------------------------------------------
# Persistência da escolha (sobrevive a reinício do Core)
# ---------------------------------------------------------------------------

def test_settings_store_round_trip(tmp_path, monkeypatch):
    import llm_settings_store as store

    monkeypatch.setattr(store, "_SETTINGS_FILE", str(tmp_path / "llm_settings.json"))
    assert store.load_settings() == {}

    assert store.save_settings("opencode_go", "glm-5.3-flash") is True
    assert store.load_settings() == {"provider": "opencode_go", "model": "glm-5.3-flash"}


def test_settings_store_ignores_corrupt_file(tmp_path, monkeypatch):
    import llm_settings_store as store

    path = tmp_path / "llm_settings.json"
    path.write_text("{ not json", encoding="utf-8")
    monkeypatch.setattr(store, "_SETTINGS_FILE", str(path))
    assert store.load_settings() == {}


def test_set_current_model_persists_selection(monkeypatch):
    import llm

    saved = {}
    monkeypatch.setattr(llm, "_PERSIST_ENABLED", True)
    monkeypatch.setattr(llm, "save_settings", lambda provider, model: saved.update(
        provider=provider, model=model,
    ) or True)
    monkeypatch.setattr(llm, "_PROVIDER_NAME", "gemini")

    assert llm.set_current_model("gemini-3.8-flash") is True
    assert saved == {"provider": "gemini", "model": "gemini-3.8-flash"}


def test_set_active_provider_persists_selection(monkeypatch):
    import llm

    monkeypatch.setenv("OPENCODE_GO_API_KEY", "k")
    saved = {}
    monkeypatch.setattr(llm, "_PERSIST_ENABLED", True)
    monkeypatch.setattr(llm, "save_settings", lambda provider, model: saved.update(
        provider=provider, model=model,
    ) or True)
    monkeypatch.setattr(llm, "_PROVIDER_NAME", "gemini")
    monkeypatch.setattr(llm, "_provider", None)
    monkeypatch.setattr(llm, "_current_model", "gemini-3.8-flash")

    assert llm.set_active_provider("opencode_go") is True
    assert saved == {"provider": "opencode_go", "model": "deepseek-v4.1-flash"}


def test_apply_persisted_settings_restores_provider_and_model(monkeypatch):
    import llm

    monkeypatch.setenv("OPENCODE_GO_API_KEY", "k")
    monkeypatch.setattr(llm, "load_settings", lambda: {
        "provider": "opencode_go", "model": "glm-5.3-flash",
    })
    monkeypatch.setattr(llm, "_PROVIDER_NAME", "gemini")
    monkeypatch.setattr(llm, "_provider", None)
    monkeypatch.setattr(llm, "_current_model", "gemini-3.8-flash")

    llm.apply_persisted_settings()

    assert llm.get_active_provider_name() == "opencode_go"
    assert llm.get_current_model() == "glm-5.3-flash"


def test_apply_persisted_settings_ignores_unavailable_provider(monkeypatch):
    import llm

    for var in ("OPENCODE_GO_API_KEY", "OPENCODE_ZEN_API_KEY", "ZEN_API_KEY", "NEXUS_LLM_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(llm, "load_settings", lambda: {"provider": "opencode_go"})
    monkeypatch.setattr(llm, "_PROVIDER_NAME", "gemini")
    monkeypatch.setattr(llm, "_provider", None)
    monkeypatch.setattr(llm, "_current_model", "gemini-3.8-flash")

    llm.apply_persisted_settings()

    assert llm.get_active_provider_name() == "gemini"
    assert llm.get_current_model() == "gemini-3.8-flash"


# ---------------------------------------------------------------------------
# llm._usage_from_response — telemetria normalizada entre providers
# ---------------------------------------------------------------------------

def test_usage_from_response_reads_gemini_object():
    import llm

    from types import SimpleNamespace

    raw = SimpleNamespace(
        prompt_token_count=10, candidates_token_count=5,
        cached_content_token_count=2, thoughts_token_count=1, total_token_count=16,
    )
    usage = llm._usage_from_response(LLMResponse(text='x', tokens_in=10, tokens_out=5, raw_usage=raw))
    assert usage['input_tokens'] == 10
    assert usage['output_tokens'] == 5
    assert usage['cached_input_tokens'] == 2
    assert usage['thinking_tokens'] == 1


def test_usage_from_response_reads_openai_dict():
    import llm

    response = LLMResponse(
        text='x', tokens_in=100, tokens_out=20,
        raw_usage={'prompt_tokens': 100, 'completion_tokens': 20, 'total_tokens': 120},
    )
    usage = llm._usage_from_response(response)
    assert usage['input_tokens'] == 100
    assert usage['output_tokens'] == 20
    assert usage['total_tokens'] == 120


def test_usage_from_response_normalizes_without_raw_metadata():
    import llm

    usage = llm._usage_from_response(LLMResponse(text='x', tokens_in=7, tokens_out=3))
    assert usage['input_tokens'] == 7
    assert usage['output_tokens'] == 3
    assert usage['total_tokens'] == 10


def test_llm_get_action_from_history_with_gemini_provider(monkeypatch):
    """Wiring completo do llm.py com o adapter Gemini real e cliente falso:
    valida ToolSpec -> function_declarations, normalização e telemetria sem rede."""
    import llm
    from types import SimpleNamespace

    captured = {}

    async def generate_content(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace(
            usage_metadata=SimpleNamespace(prompt_token_count=100, candidates_token_count=10),
            text=None,
            function_calls=[SimpleNamespace(name='timer_create', args={'duration': 300})],
            candidates=[SimpleNamespace(finish_reason='STOP')],
        )

    client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content)))
    provider = GeminiProvider(api_key='k', model='gemini-3.6-flash', client=client)

    schemas = [{
        'name': 'timer_create',
        'description': 'Cria um timer',
        'parameters': {'type': 'OBJECT', 'properties': {'duration': {'type': 'INTEGER'}},
                       'required': ['duration']},
    }]
    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: (schemas, {'timer_create': ('timer', 'create')}))
    monkeypatch.setattr(llm, '_provider', provider)
    monkeypatch.setattr(llm, '_current_model', 'gemini-3.6-flash')
    monkeypatch.setattr(llm, 'log_event', lambda *_a, **_k: None)

    result = _run(llm.get_action_from_history([{'role': 'user', 'content': 'cria um timer'}]))

    assert result['status'] == 'success'
    assert result['function_calls'] == [
        {'plugin': 'timer', 'action': 'create', 'args': {'duration': 300},
         'id': 'call_1', 'name': 'timer_create'},
    ]
    assert (result['tokens_in'], result['tokens_out']) == (100, 10)
    declarations = captured['config'].tools[0].function_declarations
    assert declarations[0].name == 'timer_create'
    assert captured['model'] == 'gemini-3.6-flash'
