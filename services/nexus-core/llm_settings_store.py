"""Persistência da escolha de provider/modelo do LLM (tela de Configurações).

Escrita atômica (`.tmp` + `os.replace`), espelhando `layout_store.py` /
`user_profile_store.py`. O arquivo é gitignored, como os demais states locais.
"""
import json
import os

_SETTINGS_FILE = os.path.join(os.path.dirname(__file__), "llm_settings.json")


def load_settings() -> dict:
    """Retorna ``{"provider": str, "model": str}`` ou ``{}`` se ausente/inválido."""
    if not os.path.exists(_SETTINGS_FILE):
        return {}
    try:
        with open(_SETTINGS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    return {
        key: data[key]
        for key in ("provider", "model")
        if isinstance(data.get(key), str) and data[key].strip()
    }


def save_settings(provider: str, model: str) -> bool:
    """Grava a escolha atual. Nunca lança; retorna se conseguiu persistir."""
    tmp = _SETTINGS_FILE + ".tmp"
    payload = {"version": "1.0", "provider": provider, "model": model}
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        os.replace(tmp, _SETTINGS_FILE)
        return True
    except Exception:
        return False
