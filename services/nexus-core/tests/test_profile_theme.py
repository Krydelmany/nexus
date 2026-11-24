"""Testes do profile_theme e auditoria objetiva W3C WCAG 2.2 (modos escuro e claro).

Sem alterar a paleta visual global do produto, este arquivo:
  1. Valida matematicamente luminância relativa e contraste WCAG 2.2 (limiar 0,04045)
     diretamente sobre ``DEVICE_THEME_TOKENS`` (escuro) e ``DEVICE_THEME_TOKENS_LIGHT`` (claro)
     em ``packages/shared-types``.
  2. Confere AA (>= 4,5:1 texto normal / >= 3,0:1 gráfico) e AAA (>= 7,0:1) nos pares aprovados.
  3. Registra e testa explicitamente as exceções conhecidas hoje (ex.: ``--text-tertiary`` no
     modo escuro, acentos/status no modo claro sobre ``--bg`` e bordas decorativas isentas),
     sem mascarar reprovações.
"""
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


def _load_device_tokens(export_name: str) -> dict[str, str]:
    """Lê os tokens hex reais de ``packages/shared-types`` (dark ou light)."""
    branding_text = _SHARED_BRANDING.read_text(encoding="utf-8")
    constants = dict(re.findall(r"export const (NEXUS_[A-Z0-9_]+)\s*=\s*'([^']+)'", branding_text))

    index_text = _SHARED_INDEX.read_text(encoding="utf-8")
    match = re.search(
        rf"export const {export_name}:\s*Record<string,\s*string>\s*=\s*\{{(.*?)\n\}}",
        index_text,
        re.S,
    )
    assert match is not None, f"{export_name} não encontrado em shared-types"
    block = match.group(1)

    tokens: dict[str, str] = {}
    for key, hex_val in re.findall(r"'(--[a-z0-9-]+)'\s*:\s*'(#(?:[0-9a-fA-F]{6}))'", block):
        tokens[key] = hex_val
    for key, const_name in re.findall(r"'(--[a-z0-9-]+)'\s*:\s*(NEXUS_[A-Z0-9_]+)", block):
        if const_name in constants:
            tokens[key] = constants[const_name]
    return tokens


def relative_luminance(hex_color: str) -> float:
    """Luminância relativa conforme W3C WCAG 2.2."""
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


def _resolved_dark_tokens(profile: dict) -> dict[str, str]:
    return {**_load_device_tokens("DEVICE_THEME_TOKENS"), **derive_theme_tokens(profile)}


def _resolved_light_tokens(profile: dict) -> dict[str, str]:
    """Espelha a cascata do DeviceScreen no modo claro: escuro -> claro -> perfil."""
    return {
        **_load_device_tokens("DEVICE_THEME_TOKENS"),
        **_load_device_tokens("DEVICE_THEME_TOKENS_LIGHT"),
        **derive_theme_tokens(profile),
    }


# ---------------------------------------------------------------------------
# Testes unitários originais de derivação
# ---------------------------------------------------------------------------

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
    assert "--bg" not in t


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
    assert out is layout


def test_with_profile_theme_injects_without_mutating_original():
    layout = {"columns": 2, "widgets": [{"id": "a"}]}
    out = with_profile_theme(layout, _profile(visual_needs="low_vision"))
    assert "theme" not in layout
    assert out is not layout
    assert out["theme"]["--bg"] == "#000000"
    assert out["widgets"] == layout["widgets"]


def test_with_profile_theme_merges_existing_layout_theme_profile_wins():
    layout = {"columns": 2, "widgets": [], "theme": {"--accent": "#123456", "--foo": "bar"}}
    out = with_profile_theme(layout, _profile(visual_needs="low_vision"))
    assert out["theme"]["--accent"] == "#5ac8fa"
    assert out["theme"]["--foo"] == "bar"


def test_with_profile_theme_none_layout():
    assert with_profile_theme(None, _profile(visual_needs="low_vision")) is None


