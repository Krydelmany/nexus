import hashlib
import json

from scripts.migrate_metrics_v1 import run
from telemetry_schema import TelemetryEnvelope


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_migration_is_deterministic_and_keeps_raw_input_immutable(tmp_path):
    raw = tmp_path / 'metrics.jsonl'
    output = tmp_path / 'metrics.v1.jsonl'
    report_path = tmp_path / 'report.json'
    raw.write_text('\n'.join([
        json.dumps({
            'ts': '2026-08-01T10:00:00+00:00',
            'type': 'dynamic_plugin_generated',
            'widget_type': 'html', 'safe': True, 'violations': [], 'lines': 12,
        }),
        json.dumps({
            'ts': '2026-08-01T10:01:00+00:00',
            'type': 'dynamic_plugin_generated', 'safe': True, 'violations': [], 'lines': 8,
        }),
        json.dumps({
            'ts': '2026-08-01T10:02:00+00:00',
            'type': 'widget_approved', 'action': 'Widget',
        }),
    ]) + '\n', encoding='utf-8')
    before = _sha256(raw)

    report = run(raw, output, report_path)

    assert _sha256(raw) == before == report['input']['sha256_after']
    assert report['counts']['migrated'] == 3
    assert report['counts']['ambiguous'] == 2
    events = [json.loads(line) for line in output.read_text(encoding='utf-8').splitlines()]
    assert [event['type'] for event in events] == [
        'html_widget_generated', 'legacy_sandbox_observation', 'legacy_widget_decision',
    ]
    assert 'safe' not in events[0]['data']['legacy_payload']
    assert events[1]['data_quality']['ambiguous'] is True
    assert events[2]['data']['decision'] == 'approved'
    assert TelemetryEnvelope.model_validate_json(json.dumps(events[0])).migration is not None


def test_invalid_json_produces_report_without_publishing_dataset(tmp_path):
    raw = tmp_path / 'metrics.jsonl'
    output = tmp_path / 'metrics.v1.jsonl'
    report_path = tmp_path / 'report.json'
    raw.write_text('{not json}\n', encoding='utf-8')

    try:
        run(raw, output, report_path)
    except ValueError as exc:
        assert 'linhas inválidas' in str(exc)
    else:
        raise AssertionError('invalid JSON must abort migration')

    assert not output.exists()
    report = json.loads(report_path.read_text(encoding='utf-8'))
    assert report['counts']['invalid'] == 1
    assert report['error'] == 'invalid_input_lines'
