"""Writer e leitura compatível da telemetria versionada do Nexus.

Eventos novos são escritos exclusivamente em ``logs/metrics.v1.jsonl`` com o
envelope de :mod:`telemetry_schema`. O ``metrics.jsonl`` legado nunca é aberto
para escrita; o leitor ainda aceita linhas planas para preservar o dashboard e
os testes enquanto a migração histórica não é executada.
"""
import asyncio
import inspect
import itertools
import json
from collections import defaultdict
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator
from uuid import UUID, uuid4

from logger import get_logger
from telemetry_schema import (
    SCHEMA_VERSION,
    TelemetryEnvelope,
    TelemetryValidationError,
    validate_event_payload,
)

_LOG_FILE = Path(__file__).parent / "logs" / "metrics.v1.jsonl"
_LOGGER = get_logger("metrics")

# Queue assíncrona — criada no nível de módulo, compatível com Python 3.10+
# sem necessidade de loop ativo na criação.
_queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue(maxsize=10000)
_process_run_id = uuid4()
_sequence = itertools.count(1)
_correlation_id: ContextVar[UUID | None] = ContextVar("telemetry_correlation_id", default=None)
_writer_task: asyncio.Task | None = None


@dataclass
class _WriterHealth:
    accepted: int = 0
    dropped_queue_full: int = 0
    rejected_validation: int = 0
    write_failures: int = 0
    shutdown_timeouts: int = 0
    last_error: str | None = None


_health = _WriterHealth()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _coerce_uuid(value: UUID | str | None) -> UUID | None:
    if value is None or isinstance(value, UUID):
        return value
    return UUID(value)


def _caller_source() -> str:
    """Deriva uma origem confiável sem depender de dados fornecidos pelo cliente."""
    frame = inspect.currentframe()
    try:
        caller = frame.f_back.f_back if frame and frame.f_back else None
        module = caller.f_globals.get("__name__") if caller else None
    finally:
        del frame
    normalized = str(module or "unknown").replace("__main__", "main")
    return f"nexus-core.{normalized}"


@contextmanager
def telemetry_scope(correlation_id: UUID | str | None = None) -> Iterator[UUID]:
    """Propaga um ``correlation_id`` ao longo de um request/turno assíncrono."""
    resolved = _coerce_uuid(correlation_id) or uuid4()
    token = _correlation_id.set(resolved)
    try:
        yield resolved
    finally:
        _correlation_id.reset(token)


def telemetry_health() -> dict[str, int | str | None]:
    """Estado observável do writer; não depende da própria fila de métricas."""
    state = asdict(_health)
    state["queue_size"] = _queue.qsize()
    state["queue_capacity"] = _queue.maxsize
    state["process_run_id"] = str(_process_run_id)
    return state


def current_correlation_id() -> UUID | None:
    """ID do escopo atual, quando o evento pertence a um request/turno."""
    return _correlation_id.get()


def log_event(
    event_type: str,
    *,
    correlation_id: UUID | str | None = None,
    causation_id: UUID | str | None = None,
    session_id: str | None = None,
    telemetry_source: str | None = None,
    telemetry_event_id: UUID | str | None = None,
    **data,
) -> bool:
    """
    Enfileira um evento validado. Nunca propaga falhas ao fluxo principal, mas
    retorna ``False`` e atualiza ``telemetry_health`` quando a observação não
    pôde ser preservada.
    """
    try:
        occurred_at = _utc_now()
        payload = validate_event_payload(event_type, data)
        entry = TelemetryEnvelope(
            event_id=_coerce_uuid(telemetry_event_id) or uuid4(),
            type=event_type,
            source=telemetry_source or _caller_source(),
            occurred_at=occurred_at,
            observed_at=occurred_at,
            process_run_id=_process_run_id,
            sequence=next(_sequence),
            correlation_id=_coerce_uuid(correlation_id) or _correlation_id.get() or uuid4(),
            causation_id=_coerce_uuid(causation_id),
            session_id=session_id,
            data=payload,
        ).model_dump(mode="json")
        _queue.put_nowait(entry)
        _health.accepted += 1
        return True
    except asyncio.QueueFull:
        _health.dropped_queue_full += 1
        _health.last_error = "queue_full"
        _LOGGER.error("Telemetry event dropped because the queue is full: %s", event_type)
    except (TelemetryValidationError, ValueError) as exc:
        _health.rejected_validation += 1
        _health.last_error = str(exc)
        _LOGGER.error("Telemetry event rejected: %s", exc)
    except Exception as exc:
        _health.rejected_validation += 1
        _health.last_error = f"unexpected_emit_error:{type(exc).__name__}"
        _LOGGER.exception("Unexpected telemetry emission failure for %s", event_type)
    return False