# ---------------------------------------------------------------------------
# Auditoria objetiva W3C WCAG 2.2 — tema escuro (DEVICE_THEME_TOKENS + perfis)
# ---------------------------------------------------------------------------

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
def test_wcag_22_dark_mode_passing_pairs_and_scale(name, profile, expected_scale):
    tokens = _resolved_dark_tokens(profile)
    bg = tokens["--bg"]
    surface = tokens["--surface-1"]

    # SC 1.4.3 (AA): texto primário, secundário e texto sobre acento >= 4,5:1.
    assert wcag_contrast_ratio(tokens["--text-primary"], bg) >= 4.5
    assert wcag_contrast_ratio(tokens["--text-primary"], surface) >= 4.5
    assert wcag_contrast_ratio(tokens["--text-secondary"], bg) >= 4.5
    assert wcag_contrast_ratio(tokens["--text-secondary"], surface) >= 4.5
    assert wcag_contrast_ratio(tokens["--on-accent"], tokens["--accent"]) >= 4.5

    # SC 1.4.11 (AA): componentes gráficos/indicadores de estado >= 3,0:1 (na prática >= 4,6:1).
    for graphical_token in ("--accent", "--success", "--timer-orange", "--error", "--stat-cyan"):
        assert wcag_contrast_ratio(tokens[graphical_token], bg) >= 3.0
        assert wcag_contrast_ratio(tokens[graphical_token], surface) >= 3.0

    # Tokens adicionais auditados em A3: --error atinge AA (>= 4,5:1) e --stat-cyan atinge AAA (>= 7,0:1).
    assert wcag_contrast_ratio(tokens["--error"], bg) >= 4.5
    assert wcag_contrast_ratio(tokens["--error"], surface) >= 4.5
    assert wcag_contrast_ratio(tokens["--stat-cyan"], bg) >= 7.0
    assert wcag_contrast_ratio(tokens["--stat-cyan"], surface) >= 7.0

    # Escala derivada (--ui-scale).
    assert tokens.get("--ui-scale") == expected_scale


def test_wcag_22_dark_mode_aaa_profiles_and_documented_exceptions():
    # Perfis de acessibilidade visual atingem AAA (>= 7,0:1) em TODOS os níveis de texto,
    # inclusive --text-tertiary.
    for profile in (_profile(visual_needs="high_contrast"), _profile(visual_needs="low_vision")):
        tokens = _resolved_dark_tokens(profile)
        for text_token in ("--text-primary", "--text-secondary", "--text-tertiary"):
            assert wcag_contrast_ratio(tokens[text_token], tokens["--bg"]) >= 7.0
            assert wcag_contrast_ratio(tokens[text_token], tokens["--surface-1"]) >= 7.0

    lv_tokens = _resolved_dark_tokens(_profile(visual_needs="low_vision"))
    hc_tokens = _resolved_dark_tokens(_profile(visual_needs="high_contrast"))
    assert wcag_contrast_ratio(lv_tokens["--text-primary"], lv_tokens["--bg"]) == pytest.approx(21.0, abs=0.01)
    # Baixa visão atinge >= 3,0:1 na borda sobre --bg (#000000 -> 3,08:1).
    assert wcag_contrast_ratio(lv_tokens["--border"], lv_tokens["--bg"]) >= 3.0

    # EXCEÇÕES CONHECIDAS DOCUMENTADAS (modo escuro — sem mascarar reprovação):
    # 1) --text-tertiary (#6b6b73) em default/child/minimal fica abaixo de 4,5:1 (3,70 no fundo / 3,29 no card),
    #    atendendo apenas texto grande (>= 3,0:1). É usado em texto auxiliar (ex.: DeviceIdlePanel.tsx).
    for profile in (_profile(), _profile(age_range="child"), _profile(interaction_style="minimal")):
        tokens = _resolved_dark_tokens(profile)
        ter_bg = wcag_contrast_ratio(tokens["--text-tertiary"], tokens["--bg"])
        ter_card = wcag_contrast_ratio(tokens["--text-tertiary"], tokens["--surface-1"])
        assert 3.0 <= ter_bg < 4.5
        assert 3.0 <= ter_card < 4.5

    # 2) Bordas de card são decorativas (isentas de SC 1.4.11 quando não são único indicador
    #    de estado/foco); abaixo de 3,0:1 em default (1,43/1,27), high_contrast (2,87/2,55)
    #    e sobre --surface-1 em low_vision (2,55).
    default_tokens = _resolved_dark_tokens(_profile())
    assert wcag_contrast_ratio(default_tokens["--border"], default_tokens["--bg"]) < 3.0
    assert wcag_contrast_ratio(hc_tokens["--border"], hc_tokens["--bg"]) == pytest.approx(2.87, abs=0.02)
    assert wcag_contrast_ratio(hc_tokens["--border"], hc_tokens["--surface-1"]) == pytest.approx(2.55, abs=0.02)
    assert wcag_contrast_ratio(lv_tokens["--border"], lv_tokens["--surface-1"]) == pytest.approx(2.55, abs=0.02)


