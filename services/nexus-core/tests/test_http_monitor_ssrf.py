"""Testes de regressão SSRF, runtime on_tick, campo interval, DNS offline e weather/rollback."""
from __future__ import annotations

import asyncio
import logging
import socket
import time
from types import SimpleNamespace

import api_routes
from fastapi import FastAPI
from fastapi.testclient import TestClient
from nexus_context import NexusContext
from plugins.http_monitor import HttpMonitorPlugin
from plugins.weather import WeatherPlugin
import pytest
import requests
import runtime
from safe_http import (
    RedirectBlockedError,
    UnsafeUrlError,
    UrlResolutionError,
    resolve_public_ips_sync,
    validate_layout_urls_syntax,
    validate_public_url,
    validate_url_syntax,
)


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
        "http://2130706433/decimal-loopback",
        "http://0x7f000001/hex-loopback",
        "file:///etc/passwd",
        "ftp://example.com/data.json",
        # B2: bypass com barra invertida e credenciais (@ / userinfo)
        "http://127.0.0.1:8000\\@1.1.1.1/x",
        "https://127.0.0.1\\@api.public.test/x",
        "http://user:pass@1.1.1.1/secret",
        "https://1.1.1.1@127.0.0.1/secret",
        "http://api.public.test\\path",
    ],
)
def test_validate_url_syntax_blocks_internal_schemes_backslash_and_credentials(blocked_url):
    with pytest.raises(UnsafeUrlError):
        validate_url_syntax(blocked_url)
    with pytest.raises(UnsafeUrlError):
        validate_public_url(blocked_url)


def test_validate_public_url_blocks_dns_resolving_to_any_non_global_ip(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        _fake_getaddrinfo_factory({
            "mixed.example.com": ["93.184.216.34", "100.64.0.1"],
            "rebind.example.com": ["127.0.0.1"],
        }),
    )
    with pytest.raises(UnsafeUrlError):
        validate_public_url("https://mixed.example.com/data.json")
    with pytest.raises(UnsafeUrlError):
        validate_public_url("https://rebind.example.com/data.json")


def test_dns_lookup_enforces_timeout_without_hanging(monkeypatch):
    def _slow_dns(*_args, **_kwargs):
        time.sleep(0.5)
        return []

    monkeypatch.setattr(socket, "getaddrinfo", _slow_dns)
    t0 = time.monotonic()
    with pytest.raises(UrlResolutionError, match="Timeout"):
        resolve_public_ips_sync("slow.example.test", 443, dns_timeout=0.05)
    assert (time.monotonic() - t0) < 0.35


def test_http_monitor_create_blocks_ssrf_and_backslash_bypass_without_fetching(monkeypatch):
    called = []
    monkeypatch.setattr(requests, "get", lambda *a, **kw: called.append((a, kw)))
    plugin = HttpMonitorPlugin()

    for bad_url in (
        "http://127.0.0.1:8000/api/layout",
        "http://127.0.0.1:8000\\@1.1.1.1/x",
        "http://user@1.1.1.1/x",
        "http://example.com:0/x",
    ):
        result = asyncio.run(plugin.execute("create", {
            "url": bad_url,
            "json_path": "columns",
            "label": "Probe",
        }))
        assert result["status"] == "error"
    assert called == []


def test_http_monitor_create_blocks_redirect_and_preserves_interval_field(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        _fake_getaddrinfo_factory({"api.public.test": ["93.184.216.34"]}),
    )
    plugin = HttpMonitorPlugin()

    # Redirect 302 bloqueado
    redirect_calls = []

    def _redirect_get(url, timeout=8, allow_redirects=True):
        redirect_calls.append({"url": url, "allow_redirects": allow_redirects})
        return SimpleNamespace(
            status_code=302,
            is_redirect=True,
            is_permanent_redirect=False,
            headers={"Location": "http://127.0.0.1:8000/health"},
        )

    monkeypatch.setattr(requests, "get", _redirect_get)
    blocked = asyncio.run(plugin.execute("create", {
        "url": "https://api.public.test/redirect",
        "json_path": "price",
        "label": "Redirect Probe",
    }))
    assert blocked["status"] == "error"
    assert "Redirecionamentos" in blocked["message"]
    assert redirect_calls == [{"url": "https://api.public.test/redirect", "allow_redirects": False}]

    # URL pública válida grava 'interval' (B3) e não '_interval'
    class _OkResponse:
        status_code = 200
        is_redirect = False
        is_permanent_redirect = False

        def raise_for_status(self):
            return None

        def json(self):
            return {"bitcoin": {"usd": 95000}}

    monkeypatch.setattr(requests, "get", lambda url, timeout=8, allow_redirects=False: _OkResponse())
    ok = asyncio.run(plugin.execute("create", {
        "url": "https://api.public.test/ticker",
        "json_path": "bitcoin.usd",
        "label": "Bitcoin",
        "unit": "USD",
        "interval": 45,
    }))
    assert ok["status"] == "success"
    widget = ok["widget"]
    assert widget["value"] == "95000"
    assert widget["interval"] == 45
    assert "_interval" not in widget


