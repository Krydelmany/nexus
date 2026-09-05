#!/usr/bin/env python3
"""
analyze_metrics.py — Resumo do metrics.v1.jsonl para monografia e debug.

Uso:
    python scripts/analyze_metrics.py
    python scripts/analyze_metrics.py --tail 500   # últimas 500 linhas
    python scripts/analyze_metrics.py --type llm_call
"""
import json
import sys
import argparse
from pathlib import Path
from collections import defaultdict, deque

# Garante UTF-8 no terminal Windows
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


LOG_FILE = Path(__file__).parent.parent / "logs" / "metrics.v1.jsonl"


# --- Utilitários estatísticos (sem dependências externas) ---

def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def percentile(values: list[float], pct: int) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = int(len(s) * pct / 100)
    return s[min(idx, len(s) - 1)]


def fmt(value: float, unit: str = "ms") -> str:
    return f"{value:.0f}{unit}"


# --- Leitura e filtragem ---

def _normalize_event(raw: dict) -> dict:
    if raw.get('schema_version') == '1.0.0' and isinstance(raw.get('data'), dict):
        normalized = dict(raw['data'])
        normalized.update({
            'type': raw.get('type'),
            'ts': raw.get('occurred_at'),
            '_event_id': raw.get('event_id'),
            '_source': raw.get('source'),
            '_correlation_id': raw.get('correlation_id'),
            '_causation_id': raw.get('causation_id'),
            '_data_quality': raw.get('data_quality'),
        })
        return normalized
    return raw