# ---------------------------------------------------------------------------
# Auditoria objetiva W3C WCAG 2.2 — tema claro (DEVICE_THEME_TOKENS_LIGHT)
# ---------------------------------------------------------------------------

def test_wcag_22_light_mode_passing_pairs_and_documented_exceptions():
    light = _load_device_tokens("DEVICE_THEME_TOKENS_LIGHT")
    bg = light["--bg"]
    surface = light["--surface-1"]

    # Textos primário e secundário atingem AAA (>= 7,0:1); terciário atinge AA (>= 4,5:1).
    assert wcag_contrast_ratio(light["--text-primary"], bg) >= 7.0
    assert wcag_contrast_ratio(light["--text-primary"], surface) >= 7.0
    assert wcag_contrast_ratio(light["--text-secondary"], bg) >= 7.0
    assert wcag_contrast_ratio(light["--text-secondary"], surface) >= 7.0
    assert wcag_contrast_ratio(light["--text-tertiary"], bg) >= 4.5
    assert wcag_contrast_ratio(light["--text-tertiary"], surface) >= 4.5

    # Texto sobre acento (--on-accent sobre --accent) e acento/status sobre card (--surface-1):
    assert wcag_contrast_ratio(light["--on-accent"], light["--accent"]) >= 4.5
    assert wcag_contrast_ratio(light["--accent"], surface) >= 4.5
    assert wcag_contrast_ratio(light["--error"], surface) >= 4.5
    assert wcag_contrast_ratio(light["--success"], surface) >= 3.0
    assert wcag_contrast_ratio(light["--timer-orange"], surface) >= 3.0
    assert wcag_contrast_ratio(light["--stat-cyan"], surface) >= 3.0

    # EXCEÇÕES CONHECIDAS DOCUMENTADAS (modo claro — registradas transparentemente):
    # - --accent (#2F72BA) sobre --bg (#EEEFF2) = 4,31:1 (passa >= 3,0:1 gráfico, abaixo de 4,5:1 texto normal).
    accent_bg = wcag_contrast_ratio(light["--accent"], bg)
    assert 3.0 <= accent_bg < 4.5
    assert accent_bg == pytest.approx(4.31, abs=0.02)
    # - --error (#DC2626) sobre --bg = 4,20:1 (passa >= 3,0:1 gráfico, abaixo de 4,5:1 texto normal).
    assert wcag_contrast_ratio(light["--error"], bg) == pytest.approx(4.20, abs=0.02)
    # - --success (#16A34A) sobre --bg = 2,87:1, --timer-orange (#D97706) = 2,77:1 e --stat-cyan (#0E9FB8) = 2,74:1 (< 3,0:1 fora de card).
    assert wcag_contrast_ratio(light["--success"], bg) == pytest.approx(2.87, abs=0.02)
    assert wcag_contrast_ratio(light["--timer-orange"], bg) == pytest.approx(2.77, abs=0.02)
    assert wcag_contrast_ratio(light["--stat-cyan"], bg) == pytest.approx(2.74, abs=0.02)
    # - Borda decorativa --border (#E2E3E8) abaixo de 3,0:1 (1,11 no fundo / 1,28 no card).
    assert wcag_contrast_ratio(light["--border"], bg) < 3.0
    assert wcag_contrast_ratio(light["--border"], surface) < 3.0


