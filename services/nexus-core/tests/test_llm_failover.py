"""Prazos, backoff, circuit breaker e failover do llm.py — tudo com providers falsos, sem rede."""
import asyncio
import json
import logging
from types import SimpleNamespace

import httpx
import pytest

import activity_log
from conversation import executor
import llm
from llm_health import provider_health
from llm_providers import GeminiProvider, LLMProviderError, LLMResponse, OpenAICompatProvider
from nexus_context import NexusContext


class FakeProvider:
    name = "fake"

    def __init__(self, generate_fn=None, stream_fn=None):
        self._generate = generate_fn
        self._stream = stream_fn
        self.calls = 0

    def model_label(self) -> str:
        return "fake"

    async def generate(self, **kwargs):
        self.calls += 1
        return await self._generate(**kwargs)

    async def stream(self, **kwargs):
        self.calls += 1
        async for event in self._stream(**kwargs):
            yield event


def _ok(text="ok", **kw) -> LLMResponse:
    return LLMResponse(text=text, model="m", provider="fake", tokens_in=1, tokens_out=1, **kw)


async def _hang(**_kwargs):
    await asyncio.Event().wait()  # nunca termina (não usa asyncio.sleep, que alguns testes trocam)
    yield  # pragma: no cover


@pytest.fixture(autouse=True)
def _setup(monkeypatch):
    monkeypatch.setattr(llm, "_PROVIDER_NAME", "gemini")
    monkeypatch.setattr(llm, "_current_model", "primary-model")
    monkeypatch.setattr(llm, "_FALLBACK_MODEL", "fallback-model")
    monkeypatch.setattr(llm, "_load_tool_schemas", lambda: ([], {}))
    monkeypatch.setattr(llm, "_provider_missing_key", lambda: False)
    monkeypatch.delenv("NEXUS_LLM_FALLBACK_PROVIDER", raising=False)
    monkeypatch.delenv("NEXUS_LLM_FALLBACK_PROVIDER_MODEL", raising=False)
    monkeypatch.delenv("NEXUS_HTML_MODEL", raising=False)
    events: list[tuple[str, dict]] = []
    monkeypatch.setattr(llm, "log_event", lambda event, **payload: events.append((event, payload)))

    delays: list[float] = []

    async def record_sleep(seconds):
        delays.append(seconds)

    monkeypatch.setattr(llm.asyncio, "sleep", record_sleep)
    return events, delays


@pytest.fixture
def events(_setup):
    return _setup[0]


@pytest.fixture
def delays(_setup):
    return _setup[1]


def _with_fallback(monkeypatch, provider: FakeProvider) -> FakeProvider:
    monkeypatch.setenv("NEXUS_LLM_FALLBACK_PROVIDER", "opencode_go")
    monkeypatch.setenv("NEXUS_LLM_FALLBACK_PROVIDER_MODEL", "fb-model")
    monkeypatch.setattr(llm, "get_fallback_provider", lambda: provider)
    return provider


def _run(coro):
    return asyncio.run(asyncio.wait_for(coro, timeout=10))


HISTORY = [{"role": "user", "content": "bom dia"}]


async def _collect(history=HISTORY):
    return [chunk async for chunk in llm.stream_llm_response(history)]


# ---------------------------------------------------------------------------
# Prazos do streaming
# ---------------------------------------------------------------------------

def test_deadlines_pass_events_through_and_close_the_source():
    closed = []

    async def source():
        try:
            yield 1
            yield 2
        finally:
            closed.append(True)

    async def go():
        return [e async for e in llm._with_stream_deadlines(source(), event_timeout=1, total_timeout=5)]

    assert _run(go()) == [1, 2]
    assert closed == [True]


def test_deadlines_time_out_when_the_first_event_never_arrives():
    async def go():
        async for _ in llm._with_stream_deadlines(_hang(), event_timeout=0.05, total_timeout=5):
            pass

    with pytest.raises(asyncio.TimeoutError):
        _run(go())


