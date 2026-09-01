"""Registro backend-authoritative de propostas que exigem decisão humana."""
from __future__ import annotations

import copy
import time
import uuid
from typing import Any, Literal


DECISION_TTL_SECONDS = 600


def _purge_expired(records: dict[str, dict], now: float) -> None:
    expired = [
        proposal_id
        for proposal_id, record in records.items()
        if now - float(record.get("created_monotonic", now)) > DECISION_TTL_SECONDS
    ]
    for proposal_id in expired:
        records.pop(proposal_id, None)


async def store_pending_widget_decision(
    ctx,
    *,
    layout: dict,
    expected_layout_signature: str | None,
    route: str,
    widget_types: list[str],
    plugin_namespaces: list[str],
    requested_operations: list[str],
    risk_level: str,
    candidate_ids: list[str],
    correlation_id: str,
) -> str:
    proposal_id = uuid.uuid4().hex
    now = time.monotonic()
    record = {
        "proposal_id": proposal_id,
        "created_monotonic": now,
        "layout": copy.deepcopy(layout),
        "expected_layout_signature": expected_layout_signature,
        "route": route,
        "widget_types": sorted({value for value in widget_types if value}),
        "plugin_namespaces": sorted({value for value in plugin_namespaces if value}),
        "requested_operations": list(dict.fromkeys(requested_operations)),
        "risk_level": risk_level,
        "candidate_ids": list(dict.fromkeys(candidate_ids)),
        "correlation_id": correlation_id,
        "capabilities": None,
        "state": "pending",
        "decision": None,
        "decision_event_id": None,
        "response": None,
        "http_status": None,
    }
    async with ctx.pending_widget_decision_lock:
        _purge_expired(ctx.pending_widget_decisions, now)
        ctx.pending_widget_decisions[proposal_id] = record
    return proposal_id


async def begin_widget_decision(
    ctx,
    proposal_id: str,
    decision: Literal["approved", "rejected"],
) -> tuple[Literal["accepted", "replay", "missing", "conflict"], dict | None]:
    """Reserva uma decisão; somente a primeira requisição pode produzir efeito."""
    now = time.monotonic()
    async with ctx.pending_widget_decision_lock:
        _purge_expired(ctx.pending_widget_decisions, now)
        record = ctx.pending_widget_decisions.get(proposal_id)
        if record is None:
            return "missing", None
        if record["state"] == "pending":
            record["state"] = "resolving"
            record["decision"] = decision
            record["decision_event_id"] = str(uuid.uuid4())
            record["decision_latency_ms"] = int((now - record["created_monotonic"]) * 1000)
            return "accepted", copy.deepcopy(record)
        if record["state"] == "settled" and record["decision"] == decision:
            return "replay", copy.deepcopy(record)
        return "conflict", copy.deepcopy(record)


async def complete_widget_decision(
    ctx,
    proposal_id: str,
    *,
    response: dict[str, Any],
    http_status: int,
) -> None:
    async with ctx.pending_widget_decision_lock:
        record = ctx.pending_widget_decisions.get(proposal_id)
        if record is None:
            return
        record["state"] = "settled"
        record["response"] = copy.deepcopy(response)
        record["http_status"] = http_status
