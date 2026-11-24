"""Testes da instrumentação de latência ponta a ponta (Core -> Device -> layout_render_ack)."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import logging

import api_routes
from fastapi import FastAPI
from fastapi.testclient import TestClient
from layout_latency import consume_layout_ack, register_layout_trace
from nexus_context import NexusContext
from scripts.measure_e2e_latency import summarize_samples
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

    record = consume_layout_ack(ctx, trace, device_sid="dev-1", now_ms=1042.5)
    assert record is not None
    assert record["trace_id"] == trace["trace_id"]
    assert record["t_server_emit_ms"] == 1000.0
    assert record["t_server_ack_ms"] == 1042.5
    assert record["e2e_render_ms"] == 42.5
    assert record["operation"] == "add_widget"
    assert record["widget_count"] == 3
    assert record["device_sid"] == "dev-1"

    # Valida no contrato estrito da telemetria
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
    # Timestamp anterior ao emit (delta negativo) é rejeitado
    assert consume_layout_ack(ctx, trace, device_sid="dev-1", now_ms=4999.0) is None


def test_socket_handler_layout_render_ack_records_metric_and_ignores_non_device(monkeypatch):
    sio = _FakeSio()
    ctx = NexusContext(logger=logging.getLogger("test"), plugins={}, current_layout={"columns": 2, "widgets": []})
    logged = []
    monkeypatch.setattr(socket_handlers, "log_event", lambda event, **data: logged.append((event, data)))
    monkeypatch.setattr(api_routes, "save_layout", lambda *_a, **_kw: True)
    monkeypatch.setattr(api_routes, "log_event", lambda *_a, **_kw: True)

    socket_handlers.register_socket_handlers(sio, ctx)
    sio.sessions["dev-sid"] = {"role": "device"}
    sio.sessions["desk-sid"] = {"role": "desktop"}

    app = FastAPI()
    api_routes.register_api_routes(app, sio, ctx)
    client = TestClient(app)

    resp = client.post("/api/update_config", json={"layout": {"columns": 2, "widgets": []}})
    assert resp.status_code == 200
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

    # Consulta via /api/metrics/e2e devolve a medição pelo trace_id
    m_resp = client.get("/api/metrics/e2e", params={"trace_id": trace_id})
    assert m_resp.status_code == 200
    assert m_resp.json()["measurement"]["trace_id"] == trace_id

    # Segundo ACK duplicado do mesmo Device é ignorado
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
