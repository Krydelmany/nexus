#!/usr/bin/env python3
"""Measure end-to-end layout broadcast -> Device paint latency against a live Core + Device.

Triggers N harmless layout updates via ``POST /api/update_config``, waits for the
connected Device to emit ``layout_render_ack`` after double ``requestAnimationFrame``,
reads the single-clock server measurement from ``GET /api/metrics/e2e``, and restores
the original layout on exit.
"""
from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import platform
import statistics
import sys
import time
from typing import Any

import requests


def summarize_samples(samples_ms: list[float]) -> dict[str, Any]:
    """Compute P50, P95, mean, min, and max in milliseconds."""
    if not samples_ms:
        return {
            "count": 0,
            "p50_ms": None,
            "p95_ms": None,
            "mean_ms": None,
            "min_ms": None,
            "max_ms": None,
        }
    ordered = sorted(float(x) for x in samples_ms)
    n = len(ordered)
    p50_idx = min(n - 1, max(0, math.ceil(0.50 * n) - 1))
    p95_idx = min(n - 1, max(0, math.ceil(0.95 * n) - 1))
    return {
        "count": n,
        "p50_ms": round(ordered[p50_idx], 3),
        "p95_ms": round(ordered[p95_idx], 3),
        "mean_ms": round(statistics.fmean(ordered), 3),
        "min_ms": round(ordered[0], 3),
        "max_ms": round(ordered[-1], 3),
    }


def _headers(token: str | None) -> dict[str, str]:
    return {"X-Nexus-Token": token} if token else {}


def _wait_for_ack(
    session: requests.Session,
    base_url: str,
    trace_id: str,
    *,
    headers: dict[str, str],
    timeout_s: float,
    poll_interval_s: float = 0.02,
) -> dict[str, Any] | None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        resp = session.get(
            f"{base_url}/api/metrics/e2e",
            params={"trace_id": trace_id},
            headers=headers,
            timeout=5,
        )
        resp.raise_for_status()
        measurement = resp.json().get("measurement")
        if measurement is not None:
            return measurement
        time.sleep(poll_interval_s)
    return None


def run_benchmark(
    base_url: str,
    *,
    runs: int = 25,
    warmup: int = 3,
    interval_ms: int = 150,
    timeout_s: float = 5.0,
    token: str | None = None,
    label: str = "local",
) -> dict[str, Any]:
    base_url = base_url.rstrip("/")
    headers = _headers(token)
    session = requests.Session()

    health = session.get(f"{base_url}/health", headers=headers, timeout=5)
    health.raise_for_status()

    layout_resp = session.get(f"{base_url}/api/layout", headers=headers, timeout=5)
    layout_resp.raise_for_status()
    original_layout = layout_resp.json()
    if not isinstance(original_layout, dict):
        original_layout = {"columns": 2, "rows": 4, "widgets": []}

    e2e_samples: list[float] = []
    client_samples: list[float] = []
    timeouts = 0
    total_iterations = warmup + runs

    try:
        for idx in range(total_iterations):
            is_warmup = idx < warmup
            working = copy.deepcopy(original_layout)
            working["_e2e_probe_seq"] = idx + 1

            t0 = time.monotonic()
            resp = session.post(
                f"{base_url}/api/update_config",
                json={
                    "layout": working,
                    "_operation": "e2e_latency_probe",
                    "_operation_summary": f"Sonda E2E {idx + 1}/{total_iterations}",
                },
                headers=headers,
                timeout=10,
            )
            resp.raise_for_status()
            body = resp.json()
            trace_id = body.get("trace_id")
            if not trace_id:
                raise RuntimeError("Core não retornou trace_id em /api/update_config.")

            measurement = _wait_for_ack(
                session,
                base_url,
                trace_id,
                headers=headers,
                timeout_s=timeout_s,
            )
            client_elapsed_ms = round((time.monotonic() - t0) * 1000.0, 3)

            if not is_warmup:
                if measurement is None:
                    timeouts += 1
                else:
                    e2e_samples.append(float(measurement["e2e_render_ms"]))
                    client_samples.append(client_elapsed_ms)

            if interval_ms > 0 and idx + 1 < total_iterations:
                time.sleep(interval_ms / 1000.0)
    finally:
        # Restaura o layout original sem deixar marcador de sonda.
        restored = copy.deepcopy(original_layout)
        restored.pop("_e2e_probe_seq", None)
        try:
            session.post(
                f"{base_url}/api/update_config",
                json={
                    "layout": restored,
                    "_operation": "e2e_latency_restore",
                    "_operation_summary": "Restauração após medição E2E",
                },
                headers=headers,
                timeout=10,
            )
        except requests.RequestException:
            pass

    return {
        "benchmark": "nexus-e2e-layout-render-v1",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "environment_label": label,
        "base_url": base_url,
        "platform": platform.platform(),
        "runs": runs,
        "warmup": warmup,
        "acked": len(e2e_samples),
        "timeouts": timeouts,
        "core_to_device_paint_ms": summarize_samples(e2e_samples),
        "client_roundtrip_to_paint_ms": summarize_samples(client_samples),
        "samples_core_to_device_paint_ms": e2e_samples,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mede latência ponta a ponta Core -> Device (paint).")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="URL do Nexus Core")
    parser.add_argument("--runs", type=int, default=25, help="Número de medições (padrão: 25)")
    parser.add_argument("--warmup", type=int, default=3, help="Aquecimento descartado (padrão: 3)")
    parser.add_argument("--interval-ms", type=int, default=150, help="Intervalo entre envios em ms")
    parser.add_argument("--timeout", type=float, default=5.0, help="Timeout por ACK em segundos")
    parser.add_argument(
        "--token",
        default=os.getenv("NEXUS_API_TOKEN") or "",
        help="Token X-Nexus-Token (opcional; usa NEXUS_API_TOKEN do ambiente se omitido)",
    )
    parser.add_argument("--label", default="local", help="Rótulo do ambiente (ex.: pi4-smartphone-wifi)")
    parser.add_argument("--output", type=Path, default=None, help="Arquivo JSON opcional para salvar o resumo")
    args = parser.parse_args(argv)

    result = run_benchmark(
        args.base_url,
        runs=args.runs,
        warmup=args.warmup,
        interval_ms=args.interval_ms,
        timeout_s=args.timeout,
        token=args.token or None,
        label=args.label,
    )
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0 if result["acked"] > 0 and result["timeouts"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