async def _metric_writer() -> None:
    """Coroutine em background: drena a queue e escreve em disco."""
    _LOG_FILE.parent.mkdir(exist_ok=True)
    while True:
        entry = None
        got_item = False
        try:
            entry = await _queue.get()
            got_item = True
            if entry is None:  # sentinel de shutdown
                break
            with open(_LOG_FILE, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            _health.write_failures += 1
            _health.last_error = f"write_error:{type(exc).__name__}"
            _LOGGER.exception("Telemetry writer failed to persist an event")
        finally:
            if got_item:
                _queue.task_done()


def start_writer(*, output_path: Path | None = None) -> asyncio.Task:
    """
    Inicia o writer assíncrono de métricas.
    Deve ser chamado a partir de um contexto async (ex: lifespan do servidor).
    Retorna a Task para que o chamador possa cancelá-la no shutdown.
    """
    global _writer_task, _LOG_FILE
    if _writer_task and not _writer_task.done():
        if output_path is not None and output_path != _LOG_FILE:
            raise ValueError("cannot change output of an active metrics writer")
        return _writer_task
    if output_path is not None:
        _LOG_FILE = Path(output_path)
    _writer_task = asyncio.create_task(_metric_writer(), name="metrics-writer")
    return _writer_task


async def stop_writer(task: asyncio.Task | None = None, *, timeout: float = 5.0) -> bool:
    """Drena a fila e encerra o writer sem perder eventos já aceitos.

    O chamador deve parar os produtores antes desta função. Caso o disco fique
    indisponível, o timeout deixa a perda explícita em ``telemetry_health`` em
    vez de cancelar silenciosamente a task no meio da fila.
    """
    global _writer_task
    writer = task or _writer_task
    if writer is None:
        return True
    if writer.done():
        await asyncio.gather(writer, return_exceptions=True)
        return True

    try:
        await asyncio.wait_for(_queue.put(None), timeout=timeout)
        await asyncio.wait_for(_queue.join(), timeout=timeout)
        await asyncio.wait_for(writer, timeout=timeout)
        return True
    except asyncio.TimeoutError:
        _health.shutdown_timeouts += 1
        _health.last_error = "shutdown_timeout"
        _LOGGER.error("Telemetry writer did not drain before shutdown timeout")
        return False
    finally:
        if writer.done() and writer is _writer_task:
            _writer_task = None


# --- Leitura e agregação ---

def _mean(values: list) -> float:
    return sum(values) / len(values) if values else 0.0


def _p95(values: list) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    return s[min(int(len(s) * 0.95), len(s) - 1)]


def _llm_cohorts(events: list[dict]) -> list[dict]:
    """Agrega chamadas comparáveis por modelo e versão do prompt.

    Eventos antigos continuam no total geral, mas não entram aqui sem ambos os
    identificadores. Isso evita comparar telemetria incompleta com as coortes
    instrumentadas mais recentes.
    """
    grouped: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for event in events:
        model = event.get("model")
        prompt_version = event.get("prompt_version")
        if isinstance(model, str) and model and isinstance(prompt_version, str) and prompt_version:
            grouped[(model, prompt_version)].append(event)

    cohorts: list[dict] = []
    for (model, prompt_version), calls in grouped.items():
        ok = [event for event in calls if not event.get("error")]
        tool_counts = [
            event["tool_count"]
            for event in ok
            if isinstance(event.get("tool_count"), (int, float))
        ]
        cohorts.append({
            "model": model,
            "prompt_version": prompt_version,
            "total": len(calls),
            "errors": len(calls) - len(ok),
            "tool_count_mean": round(_mean(tool_counts), 1) if tool_counts else None,
            "instrumented_count": len(tool_counts),
            "tokens_in_mean": round(_mean([event.get("tokens_in", 0) for event in ok])),
            "gemini_mean_ms": round(_mean([
                event["t_llm_ms"] for event in ok if event.get("t_llm_ms") is not None
            ])),
            "last_seen": max((str(event.get("ts") or "") for event in calls), default=""),
        })
    return sorted(cohorts, key=lambda cohort: cohort["last_seen"], reverse=True)


def _normalize_event(entry: dict[str, Any]) -> dict[str, Any]:
    """Adapta envelope v1 à view plana consumida pelo dashboard atual.

    A view não é o dataset acadêmico: mantém ``ts`` e os campos do payload no
    topo somente para não introduzir uma quebra visual durante o cutover.
    """
    if entry.get("schema_version") == SCHEMA_VERSION and isinstance(entry.get("data"), dict):
        normalized = dict(entry["data"])
        normalized.update({
            "ts": entry.get("occurred_at"),
            "type": entry.get("type"),
            "event_id": entry.get("event_id"),
            "schema_version": entry.get("schema_version"),
            "correlation_id": entry.get("correlation_id"),
            "causation_id": entry.get("causation_id"),
        })
        return normalized
    return entry


def _load_events(tail: int = 2000) -> list[dict]:
    if not _LOG_FILE.exists():
        return []
    lines = _LOG_FILE.read_text(encoding="utf-8").splitlines()
    if tail:
        lines = lines[-tail:]
    events = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
            if isinstance(entry, dict):
                events.append(_normalize_event(entry))
        except json.JSONDecodeError:
            continue
    return events


def read_metrics(tail: int = 2000, current_layout: dict | None = None) -> dict:
    """Lê o JSONL e retorna stats agregados junto ao estado vivo disponível."""
    events = _load_events(tail)
    if not events:
        return {"empty": True}

    by_type: dict[str, list] = defaultdict(list)
    for e in events:
        by_type[e.get("type", "unknown")].append(e)

    llm = by_type.get("llm_call", [])
    actions = by_type.get("user_action", [])
    ticks = by_type.get("tick_cycle", [])
    health = by_type.get("api_health", [])
    applied = by_type.get("layout_applied", [])
    layout_changes = by_type.get("layout_change", [])

    # --- LLM ---
    llm_ok = [e for e in llm if not e.get("error")]
    llm_auto = [e for e in llm_ok if e.get("auto_approve") is True]
    risk_counts: dict[str, int] = defaultdict(int)
    for e in llm_ok:
        if e.get("risk_level"):
            risk_counts[e["risk_level"]] += 1
    llm_latencies = [e["t_total_ms"] for e in llm_ok if e.get("t_total_ms")]
    llm_gemini = [e["t_llm_ms"] for e in llm_ok if e.get("t_llm_ms")]
    llm_tool_counts = [
        e["tool_count"]
        for e in llm_ok
        if isinstance(e.get("tool_count"), (int, float))
    ]
    plugin_counts: dict[str, int] = defaultdict(int)
    for e in llm_ok:
        if e.get("plugin"):
            plugin_counts[e["plugin"]] += 1

    # --- Fast Path ---
    act_ok = [e for e in actions if not e.get("error")]
    act_latencies = [e["t_response_ms"] for e in act_ok if e.get("t_response_ms") is not None]
    cmd_counts: dict[str, int] = defaultdict(int)
    for e in actions:
        if e.get("command"):
            cmd_counts[e["command"]] += 1

    # --- Tick ---
    # Eventos novos agregam até 60 ciclos numa linha para não transformar o
    # metrics.jsonl num log de heartbeat. Eventos antigos (uma linha por ciclo)
    # continuam compatíveis pelo fallback de um ciclo/t_tick_ms.
    tick_durations: list[int | float] = []
    tick_total_cycles = 0
    tick_error_cycles = 0
    for e in ticks:
        durations = e.get("durations_ms")
        if isinstance(durations, list):
            valid_durations = [value for value in durations if isinstance(value, (int, float))]
            tick_durations.extend(valid_durations)
            tick_total_cycles += int(e.get("cycles") or len(valid_durations))
        else:
            if e.get("t_tick_ms") is not None:
                tick_durations.append(e["t_tick_ms"])
            tick_total_cycles += int(e.get("cycles") or 1)
        tick_error_cycles += int(e.get("error_cycles") or (1 if e.get("errors") else 0))
    slowest: dict[str, list] = defaultdict(list)
    for e in ticks:
        if e.get("slowest_plugin") and e.get("slowest_ms"):
            slowest[e["slowest_plugin"]].append(e["slowest_ms"])

    # --- API Health ---
    health_ok = [e for e in health if e.get("success")]
    health_latencies = [e["t_response_ms"] for e in health_ok if e.get("t_response_ms") is not None]
    domain_stats: dict[str, dict] = defaultdict(lambda: {"ok": 0, "fail": 0, "times": []})
    for e in health:
        try:
            domain = e.get("url", "").split("/")[2]
        except IndexError:
            domain = "unknown"
        if e.get("success"):
            domain_stats[domain]["ok"] += 1
            if e.get("t_response_ms"):
                domain_stats[domain]["times"].append(e["t_response_ms"])
        else:
            domain_stats[domain]["fail"] += 1

    return {
        "period": {
            "first": events[0].get("ts"),
            "last": events[-1].get("ts"),
            "event_count": len(events),
        },
        "llm": {
            "total": len(llm),
            "errors": len(llm) - len(llm_ok),
            "auto_approve_rate": round(len(llm_auto) / len(llm_ok), 3) if llm_ok else 0,
            "risk_distribution": {lvl: risk_counts.get(lvl, 0) for lvl in ("low", "medium", "high", "critical")},
            "latency_mean_ms": round(_mean(llm_latencies)),
            "latency_p95_ms": round(_p95(llm_latencies)),
            "gemini_mean_ms": round(_mean(llm_gemini)),
            "tokens_in_mean": round(_mean([e.get("tokens_in", 0) for e in llm_ok])),
            "tokens_out_mean": round(_mean([e.get("tokens_out", 0) for e in llm_ok])),
            "tool_count_mean": round(_mean(llm_tool_counts), 1) if llm_tool_counts else None,
            "instrumented_count": len(llm_tool_counts),
            "cohorts": _llm_cohorts(llm),
            "top_plugins": sorted(
                [{"plugin": k, "count": v} for k, v in plugin_counts.items()],
                key=lambda x: -x["count"]
            )[:5],
        },
        "fast_path": {
            "total": len(actions),
            "errors": len(actions) - len(act_ok),
            "latency_mean_ms": round(_mean(act_latencies)),
            "latency_p95_ms": round(_p95(act_latencies)),
            "top_commands": sorted(
                [{"command": k, "count": v} for k, v in cmd_counts.items()],
                key=lambda x: -x["count"]
            )[:5],
        },
        "tick": {
            "total": tick_total_cycles,
            "error_rate": round(tick_error_cycles / tick_total_cycles, 3) if tick_total_cycles else 0,
            "duration_mean_ms": round(_mean(tick_durations)),
            "duration_p95_ms": round(_p95(tick_durations)),
            "slowest_plugins": sorted(
                [{"plugin": k, "avg_max_ms": round(_mean(v))} for k, v in slowest.items()],
                key=lambda x: -x["avg_max_ms"]
            )[:5],
        },
        "api_health": {
            "total": len(health),
            "success_rate": round(len(health_ok) / len(health), 3) if health else 1.0,
            "latency_mean_ms": round(_mean(health_latencies)),
            "latency_p95_ms": round(_p95(health_latencies)),
            "by_domain": sorted(
                [
                    {
                        "domain": d,
                        "ok": s["ok"],
                        "fail": s["fail"],
                        "avg_ms": round(_mean(s["times"])),
                    }
                    for d, s in domain_stats.items()
                ],
                key=lambda x: -(x["ok"] + x["fail"])
            ),
        },
        "layout": {
            "total": len(layout_changes),
            "current_widget_count": (
                len(current_layout.get("widgets", []))
                if current_layout is not None
                else None
            ),
            "op_counts": dict(
                sorted(
                    {
                        op: sum(1 for e in layout_changes if e.get("operation") == op)
                        for op in {e.get("operation") for e in layout_changes if e.get("operation")}
                    }.items(),
                    key=lambda x: -x[1],
                )
            ),
            "last_state": layout_changes[-1].get("widgets") if layout_changes else None,
        },
        "telemetry": telemetry_health(),
        "recent_events": events[-20:][::-1],
    }
