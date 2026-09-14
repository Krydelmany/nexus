"""Sinais linguísticos compartilhados pelo roteador e pelo executor do chat.

As frases de tamanho e de continuação de intenção apareciam duplicadas em
``tool_selection.py`` e ``chat_service.py``. Pequenas variações naturais como
"tela toda" funcionavam em uma camada e falhavam em outra. Este módulo mantém a
normalização e os sinais semânticos em uma única fonte, sem tentar substituir o
LLM por um parser completo de linguagem natural.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


_FULLSCREEN_RE = re.compile(
    r"(?:\bfull\s*screen\b|\btela\s+(?:cheia|toda|inteira|completa)\b|"
    r"\b(?:toda|inteira|completa)\s+a\s+tela\b|\btodo\s+o\s+espaco\b|"
    r"\bocup\w*(?:\s+a)?\s+(?:tela|tudo|todo\s+o\s+espaco)\b|"
    r"\bpreench\w*(?:\s+a)?\s+tela\b)"
)

_REGENERATE_RE = re.compile(
    r"(?:\bregen\w*\b|\brecri\w*\b|\brefa\w*\b|"
    r"\bfaz\w*\s+(?:de\s+novo|novamente)\b|"
    r"\bfac\w*\s+(?:de\s+novo|novamente)\b)"
)

_RECOMMEND_RE = re.compile(r"\b(?:recomend\w*|suger\w*|indic\w*)\b")

_CREATION_REQUEST_RE = re.compile(
    r"(?:\b(?:adicion\w*|colo(?:c|qu)\w*|cri\w*|ger\w*|mont\w*|"
    r"quero|mostr\w*|inclu\w*)\b|\bme\s+d[ae]\b)"
)

_AFFIRMATIVE_STANDALONE = frozenset({
    "beleza", "claro", "confirmado", "confirmo", "continue", "faca", "isso",
    "manda bala", "ok", "pode", "pode sim", "prossiga", "sim", "sim por favor",
    "vai",
})

# Uma palavra positiva em qualquer ponto da frase não basta para autorizar um
# plano pendente: "isso vai remover meu timer?" contém duas delas. Aceitamos
# somente pedidos de execução explícitos, opcionalmente precedidos por uma
# confirmação forte. O restante continua limitado por ``max_tokens``.
_AFFIRMATIVE_EXECUTION_RE = re.compile(
    r"^(?:(?:sim|claro|confirmo|ok|beleza|pode\s+sim)\s+)(?:por\s+favor\s+)?"
    r"(?:pode\s+)?(?:faca|faz|fazer|continue|continuar|prossiga|prosseguir|"
    r"execute|executar|aplique|aplicar|remove|remova|remover|apague|apagar|"
    r"exclua|excluir|deixe|deixar|coloque|colocar|crie|criar|gere|gera|gerar|"
    r"monte|montar|mova|mover|troque|trocar|atualize|atualizar|manda\s+bala)"
    r"\b.*$"
)
_AFFIRMATIVE_PODE_RE = re.compile(
    r"^pode\s+(?:sim\s+)?(?:fazer|seguir|continuar|executar|prosseguir|mandar)"
    r"(?:\s+(?:isso|agora|para\s+mim))?$"
)
_AFFIRMATIVE_QUALIFIER_RE = re.compile(
    r"\b(?:mas|porem|contudo|entretanto|todavia|talvez|apenas|somente|so|exceto|"
    r"mantenh\w*|preserv\w*)\b|\b(?:desde|contanto)\s+que\b|\bso\s+se\b|"
    r"\b(?:como\s+esta|depois|amanha|mais\s+tarde)\b|"
    r"\bsem\s+(?:remov\w*|apag\w*|exclu\w*|alter\w*|mex\w*|tir\w*)\b"
)
_NEGATIVE_WORDS = frozenset({
    "cancela", "cancelar", "nao", "negativo", "pare", "parar",
})

_INCOMPLETE_ACTION_RE = re.compile(
    r"^(?:(?:sim|ok|entao)\s+)?(?:pode\s+)?"
    r"(?:faz|faca|fazer|cria|crie|criar|coloca|coloque|colocar|"
    r"aplica|aplique|aplicar|remove|remova|remover|muda|mude|mudar)"
    r"\s+(?:(?:o|a|os|as|um|uma)|(?:o|a)\s+(?:tema|skin|opcao)\s+(?:de|do|da))$"
)


def normalize_text(value: object) -> str:
    """Casefold + remoção de acentos para comparações linguísticas estáveis."""
    if not isinstance(value, str):
        return ""
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def text_tokens(value: object) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", normalize_text(value)))


@dataclass(frozen=True)
class IntentSignals:
    fullscreen: bool
    regenerate: bool
    recommendation: bool
    creation_request: bool


def analyze_intent(value: object) -> IntentSignals:
    text = normalize_text(value)
    return IntentSignals(
        fullscreen=bool(_FULLSCREEN_RE.search(text)),
        regenerate=bool(_REGENERATE_RE.search(text)),
        recommendation=bool(_RECOMMEND_RE.search(text)),
        creation_request=bool(_CREATION_REQUEST_RE.search(text)),
    )


def is_short_affirmative(value: object, *, max_tokens: int = 8) -> bool:
    text = normalize_text(value).strip()
    if not text or "?" in text or is_incomplete_action(text):
        return False

    tokens = re.findall(r"[a-z0-9]+", text)
    words = set(tokens)
    if (
        len(tokens) > max_tokens
        or words & _NEGATIVE_WORDS
        or _AFFIRMATIVE_QUALIFIER_RE.search(text)
    ):
        return False

    # Pontuação enfática não muda o sentido; interrogação já foi rejeitada acima.
    phrase = re.sub(r"[!.,;:]+", " ", text)
    phrase = re.sub(r"\s+", " ", phrase).strip()
    return bool(
        phrase in _AFFIRMATIVE_STANDALONE
        or _AFFIRMATIVE_PODE_RE.fullmatch(phrase)
        or _AFFIRMATIVE_EXECUTION_RE.fullmatch(phrase)
    )


def is_incomplete_action(value: object) -> bool:
    """Fragmentos inequívocos, sem confundir 'faz o 2' ou 'pode fazer' com cortes."""
    text = re.sub(r"[!.,;:…]+", " ", normalize_text(value))
    text = re.sub(r"\s+", " ", text).strip()
    return bool(_INCOMPLETE_ACTION_RE.fullmatch(text))


def is_short_negative(value: object, *, max_tokens: int = 8) -> bool:
    words = text_tokens(value)
    return bool(
        words
        and len(words) <= max_tokens
        and (words & _NEGATIVE_WORDS or words == {"para"})
    )


def contains_fullscreen(value: object) -> bool:
    return analyze_intent(value).fullscreen


def contains_regeneration(value: object) -> bool:
    return analyze_intent(value).regenerate