def test_wcag_22_light_mode_with_profiles_known_failures_outside_rt_scope():
    """A3 (escopo mínimo sem alterar paleta): audita modo claro + perfis e documenta reprovações reais.

    A conformidade WCAG 2.2 AA/AAA validada no Relatório Técnico (p. 41 e 63) e no Artigo (p. 7)
    aplica-se exclusivamente ao tema escuro padrão combinado com os perfis de usuário.
    O modo claro combinado com `derive_theme_tokens()` possui reprovações conhecidas registradas abaixo:
    """
    # 1) high_contrast sobre modo claro: injeta texto branco (#ffffff) sem escurecer --bg (#EEEFF2) nem --surface-1 (#FFFFFF).
    hc_light = _resolved_light_tokens(_profile(visual_needs="high_contrast"))
    assert wcag_contrast_ratio(hc_light["--text-primary"], hc_light["--bg"]) == pytest.approx(1.15, abs=0.02)
    assert wcag_contrast_ratio(hc_light["--text-primary"], hc_light["--surface-1"]) == pytest.approx(1.00, abs=0.01)
    assert wcag_contrast_ratio(hc_light["--text-secondary"], hc_light["--surface-1"]) == pytest.approx(1.45, abs=0.02)
    assert wcag_contrast_ratio(hc_light["--text-tertiary"], hc_light["--surface-1"]) == pytest.approx(2.06, abs=0.02)

    # 2) low_vision sobre modo claro: escurece --bg (#000000 -> 21,00:1), mas mantém --surface-1 (#FFFFFF -> branco no branco 1,00:1)
    #    e --on-accent (#FFFFFF) sobre --accent (#5ac8fa -> 1,90:1).
    lv_light = _resolved_light_tokens(_profile(visual_needs="low_vision"))
    assert wcag_contrast_ratio(lv_light["--text-primary"], lv_light["--bg"]) == pytest.approx(21.00, abs=0.02)
    assert wcag_contrast_ratio(lv_light["--text-primary"], lv_light["--surface-1"]) == pytest.approx(1.00, abs=0.01)
    assert wcag_contrast_ratio(lv_light["--on-accent"], lv_light["--accent"]) == pytest.approx(1.90, abs=0.02)
    assert wcag_contrast_ratio(lv_light["--accent"], lv_light["--surface-1"]) == pytest.approx(1.90, abs=0.02)

    # 3) child sobre modo claro: texto principal segue AAA, mas paleta vibrante sobre fundo claro e --on-accent branco reprova (< 3,0:1 / < 4,5:1).
    child_light = _resolved_light_tokens(_profile(age_range="child"))
    assert wcag_contrast_ratio(child_light["--text-primary"], child_light["--surface-1"]) >= 7.0
    assert wcag_contrast_ratio(child_light["--on-accent"], child_light["--accent"]) == pytest.approx(2.57, abs=0.02)
    assert wcag_contrast_ratio(child_light["--accent"], child_light["--surface-1"]) == pytest.approx(2.57, abs=0.02)
    assert wcag_contrast_ratio(child_light["--success"], child_light["--surface-1"]) == pytest.approx(1.97, abs=0.02)
    assert wcag_contrast_ratio(child_light["--timer-orange"], child_light["--surface-1"]) == pytest.approx(1.83, abs=0.02)

    # 4) minimal sobre modo claro: acento cinza claro (#c8c8d0) com --on-accent branco e sobre card branco fica em 1,66:1.
    min_light = _resolved_light_tokens(_profile(interaction_style="minimal"))
    assert wcag_contrast_ratio(min_light["--text-primary"], min_light["--surface-1"]) >= 7.0
    assert wcag_contrast_ratio(min_light["--on-accent"], min_light["--accent"]) == pytest.approx(1.66, abs=0.02)
    assert wcag_contrast_ratio(min_light["--accent"], min_light["--surface-1"]) == pytest.approx(1.66, abs=0.02)
