import sys
import os
import threading
import tempfile
from pathlib import Path

# Adiciona o diretório pai ao path para importar llm_trace
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))


def _sample_trace_kwargs(tmp_path: Path) -> dict:
    return dict(
        history=[
            {"role": "user", "content": "mova o timer para o canto superior direito"},
            {"role": "model", "content": "Vou mover o timer."},
            {"role": "user", "content": "na verdade coloca no canto superior esquerdo"},
        ],
        layout_context_sent=(
            "\n\nCURRENT LAYOUT (grid: 2 columns × 3 rows):\n"
            "Visual:\n| timer   | media   |\n|         |         |\n\n"
            "Widgets:\n[\n  {\"id\": \"timer_abc\", \"type\": \"timer\", \"label\": \"Pomodoro\", \"position\": \"(0, 0)\", \"size\": \"small\"}\n]"
        ),
        function_calls=[
            {"plugin": "layout", "action": "reorder_widget",
             "args": {"widget_id": "timer_abc", "gridColumn": 0, "gridRow": 0}}
        ],
        text_response="Vou mover o Pomodoro para o canto superior esquerdo.",
        ops_log=[
            {"action": "reorder_widget", "args": {"widget_id": "timer_abc", "gridColumn": 0, "gridRow": 0},
             "status": "ok", "summary": "Move 'Pomodoro' para (0, 0)", "widget_count_after": 2, "columns_after": 2}
        ],
        auto_approve=True,
        t_llm_ms=1240,
        t_total_ms=1380,
        tokens_in=850,
        tokens_out=120,
    )


def test_format_trace_contains_request_number():
    import llm_trace
    lines = llm_trace._format_trace(req_num=42, **_sample_trace_kwargs(None))
    output = "\n".join(lines)
    assert "REQUEST #42" in output


def test_format_trace_contains_history_messages():
    import llm_trace
    lines = llm_trace._format_trace(req_num=1, **_sample_trace_kwargs(None))
    output = "\n".join(lines)
    assert "mova o timer para o canto superior direito" in output
    assert "na verdade coloca no canto superior esquerdo" in output


def test_format_trace_contains_tool_call():
    import llm_trace
    lines = llm_trace._format_trace(req_num=1, **_sample_trace_kwargs(None))
    output = "\n".join(lines)
    assert "layout_reorder_widget" in output
    assert "timer_abc" in output


def test_format_trace_ok_operation_shows_checkmark():
    import llm_trace
    lines = llm_trace._format_trace(req_num=1, **_sample_trace_kwargs(None))
    output = "\n".join(lines)
    assert "✓" in output
    assert "reorder_widget" in output


def test_format_trace_error_operation_shows_cross():
    import llm_trace
    kwargs = _sample_trace_kwargs(None)
    kwargs["ops_log"] = [
        {"action": "reorder_widget", "args": {"widget_id": "timer_xyz"},
         "status": "error", "summary": "widget_id 'timer_xyz' não encontrado",
         "widget_count_after": 2, "columns_after": 2}
    ]
    lines = llm_trace._format_trace(req_num=1, **kwargs)
    output = "\n".join(lines)
    assert "✗" in output
    assert "timer_xyz" in output


def test_format_trace_no_function_calls():
    import llm_trace
    kwargs = _sample_trace_kwargs(None)
    kwargs["function_calls"] = []
    kwargs["ops_log"] = []
    kwargs["auto_approve"] = None
    lines = llm_trace._format_trace(req_num=1, **kwargs)
    output = "\n".join(lines)
    assert "nenhuma operação" in output.lower()
    assert "n/a" in output.lower()


def test_format_trace_long_history_truncated():
    import llm_trace
    kwargs = _sample_trace_kwargs(None)
    kwargs["history"] = [
        {"role": "user" if i % 2 == 0 else "model", "content": f"mensagem {i}"}
        for i in range(15)
    ]
    lines = llm_trace._format_trace(req_num=1, **kwargs)
    output = "\n".join(lines)
    assert "omitidas" in output
    assert "15 mensagens" in output


def test_format_trace_timing_and_tokens():
    import llm_trace
    lines = llm_trace._format_trace(req_num=1, **_sample_trace_kwargs(None))
    output = "\n".join(lines)
    assert "t_llm=1240ms" in output
    assert "t_total=1380ms" in output
    assert "in=850tok" in output
    assert "out=120tok" in output


def test_write_trace_never_raises_on_bad_input(tmp_path):
    import llm_trace
    # Patches o log file para tmp_path
    original = llm_trace._LOG_FILE
    llm_trace._LOG_FILE = tmp_path / "llm_trace.log"
    try:
        # Não deve levantar exceção mesmo com dados inválidos
        llm_trace.write_trace(
            history=None,  # type inválido propositalmente
            layout_context_sent=None,
            function_calls=None,
            text_response=None,
            ops_log=None,
            auto_approve=None,
            t_llm_ms=0,
            t_total_ms=0,
            tokens_in=0,
            tokens_out=0,
        )
    except Exception as e:
        assert False, f"write_trace levantou exceção: {e}"
    finally:
        llm_trace._LOG_FILE = original


def test_write_trace_increments_counter(tmp_path):
    import llm_trace
    original = llm_trace._LOG_FILE
    original_counter = llm_trace._request_counter
    llm_trace._LOG_FILE = tmp_path / "llm_trace.log"
    llm_trace._request_counter = 0
    try:
        kwargs = _sample_trace_kwargs(tmp_path)
        llm_trace.write_trace(**kwargs)
        llm_trace.write_trace(**kwargs)
        content = (tmp_path / "llm_trace.log").read_text()
        assert "REQUEST #1" in content
        assert "REQUEST #2" in content
    finally:
        llm_trace._LOG_FILE = original
        llm_trace._request_counter = original_counter


def test_write_trace_thread_safety(tmp_path):
    import llm_trace
    original = llm_trace._LOG_FILE
    original_counter = llm_trace._request_counter
    llm_trace._LOG_FILE = tmp_path / "llm_trace.log"
    llm_trace._request_counter = 0
    errors = []
    try:
        def run():
            try:
                llm_trace.write_trace(**_sample_trace_kwargs(tmp_path))
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=run) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert not errors, f"Erros em threads: {errors}"
        content = (tmp_path / "llm_trace.log").read_text()
        # 10 blocos devem ter sido escritos
        assert content.count("REQUEST #") == 10
    finally:
        llm_trace._LOG_FILE = original
        llm_trace._request_counter = original_counter
