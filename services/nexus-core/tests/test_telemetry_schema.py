import asyncio
import json
from datetime import datetime, timezone
from uuid import uuid4

import metrics
import pytest
from telemetry_schema import (
    HtmlWidgetGeneratedData,
    TelemetryEnvelope,
    TelemetryValidationError,
    catalog_snapshot,
    validate_event_payload,
)
from telemetry_pricing import PRICING_VERSION


def _html_payload(**overrides):
    payload = {
        "candidate_id": uuid4(),
        "route": "create",
        "widget_type": "html",
        "generation_kind": "llm",
        "model": "gemini-3.6-flash",
        "prompt_version": "3.10.0",
        "tokens": {
            "input_tokens": 120,
            "cached_input_tokens": 0,
            "output_tokens": 80,
            "thinking_tokens": 10,
            "total_tokens": 210,
        },
        "cost": {
            "status": "estimated",
            "amount": 0.00039,
            "pricing_version": PRICING_VERSION,
        },
        "duration_ms": 250,
        "artifact_sha256": "a" * 64,
        "artifact_bytes": 2048,
        "validations": [
            {"name": "html_lint", "outcome": "passed", "findings": []},
            {"name": "dead_command_check", "outcome": "passed", "findings": []},
            {"name": "autocritique", "outcome": "skipped", "findings": []},
        ],
        "generation_attempts": 1,
    }
    payload.update(overrides)
    return payload


def test_html_widget_schema_rejects_fake_sandbox_safe_field():
    payload = _html_payload(safe=True)

    try:
        HtmlWidgetGeneratedData.model_validate(payload)
    except Exception as exc:
        assert "safe" in str(exc)
    else:
        raise AssertionError("html telemetry must reject a fake sandbox verdict")


def test_catalog_rejects_unregistered_and_planned_events():
    try:
        validate_event_payload("not_registered", {})
    except TelemetryValidationError as exc:
        assert "not registered" in str(exc)
    else:
        raise AssertionError("unregistered event must be rejected")

    try:
        validate_event_payload("telemetry_stale", {})
    except TelemetryValidationError as exc:
        assert "planned" in str(exc)
    else:
        raise AssertionError("planned event must not be emitted yet")


def test_catalog_accepts_tick_plugin_failure_diagnostic():
    payload = {
        "plugin_namespace": "weather",
        "widget_id": "weather-1",
        "error_type": "TimeoutError",
        "message": "TimeoutError()",
    }

    assert validate_event_payload("tick_plugin_failed", payload) == payload


def _pluginspec_validated_payload(**overrides):
    payload = {
        "condition": "B2",
        "policy_origin": "derived",
        "integrity_status": None,
        "experiment_version": "0.1.0",
        "pluginspec_schema_version": "0.2.0",
        "plugin_id": "thermal-guardian",
        "plugin_version": "0.1.0",
        "package_id": None,
        "package_version": None,
        "input_sha256": "a" * 64,
        "canonicalization_profile": "nexus-canonical-json-v1",
        "pluginspec_sha256": "b" * 64,
    }
    payload.update(overrides)
    return payload


def test_pluginspec_validation_events_are_active_and_strict():
    validated = _pluginspec_validated_payload()
    assert validate_event_payload("pluginspec_validated", validated) == validated
    rejected = {
        "condition": "B1",
        "policy_origin": "independent",
        "experiment_version": "0.1.0",
        "input_sha256": "c" * 64,
        "errors": [{
            "code": "missing-field",
            "json_pointer": "/identity/plugin_id",
            "message": "Field required",
        }],
    }
    result = validate_event_payload("pluginspec_rejected", rejected)
    assert result["pluginspec_sha256"] is None
    assert result["plugin_id"] is None
    assert catalog_snapshot()["pluginspec_validated"]["model"] == "PluginSpecValidatedData"
    assert catalog_snapshot()["pluginspec_rejected"]["model"] == "PluginSpecRejectedData"


def test_pluginspec_validated_requires_canonical_hash_and_rejects_secrets():
    missing_hash = _pluginspec_validated_payload()
    missing_hash.pop("pluginspec_sha256")
    with pytest.raises(TelemetryValidationError, match="pluginspec_sha256"):
        validate_event_payload("pluginspec_validated", missing_hash)
    with pytest.raises(TelemetryValidationError, match="gpio"):
        validate_event_payload("pluginspec_validated", _pluginspec_validated_payload(gpio=17))


@pytest.mark.parametrize(
    ("condition", "origin"),
    [("B1", "derived"), ("B2", "independent"), ("B3", "independent")],
)
def test_pluginspec_events_reject_inconsistent_condition_and_origin(condition, origin):
    with pytest.raises(TelemetryValidationError, match="requires policy_origin"):
        validate_event_payload(
            "pluginspec_validated",
            _pluginspec_validated_payload(
                condition=condition,
                policy_origin=origin,
                integrity_status="verified" if condition == "B3" else None,
            ),
        )


def test_pluginspec_rejected_requires_structured_errors_and_json_pointer():
    base = {
        "condition": "B3",
        "policy_origin": "derived",
        "integrity_status": "mismatch",
        "experiment_version": "0.1.0",
        "input_sha256": "d" * 64,
    }
    with pytest.raises(TelemetryValidationError, match="errors"):
        validate_event_payload("pluginspec_rejected", {**base, "errors": []})
    with pytest.raises(TelemetryValidationError, match="json_pointer"):
        validate_event_payload(
            "pluginspec_rejected",
            {**base, "errors": [{"code": "bad-path", "json_pointer": "identity", "message": "bad"}]},
        )


def test_pluginspec_b3_requires_integrity_and_keeps_derived_origin():
    payload = _pluginspec_validated_payload(condition="B3", policy_origin="derived")
    with pytest.raises(TelemetryValidationError, match="integrity_status"):
        validate_event_payload("pluginspec_validated", payload)
    payload["integrity_status"] = "verified"
    assert validate_event_payload("pluginspec_validated", payload)["policy_origin"] == "derived"


def test_only_migrated_envelopes_may_leave_observation_and_correlation_unknown():
    now = datetime.now(timezone.utc)
    with pytest.raises(Exception, match="live events require"):
        TelemetryEnvelope(
            event_id=uuid4(), type="tick_cycle", source="nexus-core.tests",
            occurred_at=now, observed_at=None, process_run_id=uuid4(), sequence=1,
            correlation_id=None, data={},
        )


def test_writer_persists_envelope_and_drains_queue(tmp_path, monkeypatch):
    log_file = tmp_path / "metrics.v1.jsonl"
    monkeypatch.setattr(metrics, "_LOG_FILE", log_file)
    monkeypatch.setattr(metrics, "_queue", asyncio.Queue(maxsize=10))
    monkeypatch.setattr(metrics, "_writer_task", None)

    async def run():
        writer = metrics.start_writer()
        assert metrics.log_event("tick_cycle", cycles=1, durations_ms=[3]) is True
        assert await metrics.stop_writer(writer, timeout=1.0) is True

    asyncio.run(run())

    lines = log_file.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    event = json.loads(lines[0])
    assert event["schema_version"] == "1.0.0"
    assert event["type"] == "tick_cycle"
    assert event["data"] == {"cycles": 1, "durations_ms": [3]}
    assert event["sequence"] >= 1
    assert event["correlation_id"]
