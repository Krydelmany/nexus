"""
Nexus Core — Widget Intent

Mapeia o "intent" declarado pelo LLM em `ai_dynamic_html_create` para um size
mínimo, garantindo que widgets visualmente densos (ex: demonstrações educacionais)
não sejam criados em containers pequenos demais para o conteúdo.

A coerção é DEFENSIVA: nunca reduz o size — apenas garante o mínimo do intent.
Se o LLM pedir size maior do que o intent exige, respeitamos a escolha do LLM.

Uso:
    from widget_intent import coerce_size_for_intent
    final_size, was_coerced = coerce_size_for_intent('medium', 'immersive')
    # → ('screen', True)
"""

from typing import Literal

Intent = Literal['compact', 'standard', 'immersive']
VALID_INTENTS: tuple[Intent, ...] = ('compact', 'standard', 'immersive')

# Mapa canônico: intent → size mínimo.
# compact   = info de 1 elemento (status simples, contador)
# standard  = widget rico padrão (calendário, hábitos, jogos)
# immersive = demonstração educacional / dashboard completo (tela cheia)
INTENT_MIN_SIZE: dict[str, str] = {
    'compact':   'small',
    'standard':  'large',
    'immersive': 'screen',
}

# Ordenação parcial de sizes — usada para decidir se o size pedido cabe no mínimo
# do intent. Sizes "menores" têm rank menor; sizes "maiores" (mais área visual)
# têm rank maior. 'full' (4×1) e 'tall' (1×2) ficam ordenados pela área visível.
SIZE_RANK: dict[str, int] = {
    'small':  0,   # 1×1
    'medium': 1,   # 2×1
    'tall':   2,   # 1×2
    'large':  3,   # 2×2
    'full':   4,   # 4×1
    'screen': 5,   # 4×4
}


def coerce_size_for_intent(
    requested_size: str | None,
    intent: str | None,
) -> tuple[str, bool]:
    """
    Aplica coerção mínima: garante size ≥ INTENT_MIN_SIZE[intent].

    Args:
        requested_size: size pedido pelo LLM (pode ser None, vazio ou inválido)
        intent: intent declarado pelo LLM (pode ser None ou inválido)

    Returns:
        (final_size, was_coerced) — was_coerced=True quando o size pedido
        foi insuficiente e tivemos que aumentar.

    Casos extremos:
        - intent inválido/None: trata como 'standard' (default seguro)
        - requested_size inválido/None: usa o min do intent direto (coerced=True)
    """
    effective_intent: Intent = intent if intent in VALID_INTENTS else 'standard'  # type: ignore[assignment]
    min_size = INTENT_MIN_SIZE[effective_intent]

    if requested_size not in SIZE_RANK:
        return min_size, True

    if SIZE_RANK[requested_size] < SIZE_RANK[min_size]:
        return min_size, True

    return requested_size, False