def test_deadlines_time_out_when_the_stream_stalls_midway():
    async def source():
        yield 1
        await asyncio.Event().wait()

    async def go():
        got = []
        async for event in llm._with_stream_deadlines(source(), event_timeout=0.05, total_timeout=5):
            got.append(event)
        return got

    with pytest.raises(asyncio.TimeoutError):
        _run(go())


def test_deadlines_cap_a_stream_that_never_ends_by_total_time():
    async def source():
        while True:  # cada evento chega rápido, mas o stream nunca termina
            try:
                await asyncio.wait_for(asyncio.Event().wait(), timeout=0.01)
            except asyncio.TimeoutError:
                pass
            yield 1

    async def go():
        async for _ in llm._with_stream_deadlines(source(), event_timeout=1, total_timeout=0.1):
            pass

    with pytest.raises(asyncio.TimeoutError):
        _run(go())


def test_stalled_stream_fails_fast_as_timeout_and_opens_the_model_fallback(monkeypatch):
    monkeypatch.setattr(llm, "_EVENT_TIMEOUT_S", 0.05)
    models: list[str] = []

    async def stream_fn(**kwargs):
        models.append(kwargs["model"])
        async for _ in _hang():
            yield _

    monkeypatch.setattr(llm, "_provider", FakeProvider(stream_fn=stream_fn))

    chunks = _run(_collect())

    assert models == ["primary-model", "fallback-model"]
    assert chunks[-1]["type"] == "error"
    assert chunks[-1]["error_reason"] == "TIMEOUT"
    assert chunks[-1]["provider_error"] is True


# ---------------------------------------------------------------------------
# Não-streaming: orçamento por turno e backoff
# ---------------------------------------------------------------------------

