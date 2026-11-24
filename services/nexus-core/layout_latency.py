"""Single-clock end-to-end layout broadcast -> device paint latency tracking.

The Core stamps every ``config_update`` with a unique ``trace_id`` and a server
monotonic timestamp (``t_server_emit_ms``). When the Device finishes painting
the updated layout (double ``requestAnimationFrame``), it echoes ``trace_id``
and ``t_server_emit_ms`` via ``layout_render_ack``. The Core computes
``e2e_render_ms`` on the same monotonic clock, avoiding clock skew between
PC, Raspberry Pi, and smartphone.
"""
from __future__ import annotations

import math
import time
import uuid
from typing import Any

MAX_PENDING_TRACES = 256
TRACE_TTL_MS = 60_000.0
MAX_RECENT_MEASUREMENTS = 200
_TIMESTAMP_TOLERANCE_MS = 0.01


def now_monotonic_ms() -> float:
    """Server monotonic clock in milliseconds."""
    return round(time.monotonic() * 1000.0, 3)


def _prune_pending(pending: dict[str, dict[str, Any]], now_ms: float) -> None:
    expired = [
        trace_id
        for trace_id, entry in pending.items()
        if now_ms - float(entry.get("t_server_emit_ms", 0.0)) > TRACE_TTL_MS
    ]
    for trace_id in expired:
        pending.pop(trace_id, None)
    while len(pending) >= MAX_PENDING_TRACES:
        oldest_key = next(iter(pending))
        pending.pop(oldest_key, None)


def register_layout_trace(
    ctx,
    *,
    operation: str | None = None,
    widget_count: int | None = None,
    now_ms: float | None = None,
) -> dict[str, Any]:
    """Create and record a pending layout trace on ``ctx``."""
    emit_ms = now_monotonic_ms() if now_ms is None else round(float(now_ms), 3)
    trace_id = uuid.uuid4().hex
    pending = getattr(ctx, "pending_layout_traces", None)
    if pending is None:
        pending = {}
        ctx.pending_layout_traces = pending
    _prune_pending(pending, emit_ms)
    pending[trace_id] = {
        "t_server_emit_ms": emit_ms,
        "operation": (operation or None) if isinstance(operation, str) else None,
        "widget_count": widget_count if isinstance(widget_count, int) and widget_count >= 0 else None,
        "acked_sids": set(),
    }
    ctx.last_layout_trace = {"trace_id": trace_id, "t_server_emit_ms": emit_ms}
    return {"trace_id": trace_id, "t_server_emit_ms": emit_ms}


def consume_layout_ack(
    ctx,
    payload: Any,
    *,
    device_sid: str,
    now_ms: float | None = None,
) -> dict[str, Any] | None:
    """Validate an incoming ``layout_render_ack`` and return the measurement record, or None if invalid/duplicate."""
    if not isinstance(payload, dict):
        return None
    trace_id = payload.get("trace_id")
    raw_emit = payload.get("t_server_emit_ms")
    if not isinstance(trace_id, str) or not trace_id.strip() or len(trace_id) > 64:
        return None
    if isinstance(raw_emit, bool) or not isinstance(raw_emit, (int, float)):
        return None
    emit_ms = float(raw_emit)
    if not math.isfinite(emit_ms) or emit_ms < 0:
        return None

    pending = getattr(ctx, "pending_layout_traces", None)
    if not isinstance(pending, dict):
        return None

    ack_ms = now_monotonic_ms() if now_ms is None else round(float(now_ms), 3)
    _prune_pending(pending, ack_ms)

    entry = pending.get(trace_id)
    if entry is None:
        return None

    expected_emit_ms = float(entry["t_server_emit_ms"])
    if abs(emit_ms - expected_emit_ms) > _TIMESTAMP_TOLERANCE_MS:
        return None

    acked_sids = entry.setdefault("acked_sids", set())
    if device_sid in acked_sids:
        return None

    e2e_render_ms = round(ack_ms - expected_emit_ms, 3)
    if e2e_render_ms < 0:
        return None

    acked_sids.add(device_sid)
    record = {
        "trace_id": trace_id,
        "t_server_emit_ms": expected_emit_ms,
        "t_server_ack_ms": ack_ms,
        "e2e_render_ms": e2e_render_ms,
        "operation": entry.get("operation"),
        "widget_count": entry.get("widget_count"),
        "device_sid": device_sid,
    }

    recent = getattr(ctx, "recent_e2e_latencies", None)
    if recent is None:
        recent = []
        ctx.recent_e2e_latencies = recent
    recent.append(record)
    if len(recent) > MAX_RECENT_MEASUREMENTS:
        del recent[:-MAX_RECENT_MEASUREMENTS]

    return record
