"""Testes da instrumentação de latência Core -> Device (layout_render_ack + measure_e2e_latency)."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import json
import logging
from pathlib import Path
import socket
import threading
import time

import api_routes
from fastapi import FastAPI
from fastapi.testclient import TestClient
from layout_latency import consume_layout_ack, register_layout_trace
from nexus_context import NexusContext
import pytest
import socketio
import uvicorn
from scripts.measure_e2e_latency import (
    PROBE_WIDGET_ID,
    _default_backup_path,
    main as measure_e2e_main,
    restore_from_backup,
    run_benchmark,
    summarize_samples,
)
import socket_handlers
from telemetry_schema import validate_event_payload


class _FakeSio:
    def __init__(self):
        self.handlers = {}
        self.sessions = {}
        self.emitted = []

    def event(self, fn):
        self.handlers[fn.__name__] = fn
        return fn

    @asynccontextmanager
    async def session(self, sid):
        yield self.sessions.setdefault(sid, {})

    async def emit(self, event, payload, to=None):
        self.emitted.append((event, payload, to))


def test_register_and_consume_layout_ack_single_clock():
    ctx = NexusContext(logger=logging.getLogger("test"), plugins={}, current_layout={"columns": 2, "widgets": []})
    trace = register_layout_trace(ctx, operation="add_widget", widget_count=3, now_ms=1000.0)
    assert not hasattr(ctx, "last_layout_trace")

    record = consume_layout_ack(ctx, trace, device_sid="dev-1", now_ms=1042.5)
    assert record is not None
    assert record["trace_id"] == trace["trace_id"]
    assert record["t_server_emit_ms"] == 1000.0
    assert record["t_server_ack_ms"] == 1042.5
    assert record["e2e_render_ms"] == 42.5
    assert record["operation"] == "add_widget"
    assert record["widget_count"] == 3
    assert record["device_sid"] == "dev-1"

    validated = validate_event_payload("layout_render_e2e", record)
    assert validated["e2e_render_ms"] == 42.5

    # Duplicado do mesmo device é descartado
    assert consume_layout_ack(ctx, trace, device_sid="dev-1", now_ms=1050.0) is None


def test_consume_layout_ack_rejects_invalid_and_tampered_payloads():
    ctx = NexusContext(logger=logging.getLogger("test"), plugins={})
    trace = register_layout_trace(ctx, now_ms=5000.0)

    assert consume_layout_ack(ctx, None, device_sid="dev-1", now_ms=5010.0) is None
    assert consume_layout_ack(ctx, {"trace_id": "unknown", "t_server_emit_ms": 5000.0}, device_sid="dev-1", now_ms=5010.0) is None
    assert consume_layout_ack(ctx, {"trace_id": trace["trace_id"], "t_server_emit_ms": 4990.0}, device_sid="dev-1", now_ms=5010.0) is None
    assert consume_layout_ack(ctx, {"trace_id": trace["trace_id"], "t_server_emit_ms": True}, device_sid="dev-1", now_ms=5010.0) is None
    assert consume_layout_ack(ctx, trace, device_sid="dev-1", now_ms=4999.0) is None


def test_get_layout_skip_history_and_socket_ack_filtering(monkeypatch):
    sio = _FakeSio()
    initial = {"columns": 2, "rows": 4, "widgets": [{"id": "clock-1", "type": "clock"}]}
    ctx = NexusContext(logger=logging.getLogger("test"), plugins={}, current_layout=initial)
    logged = []
    saved_calls = []

    monkeypatch.setattr(socket_handlers, "log_event", lambda event, **data: logged.append((event, data)))
    monkeypatch.setattr(
        api_routes,
        "save_layout",
        lambda layout, **kwargs: saved_calls.append(kwargs) or True,
    )
    monkeypatch.setattr(api_routes, "log_event", lambda *_a, **_kw: True)

    socket_handlers.register_socket_handlers(sio, ctx)
    sio.sessions["dev-sid"] = {"role": "device"}
    sio.sessions["desk-sid"] = {"role": "desktop"}
    ctx.connected_device_sids.add("dev-sid")

    app = FastAPI()
    api_routes.register_api_routes(app, sio, ctx)
    client = TestClient(app)

    # B4: GET /api/layout existe e devolve o layout bruto atual
    got = client.get("/api/layout")
    assert got.status_code == 200
    assert got.json()["layout"]["widgets"][0]["id"] == "clock-1"

    # C6: skip_history=True é repassado para save_layout (não polui o histórico de undo)
    resp = client.post("/api/update_config", json={"layout": {"columns": 2, "widgets": []}, "skip_history": True})
    assert resp.status_code == 200
    assert saved_calls[-1]["_skip_history"] is True
    body = resp.json()
    trace_id = body["trace_id"]
    t_emit = body["t_server_emit_ms"]
    assert isinstance(trace_id, str) and len(trace_id) == 32
    assert isinstance(t_emit, float)

    # Desktop tentando enviar ACK é ignorado
    ignored = asyncio.run(
        sio.handlers["layout_render_ack"]("desk-sid", {"trace_id": trace_id, "t_server_emit_ms": t_emit})
    )
    assert ignored["status"] == "ignored"
    assert logged == []

    # Device registrado confirma renderização
    ack_res = asyncio.run(
        sio.handlers["layout_render_ack"]("dev-sid", {"trace_id": trace_id, "t_server_emit_ms": t_emit})
    )
    assert ack_res["status"] == "ok"
    assert ack_res["e2e_render_ms"] >= 0
    assert len(logged) == 1
    assert logged[0][0] == "layout_render_e2e"

    # Consulta filtrada por trace_id + device_sid devolve apenas o device esperado
    m_ok = client.get("/api/metrics/e2e", params={"trace_id": trace_id, "device_sid": "dev-sid"})
    assert m_ok.status_code == 200
    assert m_ok.json()["measurement"]["device_sid"] == "dev-sid"
    assert m_ok.json()["connected_device_count"] == 1

    m_other = client.get("/api/metrics/e2e", params={"trace_id": trace_id, "device_sid": "other-sid"})
    assert m_other.status_code == 200
    assert m_other.json()["measurement"] is None

    # Duplicado do mesmo device é ignorado
    dup = asyncio.run(
        sio.handlers["layout_render_ack"]("dev-sid", {"trace_id": trace_id, "t_server_emit_ms": t_emit})
    )
    assert dup["status"] == "ignored"


def test_measure_e2e_latency_summary_statistics():
    summary = summarize_samples([10.0, 20.0, 30.0, 40.0, 100.0])
    assert summary["count"] == 5
    assert summary["p50_ms"] == 30.0
    assert summary["p95_ms"] == 100.0
    assert summary["mean_ms"] == 40.0
    assert summary["min_ms"] == 10.0
    assert summary["max_ms"] == 100.0
    assert summarize_samples([])["count"] == 0


def test_measure_e2e_latency_live_core_and_simulated_device(monkeypatch, tmp_path):
    """B4 + C6 + A6: executa measure_e2e_latency.run_benchmark contra Core ASGI vivo + Device Socket.IO e salva backup."""
    monkeypatch.setattr(api_routes, "save_layout", lambda *_a, **_kw: True)
    monkeypatch.setattr(api_routes, "log_event", lambda *_a, **_kw: True)
    monkeypatch.setattr(socket_handlers, "log_event", lambda *_a, **_kw: True)

    sio_server = socketio.AsyncServer(async_mode="asgi", cors_allowed_origins="*")
    initial_layout = {
        "columns": 2,
        "rows": 4,
        "widgets": [{"id": "orig-clock", "type": "clock", "size": "small", "gridColumn": 0, "gridRow": 0}],
    }
    ctx = NexusContext(logger=logging.getLogger("test-live"), plugins={}, current_layout=initial_layout)
    app = FastAPI()
    socket_handlers.register_socket_handlers(sio_server, ctx)
    api_routes.register_api_routes(app, sio_server, ctx)
    asgi_app = socketio.ASGIApp(sio_server, other_asgi_app=app)

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()

    server = uvicorn.Server(uvicorn.Config(asgi_app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 5.0
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.02)
    assert server.started, "Servidor de teste não iniciou"

    # Sem device conectado -> falha explicitamente (C6)
    with pytest.raises(RuntimeError, match="exatamente 1 Device conectado"):
        run_benchmark(base_url, runs=2, warmup=0, interval_ms=0, timeout_s=2.0)

    # Conecta 1 Device simulado via Socket.IO que devolve layout_render_ack
    device_client = socketio.Client(logger=False, engineio_logger=False)
    observed_contents = []
    registered = threading.Event()
    backup_file = tmp_path / "e2e-wifi.layout-backup.json"
    backup_existed_before_first_probe = []

    @device_client.on("config_update")
    def _on_config(payload):
        widgets = (payload.get("layout") or {}).get("widgets") or []
        if widgets and widgets[0].get("id") == "__e2e_probe_text__":
            observed_contents.append(widgets[0].get("content"))
            backup_existed_before_first_probe.append(backup_file.exists())
        if payload.get("trace_id") and payload.get("t_server_emit_ms") is not None:
            device_client.emit(
                "layout_render_ack",
                {"trace_id": payload["trace_id"], "t_server_emit_ms": payload["t_server_emit_ms"]},
            )

    try:
        device_client.connect(base_url, wait_timeout=5)
        device_client.emit("register", {"type": "device"}, callback=lambda _res: registered.set())
        assert registered.wait(timeout=3.0)

        result = run_benchmark(
            base_url,
            runs=5,
            warmup=1,
            interval_ms=10,
            timeout_s=3.0,
            label="pytest-live-core",
            backup_layout_path=backup_file,
        )
        assert result["scope"] == "core_to_device_render_only_no_llm"
        assert result["acked"] == 5
        assert result["timeouts"] == 0
        assert result["layout_restored"] is True
        assert result["layout_backup_path"] == str(backup_file)
        assert backup_existed_before_first_probe and all(backup_existed_before_first_probe)
        assert json.loads(backup_file.read_text(encoding="utf-8")) == initial_layout
        assert result["core_to_device_paint_ms"]["count"] == 5
        assert result["core_to_device_paint_ms"]["p50_ms"] >= 0
        # Mudança visual distinta observada em cada iteração (1 warmup + 5 runs = 6 textos distintos)
        assert len(set(observed_contents)) == 6
        # Layout original restaurado intacto
        assert ctx.current_layout["widgets"][0]["id"] == "orig-clock"
    finally:
        if device_client.connected:
            device_client.disconnect()
        server.should_exit = True
        thread.join(timeout=3.0)


def test_default_backup_path_places_sibling_beside_output(tmp_path):
    """A6: sem --backup-layout, o backup fica ao lado de --output como <stem>.layout-backup.json."""
    out = tmp_path / "e2e-wifi.json"
    assert _default_backup_path(out) == tmp_path / "e2e-wifi.layout-backup.json"


def test_measure_e2e_latency_refuses_overwrite_probe_panel_and_supports_restore_backup(monkeypatch, tmp_path):
    """R1: não sobrescreve backup existente, recusa iniciar sobre painel em sonda e restaura via --restore-backup."""
    monkeypatch.setattr(api_routes, "save_layout", lambda *_a, **_kw: True)
    monkeypatch.setattr(api_routes, "log_event", lambda *_a, **_kw: True)
    monkeypatch.setattr(socket_handlers, "log_event", lambda *_a, **_kw: True)

    sio_server = socketio.AsyncServer(async_mode="asgi", cors_allowed_origins="*")
    original_layout = {
        "columns": 2,
        "rows": 4,
        "widgets": [{"id": "orig-clock", "type": "clock", "size": "small", "gridColumn": 0, "gridRow": 0}],
    }
    probe_layout = {
        "columns": 2,
        "rows": 4,
        "widgets": [{"id": PROBE_WIDGET_ID, "type": "text", "content": "Sonda interrompida"}],
    }
    ctx = NexusContext(logger=logging.getLogger("test-r1"), plugins={}, current_layout=original_layout)
    app = FastAPI()
    socket_handlers.register_socket_handlers(sio_server, ctx)
    api_routes.register_api_routes(app, sio_server, ctx)
    asgi_app = socketio.ASGIApp(sio_server, other_asgi_app=app)

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()

    server = uvicorn.Server(uvicorn.Config(asgi_app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 5.0
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.02)
    assert server.started

    device_client = socketio.Client(logger=False, engineio_logger=False)
    registered = threading.Event()
    config_updates = []

    @device_client.on("config_update")
    def _on_config(payload):
        config_updates.append(payload)

    try:
        device_client.connect(base_url, wait_timeout=5)
        device_client.emit("register", {"type": "device"}, callback=lambda _res: registered.set())
        assert registered.wait(timeout=3.0)
        config_updates.clear()

        # (a) Backup existente nunca é sobrescrito e nenhum POST /api/update_config é disparado
        existing_backup = tmp_path / "e2e-wifi.layout-backup.json"
        good_json = json.dumps(original_layout, ensure_ascii=False, indent=2) + "\n"
        existing_backup.write_text(good_json, encoding="utf-8")

        with pytest.raises(FileExistsError, match="não será sobrescrito"):
            run_benchmark(
                base_url,
                runs=2,
                warmup=0,
                interval_ms=0,
                timeout_s=2.0,
                backup_layout_path=existing_backup,
            )
        assert existing_backup.read_text(encoding="utf-8") == good_json
        assert config_updates == []

        # (b) Painel já em modo sonda -> recusa iniciar sem gravar novo backup nem emitir update
        ctx.current_layout = probe_layout
        fresh_backup = tmp_path / "fresh.layout-backup.json"
        with pytest.raises(RuntimeError, match=PROBE_WIDGET_ID):
            run_benchmark(
                base_url,
                runs=2,
                warmup=0,
                interval_ms=0,
                timeout_s=2.0,
                backup_layout_path=fresh_backup,
            )
        assert not fresh_backup.exists()
        assert config_updates == []

        # (c) Restauração direta via restore_from_backup e via CLI --restore-backup devolve o layout original
        res = restore_from_backup(base_url, existing_backup)
        assert res["status"] == "ok"
        assert res["widget_count"] == 1
        assert ctx.current_layout["widgets"][0]["id"] == "orig-clock"

        ctx.current_layout = probe_layout
        rc = measure_e2e_main(["--base-url", base_url, "--restore-backup", str(existing_backup)])
        assert rc == 0
        assert ctx.current_layout["widgets"][0]["id"] == "orig-clock"
    finally:
        if device_client.connected:
            device_client.disconnect()
        server.should_exit = True
        thread.join(timeout=3.0)
