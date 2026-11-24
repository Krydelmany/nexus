"""Testes unitários de bloqueio de SSRF no HttpMonitorPlugin e em /api/update_config."""
from __future__ import annotations

import asyncio
import logging
import socket
from types import SimpleNamespace

import api_routes
from fastapi import FastAPI
from fastapi.testclient import TestClient
from nexus_context import NexusContext
from plugins.http_monitor import (
    HttpMonitorPlugin,
    validate_layout_http_monitor_urls,
    validate_public_url,
)
import pytest
import requests


def _fake_getaddrinfo_factory(mapping: dict[str, list[str]]):
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        if host not in mapping:
            raise socket.gaierror(f"Name not resolved: {host}")
        results = []
        for ip in mapping[host]:
            family = socket.AF_INET6 if ":" in ip else socket.AF_INET
            sockaddr = (ip, port or 80, 0, 0) if family == socket.AF_INET6 else (ip, port or 80)
            results.append((family, socket.SOCK_STREAM, 6, "", sockaddr))
        return results

    return _fake_getaddrinfo


@pytest.mark.parametrize(
    "blocked_url",
    [
        "http://127.0.0.1:8000/api/layout",
        "http://localhost:8000/health",
        "http://sub.localhost/secret",
        "http://10.0.0.1/admin",
        "http://192.168.1.1/status",
        "http://169.254.169.254/latest/meta-data/",
        "http://100.64.0.1/cgnat",
        "http://[::1]:8000/health",
        "http://[::ffff:127.0.0.1]/health",
        "http://[fe80::1]/link-local",
        "http://[fc00::1]/ula",
        "file:///etc/passwd",
        "ftp://example.com/data.json",
    ],
)
def test_validate_public_url_blocks_internal_non_global_and_bad_schemes(blocked_url):
    with pytest.raises(ValueError):
        validate_public_url(blocked_url)


def test_validate_public_url_blocks_dns_resolving_to_any_non_global_ip(monkeypatch):
    # Mesmo com um IP público na resposta DNS, qualquer IP não global deve bloquear.
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        _fake_getaddrinfo_factory({
            "mixed.example.com": ["93.184.216.34", "100.64.0.1"],
            "rebind.example.com": ["127.0.0.1"],
        }),
    )
    with pytest.raises(ValueError):
        validate_public_url("https://mixed.example.com/data.json")
    with pytest.raises(ValueError):
        validate_public_url("https://rebind.example.com/data.json")


def test_http_monitor_create_blocks_ssrf_without_calling_requests(monkeypatch):
    called = []
    monkeypatch.setattr(requests, "get", lambda *a, **kw: called.append((a, kw)))
    plugin = HttpMonitorPlugin()

    result = asyncio.run(plugin.execute("create", {
        "url": "http://127.0.0.1:8000/api/layout",
        "json_path": "columns",
        "label": "Local Leak",
    }))

    assert result["status"] == "error"
    assert called == []


def test_http_monitor_create_blocks_redirect_to_internal_ip(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        _fake_getaddrinfo_factory({"api.public.test": ["93.184.216.34"]}),
    )
    calls = []

    def _fake_get(url, timeout=8, allow_redirects=True):
        calls.append({"url": url, "allow_redirects": allow_redirects})
        return SimpleNamespace(
            status_code=302,
            is_redirect=True,
            is_permanent_redirect=False,
            headers={"Location": "http://127.0.0.1:8000/api/layout"},
        )

    monkeypatch.setattr(requests, "get", _fake_get)
    plugin = HttpMonitorPlugin()

    result = asyncio.run(plugin.execute("create", {
        "url": "https://api.public.test/redirect",
        "json_path": "price",
        "label": "Redirect Probe",
    }))

    assert result["status"] == "error"
    assert "Redirecionamentos" in result["message"]
    assert calls == [{"url": "https://api.public.test/redirect", "allow_redirects": False}]


