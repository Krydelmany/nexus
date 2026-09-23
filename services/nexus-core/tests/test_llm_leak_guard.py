"""
Testes do guard contra "tool call vazada como texto" — quirk do Gemini onde,
em vez de function_call estruturada, o modelo emite pseudo-código
`tool_code\nprint(default_api.foo(...))` como resposta de texto.

Sem este guard, o texto vaza para o chat do usuário (bug real observado em
produção com gemini-2.5-flash, ver logs/llm_trace.log REQUEST #9 de 2026-07-02).
"""
from llm import _looks_like_leaked_tool_call


# Caso real capturado em logs/llm_trace.log (truncado — o original tem HTML embutido)
REAL_LEAK_SAMPLE = (
    "tool_code\nprint(default_api.layout_update_html_widget(widget_id='html_f79f2b75', "
    "html='\\n<link rel=\"preconnect\" href=\"https://fonts.googleapis.com\">\\n"
    "<style>\\n  body {\\n    margin: 0;\\n...'))"
)


def test_detects_real_captured_leak():
    assert _looks_like_leaked_tool_call(REAL_LEAK_SAMPLE) is True


def test_detects_leak_wrapped_in_code_fence():
    text = "```tool_code\nprint(default_api.timer_create(duration=300))\n```"
    assert _looks_like_leaked_tool_call(text) is True


def test_normal_conversational_text_is_not_flagged():
    text = "Criei um timer de 10 minutos. Quer ajustar a duração ou o label?"
    assert _looks_like_leaked_tool_call(text) is False


def test_normal_text_mentioning_default_api_word_alone_is_not_flagged():
    # 'default_api.' sozinho sem o preâmbulo 'tool_code' no início não deve disparar
    text = "Vou usar a API padrão (default_api.something) para isso — mas não é uma tool call."
    assert _looks_like_leaked_tool_call(text) is False


def test_tool_code_without_default_api_is_not_flagged():
    # improvável, mas garante que a checagem exige AMBOS os sinais
    text = "tool_code é um termo técnico que às vezes aparece em discussões sobre LLMs."
    assert _looks_like_leaked_tool_call(text) is False


def test_empty_or_none_text_is_not_flagged():
    assert _looks_like_leaked_tool_call("") is False
    assert _looks_like_leaked_tool_call(None) is False


def test_leading_whitespace_still_detected():
    text = "  \n  tool_code\nprint(default_api.reminder_create(title='x', time='08:00'))"
    assert _looks_like_leaked_tool_call(text) is True


# ── Vazamento em bloco de invocação com pipe fullwidth (provider openai-compat) ──
# Montado com escape unicode para o teste não conter o bloco literal como markup.
_FW = '\uff5c'
DSML_LEAK_SAMPLE = (
    f"{_FW}{_FW}DSML{_FW}{_FW} calls\n"
    f"{_FW}{_FW} invoke name=\"layout_remove_widget\"\n"
    f"{_FW}{_FW} parameter name=\"widget_id\" string=\"true\"\n"
)
XML_INVOKE_LEAK_SAMPLE = '<function_calls>\n<invoke name="layout_remove_widget">\n'


def test_detects_fullwidth_pipe_tool_call_leak():
    assert _looks_like_leaked_tool_call(DSML_LEAK_SAMPLE) is True


def test_detects_xml_invoke_leak():
    assert _looks_like_leaked_tool_call(XML_INVOKE_LEAK_SAMPLE) is True


def test_detects_leak_after_prose():
    text = "Vou trocar o deck pelo player nativo.\n\n" + DSML_LEAK_SAMPLE
    assert _looks_like_leaked_tool_call(text) is True


def test_fullwidth_pipe_without_tool_words_is_not_flagged():
    assert _looks_like_leaked_tool_call(f"tabela: a {_FW} b {_FW} c") is False


def test_xml_tag_without_name_attribute_is_not_flagged():
    assert _looks_like_leaked_tool_call('<function_calls> só um exemplo de tag') is False
