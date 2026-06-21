"""
Testes unitários para risk.py (Risk Engine).

O Risk Engine é a camada de GOVERNANÇA: classifica a intenção de um conjunto de
operações de layout e decide se exigem confirmação humana. É puro e determinístico —
estes testes documentam o contrato usado por chat_service.py para definir auto_approve.
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from risk import classify_risk, is_auto_approved, RiskLevel


# ---------------------------------------------------------------------------
# classify_risk — código/HTML gerado é sempre HIGH
# ---------------------------------------------------------------------------

def test_ai_dynamic_is_high():
    """Código/HTML gerado pelo LLM exige sempre revisão humana."""
    assert classify_risk(['add_widget'], plugin_namespace='ai_dynamic') == RiskLevel.HIGH


def test_ai_dynamic_high_even_with_visual_ops():
    """O namespace ai_dynamic domina a classificação, independentemente das ops."""
    assert classify_risk(['reorder_widget'], plugin_namespace='ai_dynamic') == RiskLevel.HIGH


# ---------------------------------------------------------------------------
# classify_risk — remoção isolada é HIGH (destrutiva)
# ---------------------------------------------------------------------------

def test_remove_isolated_is_high():
    """Remover sem adicionar nada em troca é destrutivo → revisão humana."""
    assert classify_risk(['remove_widget']) == RiskLevel.HIGH


def test_remove_with_add_is_medium():
    """Remover + adicionar (substituição) não é destrutivo líquido → MEDIUM."""
    assert classify_risk(['remove_widget', 'add_widget']) == RiskLevel.MEDIUM


def test_remove_with_change_weather_city_is_not_high():
    """change_weather_city remove+recria internamente — não conta como remoção isolada."""
    level = classify_risk(['remove_widget', 'change_weather_city'])
    assert level != RiskLevel.HIGH
    assert level == RiskLevel.LOW  # sem add, sem remoção isolada → visual


# ---------------------------------------------------------------------------
# classify_risk — adição e operações visuais
# ---------------------------------------------------------------------------

def test_add_is_medium():
    assert classify_risk(['add_widget']) == RiskLevel.MEDIUM


def test_visual_only_is_low():
    """reorder/update/swap/apply_skin puros são visuais → LOW."""
    for op in ('reorder_widget', 'update_widget', 'swap_widgets', 'apply_skin'):
        assert classify_risk([op]) == RiskLevel.LOW, op


def test_empty_ops_is_low():
    assert classify_risk([]) == RiskLevel.LOW


def test_compound_add_dominates_visual():
    """Qualquer add presente eleva para MEDIUM mesmo com ops visuais juntas."""
    assert classify_risk(['reorder_widget', 'add_widget']) == RiskLevel.MEDIUM


# ---------------------------------------------------------------------------
# is_auto_approved — fronteira de aprovação
# ---------------------------------------------------------------------------

def test_auto_approved_for_low_and_medium():
    assert is_auto_approved(RiskLevel.LOW) is True
    assert is_auto_approved(RiskLevel.MEDIUM) is True


def test_not_auto_approved_for_high_and_critical():
    assert is_auto_approved(RiskLevel.HIGH) is False
    assert is_auto_approved(RiskLevel.CRITICAL) is False


def test_ai_dynamic_never_auto_approved():
    """Integração das duas funções: widget gerado nunca entra sem aprovação."""
    level = classify_risk(['add_widget'], plugin_namespace='ai_dynamic')
    assert is_auto_approved(level) is False
