"""
Testes unitários para widget_intent.py.

Cobre coerção mínima de size baseada em intent declarado pelo LLM:
  - intent='compact'   → mínimo 'small'
  - intent='standard'  → mínimo 'large'
  - intent='immersive' → mínimo 'screen'

Estratégia DEFENSIVA: nunca reduz; só aumenta quando o size pedido é insuficiente.
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import pytest
from widget_intent import (
    coerce_size_for_intent,
    INTENT_MIN_SIZE,
    SIZE_RANK,
    VALID_INTENTS,
)


# ---------------------------------------------------------------------------
# coerce_size_for_intent — casos canônicos
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("intent,expected_min", [
    ('compact',   'small'),
    ('standard',  'large'),
    ('immersive', 'screen'),
])
def test_intent_maps_to_expected_min_size(intent, expected_min):
    """Sem size pedido, retorna o mínimo do intent."""
    final, coerced = coerce_size_for_intent(None, intent)
    assert final == expected_min
    assert coerced is True


def test_compact_with_small_keeps_small():
    final, coerced = coerce_size_for_intent('small', 'compact')
    assert final == 'small'
    assert coerced is False


def test_standard_with_large_keeps_large():
    final, coerced = coerce_size_for_intent('large', 'standard')
    assert final == 'large'
    assert coerced is False


def test_immersive_with_screen_keeps_screen():
    final, coerced = coerce_size_for_intent('screen', 'immersive')
    assert final == 'screen'
    assert coerced is False


# ---------------------------------------------------------------------------
# Coerção quando size pedido é MENOR do que o mínimo
# ---------------------------------------------------------------------------

def test_immersive_with_medium_coerces_to_screen():
    """Caso real do TCC: LLM pede medium num pedido educacional."""
    final, coerced = coerce_size_for_intent('medium', 'immersive')
    assert final == 'screen'
    assert coerced is True


def test_immersive_with_large_coerces_to_screen():
    final, coerced = coerce_size_for_intent('large', 'immersive')
    assert final == 'screen'
    assert coerced is True


def test_standard_with_small_coerces_to_large():
    final, coerced = coerce_size_for_intent('small', 'standard')
    assert final == 'large'
    assert coerced is True


def test_standard_with_medium_coerces_to_large():
    final, coerced = coerce_size_for_intent('medium', 'standard')
    assert final == 'large'
    assert coerced is True


# ---------------------------------------------------------------------------
# Estratégia defensiva: nunca REDUZ — LLM pode pedir maior
# ---------------------------------------------------------------------------

def test_compact_with_large_keeps_large_not_coerced():
    """LLM pediu large com intent compact — respeitamos o size maior."""
    final, coerced = coerce_size_for_intent('large', 'compact')
    assert final == 'large'
    assert coerced is False


def test_compact_with_screen_keeps_screen():
    """Extremo: compact com screen — não reduz."""
    final, coerced = coerce_size_for_intent('screen', 'compact')
    assert final == 'screen'
    assert coerced is False


def test_standard_with_screen_keeps_screen():
    final, coerced = coerce_size_for_intent('screen', 'standard')
    assert final == 'screen'
    assert coerced is False


# ---------------------------------------------------------------------------
# Casos extremos / inputs inválidos
# ---------------------------------------------------------------------------

def test_invalid_intent_defaults_to_standard():
    """Intent desconhecido vira 'standard' (default seguro)."""
    final, coerced = coerce_size_for_intent('small', 'unknown')
    assert final == 'large'  # standard min
    assert coerced is True


def test_none_intent_defaults_to_standard():
    final, coerced = coerce_size_for_intent('medium', None)
    assert final == 'large'  # standard min
    assert coerced is True


def test_invalid_size_with_valid_intent_uses_intent_min():
    """Size inválido → cai no mínimo do intent."""
    final, coerced = coerce_size_for_intent('huge', 'standard')
    assert final == 'large'
    assert coerced is True


def test_none_size_with_immersive():
    final, coerced = coerce_size_for_intent(None, 'immersive')
    assert final == 'screen'
    assert coerced is True


# ---------------------------------------------------------------------------
# Sanidade do módulo
# ---------------------------------------------------------------------------

def test_all_intents_have_valid_min_size():
    """Garante que todo intent mapeia para um size existente no SIZE_RANK."""
    for intent, min_size in INTENT_MIN_SIZE.items():
        assert intent in VALID_INTENTS
        assert min_size in SIZE_RANK


def test_size_rank_is_strictly_ordered():
    """Ranks devem ser distintos para ordenação confiável."""
    ranks = list(SIZE_RANK.values())
    assert len(ranks) == len(set(ranks)), "SIZE_RANK tem ranks duplicados"


def test_min_sizes_follow_intent_severity():
    """compact ≤ standard ≤ immersive em rank."""
    assert SIZE_RANK[INTENT_MIN_SIZE['compact']] <= SIZE_RANK[INTENT_MIN_SIZE['standard']]
    assert SIZE_RANK[INTENT_MIN_SIZE['standard']] <= SIZE_RANK[INTENT_MIN_SIZE['immersive']]


# ---------------------------------------------------------------------------
# Matriz completa: todos os pares (intent × size)
# ---------------------------------------------------------------------------

ALL_SIZES = ['small', 'medium', 'tall', 'large', 'full', 'screen']

@pytest.mark.parametrize("intent", list(VALID_INTENTS))
@pytest.mark.parametrize("size", ALL_SIZES)
def test_matrix_all_combinations(intent, size):
    """Toda combinação (intent, size) retorna size válido e flag coerente."""
    final, coerced = coerce_size_for_intent(size, intent)
    assert final in SIZE_RANK
    # Se o size pedido era >= mínimo do intent, não houve coerção
    if SIZE_RANK[size] >= SIZE_RANK[INTENT_MIN_SIZE[intent]]:
        assert final == size
        assert coerced is False
    else:
        assert final == INTENT_MIN_SIZE[intent]
        assert coerced is True
