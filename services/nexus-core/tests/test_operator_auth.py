"""Testes de autenticação fail-closed, UTF-8, agent_link (C1) e propagação HITL (C3)."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
from pathlib import Path
import socket

import action_routes
import activity_log
import agent_link
import api_routes
from action_packages.candidates import ActionCandidateStore
from action_packages.spec import parse_action_spec
import httpx
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient
from layout_grid import layout_structure_signature
import nexus_auth
from nexus_context import NexusContext
import pytest
import socketio
import socket_handlers
import uvicorn
from widget_decisions import store_pending_widget_decision


class _Socket:
    def __init__(self):
        self.events: list[tuple[str, dict]] = []

    async def emit(self, event: str, payload: dict) -> None:
        self.events.append((event, payload))


def _set_auth(monkeypatch, *, api_token: str = "", operator_tokens: dict[str, str] | None = None):
    ops = dict(operator_tokens or {})
    monkeypatch.setattr(nexus_auth, "API_TOKEN", api_token)
    monkeypatch.setattr(nexus_auth, "OPERATOR_TOKENS", ops)
    monkeypatch.setattr(nexus_auth, "ENFORCED", bool(api_token or ops))


def test_parse_operator_tokens_valid_and_fail_closed_on_malformed():
    parsed = nexus_auth.parse_operator_tokens("giovani:tok-1, gabriel:tok:with:colon")
    assert parsed == {"giovani": "tok-1", "gabriel": "tok:with:colon"}
    assert nexus_auth.parse_operator_tokens("") == {}
    assert nexus_auth.parse_operator_tokens(None) == {}

    # C3: entradas malformadas, vazias, duplicadas ou reservadas falham fechado com ValueError
    for bad in (
        "semDoisPontos",
        "giovani:",
        ":sem-operador",
        "giovani:tok1,",
        "giovani:tok1,giovani:tok2",
        "giovani:mesmo-tok,gabriel:mesmo-tok",
        "shared-token:tok1",
        "local-dev:tok1",
        "unknown-operator:tok1",
    ):
        with pytest.raises(ValueError):
            nexus_auth.parse_operator_tokens(bad)


def test_reload_auth_config_fails_closed_on_collision_with_api_token(monkeypatch):
    monkeypatch.setenv("NEXUS_API_TOKEN", "shared-secret")
    monkeypatch.setenv("NEXUS_OPERATOR_TOKENS", "giovani:shared-secret")
    with pytest.raises(ValueError, match="colide"):
        nexus_auth.reload_auth_config()
    monkeypatch.delenv("NEXUS_API_TOKEN", raising=False)
    monkeypatch.delenv("NEXUS_OPERATOR_TOKENS", raising=False)
    nexus_auth.reload_auth_config()


def test_resolve_operator_handles_non_ascii_without_500(monkeypatch):
    """C3: cabeçalho não-ASCII (ex.: 'é' via latin-1 HTTP) retorna None/401, nunca TypeError (500)."""
    _set_auth(monkeypatch, api_token="legacy-secret", operator_tokens={"giovani": "tok-gio"})
    assert nexus_auth.resolve_operator("café") is None
    assert nexus_auth.resolve_operator("é") is None

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(nexus_auth.require_token("é"))
    assert exc_info.value.status_code == 401

    app = FastAPI(dependencies=[Depends(nexus_auth.require_token)])

    @app.get("/ping")
    async def ping():
        return {"ok": True}

    client = TestClient(app)
    # Simula byte bruto 0xe9 (latin-1 -> 'é' no ASGI/Starlette), sem falhar no encoder ASCII do cliente
    resp = client.get("/ping", headers=httpx.Headers([(b"x-nexus-token", b"\xe9")]))
    assert resp.status_code == 401
    resp2 = client.get("/ping", headers=httpx.Headers([(b"x-nexus-token", b"caf\xe9")]))
    assert resp2.status_code == 401


def test_resolve_operator_dev_legacy_and_named_tokens(monkeypatch):
    _set_auth(monkeypatch)
    assert nexus_auth.resolve_operator(None) == "local-dev"
    assert nexus_auth.token_ok(None) is True

    _set_auth(monkeypatch, api_token="legacy-secret")
    assert nexus_auth.resolve_operator("legacy-secret") == "shared-token"
    assert nexus_auth.resolve_operator("wrong") is None
    assert nexus_auth.resolve_operator(None) is None

    _set_auth(
        monkeypatch,
        api_token="legacy-secret",
        operator_tokens={"giovani": "tok-gio", "gabriel": "tok-gab"},
    )
    assert nexus_auth.resolve_operator("tok-gio") == "giovani"
    assert nexus_auth.resolve_operator("tok-gab") == "gabriel"
    assert nexus_auth.resolve_operator("legacy-secret") == "shared-token"
    assert nexus_auth.resolve_operator("invalid-token") is None


def test_resolve_operator_uses_utf8_bytes_in_hmac_compare_digest(monkeypatch):
    _set_auth(monkeypatch, operator_tokens={"giovani": "tok-gio"})
    calls = []
    real_compare = hmac.compare_digest

    def _spy_compare(a, b):
        calls.append((a, b))
        return real_compare(a, b)

    monkeypatch.setattr(nexus_auth.hmac, "compare_digest", _spy_compare)
    assert nexus_auth.resolve_operator("tok-gio") == "giovani"
    assert calls == [(b"tok-gio", b"tok-gio")]


def test_agent_link_fails_closed_when_only_operator_tokens_are_active(monkeypatch):
    """C1: com apenas NEXUS_OPERATOR_TOKENS ativo, agente do PC sem token é recusado."""
    monkeypatch.delenv("NEXUS_AGENT_TOKEN", raising=False)
    monkeypatch.delenv("NEXUS_API_TOKEN", raising=False)
    _set_auth(monkeypatch, operator_tokens={"giovani": "tok-gio"})

    assert agent_link.agent_token_ok(None) is False
    assert agent_link.agent_token_ok("") is False
    assert agent_link.agent_token_ok("tok-gio") is False

    # Definindo NEXUS_AGENT_TOKEN explícito, exige esse token (e aceita não-ASCII sem 500)
    monkeypatch.setenv("NEXUS_AGENT_TOKEN", "agent-secret")
    assert agent_link.agent_token_ok("agent-secret") is True
    assert agent_link.agent_token_ok("tok-gio") is False
    assert agent_link.agent_token_ok("é") is False

    # Sem nenhuma autenticação no Core (modo dev), agente sem token continua permitido
    monkeypatch.delenv("NEXUS_AGENT_TOKEN", raising=False)
    _set_auth(monkeypatch)
    assert agent_link.agent_token_ok(None) is True


def test_hitl_widget_decision_records_operator_id_and_enforces_401(monkeypatch):
    _set_auth(monkeypatch, operator_tokens={"giovani": "tok-gio", "gabriel": "tok-gab"})
    current = {"columns": 2, "widgets": [{"id": "w1", "type": "clock", "size": "small", "gridColumn": 0, "gridRow": 0}]}
    proposed = {"columns": 2, "widgets": [{"id": "w2", "type": "timer", "size": "small", "gridColumn": 0, "gridRow": 0}]}

    sio = _Socket()
    ctx = NexusContext(logger=logging.getLogger("test"), plugins={}, current_layout=current)
    telemetry_events = []
    activity_events = []

    monkeypatch.setattr(api_routes, "save_layout", lambda *_a, **_kw: True)
    monkeypatch.setattr(api_routes, "log_event", lambda event, **data: telemetry_events.append((event, data)))
    monkeypatch.setattr(
        activity_log,
        "record",
        lambda kind, title, **kwargs: activity_events.append((kind, kwargs)),
    )

    app = FastAPI(dependencies=[Depends(nexus_auth.require_token)])
    api_routes.register_api_routes(app, sio, ctx)
    client = TestClient(app)

    proposal_id = asyncio.run(store_pending_widget_decision(
        ctx,
        layout=proposed,
        expected_layout_signature=layout_structure_signature(current),
        route="chat",
        widget_types=["timer"],
        plugin_namespaces=["ai_dynamic"],
        requested_operations=["add_widget"],
        risk_level="high",
        candidate_ids=[],
        correlation_id="00000000-0000-4000-8000-000000000002",
    ))

    assert client.post(f"/api/widget-decisions/{proposal_id}", json={"decision": "approved"}).status_code == 401
    assert client.post(
        f"/api/widget-decisions/{proposal_id}",
        headers={"X-Nexus-Token": "wrong"},
        json={"decision": "approved"},
    ).status_code == 401

    ok = client.post(
        f"/api/widget-decisions/{proposal_id}",
        headers={"X-Nexus-Token": "tok-gab"},
        json={"decision": "approved"},
    )
    assert ok.status_code == 200
    assert ok.json()["operator_id"] == "gabriel"
    approved_telemetry = [data for ev, data in telemetry_events if ev == "widget_approved"]
    assert len(approved_telemetry) == 1
    assert approved_telemetry[0]["operator_id"] == "gabriel"
    approved_activity = [kw for kind, kw in activity_events if kind == "assistant_approved"]
    assert len(approved_activity) == 1
    assert approved_activity[0]["meta"]["operator_id"] == "gabriel"


def test_action_candidate_approval_records_operator_id_in_approval_json(monkeypatch, tmp_path):
    _set_auth(monkeypatch, operator_tokens={"giovani": "tok-gio"})
    monkeypatch.setattr(api_routes, "save_layout", lambda *_a, **_kw: True)

    sio = _Socket()
    ctx = NexusContext(logger=logging.getLogger("test"), plugins={}, current_layout={"columns": 2, "widgets": []})
    store = ActionCandidateStore(tmp_path)
    registry = action_routes.create_action_registry(sio, store, ctx)

    human_backend = (
        Path(__file__).resolve().parents[1]
        / "reference_packages"
        / "focus_light_human"
        / "plugin"
        / "backend.py"
    ).read_bytes()
    spec_sha = parse_action_spec(
        (store.contract_dir("focus-light") / "plugin-spec.json").read_bytes()
    ).spec_sha256.value
    run_id = "run-operator-test"
    run_dir = tmp_path / "candidates" / run_id
    (run_dir / "attempt-0" / "plugin").mkdir(parents=True)
    backend_rel = "attempt-0/plugin/backend.py"
    (run_dir / backend_rel).write_bytes(human_backend)
    backend_sha = hashlib.sha256(human_backend).hexdigest()
    (run_dir / "provenance.json").write_text(
        json.dumps({
            "run_id": run_id,
            "plugin_id": "focus-light",
            "status": "awaiting-human-review",
            "author": "human",
            "spec_sha256": spec_sha,
            "created_at": "2026-11-24T00:00:00Z",
            "candidate": {"backend": backend_rel, "backend_sha256": backend_sha},
            "attempts": [{"attempt": 0, "status": "passed", "model": None}],
        }),
        encoding="utf-8",
    )

    app = FastAPI(dependencies=[Depends(nexus_auth.require_token)])
    action_routes.register_action_routes(app, registry, sio, ctx, store=store)
    client = TestClient(app)

    assert client.post(f"/api/actions/candidates/{run_id}/approve", json={"sha256": backend_sha}).status_code == 401

    resp = client.post(
        f"/api/actions/candidates/{run_id}/approve",
        headers={"X-Nexus-Token": "tok-gio"},
        json={"sha256": backend_sha},
    )
    assert resp.status_code == 200
    assert resp.json()["operator_id"] == "giovani"

    approval = json.loads((tmp_path / "installed" / "focus-light" / "approval.json").read_text(encoding="utf-8"))
    assert approval["operator_id"] == "giovani"
    assert approval["by"] == "giovani"


def test_parse_operator_tokens_never_leaks_secret_in_error_message():
    """A2: erros de configuração citam apenas o índice da entrada, nunca o valor/segredo."""
    cases = [
        ("gio:abc,SEGREDO2", "#2", ("SEGREDO2", "abc")),
        (":SEGREDO3", "#1", ("SEGREDO3",)),
        ("SEGREDO4:", "#1", ("SEGREDO4",)),
        ("gio:SEGREDO5,gab:SEGREDO5", "#2", ("SEGREDO5",)),
    ]
    for raw, expected_index, forbidden_values in cases:
        with pytest.raises(ValueError) as exc_info:
            nexus_auth.parse_operator_tokens(raw)
        message = str(exc_info.value)
        assert expected_index in message
        for secret in forbidden_values:
            assert secret not in message


def test_extract_auth_token_and_surrogates_fail_closed(monkeypatch):
    """A1: auth não-dict, token não-str e surrogate UTF-16 ('\\ud800') são recusados sem exceção."""
    _set_auth(monkeypatch, api_token="legacy-secret", operator_tokens={"giovani": "tok-gio"})
    monkeypatch.setenv("NEXUS_AGENT_TOKEN", "tok-agent")

    for bad_auth in (None, "texto", 123, ["tok-gio"], {}, {"token": ""}, {"token": 123}, {"token": "\ud800"}):
        assert nexus_auth.extract_auth_token(bad_auth) is None

    assert nexus_auth.extract_auth_token({"token": "tok-gio"}) == "tok-gio"
    assert nexus_auth.resolve_operator("\ud800") is None
    assert nexus_auth.token_ok("\ud800") is False
    assert agent_link.agent_token_ok("\ud800") is False
    assert agent_link.agent_token_ok(123) is False


def test_socketio_connect_handlers_fail_closed_on_unexpected_exception(monkeypatch):
    """A1: exceção inesperada dentro da validação de auth recusa handshake (return False)."""
    _set_auth(monkeypatch, operator_tokens={"giovani": "tok-gio"})

    class _FakeSio:
        def __init__(self):
            self.events = {}

        def event(self, fn):
            self.events[("/", fn.__name__)] = fn
            return fn

        def on(self, name, namespace="/"):
            def _dec(fn):
                self.events[(namespace, name)] = fn
                return fn
            return _dec

    sio = _FakeSio()
    ctx = NexusContext(logger=logging.getLogger("test-sio"), plugins={})
    hub = agent_link.AgentHub()
    socket_handlers.register_socket_handlers(sio, ctx)
    agent_link.register_agent_namespace(sio, hub)

    monkeypatch.setattr(socket_handlers, "resolve_operator", lambda _tok: (_ for _ in ()).throw(RuntimeError("boom")))
    monkeypatch.setattr(agent_link, "agent_token_ok", lambda _tok: (_ for _ in ()).throw(RuntimeError("boom")))

    assert asyncio.run(sio.events[("/", "connect")]("sid-1", {}, {"token": "tok-gio"})) is False
    assert asyncio.run(sio.events[("/agent", "connect")]("sid-2", {}, {"token": "tok-agent"})) is False


def test_socketio_real_core_and_agent_refuse_invalid_auth_and_block_events(monkeypatch):
    """A1: servidor Socket.IO real (Core '/' e Agente '/agent') recusa payloads inválidos e impede eventos subsequentes."""
    _set_auth(monkeypatch, operator_tokens={"giovani": "tok-gio"})
    monkeypatch.setenv("NEXUS_AGENT_TOKEN", "tok-agent")
    monkeypatch.setattr(socket_handlers, "log_event", lambda *_a, **_kw: True)
    monkeypatch.setattr(agent_link, "log_event", lambda *_a, **_kw: True)

    async def _exercise():
        sio = socketio.AsyncServer(async_mode="asgi", cors_allowed_origins="*")
        ctx = NexusContext(
            logger=logging.getLogger("test-real-sio"),
            plugins={},
            current_layout={"columns": 2, "widgets": [{"id": "secret-widget", "type": "clock"}]},
        )
        hub = agent_link.AgentHub()
        socket_handlers.register_socket_handlers(sio, ctx)
        agent_link.register_agent_namespace(sio, hub)

        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()

        server = uvicorn.Server(
            uvicorn.Config(socketio.ASGIApp(sio), host="127.0.0.1", port=port, log_level="error")
        )
        serve_task = asyncio.create_task(server.serve())
        while not server.started:
            await asyncio.sleep(0.02)

        url = f"http://127.0.0.1:{port}"
        invalid_payloads = [
            {"token": "wrong"},
            "texto",
            {"token": "\ud800"},
            {"token": 123},
            None,
        ]
        try:
            # 1) Core namespace ('/'): todos os auth inválidos são recusados e não conseguem registrar nem ler layout
            for bad_auth in invalid_payloads:
                received = []
                intruder = socketio.AsyncClient(reconnection=False)
                intruder.on("config_update", lambda data, bucket=received: bucket.append(data))
                intruder.on("hello", lambda data, bucket=received: bucket.append(data))
                with pytest.raises(socketio.exceptions.ConnectionError):
                    await intruder.connect(url, auth=bad_auth, transports=["websocket"], wait_timeout=5)
                assert not intruder.connected
                with pytest.raises(socketio.exceptions.BadNamespaceError):
                    await intruder.call("register", {"type": "device"}, timeout=2)
                assert received == []
                assert len(ctx.connected_device_sids) == 0

            # 2) Agent namespace ('/agent'): todos os auth inválidos são recusados e não conseguem enviar hello
            for bad_auth in invalid_payloads:
                intruder = socketio.AsyncClient(reconnection=False)
                with pytest.raises(socketio.exceptions.ConnectionError):
                    await intruder.connect(
                        url,
                        auth=bad_auth,
                        namespaces=["/agent"],
                        transports=["websocket"],
                        wait_timeout=5,
                    )
                assert not intruder.connected
                with pytest.raises(socketio.exceptions.BadNamespaceError):
                    await intruder.call(
                        "hello",
                        {"v": 1, "hostname": "INTRUSO", "namespaces": ["media"]},
                        namespace="/agent",
                        timeout=2,
                    )
                assert not hub.connected
                assert not hub.seen

            # 3) Conexão legítima no Core ('/') funciona normalmente
            got_layout = asyncio.Event()
            valid_dev = socketio.AsyncClient(reconnection=False)
            valid_dev.on("config_update", lambda _data: got_layout.set())
            await valid_dev.connect(url, auth={"token": "tok-gio"}, transports=["websocket"], wait_timeout=5)
            reg = await valid_dev.call("register", {"type": "device"}, timeout=5)
            assert reg == {"status": "ok"}
            await asyncio.wait_for(got_layout.wait(), timeout=3.0)
            assert len(ctx.connected_device_sids) == 1
            await valid_dev.disconnect()

            # 4) Conexão legítima no Agent ('/agent') funciona normalmente
            valid_agent = socketio.AsyncClient(reconnection=False)
            await valid_agent.connect(
                url,
                auth={"token": "tok-agent"},
                namespaces=["/agent"],
                transports=["websocket"],
                wait_timeout=5,
            )
            hello_res = await valid_agent.call(
                "hello",
                {"v": 1, "hostname": "pc-legit", "platform": "win32", "namespaces": ["media"]},
                namespace="/agent",
                timeout=5,
            )
            assert hello_res == {"ok": True}
            assert hub.connected and hub.info["hostname"] == "pc-legit"
            await valid_agent.disconnect()
        finally:
            server.should_exit = True
            await serve_task

    asyncio.run(_exercise())
