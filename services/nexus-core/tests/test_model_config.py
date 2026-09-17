from llm import GEMINI_MODELS, _DEFAULT_MODEL, _FALLBACK_MODEL, _PROVIDER_DEFAULT_MODEL


def test_gemini_3_8_is_available_and_is_the_gemini_default_model():
    assert GEMINI_MODELS["gemini-3.8-flash"] == "3.8 Flash"
    assert _DEFAULT_MODEL == "gemini-3.8-flash"
    assert _PROVIDER_DEFAULT_MODEL["gemini"] == "gemini-3.8-flash"


def test_gemini_3_5_remains_available_as_fallback():
    assert GEMINI_MODELS["gemini-3.5-flash"] == "3.5 Flash"
    assert _FALLBACK_MODEL == "gemini-3.5-flash"
