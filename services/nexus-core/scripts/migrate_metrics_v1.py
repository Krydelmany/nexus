#!/usr/bin/env python3
"""Migra JSONL legado para um dataset v1 sem alterar o arquivo de entrada."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Permite executar o script diretamente com ``python scripts/...``.
SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from telemetry_schema import TelemetryEnvelope


MIGRATOR_VERSION = "1.0.0"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_utc(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError("timestamp ausente")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp sem timezone")
    return parsed.astimezone(timezone.utc).isoformat(timespec="microseconds")


def migrate_event(entry: dict[str, Any], *, input_hash: str, line_number: int) -> tuple[dict, str, bool]:
    legacy_type = str(entry.get("type") or "unknown")
    raw_payload = {key: value for key, value in entry.items() if key not in {"ts", "type"}}
    data_quality = {
        "unknown_fields": ["correlation_id", "session_id", "causation_id"],
        "not_applicable_fields": [],
        "ambiguous": False,
    }
    target_type = "legacy_event"
    data: dict[str, Any] = {"legacy_type": legacy_type, "legacy_payload": raw_payload}

    if legacy_type == "dynamic_plugin_generated" and entry.get("widget_type") == "html":
        target_type = "html_widget_generated"
        data = {
            "legacy_type": legacy_type,
            "widget_type": "html",
            "legacy_payload": {
                key: value for key, value in raw_payload.items()
                if key not in {"safe", "violations"}
            },
        }
        data_quality["unknown_fields"].extend([
            "route", "model", "prompt_version", "tokens", "cost",
            "duration_ms", "artifact_sha256", "artifact_bytes", "validations",
        ])
    elif legacy_type == "dynamic_plugin_generated":
        target_type = "legacy_sandbox_observation"
        data = {"legacy_type": legacy_type, "legacy_payload": raw_payload}
        data_quality["unknown_fields"].extend([
            "candidate_id", "sandbox_run_id", "stage", "policy_version",
            "policy_sha256", "duration_ms", "budget", "artifact_sha256",
        ])
        data_quality["ambiguous"] = True
    elif legacy_type in {"widget_approved", "widget_rejected"}:
        target_type = "legacy_widget_decision"
        data = {
            "legacy_type": legacy_type,
            "decision": "approved" if legacy_type == "widget_approved" else "rejected",
            "legacy_payload": raw_payload,
        }
        data_quality["unknown_fields"].extend([
            "proposal_id", "risk_level", "plugin_namespaces", "package_id",
            "candidate_ids", "decision_latency_ms",
        ])
        data_quality["ambiguous"] = True

    event_id = uuid.uuid5(uuid.NAMESPACE_URL, f"nexus:metrics:{input_hash}:{line_number}")
    process_run_id = uuid.uuid5(uuid.NAMESPACE_URL, f"nexus:metrics-run:{input_hash}")
    event = {
        "schema_version": "1.0.0",
        "event_id": str(event_id),
        "type": target_type,
        "source": "nexus-core.legacy",
        "occurred_at": parse_utc(entry.get("ts")),
        "observed_at": None,
        "process_run_id": str(process_run_id),
        "sequence": line_number,
        "correlation_id": None,
        "causation_id": None,
        "session_id": None,
        "data": data,
        "data_quality": data_quality,
        "migration": {
            "input_sha256": input_hash,
            "line_number": line_number,
            "migrator_version": MIGRATOR_VERSION,
            "legacy_type": legacy_type,
        },
    }
    # A migração preserva lacunas históricas como null/data_quality, mas cada
    # linha continua obedecendo ao envelope versionado e UTC do dataset v1.
    TelemetryEnvelope.model_validate_json(json.dumps(event))
    return event, target_type, bool(data_quality["ambiguous"])


def run(input_path: Path, output_path: Path, report_path: Path) -> dict:
    if input_path.resolve() == output_path.resolve():
        raise ValueError("input e output não podem ser o mesmo arquivo")
    if output_path.exists():
        raise FileExistsError(f"output já existe: {output_path}")
    if not input_path.is_file():
        raise FileNotFoundError(f"input não encontrado: {input_path}")

    input_hash_before = sha256_file(input_path)
    source_counts: Counter[str] = Counter()
    target_counts: Counter[str] = Counter()
    invalid_lines: list[dict[str, Any]] = []
    ambiguous_lines = 0
    first_ts: str | None = None
    last_ts: str | None = None
    migrated_count = 0
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_name(f".{output_path.name}.tmp")
    if temporary.exists():
        raise FileExistsError(f"arquivo temporário já existe: {temporary}")

    try:
        with input_path.open("r", encoding="utf-8") as source, temporary.open("x", encoding="utf-8") as output:
            for line_number, line in enumerate(source, start=1):
                if not line.strip():
                    invalid_lines.append({"line_number": line_number, "reason": "blank_line"})
                    continue
                try:
                    entry = json.loads(line)
                    if not isinstance(entry, dict):
                        raise ValueError("linha JSON não é objeto")
                    migrated, target_type, ambiguous = migrate_event(
                        entry, input_hash=input_hash_before, line_number=line_number,
                    )
                except (ValueError, json.JSONDecodeError) as exc:
                    invalid_lines.append({"line_number": line_number, "reason": str(exc)})
                    continue
                source_counts[str(entry.get("type") or "unknown")] += 1
                target_counts[target_type] += 1
                ambiguous_lines += int(ambiguous)
                first_ts = first_ts or migrated["occurred_at"]
                last_ts = migrated["occurred_at"]
                output.write(json.dumps(migrated, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")
                migrated_count += 1

        input_hash_after = sha256_file(input_path)
        report = {
            "migrator_version": MIGRATOR_VERSION,
            "input": {
                "path": str(input_path),
                "sha256_before": input_hash_before,
                "sha256_after": input_hash_after,
                "bytes": input_path.stat().st_size,
            },
            "output": {"path": str(output_path), "sha256": None},
            "counts": {
                "migrated": migrated_count,
                "invalid": len(invalid_lines),
                "ambiguous": ambiguous_lines,
                "source_types": dict(sorted(source_counts.items())),
                "target_types": dict(sorted(target_counts.items())),
            },
            "period": {"first": first_ts, "last": last_ts},
            "invalid_lines": invalid_lines,
            "ruleset": "html_without_fake_sandbox; python_aggregate_as_legacy_observation; no_temporal_correlation",
        }
        if input_hash_before != input_hash_after:
            report["error"] = "input_changed_during_migration"
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            raise RuntimeError("input mudou durante a migração")
        if invalid_lines:
            report["error"] = "invalid_input_lines"
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            raise ValueError("input contém linhas inválidas; nenhuma saída foi publicada")
        report["output"]["sha256"] = sha256_file(temporary)
        os.replace(temporary, output_path)
    finally:
        if temporary.exists():
            temporary.unlink()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = run(args.input, args.output, args.report)
    except Exception as exc:
        print(f"[ERRO] {exc}", file=sys.stderr)
        return 1
    print(json.dumps(report["counts"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
