import asyncio

from plugins import ai_dynamic
import html_telemetry


_SAFE_CODE = """
def generate():
    return {"type": "stat", "value": "42", "unit": "x"}
"""


def test_html_emits_one_final_html_event_without_fake_sandbox_verdict(monkeypatch):
    events = []
    monkeypatch.setattr(ai_dynamic, "log_event", lambda event, **data: events.append((event, data)))
    monkeypatch.setattr(html_telemetry, "log_event", lambda event, **data: events.append((event, data)))

    result = asyncio.run(ai_dynamic.AiDynamicPlugin().execute("html_create", {
        "html": "<main><strong>42</strong></main>",
        "label": "Indicador",
        "_telemetry_route": "create",
        "_telemetry_generation": {
            "model": "gemini-3.6-flash",
            "prompt_version": "1.0.0",
            "duration_ms": 12,
            "attempts": 1,
            "tokens": {
                "input_tokens": 10,
                "cached_input_tokens": 0,
                "output_tokens": 5,
                "thinking_tokens": 0,
                "total_tokens": 15,
            },
        },
    }))

    assert result["status"] == "success"
    html_events = [data for event, data in events if event == "html_widget_generated"]
    assert len(html_events) == 1
    assert "safe" not in html_events[0]
    assert not any(event == "sandbox_verdict" for event, _ in events)
    assert not any(event == "dynamic_plugin_generated" for event, _ in events)


def test_ast_rejection_emits_only_real_terminal_ast_stage(monkeypatch):
    events = []
    monkeypatch.setattr(ai_dynamic, "log_event", lambda event, **data: events.append((event, data)))

    result = asyncio.run(ai_dynamic.AiDynamicPlugin().execute("create", {
        "code": "import os\n\ndef generate():\n    return {}",
    }))

    assert result["status"] == "error"
    verdicts = [data for event, data in events if event == "sandbox_verdict"]
    assert [(item["stage"], item["outcome"], item["is_terminal"]) for item in verdicts] == [
        ("static_ast", "rejected", True),
    ]
    assert not any(event == "dynamic_plugin_generated" for event, _ in events)


def test_safe_python_emits_ast_restricted_and_runtime_stages(monkeypatch):
    events = []
    monkeypatch.setattr(ai_dynamic, "log_event", lambda event, **data: events.append((event, data)))
    async def isolated_ok(_code):
        return {"type": "stat", "value": "42", "unit": "x"}
    monkeypatch.setattr(ai_dynamic, "execute_generate_isolated", isolated_ok)

    result = asyncio.run(ai_dynamic.AiDynamicPlugin().execute("create", {"code": _SAFE_CODE}))

    assert result["status"] == "success"
    verdicts = [data for event, data in events if event == "sandbox_verdict"]
    assert [(item["stage"], item["outcome"], item["is_terminal"]) for item in verdicts] == [
        ("static_ast", "passed", False),
        ("restricted_python", "passed", False),
        ("isolated_runtime", "passed", True),
    ]
    assert len({item["candidate_id"] for item in verdicts}) == 1
    assert len({item["sandbox_run_id"] for item in verdicts}) == 1
