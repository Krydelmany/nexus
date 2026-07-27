from llm import GEMINI_MODELS, _DEFAULT_MODEL, _FALLBACK_MODEL, get_current_model


def test_gemini_3_6_is_available_and_is_the_initial_model():
    assert GEMINI_MODELS["gemini-3.6-flash"] == "3.6 Flash"
    assert _DEFAULT_MODEL == "gemini-3.6-flash"
    assert get_current_model() == "gemini-3.6-flash"


def test_gemini_3_5_remains_available_as_fallback():
    assert GEMINI_MODELS["gemini-3.5-flash"] == "3.5 Flash"
    assert _FALLBACK_MODEL == "gemini-3.5-flash"
