"""Preferências do device que o desktop controla (tela de Configurações).

O device é outro aparelho (o Pi), então não enxerga o tema salvo no navegador do
desktop: a escolha mora aqui e chega ao device pelo evento `device_settings`.

    appearance   "follow" (igual ao desktop) | "light" | "dark"
    desktop_mode último modo informado pelo desktop ("light" | "dark")
    aura         luz de atividade nas bordas do device (bool)
    background   estilo do fundo: "plain" (liso) | "aurora" (luz suave da marca) | "dots" (pontos)
    night_dim    escurece a tela das 22h às 6h (bool)

Escrita atômica (`.tmp` + `os.replace`), como os demais stores. Arquivo gitignored.
"""
from __future__ import annotations

import json
import os

_SETTINGS_FILE = os.path.join(os.path.dirname(__file__), "device_settings.json")

APPEARANCES = ("follow", "light", "dark")
MODES = ("light", "dark")
BACKGROUNDS = ("plain", "aurora", "dots")
DEFAULTS: dict = {
    "appearance": "follow",
    "desktop_mode": "dark",
    "aura": True,
    "background": "plain",
    "night_dim": False,
}


def _clean(data: dict) -> dict:
    settings = dict(DEFAULTS)
    if data.get("appearance") in APPEARANCES:
        settings["appearance"] = data["appearance"]
    if data.get("desktop_mode") in MODES:
        settings["desktop_mode"] = data["desktop_mode"]
    if isinstance(data.get("aura"), bool):
        settings["aura"] = data["aura"]
    if data.get("background") in BACKGROUNDS:
        settings["background"] = data["background"]
    if isinstance(data.get("night_dim"), bool):
        settings["night_dim"] = data["night_dim"]
    return settings


def load_device_settings() -> dict:
    """Preferências salvas, completadas com os padrões. Nunca lança."""
    if not os.path.exists(_SETTINGS_FILE):
        return dict(DEFAULTS)
    try:
        with open(_SETTINGS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return dict(DEFAULTS)
    return _clean(data if isinstance(data, dict) else {})


def save_device_settings(settings: dict) -> bool:
    tmp = _SETTINGS_FILE + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"version": "1.0", **_clean(settings)}, f, ensure_ascii=False, indent=2)
        os.replace(tmp, _SETTINGS_FILE)
        return True
    except Exception:
        return False


def update_device_settings(patch: dict) -> dict:
    """Aplica só os campos informados e válidos; levanta ValueError para valores inválidos."""
    if "appearance" in patch and patch["appearance"] not in APPEARANCES:
        raise ValueError(f"Aparência inválida: {patch['appearance']!r}")
    if "desktop_mode" in patch and patch["desktop_mode"] not in MODES:
        raise ValueError(f"Modo inválido: {patch['desktop_mode']!r}")
    if "aura" in patch and not isinstance(patch["aura"], bool):
        raise ValueError("A luz de atividade precisa ser verdadeiro ou falso.")
    if "background" in patch and patch["background"] not in BACKGROUNDS:
        raise ValueError(f"Fundo inválido: {patch['background']!r}")
    if "night_dim" in patch and not isinstance(patch["night_dim"], bool):
        raise ValueError("Escurecer à noite precisa ser verdadeiro ou falso.")
    settings = {**load_device_settings(), **patch}
    save_device_settings(settings)
    return _clean(settings)


def resolved_mode(settings: dict) -> str:
    """O modo que o device deve usar agora."""
    if settings.get("appearance") in MODES:
        return settings["appearance"]
    return settings.get("desktop_mode") if settings.get("desktop_mode") in MODES else "dark"


def device_settings_payload(settings: dict | None = None) -> dict:
    current = _clean(settings if settings is not None else load_device_settings())
    return {**current, "mode": resolved_mode(current)}