def test_http_monitor_create_accepts_valid_public_url(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        _fake_getaddrinfo_factory({"api.public.test": ["93.184.216.34"]}),
    )
    calls = []

    class _OkResponse:
        status_code = 200
        is_redirect = False
        is_permanent_redirect = False

        def raise_for_status(self):
            return None

        def json(self):
            return {"bitcoin": {"usd": 95000}}

    def _fake_get(url, timeout=8, allow_redirects=True):
        calls.append({"url": url, "allow_redirects": allow_redirects})
        return _OkResponse()

    monkeypatch.setattr(requests, "get", _fake_get)
    plugin = HttpMonitorPlugin()

    result = asyncio.run(plugin.execute("create", {
        "url": "https://api.public.test/ticker",
        "json_path": "bitcoin.usd",
        "label": "Bitcoin",
        "unit": "USD",
    }))

    assert result["status"] == "success"
    assert result["widget"]["value"] == "95000"
    assert calls == [{"url": "https://api.public.test/ticker", "allow_redirects": False}]


def test_http_monitor_tick_blocks_internal_url_and_redirects(monkeypatch):
    called = []
    monkeypatch.setattr(requests, "get", lambda *a, **kw: called.append((a, kw)))
    plugin = HttpMonitorPlugin()

    state = {
        "type": "stat",
        "id": "hm-1",
        "_source_plugin": "http_monitor",
        "_url": "http://169.254.169.254/latest/meta-data/",
        "_json_path": "value",
        "_interval": 1,
        "_tick_counter": 0,
    }
    updated = asyncio.run(plugin.tick(state))
    assert updated["value"] == "URL bloqueada"
    assert called == []

    # Agora com URL pública cujo servidor responde 302 para IP interno:
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        _fake_getaddrinfo_factory({"api.public.test": ["93.184.216.34"]}),
    )

    def _redirect_get(url, timeout=10, allow_redirects=True):
        assert allow_redirects is False
        return SimpleNamespace(status_code=302, is_redirect=True, is_permanent_redirect=False)

    monkeypatch.setattr(requests, "get", _redirect_get)
    state_public = {**state, "_url": "https://api.public.test/r", "_tick_counter": 0}
    updated_redirect = asyncio.run(plugin.tick(state_public))
    assert updated_redirect["value"] == "Redirect bloqueado"


def test_update_config_rejects_injected_internal_stat_url_and_accepts_public(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        _fake_getaddrinfo_factory({"api.public.test": ["93.184.216.34"]}),
    )
    monkeypatch.setattr(api_routes, "save_layout", lambda *_a, **_kw: True)
    monkeypatch.setattr(api_routes, "log_event", lambda *_a, **_kw: True)

    class _Socket:
        def __init__(self):
            self.events = []

        async def emit(self, event, payload):
            self.events.append((event, payload))

    sio = _Socket()
    ctx = NexusContext(logger=logging.getLogger("test"), plugins={}, current_layout={"columns": 2, "widgets": []})
    app = FastAPI()
    api_routes.register_api_routes(app, sio, ctx)
    client = TestClient(app)

    bad = client.post("/api/update_config", json={
        "layout": {
            "columns": 2,
            "widgets": [{
                "id": "injected-1",
                "type": "stat",
                "_source_plugin": "http_monitor",
                "_url": "http://127.0.0.1:8000/api/layout",
                "_json_path": "columns",
            }],
        },
    })
    assert bad.status_code == 400
    assert sio.events == []

    good = client.post("/api/update_config", json={
        "layout": {
            "columns": 2,
            "widgets": [{
                "id": "valid-1",
                "type": "stat",
                "_source_plugin": "http_monitor",
                "_url": "https://api.public.test/ticker",
                "_json_path": "bitcoin.usd",
            }],
        },
    })
    assert good.status_code == 200
    assert good.json()["status"] == "ok"
    assert any(ev == "config_update" for ev, _ in sio.events)


def test_validate_layout_helper_ignores_non_url_widgets():
    validate_layout_http_monitor_urls({
        "columns": 2,
        "widgets": [{"id": "clock-1", "type": "clock"}],
    })
