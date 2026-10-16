"""Diário de atividade do Nexus: o que aconteceu no painel, em linguagem humana.

Não é a telemetria de pesquisa (`metrics.py`, esquema estrito para o dataset do TCC) nem o
log técnico (`logger.py`, texto para quem depura). Aqui cada linha é uma frase que a pessoa
leria sobre o próprio painel — "Widget redimensionado", "Assistente alterou o painel",
"Dispositivo desconectado" — com quem fez (você, o assistente, o dispositivo, o sistema).

    {"id": "a1b2c3d4e5f6", "ts": "2026-10-16T12:00:00.123Z",
     "category": "panel" | "assistant" | "device" | "system",
     "kind": "resize_widget", "title": "Widget redimensionado", "detail": "…",
     "actor": "user" | "assistant" | "device" | "system",
     "severity": "info" | "warning" | "error", "meta": {…}}

Persistência: JSONL em ``logs/activity.jsonl``, com teto de ``MAX_EVENTS`` (compactado em
lotes). Gravar é "melhor esforço": uma falha aqui nunca derruba a operação registrada.
Texto livre do usuário (o pedido ao assistente) é guardado truncado, em arquivo local.
"""
from __future__ import annotations

import asyncio
import json
import threading
import uuid
from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from logger import get_logger

_logger = get_logger("activity_log")

MAX_EVENTS = 500
_COMPACT_EVERY = 100
_FILE = Path(__file__).parent / "logs" / "activity.jsonl"

CATEGORIES = ("panel", "assistant", "device", "system")
ACTORS = ("user", "assistant", "device", "system")
SEVERITIES = ("info", "warning", "error")

_TITLE_MAX = 120
_DETAIL_MAX = 240
_META_KEYS_MAX = 8

_lock = threading.RLock()
_events: deque[dict[str, Any]] | None = None  # carregado do disco na primeira leitura/escrita
_since_compact = 0
_broadcast: tuple[Any, asyncio.AbstractEventLoop] | None = None
_actor: ContextVar[str] = ContextVar("nexus_activity_actor", default="user")


# ---------------------------------------------------------------------------
# Quem está agindo
# ---------------------------------------------------------------------------

@contextmanager
def acting_as(actor: str) -> Iterator[None]:
    """Marca os eventos gravados dentro do bloco como feitos por `actor`."""
    token = _actor.set(actor if actor in ACTORS else "system")
    try:
        yield
    finally:
        _actor.reset(token)


# ---------------------------------------------------------------------------
# Estado e disco
# ---------------------------------------------------------------------------

def _clip(text: Any, limit: int) -> str:
    value = " ".join(str(text).split())
    return value if len(value) <= limit else value[: limit - 1].rstrip() + "…"


def _clean_meta(meta: dict[str, Any] | None) -> dict[str, Any]:
    clean: dict[str, Any] = {}
    for key, value in (meta or {}).items():
        if len(clean) >= _META_KEYS_MAX:
            break
        if isinstance(value, (bool, int, float)) or value is None:
            clean[str(key)] = value
        elif isinstance(value, str):
            clean[str(key)] = _clip(value, 80)
    return clean


def _load() -> deque[dict[str, Any]]:
    global _events
    with _lock:
        if _events is not None:
            return _events
        loaded: deque[dict[str, Any]] = deque(maxlen=MAX_EVENTS)
        try:
            for line in _FILE.read_text(encoding="utf-8").splitlines():
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(entry, dict) and entry.get("id") and entry.get("kind") and entry.get("title"):
                    loaded.append(entry)
        except FileNotFoundError:
            pass
        except OSError:
            _logger.warning("Não foi possível ler %s", _FILE, exc_info=True)
        _events = loaded
        return _events


def _append_to_disk(event: dict[str, Any]) -> None:
    global _since_compact
    _FILE.parent.mkdir(parents=True, exist_ok=True)
    with _FILE.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, ensure_ascii=False) + "\n")
    _since_compact += 1
    if _since_compact >= _COMPACT_EVERY:
        _rewrite_from_memory()


def _rewrite_from_memory() -> None:
    global _since_compact
    temp = _FILE.with_suffix(".jsonl.tmp")
    body = "".join(json.dumps(event, ensure_ascii=False) + "\n" for event in (_events or ()))
    temp.write_text(body, encoding="utf-8")
    temp.replace(_FILE)
    _since_compact = 0


def reset() -> None:
    """Descarta o estado em memória (o arquivo fica): simula uma reinicialização nos testes."""
    global _events, _since_compact
    with _lock:
        _events = None
        _since_compact = 0


# ---------------------------------------------------------------------------
# Tempo real
# ---------------------------------------------------------------------------

def configure_broadcast(sio: Any) -> None:
    """Liga o envio ao vivo (`activity_event`) para os clientes conectados.

    Deve ser chamado de dentro do loop do servidor. `None` desliga.
    """
    global _broadcast
    _broadcast = (sio, asyncio.get_running_loop()) if sio is not None else None


def _push(event: dict[str, Any]) -> None:
    target = _broadcast
    if target is None:
        return
    sio, loop = target
    try:
        coroutine = sio.emit("activity_event", event)
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is loop:
            loop.create_task(coroutine)
        else:
            asyncio.run_coroutine_threadsafe(coroutine, loop)
    except Exception:  # noqa: BLE001 — o envio ao vivo é opcional
        _logger.warning("Falha ao enviar activity_event", exc_info=True)


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

