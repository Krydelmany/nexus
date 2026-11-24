"""Testes do profile_theme (tokens de acessibilidade derivados do perfil ativo + WCAG 2.2)."""
from __future__ import annotations

from pathlib import Path
import re

import pytest
from profile_theme import derive_theme_tokens, with_profile_theme

_NEUTRAL = {
    "age_range": "adult",
    "visual_needs": "standard",
    "tech_familiarity": "medium",
    "interaction_style": "balanced",
    "notes": "",
    "context": "",
}

_REPO_ROOT = Path(__file__).resolve().parents[3]
_SHARED_INDEX = _REPO_ROOT / "packages" / "shared-types" / "src" / "index.ts"
_SHARED_BRANDING = _REPO_ROOT / "packages" / "shared-types" / "src" / "branding.ts"


def _profile(**over) -> dict:
    return {**_NEUTRAL, **over}


def _load_base_device_tokens() -> dict[str, str]:
    """Lê os tokens base reais de packages/shared-types para evitar divergência com o Device."""
    branding_text = _SHARED_BRANDING.read_text(encoding="utf-8")
    constants = dict(re.findall(r"export const (NEXUS_[A-Z0-9_]+)\s*=\s*'([^']+)'", branding_text))

    index_text = _SHARED_INDEX.read_text(encoding="utf-8")
    match = re.search(
        r"export const DEVICE_THEME_TOKENS:\s*Record<string,\s*string>\s*=\s*\{(.*?)\n\}",
        index_text,
        re.S,
    )
    assert match is not None, "DEVICE_THEME_TOKENS não encontrado em shared-types"
    block = match.group(1)

    tokens: dict[str, str] = {}
    for key, hex_val in re.findall(r"'(--[a-z0-9-]+)'\s*:\s*'(#(?:[0-9a-fA-F]{6}))'", block):
        tokens[key] = hex_val
    for key, const_name in re.findall(r"'(--[a-z0-9-]+)'\s*:\s*(NEXUS_[A-Z0-9_]+)", block):
        if const_name in constants:
            tokens[key] = constants[const_name]
    return tokens


def relative_luminance(hex_color: str) -> float:
    """Luminância relativa conforme W3C WCAG 2.2 (Seção Relative Luminance)."""
    cleaned = hex_color.strip().lstrip("#")
    assert len(cleaned) == 6, f"Cor hex inválida: {hex_color}"
    channels = []
    for offset in (0, 2, 4):
        srgb = int(cleaned[offset:offset + 2], 16) / 255.0
        linear = srgb / 12.92 if srgb <= 0.04045 else ((srgb + 0.055) / 1.055) ** 2.4
        channels.append(linear)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def wcag_contrast_ratio(color_a: str, color_b: str) -> float:
    """Razão de contraste (L1 + 0.05) / (L2 + 0.05) conforme W3C WCAG 2.2."""
    lum_a = relative_luminance(color_a)
    lum_b = relative_luminance(color_b)
    lighter, darker = (lum_a, lum_b) if lum_a >= lum_b else (lum_b, lum_a)
    return (lighter + 0.05) / (darker + 0.05)


def _resolved_tokens(profile: dict) -> dict[str, str]:
    return {**_load_base_device_tokens(), **derive_theme_tokens(profile)}


def test_neutral_profile_yields_no_tokens():
    assert derive_theme_tokens(_NEUTRAL) == {}
    assert derive_theme_tokens(None) == {}


def test_low_vision_sets_high_contrast_and_black_bg():
    t = derive_theme_tokens(_profile(visual_needs="low_vision"))
    assert t["--text-primary"] == "#ffffff"
    assert t["--bg"] == "#000000"
    assert t["--accent"] == "#5ac8fa"
    assert t["--ui-scale"] == "1.3"


def test_high_contrast_strengthens_text_but_not_black_bg():
    t = derive_theme_tokens(_profile(visual_needs="high_contrast"))
    assert t["--text-primary"] == "#ffffff"
    assert "--bg" not in t  # bg preto é exclusivo de low_vision


def test_child_uses_vibrant_accent():
    t = derive_theme_tokens(_profile(age_range="child", interaction_style="playful"))
    assert t["--accent"] == "#ff7a59"
    assert t["--success"] == "#2dd36f"


def test_minimal_uses_neutral_accent():
    t = derive_theme_tokens(_profile(interaction_style="minimal"))
    assert t["--accent"] == "#c8c8d0"


