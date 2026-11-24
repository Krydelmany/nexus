"""Testes de autenticação individual de operador (NEXUS_OPERATOR_TOKENS) e propagação no HITL."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
from pathlib import Path

import action_routes
import activity_log
import api_routes
from action_packages.candidates import ActionCandidateStore
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from layout_grid import layout_structure_signature
import nexus_auth
from nexus_context import NexusContext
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


def test_parse_operator_tokens_parses_multiple_entries_safely():
    parsed = nexus_auth.parse_operator_tokens("giovani:tok-1, gabriel:tok:with:colon , invalid , :empty ")
    assert parsed == {
        "giovani": "tok-1",
        "gabriel": "tok:with:colon",
    }


def test_resolve_operator_dev_legacy_and_named_tokens(monkeypatch):
    # Modo dev sem token
    _set_auth(monkeypatch)
    assert nexus_auth.resolve_operator(None) == "local-dev"
    assert nexus_auth.token_ok(None) is True

    # Token único legado
    _set_auth(monkeypatch, api_token="legacy-secret")
    assert nexus_auth.resolve_operator("legacy-secret") == "shared-token"
    assert nexus_auth.resolve_operator("wrong") is None
    assert nexus_auth.resolve_operator(None) is None

    # Múltiplos operadores nomeados
    _set_auth(
        monkeypatch,
        api_token="legacy-secret",
        operator_tokens={"giovani": "tok-gio", "gabriel": "tok-gab"},
    )
    assert nexus_auth.resolve_operator("tok-gio") == "giovani"
    assert nexus_auth.resolve_operator("tok-gab") == "gabriel"
    assert nexus_auth.resolve_operator("legacy-secret") == "shared-token"
    assert nexus_auth.resolve_operator("invalid-token") is None


def test_resolve_operator_uses_hmac_compare_digest(monkeypatch):
    _set_auth(monkeypatch, operator_tokens={"giovani": "tok-gio"})
    calls = []
    real_compare = hmac.compare_digest

    def _spy_compare(a, b):
        calls.append((a, b))
        return real_compare(a, b)

    monkeypatch.setattr(nexus_auth.hmac, "compare_digest", _spy_compare)
    assert nexus_auth.resolve_operator("tok-gio") == "giovani"
    assert calls == [("tok-gio", "tok-gio")]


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

    # Sem token -> 401
    unauth = client.post(f"/api/widget-decisions/{proposal_id}", json={"decision": "approved"})
    assert unauth.status_code == 401

    # Token inválido -> 401
    bad = client.post(
        f"/api/widget-decisions/{proposal_id}",
        headers={"X-Nexus-Token": "wrong"},
        json={"decision": "approved"},
    )
    assert bad.status_code == 401

    # Token nomeado -> 200 e operator_id propagado em resposta, telemetria e activity_log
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
    from action_packages.spec import parse_action_spec
    spec_sha = parse_action_spec((store.contract_dir("focus-light") / "plugin-spec.json").read_bytes()).spec_sha256.value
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

    unauth = client.post(f"/api/actions/candidates/{run_id}/approve", json={"sha256": backend_sha})
    assert unauth.status_code == 401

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
