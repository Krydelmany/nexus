"""
Nexus Core — Theme tokens derivados do perfil ativo (acessibilidade determinística).

O perfil de usuário já é injetado como TEXTO no system prompt
(build_user_profile_context), mas isso depende de o LLM LEMBRAR de aplicar e ser
consistente. Aqui derivamos overrides de CSS custom properties que o device aplica
DIRETAMENTE — adaptação visual determinística, sem depender do LLM e sem regenerar
widgets (basta sobrescrever o token; quem usa var(--x) muda junto).

Escopo honesto: COR/CONTRASTE propaga via var() automaticamente (alto valor para baixa
visão e alto contraste). Tamanho de fonte NÃO é forçado por token aqui — num painel de
tamanho fixo, aumentar a fonte sem reduzir conteúdo causa overflow/clipping; densidade e
fonte continuam guiadas pelo prompt do perfil, que co-ajusta a quantidade de conteúdo.

with_profile_theme() injeta os tokens APENAS no payload emitido (config_update), nunca no
layout persistido — o tema é estado derivado do perfil, não do layout.
"""
from user_profile_store import is_neutral_profile


def derive_theme_tokens(profile: dict | None) -> dict[str, str]:
    """Mapeia o perfil ativo para overrides de CSS custom properties. {} se neutro."""
    if is_neutral_profile(profile):
        return {}

    p = profile or {}
    visual = p.get("visual_needs", "standard")
    age = p.get("age_range", "adult")
    style = p.get("interaction_style", "balanced")

    tokens: dict[str, str] = {}

    # Alto contraste / baixa visão: texto mais forte, sem cinzas fracos, borda visível.
    if visual in ("low_vision", "high_contrast"):
        tokens.update({
            "--text-primary": "#ffffff",
            "--text-secondary": "#d6d6de",
            "--text-tertiary": "#b4b4be",
            "--text-disabled": "#8c8c96",
            "--border": "#5a5a64",
        })
    # Baixa visão: fundo preto puro + acento mais claro/vívido (contraste máximo sobre
    # preto — variante light do azul iOS base) e fontes gigantes.
    if visual == "low_vision":
        tokens.update({"--bg": "#000000", "--accent": "#5ac8fa", "--ui-scale": "1.3"})

    # Criança ou estilo divertido: paleta mais vibrante/saturada.
    if age == "child" or style == "playful":
        tokens.update({
            "--accent": "#ff7a59",
            "--success": "#2dd36f",
            "--timer-orange": "#ffb020",
        })
    # Crianças: alvos de toque maiores e texto mais legível.
    if age == "child":
        tokens["--ui-scale"] = "1.2"

    # Minimalista: acento neutro (monocromático).
    if style == "minimal":
        tokens["--accent"] = "#c8c8d0"

    return tokens


def with_profile_theme(layout: dict | None, profile: dict | None) -> dict | None:
    """
    Devolve uma CÓPIA RASA do layout com `theme` = (theme do layout) + tokens do perfil.

    Não muta o original (para o tema derivado nunca ser persistido em layout.json).
    Tokens do perfil têm precedência sobre um eventual theme do layout — a adaptação de
    acessibilidade não deve ser sobrescrita por tema estético. Sem tokens → layout inalterado.
    """
    if not layout:
        return layout
    derived = derive_theme_tokens(profile)
    existing = layout.get("theme") or {}
    merged = {**existing, **derived}
    if not merged:
        return layout
    return {**layout, "theme": merged}
