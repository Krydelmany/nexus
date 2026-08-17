"""Testes do profile_theme (tokens de acessibilidade derivados do perfil ativo)."""
from profile_theme import derive_theme_tokens, with_profile_theme

_NEUTRAL = {
    "age_range": "adult",
    "visual_needs": "standard",
    "tech_familiarity": "medium",
    "interaction_style": "balanced",
    "notes": "",
    "context": "",
}


def _profile(**over) -> dict:
    return {**_NEUTRAL, **over}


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
