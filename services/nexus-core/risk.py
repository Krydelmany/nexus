"""
Risk Engine — classificação de risco das operações orquestradas pelo LLM.

Camada de GOVERNANÇA / INTENÇÃO: decide o nível de supervisão exigido por um
conjunto de operações antes de aplicá-las ao layout. É distinta — e complementar
— da camada de ENFORCEMENT técnico (sandbox AST em `ai_dynamic` / RestrictedPython),
que garante o isolamento real da execução.

Defense in depth:
    Risk Engine → classifica a INTENÇÃO e exige supervisão proporcional.
    Sandbox AST → IMPÕE os limites técnicos (isolamento, sem import/exec/open).

São camadas diferentes, não duplicadas: o nível CRITICAL existe como política
declarada mesmo para ações que o sandbox já tornaria impossíveis.

Níveis:
    LOW      — operações visuais/posicionais (reorder, swap, update, skin) → auto
    MEDIUM   — adição/ajuste de widgets de plugins confiáveis → auto + log reforçado
    HIGH     — código/HTML gerado (ai_dynamic) ou remoção isolada → confirmação humana
    CRITICAL — política para ações de sistema (shell/fs/net); hoje inalcançável pela
               superfície de tools do LLM e bloqueada pelo sandbox.

`auto_approve = nível ∈ {LOW, MEDIUM}`. O comportamento é idêntico ao antigo
`_determine_approval` booleano — este módulo apenas o formaliza e o torna observável.
"""
from __future__ import annotations

from enum import Enum


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


def classify_risk(ops_performed: list[str], plugin_namespace: str | None = None) -> RiskLevel:
    """
    Classifica o risco de um conjunto de operações de layout.

    Preserva exatamente as regras do antigo `_determine_approval`:
      - ai_dynamic (código/HTML executável) → HIGH (sempre revisão humana)
      - remove isolado (sem add compensatório nem change_weather_city) → HIGH
      - qualquer add → MEDIUM
      - apenas operações visuais/posicionais → LOW
    """
    if plugin_namespace == 'ai_dynamic':
        return RiskLevel.HIGH

    has_remove = 'remove_widget' in ops_performed
    has_add = 'add_widget' in ops_performed
    has_compound_replace = 'change_weather_city' in ops_performed

    if has_remove and not has_add and not has_compound_replace:
        return RiskLevel.HIGH

    if has_add:
        return RiskLevel.MEDIUM

    return RiskLevel.LOW


def is_auto_approved(level: RiskLevel) -> bool:
    """auto_approve = nível baixo o suficiente para dispensar confirmação humana."""
    return level in (RiskLevel.LOW, RiskLevel.MEDIUM)