def test_http_monitor_on_tick_enforces_ssrf_through_runtime_cycle(monkeypatch):
    """B1: runtime._run_tick_cycle chama on_tick e aplica proteção SSRF e bloqueio de redirect."""
    called = []
    monkeypatch.setattr(requests, "get", lambda *a, **kw: called.append((a, kw)))
    plugin = HttpMonitorPlugin()

    class _SilentLogger:
        def info(self, *a, **k): pass
        def warning(self, *a, **k): pass
        def error(self, *a, **k): pass
        def exception(self, *a, **k): pass
        def debug(self, *a, **k): pass

    class _FakeSocket:
        def __init__(self):
            self.emitted = []

        async def emit(self, event, data, to=None):
            self.emitted.append((event, data, to))

    widget = {
        "id": "hm-rt-1",
        "type": "stat",
        "value": "old",
        "interval": 1,
        "_tick_counter": 0,
        "_url": "http://127.0.0.1:8000\\@1.1.1.1/secret",
        "_json_path": "value",
    }
    ctx = NexusContext(
        logger=_SilentLogger(),
        plugins={"http_monitor": plugin},
        current_layout={"columns": 2, "widgets": [widget]},
    )
    ctx.widget_type_to_plugin = {"stat": "http_monitor"}
    monkeypatch.setattr(runtime, "save_layout", lambda *_a, **_kw: True)

    res = asyncio.run(runtime._run_tick_cycle(ctx, _FakeSocket(), runtime._TickLoopState()))
    assert res["errors"] == []
    assert ctx.current_layout["widgets"][0]["value"] == "URL bloqueada"
    assert called == []

    # Agora testa redirect no ciclo do runtime
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        _fake_getaddrinfo_factory({"api.public.test": ["93.184.216.34"]}),
    )

    def _redirect_get(url, timeout=10, allow_redirects=True):
        assert allow_redirects is False
        return SimpleNamespace(status_code=302, is_redirect=True, is_permanent_redirect=False)

    monkeypatch.setattr(requests, "get", _redirect_get)
    ctx.current_layout["widgets"][0]["_url"] = "https://api.public.test/r"
    ctx.current_layout["widgets"][0]["_tick_counter"] = 0
    asyncio.run(runtime._run_tick_cycle(ctx, _FakeSocket(), runtime._TickLoopState()))
    assert ctx.current_layout["widgets"][0]["value"] == "Redirect bloqueado"


def test_weather_on_tick_blocks_ssrf_and_redirects(monkeypatch):
    """C5: WeatherPlugin usa o mesmo cliente HTTP seguro no on_tick."""
    called = []
    monkeypatch.setattr("plugins.weather.requests.get", lambda *a, **kw: called.append((a, kw)))
    plugin = WeatherPlugin()

    base_weather = {
        "id": "weather_1",
        "type": "weather",
        "label": "Clima",
        "value": "22.0",
        "condition": "clear",
        "is_day": True,
        "temp_trend": "same",
        "forecast": [],
        "interval": 1,
        "_tick_counter": 0,
        "_url": "http://127.0.0.1:8000/internal",
    }
    res = asyncio.run(plugin.on_tick(base_weather))
    assert res["value"] == "22.0"
    assert called == []

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        _fake_getaddrinfo_factory({"api.open-meteo.com": ["93.184.216.34"]}),
    )

    def _redirect_get(url, timeout=5, allow_redirects=True):
        assert allow_redirects is False
        return SimpleNamespace(status_code=301, is_redirect=True, is_permanent_redirect=True)

    monkeypatch.setattr("plugins.weather.requests.get", _redirect_get)
    w_redir = {**base_weather, "_url": "https://api.open-meteo.com/v1/forecast?x=1"}
    res2 = asyncio.run(plugin.on_tick(w_redir))
    assert res2["value"] == "22.0"


def test_update_config_and_rollback_redo_block_forbidden_urls_but_allow_offline_public_hostname(monkeypatch):
    """C4 + C5: salvar/editar/restaurar offline não quebra se DNS falhar, mas rejeita URLs proibidas."""
    def _offline_dns(*_args, **_kwargs):
        raise socket.gaierror("offline")

    monkeypatch.setattr(socket, "getaddrinfo", _offline_dns)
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

    # URL interna ou com bypass \@ -> 400 mesmo offline
    for bad_url in ("http://127.0.0.1:8000/api/layout", "http://127.0.0.1:8000\\@1.1.1.1/x"):
        bad = client.post("/api/update_config", json={
            "layout": {
                "columns": 2,
                "widgets": [{
                    "id": "injected-1",
                    "type": "stat",
                    "_url": bad_url,
                    "_json_path": "columns",
                }],
            },
        })
        assert bad.status_code == 400
    assert sio.events == []

    # Hostname público legítimo (ex.: widget de clima) pode ser editado offline sem depender de DNS
    offline_ok = client.post("/api/update_config", json={
        "layout": {
            "columns": 2,
            "widgets": [{
                "id": "weather-1",
                "type": "weather",
                "_url": "https://api.open-meteo.com/v1/forecast?latitude=-21.2&longitude=-50.4",
            }],
        },
    })
    assert offline_ok.status_code == 200
    assert offline_ok.json()["status"] == "ok"

    # Rollback / Redo rejeitam layout histórico contendo URL interna (C5)
    poisoned = {
        "columns": 2,
        "widgets": [{"id": "old-bad", "type": "weather", "_url": "http://169.254.169.254/latest/meta-data/"}],
    }
    monkeypatch.setattr(api_routes, "rollback_layout", lambda steps: poisoned)
    monkeypatch.setattr(api_routes, "redo_layout", lambda: poisoned)

    rb = client.post("/api/layout/rollback", json={"steps": 1})
    assert rb.status_code == 400
    rd = client.post("/api/layout/redo")
    assert rd.status_code == 400


