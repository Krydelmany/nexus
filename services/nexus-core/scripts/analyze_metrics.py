#!/usr/bin/env python3
"""
analyze_metrics.py — Resumo do metrics.jsonl para monografia e debug.

Uso:
    python scripts/analyze_metrics.py
    python scripts/analyze_metrics.py --tail 500   # últimas 500 linhas
    python scripts/analyze_metrics.py --type llm_call
"""
import json
import sys
import argparse
from pathlib import Path
from collections import defaultdict

# Garante UTF-8 no terminal Windows
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


LOG_FILE = Path(__file__).parent.parent / "logs" / "metrics.jsonl"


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

def load_events(tail: int | None = None, type_filter: str | None = None) -> list[dict]:
    if not LOG_FILE.exists():
        print(f"[ERRO] Arquivo não encontrado: {LOG_FILE}")
        sys.exit(1)

    lines = LOG_FILE.read_text(encoding="utf-8").splitlines()
    if tail:
        lines = lines[-tail:]

    events = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            e = json.loads(line)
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


# --- Main ---

def main():
    parser = argparse.ArgumentParser(description="Análise do metrics.jsonl do Nexus")
    parser.add_argument("--tail", type=int, default=None, help="Ler apenas as últimas N linhas")
    parser.add_argument("--type", dest="type_filter", default=None,
                        help="Filtrar por tipo de evento (ex: llm_call)")
    args = parser.parse_args()

    events = load_events(tail=args.tail, type_filter=args.type_filter)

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
