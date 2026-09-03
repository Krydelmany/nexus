import json
from uuid import uuid4

import pytest

from scripts.analyze_metrics import analyze_capability_broker, analyze_sandbox, load_events


def _envelope(*, event_id: str, source: str = 'nexus-core.tests', **data):
    return {
        'schema_version': '1.0.0',
        'event_id': event_id,
        'source': source,
        'type': data.pop('type', 'html_widget_generated'),
        'occurred_at': '2026-08-29T12:00:00+00:00',
        'data': data,
    }


def test_analyzer_flattens_v1_and_deduplicates_identical_event_identity(tmp_path):
    event_id = str(uuid4())
    event = _envelope(event_id=event_id, route='create', widget_type='html')
    dataset = tmp_path / 'metrics.v1.jsonl'
    dataset.write_text(
        '\n'.join([json.dumps(event), json.dumps(event)]) + '\n', encoding='utf-8'
    )

    events = load_events(dataset)

    assert len(events) == 1
    assert events[0]['type'] == 'html_widget_generated'
    assert events[0]['_event_id'] == event_id


def test_analyzer_fails_on_v1_identity_collision(tmp_path):
    event_id = str(uuid4())
    first = _envelope(event_id=event_id, route='create')
    conflicting = _envelope(event_id=event_id, route='update')
    dataset = tmp_path / 'metrics.v1.jsonl'
    dataset.write_text(
        '\n'.join([json.dumps(first), json.dumps(conflicting)]) + '\n', encoding='utf-8'
    )

    with pytest.raises(ValueError, match='colisão de identidade'):
        load_events(dataset)


def test_sandbox_summary_counts_runs_without_a_terminal_verdict(capsys):
    run_with_terminal = str(uuid4())
    run_without_terminal = str(uuid4())
    candidate_id = str(uuid4())

    analyze_sandbox([
        {'type': 'sandbox_verdict', 'candidate_id': candidate_id, 'sandbox_run_id': run_with_terminal,
         'stage': 'static_ast', 'outcome': 'passed', 'is_terminal': False},
        {'type': 'sandbox_verdict', 'candidate_id': candidate_id, 'sandbox_run_id': run_with_terminal,
         'stage': 'isolated_runtime', 'outcome': 'passed', 'is_terminal': True},
        {'type': 'sandbox_verdict', 'candidate_id': candidate_id, 'sandbox_run_id': run_without_terminal,
         'stage': 'static_ast', 'outcome': 'passed', 'is_terminal': False},
    ])

    assert 'Runs sem terminal único: 1' in capsys.readouterr().out


def test_capability_broker_summary_reports_decisions_safety_and_latency(capsys):
    analyze_capability_broker([
        {
            'type': 'capability_request_decided',
            'decision': 'allowed',
            'reason_code': 'allowed',
            'safe_state': 'not-needed',
            'quarantine_signaled': False,
            'duration_ms': 2,
        },
        {
            'type': 'capability_request_decided',
            'decision': 'denied',
            'reason_code': 'reading-stale',
            'safe_state': 'confirmed',
            'quarantine_signaled': True,
            'duration_ms': 4,
        },
    ])

    output = capsys.readouterr().out
    assert "Decisões             : {'allowed': 1, 'denied': 1}" in output
    assert "Safe state           : {'confirmed': 1, 'not-needed': 1}" in output
    assert "Sinais de quarentena : 1" in output
    assert "p95=4ms" in output