def load_events(path: Path, tail: int | None = None, type_filter: str | None = None) -> list[dict]:
    if not path.exists():
        print(f"[ERRO] Arquivo não encontrado: {path}")
        sys.exit(1)

    with path.open(encoding="utf-8") as source:
        lines = list(source) if tail is None else deque(source, maxlen=tail)

    events = []
    seen_identities: dict[tuple[str, str], str] = {}
    for line_number, line in enumerate(lines, start=1):
        line = line.strip()
        if not line:
            continue
        try:
            raw = json.loads(line)
            if not isinstance(raw, dict):
                raise ValueError('linha JSON não é objeto')
            if raw.get("schema_version") == "1.0.0":
                source = raw.get("source")
                event_id = raw.get("event_id")
                if not isinstance(source, str) or not isinstance(event_id, str):
                    raise ValueError(f"evento v1 incompleto na linha {line_number}")
                identity = (source, event_id)
                fingerprint = json.dumps(raw, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                previous = seen_identities.get(identity)
                if previous is not None:
                    if previous != fingerprint:
                        raise ValueError(
                            f"colisão de identidade v1 para source/event_id na linha {line_number}"
                        )
                    continue
                seen_identities[identity] = fingerprint
            e = _normalize_event(raw)
            if type_filter and e.get("type") != type_filter:
                continue
            events.append(e)
        except json.JSONDecodeError:
            continue
    return events


# --- Seções de análise ---

def analyze_llm_calls(events: list[dict]):
    data = [e for e in events if e["type"] == "llm_call"]
    if not data:
        print("  (nenhum evento llm_call)\n")
        return

    total = len(data)
    errors = [e for e in data if e.get("error")]
    ok = [e for e in data if not e.get("error")]

    latencies = [e["t_total_ms"] for e in ok if e.get("t_total_ms")]
    llm_only = [e["t_llm_ms"] for e in ok if e.get("t_llm_ms")]
    plugin_only = [e["t_plugin_ms"] for e in ok if e.get("t_plugin_ms")]
    tokens_in = [e["tokens_in"] for e in ok if e.get("tokens_in")]
    tokens_out = [e["tokens_out"] for e in ok if e.get("tokens_out")]
    tool_counts = [e["tool_count"] for e in ok if e.get("tool_count") is not None]

    auto = [e for e in ok if e.get("auto_approve") is True]
    manual = [e for e in ok if e.get("auto_approve") is False]

    print(f"  Total de chamadas     : {total}")
    print(f"  Erros                 : {len(errors)} ({len(errors)/total*100:.1f}%)")
    print(f"  Auto-aprovadas        : {len(auto)} ({len(auto)/total*100:.1f}%)")
    print(f"  Aprovação manual      : {len(manual)} ({len(manual)/total*100:.1f}%)")

    if latencies:
        print(f"\n  Latência total (ponta a ponta):")
        print(f"    média  : {fmt(mean(latencies))}")
        print(f"    p50    : {fmt(percentile(latencies, 50))}")
        print(f"    p95    : {fmt(percentile(latencies, 95))}")
        print(f"    máximo : {fmt(max(latencies))}")

    if llm_only:
        print(f"\n  Latência Gemini API:")
        print(f"    média  : {fmt(mean(llm_only))}")
        print(f"    p95    : {fmt(percentile(llm_only, 95))}")

    if plugin_only:
        print(f"\n  Latência plugins:")
        print(f"    média  : {fmt(mean(plugin_only))}")
        print(f"    p95    : {fmt(percentile(plugin_only, 95))}")

    if tokens_in:
        print(f"\n  Tokens:")
        print(f"    entrada (média) : {mean(tokens_in):.0f}")
        print(f"    saída   (média) : {mean(tokens_out):.0f}")

    if tool_counts:
        print(f"\n  Schemas de tools enviados:")
        print(f"    média  : {mean(tool_counts):.1f}")
        print(f"    mínimo : {min(tool_counts)}")
        print(f"    máximo : {max(tool_counts)}")

    cohorts: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for event in data:
        model = event.get("model")
        prompt_version = event.get("prompt_version")
        if isinstance(model, str) and model and isinstance(prompt_version, str) and prompt_version:
            cohorts[(model, prompt_version)].append(event)
    if cohorts:
        print(f"\n  Comparativo por modelo e prompt:")
        for (model, prompt_version), calls in sorted(
            cohorts.items(), key=lambda item: max((str(e.get("ts") or "") for e in item[1]), default=""), reverse=True
        ):
            cohort_ok = [event for event in calls if not event.get("error")]
            cohort_tools = [
                event["tool_count"]
                for event in cohort_ok
                if isinstance(event.get("tool_count"), (int, float))
            ]
            cohort_tokens = [event.get("tokens_in", 0) for event in cohort_ok]
            cohort_latency = [
                event["t_llm_ms"] for event in cohort_ok if event.get("t_llm_ms") is not None
            ]
            tools = f"{mean(cohort_tools):.1f}" if cohort_tools else "N/D"
            print(
                f"    {model} · prompt {prompt_version}: {len(calls)} chamadas | "
                f"tools={tools} ({len(cohort_tools)} instrumentadas) | "
                f"tokens={mean(cohort_tokens):.0f} | gemini={mean(cohort_latency):.0f}ms"
            )

    # Plugins mais chamados
    plugin_counts: dict[str, int] = defaultdict(int)
    for e in ok:
        if e.get("plugin"):
            plugin_counts[e["plugin"]] += 1
    if plugin_counts:
        print(f"\n  Plugins mais usados:")
        for ns, count in sorted(plugin_counts.items(), key=lambda x: -x[1]):
            print(f"    {ns:<20} {count}x")
    print()


def analyze_tick_cycles(events: list[dict]):
    data = [e for e in events if e["type"] == "tick_cycle"]
    if not data:
        print("  (nenhum evento tick_cycle)\n")
        return

    total = 0
    error_cycles = 0
    durations: list[float] = []
    widget_counts: list[int] = []
    for event in data:
        sampled = event.get("durations_ms")
        if isinstance(sampled, list):
            valid = [value for value in sampled if isinstance(value, (int, float))]
            durations.extend(valid)
            cycles = int(event.get("cycles") or len(valid))
        else:
            if event.get("t_tick_ms") is not None:
                durations.append(event["t_tick_ms"])
            cycles = int(event.get("cycles") or 1)
        total += cycles
        error_cycles += int(event.get("error_cycles") or (1 if event.get("errors") else 0))
        if event.get("widget_count") is not None:
            widget_counts.extend([event["widget_count"]] * max(cycles, 1))

    slowest: dict[str, list[int]] = defaultdict(list)
    for e in data:
        if e.get("slowest_plugin") and e.get("slowest_ms"):
            slowest[e["slowest_plugin"]].append(e["slowest_ms"])

    print(f"  Total de ciclos       : {total}")
    print(f"  Ciclos com erros      : {error_cycles} ({error_cycles/total*100:.1f}%)")

    if widget_counts:
        print(f"  Widgets (média)       : {mean(widget_counts):.1f}")

    if durations:
        print(f"\n  Duração do ciclo:")
        print(f"    média  : {fmt(mean(durations))}")
        print(f"    p95    : {fmt(percentile(durations, 95))}")
        print(f"    máximo : {fmt(max(durations))}")

    if slowest:
        print(f"\n  Plugin mais lento por namespace (média do pior tempo):")
        for ns, times in sorted(slowest.items(), key=lambda x: -mean(x[1])):
            print(f"    {ns:<20} avg_max={fmt(mean(times))}")
    print()


def analyze_api_health(events: list[dict]):
    data = [e for e in events if e["type"] == "api_health"]
    if not data:
        print("  (nenhum evento api_health)\n")
        return

    total = len(data)
    failed = [e for e in data if not e.get("success")]
    ok = [e for e in data if e.get("success")]
    latencies = [e["t_response_ms"] for e in ok if e.get("t_response_ms") is not None]

    print(f"  Total de fetches      : {total}")
    print(f"  Falhas                : {len(failed)} ({len(failed)/total*100:.1f}%)")

    if latencies:
        print(f"\n  Latência HTTP:")
        print(f"    média  : {fmt(mean(latencies))}")
        print(f"    p95    : {fmt(percentile(latencies, 95))}")
        print(f"    máximo : {fmt(max(latencies))}")

    # Por URL (domínio)
    url_stats: dict[str, dict] = defaultdict(lambda: {"ok": 0, "fail": 0, "times": []})
    for e in data:
        url = e.get("url", "unknown")
        # Extrai domínio
        try:
            domain = url.split("/")[2]
        except IndexError:
            domain = url
        if e.get("success"):
            url_stats[domain]["ok"] += 1
            if e.get("t_response_ms"):
                url_stats[domain]["times"].append(e["t_response_ms"])
        else:
            url_stats[domain]["fail"] += 1

    if url_stats:
        print(f"\n  Por domínio:")
        for domain, s in sorted(url_stats.items()):
            avg = fmt(mean(s["times"])) if s["times"] else "N/A"
            print(f"    {domain:<40} ok={s['ok']} fail={s['fail']} avg={avg}")
    print()


def analyze_user_actions(events: list[dict]):
    data = [e for e in events if e["type"] == "user_action"]
    if not data:
        print("  (nenhum evento user_action)\n")
        return

    total = len(data)
    ok = [e for e in data if not e.get("error")]
    latencies = [e["t_response_ms"] for e in ok if e.get("t_response_ms") is not None]

    print(f"  Total de ações        : {total}")
    print(f"  Erros                 : {total - len(ok)}")

    if latencies:
        print(f"\n  Latência (Fast Path):")
        print(f"    média  : {fmt(mean(latencies))}")
        print(f"    p95    : {fmt(percentile(latencies, 95))}")
        print(f"    máximo : {fmt(max(latencies))}")

    cmd_counts: dict[str, int] = defaultdict(int)
    for e in data:
        if e.get("command"):
            cmd_counts[e["command"]] += 1
    if cmd_counts:
        print(f"\n  Comandos mais usados:")
        for cmd, count in sorted(cmd_counts.items(), key=lambda x: -x[1])[:10]:
            print(f"    {cmd:<30} {count}x")
    print()


def analyze_layout_applied(events: list[dict]):
    data = [e for e in events if e["type"] == "layout_applied"]
    if not data:
        print("  (nenhum evento layout_applied)\n")
        return

    total = len(data)
    widget_counts = [e["widget_count"] for e in data if e.get("widget_count") is not None]
    print(f"  Layouts aplicados     : {total}")
    if widget_counts:
        print(f"  Widgets por aplicação : média={mean(widget_counts):.1f} máx={max(widget_counts)}")
    print()


def analyze_html_generation(events: list[dict]):
    data = [event for event in events if event['type'] == 'html_widget_generated']
    if not data:
        print("  (nenhum HTML v1 observado)\n")
        return
    routes: dict[str, int] = defaultdict(int)
    estimated = []
    for event in data:
        routes[str(event.get('route') or 'unknown')] += 1
        cost = event.get('cost') or {}
        if isinstance(cost, dict) and cost.get('status') == 'estimated' and isinstance(cost.get('amount'), (int, float)):
            estimated.append(float(cost['amount']))
    print(f"  Artefatos HTML       : {len(data)}")
    print(f"  Por rota             : {dict(sorted(routes.items()))}")
    print(f"  Custo estimado (USD) : {sum(estimated):.6f} ({len(estimated)}/{len(data)} cobertos)")
    print()


def analyze_sandbox(events: list[dict]):
    data = [event for event in events if event['type'] == 'sandbox_verdict']
    if not data:
        print("  (nenhum veredito de sandbox v1 observado)\n")
        return
    candidates = {str(event.get('candidate_id')) for event in data if event.get('candidate_id')}
    runs = {str(event.get('sandbox_run_id')) for event in data if event.get('sandbox_run_id')}
    terminal_by_run: dict[str, int] = defaultdict(int)
    stages: dict[str, int] = defaultdict(int)
    outcomes: dict[str, int] = defaultdict(int)
    for event in data:
        stages[str(event.get('stage') or 'unknown')] += 1
        outcomes[str(event.get('outcome') or 'unknown')] += 1
        if event.get('is_terminal'):
            terminal_by_run[str(event.get('sandbox_run_id'))] += 1
    invalid_runs = sum(1 for run_id in runs if terminal_by_run[run_id] != 1)
    print(f"  Linhas por estágio   : {len(data)}")
    print(f"  Candidatos distintos : {len(candidates)}")
    print(f"  Runs distintos       : {len(runs)}")
    print(f"  Estágios             : {dict(sorted(stages.items()))}")
    print(f"  Resultados           : {dict(sorted(outcomes.items()))}")
    print(f"  Runs sem terminal único: {invalid_runs}")
    print()


def analyze_human_decisions(events: list[dict]):
    data = [event for event in events if event['type'] in {'widget_approved', 'widget_rejected'}]
    if not data:
        print("  (nenhuma decisão humana v1 observada)\n")
        return
    complete = [event for event in data if not (event.get('_data_quality') or {}).get('unknown_fields')]
    approved = sum(1 for event in complete if event['type'] == 'widget_approved')
    latencies = [
        event['decision_latency_ms']
        for event in complete
        if isinstance(event.get('decision_latency_ms'), (int, float))
    ]
    print(f"  Decisões registradas : {len(data)}")
    print(f"  Elegíveis por contexto: {len(complete)}/{len(data)}")
    print(f"  Aprovações elegíveis : {approved}/{len(complete)}" if complete else "  Aprovações elegíveis : N/D")
    if latencies:
        print(f"  Latência de decisão  : média={fmt(mean(latencies))} p95={fmt(percentile(latencies, 95))}")
    print()


def analyze_capability_broker(events: list[dict]):
    data = [event for event in events if event['type'] == 'capability_request_decided']
    if not data:
        print("  (nenhuma decisão do Capability Broker observada)\n")
        return
    decisions: dict[str, int] = defaultdict(int)
    reasons: dict[str, int] = defaultdict(int)
    safe_states: dict[str, int] = defaultdict(int)
    latencies = []
    for event in data:
        decisions[str(event.get('decision') or 'unknown')] += 1
        reasons[str(event.get('reason_code') or 'unknown')] += 1
        safe_states[str(event.get('safe_state') or 'unknown')] += 1
        if isinstance(event.get('duration_ms'), (int, float)):
            latencies.append(event['duration_ms'])
    quarantine_signals = sum(1 for event in data if event.get('quarantine_signaled'))
    print(f"  Requests             : {len(data)}")
    print(f"  Decisões             : {dict(sorted(decisions.items()))}")
    print(f"  Razões               : {dict(sorted(reasons.items()))}")
    print(f"  Safe state           : {dict(sorted(safe_states.items()))}")
    print(f"  Sinais de quarentena : {quarantine_signals}")
    if latencies:
        print(
            "  Latência             : "
            f"média={fmt(mean(latencies))} "
            f"p50={fmt(percentile(latencies, 50))} "
            f"p95={fmt(percentile(latencies, 95))}"
        )
    print()


def analyze_assurance(events: list[dict]):
    completed = [e for e in events if e["type"] == "assurance_scenario_completed"]
    groups = defaultdict(list)
    for event in completed:
        groups[(event["condition"], event["stage"])].append(event)
    if not groups:
        print("  (nenhum cenário de assurance observado)\n")
        return
    for (condition, stage), rows in sorted(groups.items()):
        passed = sum(e["status"] == "passed" for e in rows)
        durations = [e["duration_ms"] for e in rows]
        print(f"  {condition}/{stage}: {passed}/{len(rows)} cenários passaram; "
              f"p95={fmt(percentile(durations, 95))}; "
              f"violações={sum(e['violation_count'] for e in rows)}")
    print("  Contagens descritivas de cenários; não são unidades independentes nem taxa causal de false accept.\n")


# --- Main ---

def main():
    parser = argparse.ArgumentParser(description="Análise do metrics.v1.jsonl do Nexus")
    parser.add_argument("--input", type=Path, default=LOG_FILE, help="Dataset v1 a analisar")
    parser.add_argument("--tail", type=int, default=None, help="Ler apenas as últimas N linhas")
    parser.add_argument("--type", dest="type_filter", default=None,
                        help="Filtrar por tipo de evento (ex: llm_call)")
    args = parser.parse_args()

    events = load_events(args.input, tail=args.tail, type_filter=args.type_filter)

    if not events:
        print("Nenhum evento encontrado.")
        return

    type_counts: dict[str, int] = defaultdict(int)
    for e in events:
        type_counts[e.get("type", "unknown")] += 1

    first_ts = events[0].get("ts", "?")
    last_ts = events[-1].get("ts", "?")

    print("=" * 60)
    print(f"  NEXUS — MÉTRICAS ({len(events)} eventos)")
    print(f"  {first_ts}  -->  {last_ts}")
    print("=" * 60)
    print(f"\n  Eventos por tipo:")
    for t, n in sorted(type_counts.items()):
        print(f"    {t:<25} {n}")
    print()

    sections = [
        ("LLM CALLS", analyze_llm_calls),
        ("FAST PATH (user_action)", analyze_user_actions),
        ("TICK CYCLES", analyze_tick_cycles),
        ("API HEALTH", analyze_api_health),
        ("LAYOUTS APLICADOS", analyze_layout_applied),
        ("HTML GERADO", analyze_html_generation),
        ("SANDBOX", analyze_sandbox),
        ("DECISÕES HUMANAS", analyze_human_decisions),
        ("CAPABILITY REQUEST DECIDED (BROKER)", analyze_capability_broker),
        ("ASSURANCE SCENARIO COMPLETED", analyze_assurance),
    ]

    for title, fn in sections:
        if args.type_filter and not any(
            t in title.lower() for t in [args.type_filter.replace("_", " ")]
        ):
            continue
        print(f"--- {title} {'-' * (55 - len(title))}")
        fn(events)

    print("=" * 60)


if __name__ == "__main__":
    main()