def test_with_profile_theme_neutral_returns_layout_unchanged():
    layout = {"columns": 2, "widgets": []}
    out = with_profile_theme(layout, _NEUTRAL)
    assert out is layout  # sem tokens → mesmo objeto, sem custo


def test_with_profile_theme_injects_without_mutating_original():
    layout = {"columns": 2, "widgets": [{"id": "a"}]}
    out = with_profile_theme(layout, _profile(visual_needs="low_vision"))
    # não muta o original (não persiste tema no layout.json)
    assert "theme" not in layout
    # cópia traz o tema
    assert out is not layout
    assert out["theme"]["--bg"] == "#000000"
    assert out["widgets"] == layout["widgets"]


def test_with_profile_theme_merges_existing_layout_theme_profile_wins():
    layout = {"columns": 2, "widgets": [], "theme": {"--accent": "#123456", "--foo": "bar"}}
    out = with_profile_theme(layout, _profile(visual_needs="low_vision"))
    # token do perfil sobrescreve o do layout; tokens não-conflitantes do layout permanecem
    assert out["theme"]["--accent"] == "#5ac8fa"
    assert out["theme"]["--foo"] == "bar"


def test_with_profile_theme_none_layout():
    assert with_profile_theme(None, _profile(visual_needs="low_vision")) is None


def test_wcag_formula_reference_values():
    assert wcag_contrast_ratio("#ffffff", "#000000") == pytest.approx(21.0, abs=0.01)
    assert wcag_contrast_ratio("#777777", "#777777") == pytest.approx(1.0, abs=0.001)


@pytest.mark.parametrize(
    ("name", "profile", "expected_scale"),
    [
        ("default", _profile(), None),
        ("high_contrast", _profile(visual_needs="high_contrast"), None),
        ("low_vision", _profile(visual_needs="low_vision"), "1.3"),
        ("child", _profile(age_range="child"), "1.2"),
        ("minimal", _profile(interaction_style="minimal"), None),
    ],
)
def test_wcag_22_contrast_and_scale_for_all_profiles(name, profile, expected_scale):
    tokens = _resolved_tokens(profile)
    bg = tokens["--bg"]
    surface = tokens["--surface-1"]

    # SC 1.4.3 (WCAG 2.2 AA): texto normal >= 4.5:1 sobre fundo e superfície de card.
    assert wcag_contrast_ratio(tokens["--text-primary"], bg) >= 4.5
    assert wcag_contrast_ratio(tokens["--text-primary"], surface) >= 4.5
    assert wcag_contrast_ratio(tokens["--text-secondary"], bg) >= 4.5
    assert wcag_contrast_ratio(tokens["--text-secondary"], surface) >= 4.5
    assert wcag_contrast_ratio(tokens["--on-accent"], tokens["--accent"]) >= 4.5

    # SC 1.4.11 (WCAG 2.2 AA): componentes gráficos/interativos relevantes >= 3.0:1.
    for graphical_token in ("--accent", "--success", "--timer-orange"):
        assert wcag_contrast_ratio(tokens[graphical_token], bg) >= 3.0
        assert wcag_contrast_ratio(tokens[graphical_token], surface) >= 3.0

    # Escala derivada do perfil (--ui-scale).
    assert tokens.get("--ui-scale") == expected_scale


def test_wcag_22_aaa_and_border_contrast_for_visual_accessibility_profiles():
    default_tokens = _resolved_tokens(_profile())
    hc_tokens = _resolved_tokens(_profile(visual_needs="high_contrast"))
    lv_tokens = _resolved_tokens(_profile(visual_needs="low_vision"))

    # SC 1.4.6 (WCAG 2.2 AAA): >= 7.0:1 para textos primário, secundário e terciário.
    for tokens in (hc_tokens, lv_tokens):
        for text_token in ("--text-primary", "--text-secondary", "--text-tertiary"):
            assert wcag_contrast_ratio(tokens[text_token], tokens["--bg"]) >= 7.0
            assert wcag_contrast_ratio(tokens[text_token], tokens["--surface-1"]) >= 7.0

    # Baixa visão atinge 21:1 em texto primário e >= 3.0:1 na borda sobre fundo preto.
    assert wcag_contrast_ratio(lv_tokens["--text-primary"], lv_tokens["--bg"]) == pytest.approx(21.0, abs=0.01)
    assert wcag_contrast_ratio(lv_tokens["--border"], lv_tokens["--bg"]) >= 3.0
    assert wcag_contrast_ratio(hc_tokens["--border"], hc_tokens["--bg"]) > wcag_contrast_ratio(
        default_tokens["--border"], default_tokens["--bg"]
    )
