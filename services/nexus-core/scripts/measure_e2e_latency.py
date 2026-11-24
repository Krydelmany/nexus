#!/usr/bin/env python3
"""Mede a latência ponta a ponta Core -> Device (renderização na tela, sem inferência LLM).

Fluxo:
  1. Confirma ``GET /health`` e exige **exatamente 1 Device conectado** via ``GET /api/metrics/e2e``.
  2. Lê o layout bruto atual via ``GET /api/layout``.
  3. Envia ``warmup + runs`` atualizações com mudança visual real (widget ``text`` temporário
     cujo conteúdo muda a cada iteração) usando ``skip_history=True`` (não polui o undo).
  4. Aguarda o ``layout_render_ack`` (após duplo ``requestAnimationFrame``) especificamente do
     ``device_sid`` conectado e coleta o tempo em relógio monotônico único do Core.
  5. Restaura o layout original com ``skip_history=True`` e valida explicitamente o sucesso da
     restauração (falha com erro claro se 400/409/5xx ou erro de rede).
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
import tempfile
import time
from typing import Any

import requests


def summarize_samples(samples_ms: list[float]) -> dict[str, Any]:
    """Calcula P50, P95, média, mínimo e máximo em milissegundos."""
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


PROBE_WIDGET_ID = "__e2e_probe_text__"


def _probe_layout(iteration: int, total: int) -> dict[str, Any]:
    """Layout mínimo com mudança visual real a cada iteração (força DOM + paint no Device)."""
    return {
        "columns": 2,
        "rows": 4,
        "widgets": [
            {
                "id": PROBE_WIDGET_ID,
                "type": "text",
                "label": "Sonda Core -> Device",
                "content": f"Medição visual {iteration}/{total}",
                "size": "small",
                "gridColumn": 0,
                "gridRow": 0,
            }
        ],
    }


def _contains_probe_widget(layout: dict[str, Any]) -> bool:
    """Retorna True se o layout já contiver o widget temporário da sonda E2E."""
    widgets = layout.get("widgets")
    if not isinstance(widgets, list):
        return False
    return any(
        isinstance(widget, dict) and widget.get("id") == PROBE_WIDGET_ID
        for widget in widgets
    )


def _wait_for_ack(
    session: requests.Session,
    base_url: str,
    trace_id: str,
    device_sid: str,
    *,
    headers: dict[str, str],
    timeout_s: float,
    poll_interval_s: float = 0.02,
) -> dict[str, Any] | None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        resp = session.get(
            f"{base_url}/api/metrics/e2e",
            params={"trace_id": trace_id, "device_sid": device_sid},
            headers=headers,
            timeout=5,
        )
        resp.raise_for_status()
        measurement = resp.json().get("measurement")
        if measurement is not None:
            return measurement
        time.sleep(poll_interval_s)
    return None


def _default_backup_path(output: Path | None) -> Path:
    """Define o caminho do backup do layout original (ao lado de --output ou em pasta temporária)."""
    if output is not None:
        return output.with_name(f"{output.stem}.layout-backup.json")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return Path(tempfile.gettempdir()) / f"nexus-e2e-layout-backup-{stamp}-{os.getpid()}.json"


def _backup_exists_error(path: Path) -> FileExistsError:
    return FileExistsError(
        f"Arquivo de backup já existe e não será sobrescrito: {path}. "
        f'Se uma execução anterior foi interrompida, restaure primeiro com: '
        f'measure_e2e_latency.py --restore-backup "{path}" '
        f"(ou informe outro --backup-layout / --output após confirmar que o painel está íntegro)."
    )


def _write_layout_backup(path: Path, layout: dict[str, Any]) -> Path:
    """Grava o layout original em disco com criação exclusiva (nunca sobrescreve backup existente)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(layout, ensure_ascii=False, indent=2) + "\n"
    try:
        with path.open("x", encoding="utf-8") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
    except FileExistsError as exc:
        raise _backup_exists_error(path) from exc
    return path


