"""
Sistema de métricas do Nexus — Issue #16.

Escreve eventos em JSON Lines (logs/metrics.jsonl).
Sem dependências externas — apenas stdlib.

Uso:
    from metrics import log_event, read_metrics
    log_event("llm_call", t_llm_ms=1200, plugin="timer", action="create")
    data = read_metrics(tail=500)

I/O assíncrono:
    log_event() é fire-and-forget: enfileira o evento numa asyncio.Queue.
    O writer em background (_metric_writer) drena a queue e escreve em disco,
    fora do caminho crítico dos requests.
    Chamar start_writer() no lifespan do servidor para ativar.
"""
import asyncio
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

_LOG_FILE = Path(__file__).parent / "logs" / "metrics.jsonl"

# Queue assíncrona — criada no nível de módulo, compatível com Python 3.10+
# sem necessidade de loop ativo na criação.
_queue: asyncio.Queue = asyncio.Queue()


def log_event(event_type: str, **data) -> None:
    """
    Enfileira um evento para escrita assíncrona. Nunca lança exceção.
    Fire-and-forget: retorna imediatamente, sem I/O de disco.
    """
    try:
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "type": event_type,
            **data,
        }
        _queue.put_nowait(entry)
    except Exception:
        # Métricas nunca devem quebrar o sistema principal
        pass


async def _metric_writer() -> None:
    """Coroutine em background: drena a queue e escreve em disco."""
    _LOG_FILE.parent.mkdir(exist_ok=True)
    while True:
        try:
            entry = await _queue.get()
            if entry is None:  # sentinel de shutdown
                break
            with open(_LOG_FILE, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except asyncio.CancelledError:
            break
        except Exception:
            pass
        finally:
            try:
                _queue.task_done()
            except Exception:
                pass


def start_writer() -> asyncio.Task:
    """
    Inicia o writer assíncrono de métricas.
    Deve ser chamado a partir de um contexto async (ex: lifespan do servidor).
    Retorna a Task para que o chamador possa cancelá-la no shutdown.
    """
    return asyncio.create_task(_metric_writer(), name="metrics-writer")


# --- Leitura e agregação ---

def _mean(values: list) -> float:
    return sum(values) / len(values) if values else 0.0


def _p95(values: list) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    return s[min(int(len(s) * 0.95), len(s) - 1)]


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
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return events


def read_metrics(tail: int = 2000) -> dict:
    """Lê o JSONL e retorna stats agregados para a API REST."""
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
    layout_full = by_type.get("layout_full_decision", [])

    # --- LLM ---
    llm_ok = [e for e in llm if not e.get("error")]
    llm_auto = [e for e in llm_ok if e.get("auto_approve") is True]
    llm_latencies = [e["t_total_ms"] for e in llm_ok if e.get("t_total_ms")]
    llm_gemini = [e["t_llm_ms"] for e in llm_ok if e.get("t_llm_ms")]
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
    tick_durations = [e["t_tick_ms"] for e in ticks if e.get("t_tick_ms") is not None]
    tick_errors = sum(1 for e in ticks if e.get("errors"))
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

    # --- Layout cheio (decisões) ---
    full_required = [e for e in layout_full if e.get("phase") == "required"]
    full_resolved = [e for e in layout_full if e.get("phase") == "resolved"]
    full_accepted = [e for e in full_resolved if e.get("accepted") is True]
    strategy_counts: dict[str, int] = defaultdict(int)
    for e in full_resolved:
        strategy = e.get("strategy")
        if strategy:
            strategy_counts[strategy] += 1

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
            "latency_mean_ms": round(_mean(llm_latencies)),
            "latency_p95_ms": round(_p95(llm_latencies)),
            "gemini_mean_ms": round(_mean(llm_gemini)),
            "tokens_in_mean": round(_mean([e.get("tokens_in", 0) for e in llm_ok])),
            "tokens_out_mean": round(_mean([e.get("tokens_out", 0) for e in llm_ok])),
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
            "total": len(ticks),
            "error_rate": round(tick_errors / len(ticks), 3) if ticks else 0,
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
            "applied_total": len(applied),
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
        "layout_full": {
            "required_total": len(full_required),
            "resolved_total": len(full_resolved),
            "accepted_total": len(full_accepted),
            "accepted_rate": round(len(full_accepted) / len(full_resolved), 3) if full_resolved else 0,
            "strategy_counts": dict(sorted(strategy_counts.items(), key=lambda x: -x[1])),
        },
        "recent_events": events[-20:][::-1],
    }