def test_backoff_doubles_between_provider_failures(monkeypatch, delays, events):
    async def generate_fn(**_kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(llm, "_provider", FakeProvider(generate_fn=generate_fn))

    result = _run(llm.get_action_from_history(HISTORY))

    assert result["status"] == "error"
    assert delays == [1.0, 2.0]
    assert [p["delay_s"] for e, p in events if e == "llm_retry"] == [1.0, 2.0]
    assert result["provider_error"] is True


def test_turn_budget_stops_retrying_a_provider_that_keeps_timing_out(monkeypatch):
    monkeypatch.setattr(llm, "_LLM_TIMEOUT", 0.3)
    monkeypatch.setattr(llm, "_TURN_BUDGET_S", 0.5)
    monkeypatch.setattr(llm, "_MIN_ATTEMPT_WINDOW_S", 0.01)
    provider = FakeProvider(generate_fn=lambda **_k: asyncio.Event().wait())
    monkeypatch.setattr(llm, "_provider", provider)

    result = _run(llm.get_action_from_history(HISTORY))

    assert provider.calls == 2  # sem orçamento seriam 3 tentativas de 0.3s
    assert result["error_reason"] == "TIMEOUT"
    assert result["provider_error"] is True


def test_leaked_tool_call_is_a_model_problem_not_a_provider_failure(monkeypatch):
    async def generate_fn(**_kwargs):
        return _ok("```tool_code\nprint(default_api.timer_create(duration=300))\n```")

    monkeypatch.setattr(llm, "_provider", FakeProvider(generate_fn=generate_fn))

    for _ in range(3):
        result = _run(llm.get_action_from_history(HISTORY))
        assert result["error_reason"] == "TOOL_CODE_LEAK"
        assert "provider_error" not in result

    assert provider_health.snapshot() == {}


# ---------------------------------------------------------------------------
# Circuit breaker: não-streaming
# ---------------------------------------------------------------------------

def _failing_primary(monkeypatch) -> FakeProvider:
    async def generate_fn(**_kwargs):
        raise RuntimeError("primary down")

    provider = FakeProvider(generate_fn=generate_fn)
    monkeypatch.setattr(llm, "_provider", provider)
    return provider


def _healthy_fallback(monkeypatch, text="do reserva") -> FakeProvider:
    async def generate_fn(**_kwargs):
        return _ok(text)

    return _with_fallback(monkeypatch, FakeProvider(generate_fn=generate_fn))


def test_circuit_opens_after_two_failed_turns_and_routes_straight_to_the_fallback(monkeypatch, events):
    primary = _failing_primary(monkeypatch)
    fallback = _healthy_fallback(monkeypatch)

    for _ in range(2):
        result = _run(llm.get_action_from_history(HISTORY))
        assert result["text_response"] == "do reserva"  # o fallback salva o turno de qualquer forma
    calls_after_two_turns = primary.calls
    assert calls_after_two_turns == 6  # 2 turnos × 3 tentativas
    assert provider_health.is_open("gemini")

    result = _run(llm.get_action_from_history(HISTORY))

    assert primary.calls == calls_after_two_turns  # o primário nem foi chamado
    assert fallback.calls == 3
    assert result["text_response"] == "do reserva"
    assert result["fallback_provider_used"] is True
    assert result["initial_provider"] == "gemini"
    assert result["model"] == "fb-model"
    assert [p["stage"] for e, p in events if e == "llm_circuit_skip"] == ["action"]


def test_opening_the_circuit_is_recorded_in_the_activity_log(monkeypatch):
    _failing_primary(monkeypatch)
    _healthy_fallback(monkeypatch)

    for _ in range(2):
        _run(llm.get_action_from_history(HISTORY))

    entries = [e for e in activity_log.list_events()["events"] if e["kind"] == "provider_unstable"]
    assert len(entries) == 1
    assert entries[0]["severity"] == "warning"
    assert "reserva" in entries[0]["detail"]


def test_without_a_fallback_the_primary_is_still_tried_with_the_circuit_open(monkeypatch):
    primary = _failing_primary(monkeypatch)
    provider_health.record_failure("gemini")
    provider_health.record_failure("gemini")
    assert provider_health.is_open("gemini")

    result = _run(llm.get_action_from_history(HISTORY))

    assert primary.calls == 3  # tentou normalmente
    assert result["status"] == "error"


def test_skipped_primary_is_retried_when_the_fallback_also_fails_and_closes_on_success(monkeypatch):
    provider_health.record_failure("gemini")
    provider_health.record_failure("gemini")

    async def primary_generate(**_kwargs):
        return _ok("o primário voltou")

    async def fallback_generate(**_kwargs):
        raise RuntimeError("reserva sem chave")

    primary = FakeProvider(generate_fn=primary_generate)
    monkeypatch.setattr(llm, "_provider", primary)
    _with_fallback(monkeypatch, FakeProvider(generate_fn=fallback_generate))

    result = _run(llm.get_action_from_history(HISTORY))

    assert result["status"] == "success"
    assert result["text_response"] == "o primário voltou"
    assert result["fallback_provider_used"] is False
    assert primary.calls == 1
    assert provider_health.is_open("gemini") is False  # o sucesso fechou o circuito


def test_a_success_between_failures_keeps_the_circuit_closed(monkeypatch):
    results = iter([RuntimeError("x")] * 3 + ["ok"] + [RuntimeError("x")] * 3)

    async def generate_fn(**_kwargs):
        item = next(results)
        if isinstance(item, Exception):
            raise item
        return _ok(item)

    monkeypatch.setattr(llm, "_provider", FakeProvider(generate_fn=generate_fn))

    statuses = [_run(llm.get_action_from_history(HISTORY))["status"] for _ in range(3)]

    assert statuses == ["error", "success", "error"]
    assert provider_health.is_open("gemini") is False


def test_switching_model_or_provider_resets_the_circuit(monkeypatch):
    provider_health.record_failure("gemini")
    provider_health.record_failure("gemini")
    assert provider_health.is_open("gemini")

    assert llm.set_current_model("gemini-3.5-flash") is True

    assert provider_health.is_open("gemini") is False


# ---------------------------------------------------------------------------
# Circuit breaker: streaming
# ---------------------------------------------------------------------------

def _stream_of(*events_):
    async def stream_fn(**_kwargs):
        for event in events_:
            yield event

    return stream_fn


def _boom_stream():
    async def stream_fn(**_kwargs):
        raise RuntimeError("primary down")
        yield  # pragma: no cover

    return stream_fn


def test_stream_circuit_skips_the_primary_after_two_failed_turns(monkeypatch, events):
    primary = FakeProvider(stream_fn=_boom_stream())
    monkeypatch.setattr(llm, "_provider", primary)
    fallback = _with_fallback(monkeypatch, FakeProvider(stream_fn=_stream_of(
        {"type": "text", "content": "do reserva"},
        {"type": "complete", "response": _ok("do reserva")},
    )))

    for _ in range(2):
        chunks = _run(_collect())
        assert chunks[-1]["type"] == "complete"
    primary_calls = primary.calls
    assert provider_health.is_open("gemini")

    chunks = _run(_collect())

    assert primary.calls == primary_calls
    assert fallback.calls == 3
    final = chunks[-1]["result"]
    assert final["fallback_provider_used"] is True
    assert final["initial_provider"] == "gemini"
    assert [p["stage"] for e, p in events if e == "llm_circuit_skip"] == ["stream"]


def test_stream_retries_the_primary_when_the_skipped_fallback_fails(monkeypatch):
    provider_health.record_failure("gemini")
    provider_health.record_failure("gemini")
    primary = FakeProvider(stream_fn=_stream_of(
        {"type": "text", "content": "voltei"},
        {"type": "complete", "response": _ok("voltei")},
    ))
    monkeypatch.setattr(llm, "_provider", primary)
    _with_fallback(monkeypatch, FakeProvider(stream_fn=_boom_stream()))

    chunks = _run(_collect())

    assert [c["type"] for c in chunks] == ["text", "complete"]
    assert not chunks[-1]["result"].get("fallback_provider_used")
    assert provider_health.is_open("gemini") is False


def test_stream_error_reports_the_active_provider_when_both_fail(monkeypatch):
    provider_health.record_failure("gemini")
    provider_health.record_failure("gemini")
    monkeypatch.setattr(llm, "_provider", FakeProvider(stream_fn=_boom_stream()))
    _with_fallback(monkeypatch, FakeProvider(stream_fn=_boom_stream()))

    chunks = _run(_collect())

    assert [c["type"] for c in chunks] == ["error"]
    assert chunks[0]["error_reason"] != "CIRCUIT_OPEN"


# ---------------------------------------------------------------------------
# Geração/refino de HTML (chamadas sem tools)
# ---------------------------------------------------------------------------

def _html_stream(html: str, *, reasoning: tuple[str, ...] = ()):
    """Stream falso de uma geração de HTML: raciocínio (opcional), o HTML e o final."""
    async def stream_fn(**_kwargs):
        for part in reasoning:
            yield {"type": "reasoning", "content": part}
        yield {"type": "text", "content": html}
        yield {"type": "complete", "response": _ok(html)}

    return stream_fn


async def _pause(seconds: float) -> None:
    # Espera real sem asyncio.sleep (que a fixture troca por um gravador).
    loop = asyncio.get_running_loop()
    done = loop.create_future()
    loop.call_later(seconds, done.set_result, None)
    await done


def test_html_generation_falls_back_to_the_reserve_provider(monkeypatch):
    async def primary_stream(**_kwargs):
        raise LLMProviderError("Gemini falhou: 503 UNAVAILABLE")
        yield  # pragma: no cover

    models: list[str] = []

    async def fallback_stream(**kwargs):
        models.append(kwargs["model"])
        yield {"type": "complete", "response": _ok("<div>ok</div>")}

    primary = FakeProvider(stream_fn=primary_stream)
    monkeypatch.setattr(llm, "_provider", primary)
    _with_fallback(monkeypatch, FakeProvider(stream_fn=fallback_stream))

    html, telemetry = _run(llm.generate_widget_html("faça um relógio"))

    assert html == "<div>ok</div>"
    assert models == ["fb-model"]
    assert telemetry["model"] == "fb-model"
    assert primary.calls == 1


def test_html_generation_skips_the_primary_while_its_circuit_is_open(monkeypatch):
    provider_health.record_failure("gemini")
    provider_health.record_failure("gemini")

    async def primary_stream(**_kwargs):
        raise AssertionError("o primário não deveria ser chamado")
        yield  # pragma: no cover

    primary = FakeProvider(stream_fn=primary_stream)
    monkeypatch.setattr(llm, "_provider", primary)
    _with_fallback(monkeypatch, FakeProvider(stream_fn=_html_stream("<div>reserva</div>")))

    html, _telemetry = _run(llm.generate_widget_html("faça um relógio"))

    assert html == "<div>reserva</div>"
    assert primary.calls == 0


def test_html_generation_reports_account_failures_instead_of_a_generic_retry_hint(monkeypatch):
    async def stream_fn(**_kwargs):
        raise LLMProviderError("HTTP 402: credits are depleted")
        yield  # pragma: no cover

    monkeypatch.setattr(llm, "_provider", FakeProvider(stream_fn=stream_fn))

    html, telemetry = _run(llm.generate_widget_html("faça um relógio"))

    assert html is None
    assert telemetry["failure_reason"] == "BILLING"
    assert "créditos" in telemetry["failure_message"]


def test_html_generation_silence_times_out_without_an_account_message(monkeypatch):
    monkeypatch.setattr(llm, "_HTML_GEN_IDLE_TIMEOUT_S", 0.05)
    monkeypatch.setattr(llm, "_provider", FakeProvider(stream_fn=_hang))

    html, telemetry = _run(llm.generate_widget_html("faça um relógio"))

    assert html is None
    assert "failure_message" not in telemetry


def test_html_generation_is_not_cut_while_the_model_keeps_thinking(monkeypatch):
    # O raciocínio inteiro (0,5 s) passa do prazo de silêncio (0,2 s), mas cada parte
    # chega antes dele: a geração não é interrompida.
    monkeypatch.setattr(llm, "_HTML_GEN_IDLE_TIMEOUT_S", 0.2)

    async def slow_thinker(**_kwargs):
        for _ in range(5):
            await _pause(0.1)
            yield {"type": "reasoning", "content": "pensando"}
        yield {"type": "text", "content": "<div>pronto</div>"}
        yield {"type": "complete", "response": _ok("<div>pronto</div>")}

    monkeypatch.setattr(llm, "_provider", FakeProvider(stream_fn=slow_thinker))

    html, _telemetry = _run(llm.generate_widget_html("faça um relógio"))

    assert html == "<div>pronto</div>"


def test_html_generation_ceiling_stops_an_endless_stream(monkeypatch):
    monkeypatch.setattr(llm, "_HTML_GEN_IDLE_TIMEOUT_S", 0.2)
    monkeypatch.setattr(llm, "_HTML_GEN_MAX_S", 0.3)

    async def never_ends(**_kwargs):
        while True:
            await _pause(0.05)
            yield {"type": "reasoning", "content": "..."}

    monkeypatch.setattr(llm, "_provider", FakeProvider(stream_fn=never_ends))

    html, _telemetry = _run(llm.generate_widget_html("faça um relógio"))

    assert html is None


def test_html_generation_tells_the_listener_what_the_model_is_doing(monkeypatch):
    stream = _html_stream("<div>grama</div>", reasoning=("verde", "marrom", "pixels"))
    monkeypatch.setattr(llm, "_provider", FakeProvider(stream_fn=stream))
    messages: list[str] = []
    token = llm.HTML_PROGRESS.set(messages.append)
    try:
        html, _telemetry = _run(llm.generate_widget_html("skin de minecraft"))
    finally:
        llm.HTML_PROGRESS.reset(token)

    assert html == "<div>grama</div>"
    # Uma frase por fase (as outras partes caem no intervalo mínimo entre avisos).
    assert len(messages) == 2
    assert messages[0].startswith("Pensando no visual... ")
    assert messages[1] == "Escrevendo o código... 16 caracteres"


def test_progress_phrases_read_naturally():
    assert llm._format_elapsed(35) == "35 s"
    assert llm._format_elapsed(80) == "1 min 20 s"
    assert llm._format_elapsed(120) == "2 min"
    assert llm._format_chars(950) == "950 caracteres"
    assert llm._format_chars(4300) == "4 mil caracteres"


def test_a_failing_progress_listener_does_not_break_the_generation(monkeypatch):
    monkeypatch.setattr(llm, "_provider", FakeProvider(stream_fn=_html_stream("<div>ok</div>", reasoning=("x",))))

    def broken(_message):
        raise RuntimeError("tela fechou")

    token = llm.HTML_PROGRESS.set(broken)
    try:
        html, _telemetry = _run(llm.generate_widget_html("faça um relógio"))
    finally:
        llm.HTML_PROGRESS.reset(token)

    assert html == "<div>ok</div>"


def test_refine_uses_the_same_model_routing_as_the_generator(monkeypatch):
    monkeypatch.setenv("NEXUS_HTML_MODEL", "gemini-3.1-pro-preview")
    models: list[str] = []

    async def generate_fn(**kwargs):
        models.append(kwargs["model"])
        return _ok("<div>corrigido</div>")

    monkeypatch.setattr(llm, "_provider", FakeProvider(generate_fn=generate_fn))

    html, telemetry = _run(llm.refine_html_widget("<div></div>", ["overflow"]))

    assert html == "<div>corrigido</div>"
    assert models == ["gemini-3.1-pro-preview"]
    assert telemetry["model"] == "gemini-3.1-pro-preview"


def test_chat_shows_the_account_failure_message_when_html_generation_fails(monkeypatch):
    monkeypatch.setattr(executor, "log_event", lambda *a, **k: None)

    class CreatePlugin:
        namespace = "ai_dynamic"
        widget_type = "html"
        is_singleton = False

        async def execute(self, action, args):
            raise AssertionError("não deve executar sem HTML")

    async def failing_generate(request, **_kwargs):
        return None, {"failure_message": "Os créditos do provedor de IA acabaram."}

    monkeypatch.setattr(llm, "generate_widget_html", failing_generate)
    ctx = NexusContext(
        logger=logging.getLogger("test"), plugins={"ai_dynamic": CreatePlugin()},
    )
    calls = [{
        "plugin": "ai_dynamic", "action": "html_create",
        "args": {"brief": "um relógio", "label": "Relógio", "description": "d",
                 "intent": "standard", "size": "large"},
    }]

    result = _run(executor._execute_function_calls(
        calls, ctx, {"columns": 2, "widgets": []}, user_prompt="crie um relógio",
    ))

    assert result.text_additions == ["Os créditos do provedor de IA acabaram."]
    assert result.ops_log[-1]["status"] == "error"


# ---------------------------------------------------------------------------
# Disponibilidade de chave: a tela e o Core usam a mesma resolução
# ---------------------------------------------------------------------------

def test_availability_matches_how_get_provider_resolves_keys(monkeypatch):
    for var in ("GEMINI_API_KEY", "NEXUS_LLM_API_KEY", "OPENCODE_GO_API_KEY",
                "OPENCODE_ZEN_API_KEY", "ZEN_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(llm, "GEMINI_API_KEY", None)
    assert llm._provider_available("opencode_go") is False
    assert llm._provider_available("gemini") is False

    monkeypatch.setenv("NEXUS_LLM_API_KEY", "k")  # get_provider('opencode_go') aceita esta chave
    assert llm._provider_available("opencode_go") is True
    assert llm._provider_available("gemini") is True


# ---------------------------------------------------------------------------
# Adapters REAIS sobre transporte falso: prova que o cancelamento por prazo
# atravessa httpx / google-genai sem deixar tarefa pendurada.
# ---------------------------------------------------------------------------

def _sse(*payloads: dict) -> bytes:
    return b"".join(f"data: {json.dumps(p)}\n\n".encode() for p in payloads) + b"data: [DONE]\n\n"


class _StallingBody(httpx.AsyncByteStream):
    """Entrega o primeiro pedaço e depois trava para sempre (stream travado no meio)."""

    def __init__(self, first: bytes) -> None:
        self._first = first

    async def __aiter__(self):
        yield self._first
        await asyncio.Event().wait()


def _openai_provider(handler) -> OpenAICompatProvider:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return OpenAICompatProvider(model="m", api_key="k", base_url="https://example.test/v1", client=client)


async def _collect_and_assert_no_leftover_tasks():
    chunks = await _collect()
    loop = asyncio.get_running_loop()
    for _ in range(3):  # deixa cancelamentos pendentes assentarem (asyncio.sleep está trocado)
        settled = loop.create_future()
        loop.call_soon(settled.set_result, None)
        await settled
    leftover = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
    assert leftover == []
    return chunks


def test_real_openai_compat_stream_still_completes_normally(monkeypatch):
    def handler(_request):
        body = _sse(
            {"choices": [{"delta": {"content": "Olá! Tudo certo por aqui, como posso ajudar hoje?"}}]},
            {"choices": [{"delta": {}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 7, "completion_tokens": 3}},
        )
        return httpx.Response(200, content=body)

    monkeypatch.setattr(llm, "_provider", _openai_provider(handler))

    chunks = _run(_collect())

    assert [c["type"] for c in chunks] == ["text", "complete"]
    assert chunks[-1]["result"]["tokens_in"] == 7


def test_real_openai_compat_stall_before_any_byte_times_out_cleanly(monkeypatch):
    monkeypatch.setattr(llm, "_EVENT_TIMEOUT_S", 0.1)

    async def handler(_request):
        await asyncio.Event().wait()

    monkeypatch.setattr(llm, "_provider", _openai_provider(handler))

    chunks = _run(_collect_and_assert_no_leftover_tasks())

    assert chunks[-1]["type"] == "error"
    assert chunks[-1]["error_reason"] == "TIMEOUT"


def test_real_openai_compat_stall_midway_never_emits_partial_text(monkeypatch):
    monkeypatch.setattr(llm, "_EVENT_TIMEOUT_S", 0.1)
    first = _sse({"choices": [{"delta": {"content": "Olá, tudo"}}]})[:-len(b"data: [DONE]\n\n")]

    def handler(_request):
        return httpx.Response(200, stream=_StallingBody(first))

    monkeypatch.setattr(llm, "_provider", _openai_provider(handler))

    chunks = _run(_collect_and_assert_no_leftover_tasks())

    assert [c["type"] for c in chunks] == ["error"]  # nenhum texto parcial chegou ao chat
    assert chunks[0]["provider_error"] is True


def test_real_gemini_stream_stall_times_out_cleanly(monkeypatch):
    monkeypatch.setattr(llm, "_EVENT_TIMEOUT_S", 0.1)

    async def generate_content_stream(**_kwargs):
        await asyncio.Event().wait()

    client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(
        generate_content_stream=generate_content_stream,
    )))
    monkeypatch.setattr(llm, "_provider", GeminiProvider(api_key="k", model="primary-model", client=client))

    chunks = _run(_collect_and_assert_no_leftover_tasks())

    assert chunks[-1]["error_reason"] == "TIMEOUT"
