import json

import metrics


def _write_events(path, events):
    path.write_text(
        "\n".join(json.dumps(event) for event in events) + "\n",
        encoding="utf-8",
    )


def test_read_metrics_groups_llm_calls_by_model_and_prompt_version(tmp_path, monkeypatch):
    log_file = tmp_path / "metrics.jsonl"
    monkeypatch.setattr(metrics, "_LOG_FILE", log_file)
    _write_events(log_file, [
        {
            "ts": "2026-08-17T10:00:00+00:00",
            "type": "llm_call",
            "model": "gemini-3.6-flash",
            "prompt_version": "3.7.0",
            "tool_count": 1,
            "tokens_in": 4000,
            "t_llm_ms": 1200,
            "t_total_ms": 1300,
        },
        {
            "ts": "2026-08-17T10:01:00+00:00",
            "type": "llm_call",
            "model": "gemini-3.6-flash",
            "prompt_version": "3.7.0",
            "tool_count": 3,
            "tokens_in": 5000,
            "t_llm_ms": 1600,
            "t_total_ms": 1700,
        },
        {
            "ts": "2026-08-17T10:02:00+00:00",
            "type": "llm_call",
            "model": "gemini-3.7-flash",
            "prompt_version": "3.8.0",
            "error": "timeout",
        },
        {
            "ts": "2026-08-17T10:03:00+00:00",
            "type": "llm_call",
            "tokens_in": 9000,
            "t_llm_ms": 2500,
            "t_total_ms": 2600,
        },
    ])

    result = metrics.read_metrics(tail=100)

    assert result["llm"]["total"] == 4
    assert result["llm"]["tool_count_mean"] == 2.0
    assert result["llm"]["instrumented_count"] == 2
    assert result["llm"]["cohorts"] == [
        {
            "model": "gemini-3.7-flash",
            "prompt_version": "3.8.0",
            "total": 1,
            "errors": 1,
            "tool_count_mean": None,
            "instrumented_count": 0,
            "tokens_in_mean": 0,
            "gemini_mean_ms": 0,
            "last_seen": "2026-08-17T10:02:00+00:00",
        },
        {
            "model": "gemini-3.6-flash",
            "prompt_version": "3.7.0",
            "total": 2,
            "errors": 0,
            "tool_count_mean": 2.0,
            "instrumented_count": 2,
            "tokens_in_mean": 4500,
            "gemini_mean_ms": 1400,
            "last_seen": "2026-08-17T10:01:00+00:00",
        },
    ]


def test_read_metrics_separates_live_widget_count_from_historical_layout(tmp_path, monkeypatch):
    log_file = tmp_path / "metrics.jsonl"
    monkeypatch.setattr(metrics, "_LOG_FILE", log_file)
    historical_widgets = [{"id": "timer-old", "type": "timer"}]
    current_layout = {
        "widgets": [
            {"id": "timer-live", "type": "timer"},
            {"id": "weather-live", "type": "weather"},
        ],
    }
    _write_events(log_file, [
        {
            "ts": "2026-08-17T10:00:00+00:00",
            "type": "layout_change",
            "operation": "add_widget",
            "widgets": historical_widgets,
        },
    ])

    result = metrics.read_metrics(tail=100, current_layout=current_layout)

    assert result["layout"]["current_widget_count"] == 2
    assert result["layout"]["last_state"] == historical_widgets

    without_live_layout = metrics.read_metrics(tail=100)

    assert without_live_layout["layout"]["current_widget_count"] is None