def record(
    kind: str,
    title: str,
    *,
    category: str = "system",
    actor: str | None = None,
    severity: str = "info",
    detail: str | None = None,
    widget_id: str | None = None,
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Grava um evento e o devolve. Nunca levanta: sem disco, o evento fica só em memória."""
    resolved_actor = _actor.get() if actor is None else actor
    event: dict[str, Any] = {
        "id": uuid.uuid4().hex[:12],
        "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "category": category if category in CATEGORIES else "system",
        "kind": _clip(kind, 60),
        "title": _clip(title, _TITLE_MAX),
        "actor": resolved_actor if resolved_actor in ACTORS else "system",
        "severity": severity if severity in SEVERITIES else "info",
    }
    if detail:
        event["detail"] = _clip(detail, _DETAIL_MAX)
    if widget_id:
        event["widget_id"] = _clip(widget_id, 80)
    clean_meta = _clean_meta(meta)
    if clean_meta:
        event["meta"] = clean_meta

    with _lock:
        _load().append(event)
        try:
            _append_to_disk(event)
        except Exception:  # noqa: BLE001 — registrar nunca derruba a operação registrada
            _logger.warning("Não foi possível gravar o diário de atividade", exc_info=True)
    _push(event)
    return event


def list_events(
    *,
    limit: int = 100,
    before: str | None = None,
    category: str | None = None,
    problems_only: bool = False,
) -> dict[str, Any]:
    """Eventos do mais novo para o mais antigo. `before` pagina para trás a partir de um id."""
    limit = max(1, min(int(limit), 200))
    with _lock:
        chronological = list(_load())

    if category in CATEGORIES:
        chronological = [event for event in chronological if event["category"] == category]
    if problems_only:
        chronological = [event for event in chronological if event.get("severity") in ("warning", "error")]
    total = len(chronological)

    newest_first = chronological[::-1]
    if before:
        ids = [event["id"] for event in newest_first]
        if before in ids:
            newest_first = newest_first[ids.index(before) + 1:]
    return {"events": newest_first[:limit], "total": total}


def clear() -> None:
    """Apaga o diário (memória e disco)."""
    with _lock:
        _load().clear()
        try:
            _FILE.parent.mkdir(parents=True, exist_ok=True)
            _FILE.write_text("", encoding="utf-8")
        except OSError:
            _logger.warning("Não foi possível limpar o diário de atividade", exc_info=True)


# ---------------------------------------------------------------------------
# Eventos com frase pronta (um lugar só para o texto que a pessoa lê)
# ---------------------------------------------------------------------------

_PANEL_TITLES = {
    "resize_widget": "Widget redimensionado",
    "move_widget": "Widget movido",
    "remove_widget": "Widget removido",
    "add_widget": "Widget adicionado",
    "reorder_widget": "Widget reorganizado",
    "update_widget_config": "Conteúdo do widget atualizado",
    "apply_skin": "Aparência alterada",
    "rollback": "Alteração desfeita",
    "redo": "Alteração refeita",
    "button_press": "Widget atualizado por um toque",
}
# Estado interativo de widgets HTML muda a cada toque: ruído, não história do painel.
_SILENT_OPERATIONS = frozenset({"html_widget_state"})


def record_layout_change(operation: str, summary: str = "") -> dict[str, Any] | None:
    """Chamado por `layout_store.save_layout` quando uma mudança nomeada é persistida."""
    if not operation or operation in _SILENT_OPERATIONS:
        return None
    return record(
        operation,
        _PANEL_TITLES.get(operation, "Painel atualizado"),
        category="panel",
        detail=summary or None,
    )


def record_assistant_turn(
    *,
    prompt: str | None,
    changes: list[str],
    auto_approve: bool | None,
    risk_level: str | None,
    duration_ms: int,
    provider: str | None = None,
    model: str | None = None,
    fallback_used: bool = False,
) -> dict[str, Any]:
    """Um pedido ao assistente e o que ele fez com ele."""
    if changes and auto_approve is False:
        title = "Assistente propôs uma alteração"
    elif changes:
        title = "Assistente alterou o painel"
    else:
        title = "Assistente respondeu"
    parts = []
    if prompt:
        parts.append(f"“{_clip(prompt, 110)}”")
    if changes:
        parts.append(_clip("; ".join(changes[:3]), 120))
    return record(
        "assistant_request",
        title,
        category="assistant",
        actor="assistant",
        detail=" → ".join(parts) or None,
        meta={
            "auto_approve": auto_approve,
            "risk": risk_level,
            "ms": duration_ms,
            "provider": provider,
            "model": model,
            "fallback": fallback_used or None,
        },
    )


def record_assistant_failure(*, prompt: str | None, message: str) -> dict[str, Any]:
    """O assistente não conseguiu responder (provedor fora do ar, chave ausente…)."""
    parts = []
    if prompt:
        parts.append(f"“{_clip(prompt, 110)}”")
    parts.append(_clip(message, 110))
    return record(
        "assistant_failed",
        "O assistente não conseguiu responder",
        category="assistant",
        actor="assistant",
        severity="error",
        detail=" → ".join(parts),
    )