def test_validate_layout_helper_ignores_non_url_widgets():
    validate_layout_urls_syntax({
        "columns": 2,
        "widgets": [{"id": "clock-1", "type": "clock"}],
    })


def test_validate_url_syntax_raises_unsafe_url_error_on_malformed_ipv6():
    """A5: URL malformada (ex.: http://[::1) lança UnsafeUrlError, nunca ValueError cru."""
    for malformed in ("http://[::1", "http://[::1:80/", "http://example.com:99999/"):
        with pytest.raises(UnsafeUrlError) as exc_info:
            validate_url_syntax(malformed)
        assert type(exc_info.value) is UnsafeUrlError


def test_widget_config_allows_empty_or_local_url_for_iframe_while_server_url_stays_blocked(monkeypatch):
    """A4: _config.url alimenta apenas o iframe (aceita vazio/local); _url no layout segue protegido."""
    monkeypatch.setattr(api_routes, "save_layout", lambda *_a, **_kw: True)
    monkeypatch.setattr(api_routes, "log_event", lambda *_a, **_kw: True)

    class _Socket:
        async def emit(self, *_a, **_kw):
            return None

    ctx = NexusContext(
        logger=logging.getLogger("test"),
        plugins={},
        current_layout={
            "columns": 2,
            "widgets": [{"id": "html-1", "type": "html", "html": "<div>ok</div>", "_config": {}}],
        },
    )
    app = FastAPI()
    api_routes.register_api_routes(app, _Socket(), ctx)
    client = TestClient(app)

    for cfg in ({"url": ""}, {"url": "http://127.0.0.1:3000/embed"}):
        resp = client.post("/api/widget/config", json={"widget_id": "html-1", "config": cfg})
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"
        assert ctx.current_layout["widgets"][0]["_config"] == cfg


def test_rollback_and_redo_validate_before_mutating_disk_history(monkeypatch, tmp_path):
    """A5: HTTP 400 em rollback/redo preserva layout_history.json e layout_redo.json intactos."""
    import json
    import layout_store

    layout_file = tmp_path / "layout.json"
    history_file = tmp_path / "layout_history.json"
    redo_file = tmp_path / "layout_redo.json"

    safe_layout = {"columns": 2, "widgets": [{"id": "clock-1", "type": "clock", "gridColumn": 0, "gridRow": 0}]}
    poisoned_layout = {
        "columns": 2,
        "widgets": [{"id": "bad-1", "type": "weather", "_url": "http://169.254.169.254/latest/meta-data/"}],
    }

    layout_file.write_text(json.dumps({"version": "1.0", "layout": safe_layout}), encoding="utf-8")
    initial_history = json.dumps({"version": "1.0", "entries": [{"seq": 1, "summary": "old", "layout": poisoned_layout}]})
    initial_redo = json.dumps({"version": "1.0", "entries": [{"layout": poisoned_layout}]})
    history_file.write_text(initial_history, encoding="utf-8")
    redo_file.write_text(initial_redo, encoding="utf-8")

    monkeypatch.setattr(layout_store, "LAYOUT_FILE", str(layout_file))
    monkeypatch.setattr(layout_store, "LAYOUT_HISTORY_FILE", str(history_file))
    monkeypatch.setattr(layout_store, "LAYOUT_REDO_FILE", str(redo_file))
    monkeypatch.setattr(api_routes, "log_event", lambda *_a, **_kw: True)

    class _Socket:
        async def emit(self, *_a, **_kw):
            return None

    ctx = NexusContext(logger=logging.getLogger("test"), plugins={}, current_layout=safe_layout)
    app = FastAPI()
    api_routes.register_api_routes(app, _Socket(), ctx)
    client = TestClient(app)

    rb = client.post("/api/layout/rollback", json={"steps": 1})
    assert rb.status_code == 400
    assert history_file.read_text(encoding="utf-8") == initial_history
    assert redo_file.read_text(encoding="utf-8") == initial_redo
    assert ctx.current_layout == safe_layout

    rd = client.post("/api/layout/redo")
    assert rd.status_code == 400
    assert history_file.read_text(encoding="utf-8") == initial_history
    assert redo_file.read_text(encoding="utf-8") == initial_redo
    assert ctx.current_layout == safe_layout
