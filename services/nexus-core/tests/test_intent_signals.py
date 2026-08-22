import pytest

from intent_signals import (
    analyze_intent,
    is_short_affirmative,
    is_short_negative,
)


@pytest.mark.parametrize('phrase', [
    'tela cheia',
    'tela toda',
    'toda a tela',
    'ocupe a tela',
    'full screen',
])
def test_fullscreen_variants_share_one_classifier(phrase):
    assert analyze_intent(phrase).fullscreen is True


@pytest.mark.parametrize('phrase', [
    'regenere',
    'refaça',
    'faça de novo',
    'recrie',
])
def test_regeneration_variants_share_one_classifier(phrase):
    assert analyze_intent(phrase).regenerate is True


@pytest.mark.parametrize('phrase', [
    'sim',
    'pode fazer para mim',
    'faça',
    'continue',
    'manda bala',
    'sim, remova',
    'pode sim, remove eles',
    'sim, deixe em tela cheia',
])
def test_natural_short_confirmations_are_recognized(phrase):
    assert is_short_affirmative(phrase) is True
    assert is_short_negative(phrase) is False


@pytest.mark.parametrize('phrase', [
    'isso vai remover meu timer?',
    'pode explicar o que será removido?',
    'vai apagar tudo?',
    'isso está certo?',
    'isso vai remover meu timer',
    'pode explicar o que será removido',
    'sim, mas mantenha o timer',
    'pode sim, mas preserve o relógio',
    'sim, remova o clima, mas mantenha o timer',
    'sim, faça sem remover o timer',
    'sim, geralmente isso remove meu timer',
    'sim, facilmente isso apaga tudo',
    'sim, remova só o timer',
    'sim, deixe como está',
    'sim, faça depois',
])
def test_questions_explanations_and_qualified_answers_do_not_confirm(phrase):
    assert is_short_affirmative(phrase) is False


@pytest.mark.parametrize('phrase', ['não', 'cancela', 'pare', 'para'])
def test_short_cancellations_are_recognized(phrase):
    assert is_short_negative(phrase) is True