def restore_from_backup(
    base_url: str,
    backup_path: Path,
    *,
    token: str | None = None,
) -> dict[str, Any]:
    """Carrega um backup JSON do disco e restaura no Core via POST /api/update_config."""
    if not backup_path.exists():
        raise FileNotFoundError(f"Arquivo de backup não encontrado: {backup_path}")
    raw = json.loads(backup_path.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and isinstance(raw.get("layout"), dict):
        layout = raw["layout"]
    elif isinstance(raw, dict):
        layout = raw
    else:
        raise ValueError(f"Backup inválido em {backup_path}: esperado objeto JSON de layout.")

    if not isinstance(layout.get("widgets"), list):
        raise ValueError(f"Backup inválido em {backup_path}: campo 'widgets' ausente ou inválido.")
    if _contains_probe_widget(layout):
        raise RuntimeError(
            f"O arquivo {backup_path} contém o widget de sonda ({PROBE_WIDGET_ID}); "
            "restauração recusada para não gravar a sonda como layout definitivo."
        )

    base_url = base_url.rstrip("/")
    headers = _headers(token)
    session = requests.Session()
    _restore_layout(session, base_url, layout, headers=headers)
    return {
        "status": "ok",
        "restored_from": str(backup_path),
        "widget_count": len(layout["widgets"]),
    }


def _restore_layout(
    session: requests.Session,
    base_url: str,
    original_layout: dict[str, Any],
    *,
    headers: dict[str, str],
) -> None:
    resp = session.post(
        f"{base_url}/api/update_config",
        json={
            "layout": original_layout,
            "_operation": "e2e_latency_restore",
            "_operation_summary": "Restauração após medição Core -> Device",
            "skip_history": True,
        },
        headers=headers,
        timeout=10,
    )
    if resp.status_code != 200:
        raise RuntimeError(
            f"Falha ao restaurar layout original (HTTP {resp.status_code}): {resp.text[:200]}"
        )
    body = resp.json()
    if body.get("status") != "ok":
        raise RuntimeError(f"Core recusou restauração do layout original: {body}")


def run_benchmark(
    base_url: str,
    *,
    runs: int = 25,
    warmup: int = 3,
    interval_ms: int = 150,
    timeout_s: float = 5.0,
    token: str | None = None,
    label: str = "local",
    backup_layout_path: Path | None = None,
) -> dict[str, Any]:
    base_url = base_url.rstrip("/")
    headers = _headers(token)
    session = requests.Session()

    target_backup_path = backup_layout_path if backup_layout_path is not None else _default_backup_path(None)
    if target_backup_path.exists():
        raise _backup_exists_error(target_backup_path)

    health = session.get(f"{base_url}/health", headers=headers, timeout=5)
    health.raise_for_status()

    e2e_status = session.get(f"{base_url}/api/metrics/e2e", headers=headers, timeout=5)
    e2e_status.raise_for_status()
    connected_devices = e2e_status.json().get("connected_devices") or []
    if len(connected_devices) != 1:
        raise RuntimeError(
            f"A medição Core -> Device exige exatamente 1 Device conectado; encontrados: {len(connected_devices)} ({connected_devices})."
        )
    target_device_sid = connected_devices[0]

    layout_resp = session.get(f"{base_url}/api/layout", headers=headers, timeout=5)
    layout_resp.raise_for_status()
    original_layout = layout_resp.json().get("layout")
    if not isinstance(original_layout, dict):
        raise RuntimeError("GET /api/layout não retornou um objeto 'layout' válido.")
    if _contains_probe_widget(original_layout):
        raise RuntimeError(
            f"O painel atual já contém o widget da sonda E2E ({PROBE_WIDGET_ID}). "
            "Medição recusada para não gravar a sonda como backup do layout real. "
            "Restaure primeiro o layout anterior com --restore-backup <arquivo.layout-backup.json>."
        )

    # A6 + R1: grava backup com criação exclusiva ANTES de qualquer sonda (nunca sobrescreve backup existente).
    resolved_backup_path = _write_layout_backup(target_backup_path, original_layout)
    print(f"[backup] Layout original salvo em: {resolved_backup_path}", file=sys.stderr)

    e2e_samples: list[float] = []
    client_samples: list[float] = []
    timeouts = 0
    total_iterations = warmup + runs
    restore_error: str | None = None
    run_error: Exception | None = None

    try:
        for idx in range(total_iterations):
            is_warmup = idx < warmup
            probe = _probe_layout(idx + 1, total_iterations)

            t0 = time.monotonic()
            resp = session.post(
                f"{base_url}/api/update_config",
                json={
                    "layout": probe,
                    "_operation": "e2e_latency_probe",
                    "_operation_summary": f"Sonda Core -> Device {idx + 1}/{total_iterations}",
                    "skip_history": True,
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
                target_device_sid,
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
    except Exception as exc:  # noqa: BLE001
        run_error = exc
    finally:
        try:
            _restore_layout(
                session,
                base_url,
                copy.deepcopy(original_layout),
                headers=headers,
            )
        except Exception as exc:  # noqa: BLE001
            restore_error = f"{exc} (backup salvo em: {resolved_backup_path})"

    if run_error is not None:
        if restore_error is not None:
            raise RuntimeError(
                f"Erro durante a medição ({run_error}) E falha ao restaurar layout ({restore_error})"
            ) from run_error
        raise run_error

    if restore_error is not None:
        raise RuntimeError(restore_error)

    return {
        "benchmark": "nexus-core-to-device-render-v1",
        "scope": "core_to_device_render_only_no_llm",
        "description": "Latência ponta a ponta Core -> Device até o paint na tela (sem inferência LLM)",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "environment_label": label,
        "base_url": base_url,
        "device_sid": target_device_sid,
        "platform": platform.platform(),
        "runs": runs,
        "warmup": warmup,
        "acked": len(e2e_samples),
        "timeouts": timeouts,
        "layout_restored": True,
        "layout_backup_path": str(resolved_backup_path),
        "core_to_device_paint_ms": summarize_samples(e2e_samples),
        "client_roundtrip_to_paint_ms": summarize_samples(client_samples),
        "samples_core_to_device_paint_ms": e2e_samples,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Mede latência Core -> Device até o paint na tela (sem inferência LLM)."
    )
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
    parser.add_argument(
        "--backup-layout",
        type=Path,
        default=None,
        help="Arquivo JSON para backup do layout original antes da sonda (padrão: <output>.layout-backup.json ou pasta temporária; nunca sobrescreve arquivo existente)",
    )
    parser.add_argument(
        "--restore-backup",
        type=Path,
        default=None,
        help="Restaura um arquivo de backup de layout no Core via POST /api/update_config e encerra",
    )
    args = parser.parse_args(argv)

    if args.restore_backup is not None:
        restored = restore_from_backup(
            args.base_url,
            args.restore_backup,
            token=args.token or None,
        )
        print(json.dumps(restored, ensure_ascii=False, indent=2))
        return 0

    backup_path = args.backup_layout if args.backup_layout is not None else _default_backup_path(args.output)
    result = run_benchmark(
        args.base_url,
        runs=args.runs,
        warmup=args.warmup,
        interval_ms=args.interval_ms,
        timeout_s=args.timeout,
        token=args.token or None,
        label=args.label,
        backup_layout_path=backup_path,
    )
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0 if result["acked"] > 0 and result["timeouts"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
