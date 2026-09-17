import asyncio
import json
import sys
from types import ModuleType

import pytest

import chat_service
import llm
from scripts.eval_prompt import (
    GOLDEN_SET,
    availability_variant_for_case,
    check_case,
    resolve_case_for_available_tools,
    run_case,
    summarize,
)


def test_check_case_requires_question_text_when_configured():
    case = {
        'expected_tools': [],
        'expected_text_any_of': ['?', 'prefere'],
    }

    assert check_case(case, [], 'Você prefere checklist ou trilha de estudos?') is True
    assert check_case(case, [], 'Vou criar um widget agora.') is False


def test_check_case_still_rejects_tools_in_text_only_case():
    case = {
        'expected_tools': [],
        'expected_text_any_of': ['?'],
    }

    assert check_case(case, ['ai_dynamic_html_create'], 'Qual tamanho você prefere?') is False


def test_check_case_rejects_explicitly_forbidden_extra_tool():
    case = {
        'expected_tools': ['layout_reorder_widget'],
        'forbidden_tools': ['layout_update_html_widget'],
    }

    assert check_case(case, ['layout_reorder_widget']) is True
    assert check_case(
        case,
        ['layout_reorder_widget', 'layout_update_html_widget'],
    ) is False


def test_summary_reports_average_selected_tool_count():
    result = summarize([[
        {
            'category': 'layout',
            'passed': True,
            'tokens_in': 100,
            't_llm_ms': 500,
            'tools_sent': ['layout_reorder_widget'],
        },
        {
            'category': 'criacao',
            'passed': True,
            'tokens_in': 200,
            't_llm_ms': 700,
            'tools_sent': ['timer_create', 'layout_reorder_widget'],
        },
    ]])

    assert result['tools_sent_mean'] == 1.5


def test_platform_dependent_case_uses_unavailable_expectation():
    case = {
        'id': 'media',
        'requires_available_tool': 'media_create',
        'expected_tools': ['media_create'],
        'when_unavailable': {
            'expected_tools': [],
            'expected_text_any_of': ['indisponível', 'Windows'],
        },
    }

    unavailable = resolve_case_for_available_tools(case, {'system_stats_get'})
    available = resolve_case_for_available_tools(case, {'media_create'})

    assert unavailable['expected_tools'] == []
    assert unavailable['expected_text_any_of'] == ['indisponível', 'Windows']
    assert available is case
    assert availability_variant_for_case(case, {'system_stats_get'}) == 'unavailable'
    assert availability_variant_for_case(case, {'media_create'}) == 'available'


@pytest.mark.parametrize(
    ('available_tools', 'function_calls', 'text', 'expected_variant'),
    [
        (
            {'system_stats_get'},
            [],
            'O controle de mídia está indisponível nesta plataforma.',
            'unavailable',
        ),
        (
            {'media_create', 'system_stats_get'},
            [{'plugin': 'media', 'action': 'create', 'args': {}}],
            '',
            'available',
        ),
    ],
)
def test_run_case_records_tool_inventory_and_effective_variant(
    monkeypatch,
    available_tools,
    function_calls,
    text,
    expected_variant,
):
    case = {
        'id': 'media',
        'category': 'criacao',
        'history': [{'role': 'user', 'content': 'adicione mídia'}],
        'requires_available_tool': 'media_create',
        'expected_tools': ['media_create'],
        'when_unavailable': {
            'expected_tools': [],
            'expected_text_any_of': ['indisponível'],
        },
    }
    fake_llm = ModuleType('llm')

    async def fake_get_action_from_history(history, current_layout=None):
        return {
            'function_calls': function_calls,
            'text_response': text,
            'tokens_in': 10,
            'tokens_out': 3,
            'tools_sent': sorted(available_tools),
            't_llm_ms': 5,
            'model': 'fake',
        }

    fake_llm.get_action_from_history = fake_get_action_from_history
    fake_llm.get_available_tool_names = lambda: set(available_tools)
    monkeypatch.setitem(sys.modules, 'llm', fake_llm)

    result = asyncio.run(run_case(case, {}, set(available_tools)))

    assert result['passed'] is True
    assert result['available_tool_names'] == sorted(available_tools)
    assert result['availability_variant'] == expected_variant
    assert result['requires_available_tool'] == 'media_create'


def test_compound_media_case_explicitly_forbids_fake_html():
    data = json.loads(GOLDEN_SET.read_text(encoding='utf-8'))
    case = next(
        case for case in data['cases']
        if case['id'] == 'composto-midia-cpu-e-recomendacao'
    )

    assert 'ai_dynamic_html_create' in case['forbidden_tools']


def test_media_transport_case_uses_native_player_not_a_deck():
    data = json.loads(GOLDEN_SET.read_text(encoding='utf-8'))
    case = next(
        case for case in data['cases']
        if case['id'] == 'create-media-player-with-transport-terms'
    )

    assert case['expected_tools'] == ['media_create']
    assert 'controls_deck_create' in case['forbidden_tools']


def test_run_case_does_not_score_terminal_fallback_failure(monkeypatch):
    fake_llm = ModuleType('llm')

    async def failed_get_action_from_history(history, current_layout=None):
        return {
            'status': 'error',
            'message': 'indisponível',
            'error_reason': 'RuntimeError',
            't_llm_ms': 2500,
            'model': 'fallback-model',
            'fallback_used': True,
            'retry_count': 2,
            'tokens_in': 40,
        }

    fake_llm.get_action_from_history = failed_get_action_from_history
    fake_llm.get_available_tool_names = lambda: {'timer_create'}
    monkeypatch.setitem(sys.modules, 'llm', fake_llm)
    case = {
        'id': 'timer',
        'category': 'criacao',
        'history': [{'role': 'user', 'content': 'adicione timer'}],
        'expected_tools': ['timer_create'],
    }

    result = asyncio.run(run_case(case, {}, {'timer_create'}))

    assert result['passed'] is None
    assert 'RuntimeError' in result['error']
    assert result['fallback_used'] is True
    assert result['retry_count'] == 2


def test_orchestrated_mode_scores_the_contract_batch_not_only_model_calls(monkeypatch):
    observed_kwargs = []

    async def fake_get_action_from_history(history, current_layout=None, **kwargs):
        observed_kwargs.append(kwargs)
        return {
            'function_calls': [{
                'plugin': 'layout',
                'action': 'apply_skin',
                'args': {
                    'widget_id': '__last_added__',
                    'skin_brief': 'Quero um monitor do sistema com o tema do Homem de Ferro',
                },
            }],
            'text_response': '',
            'tokens_in': 10,
            'tokens_out': 3,
            'tools_sent': ['system_stats_get', 'layout_apply_skin'],
            't_llm_ms': 5,
            'model': 'fake',
        }

    monkeypatch.setattr(llm, 'get_action_from_history', fake_get_action_from_history)
    monkeypatch.setattr(
        chat_service,
        'log_event',
        lambda *args, **kwargs: pytest.fail('a avaliação não deve emitir telemetria de cobertura'),
    )
    case = {
        'id': 'monitor-theme',
        'category': 'criacao',
        'history': [{
            'role': 'user',
            'content': 'Quero um monitor do sistema com o tema do Homem de Ferro',
        }],
        'expected_tools': ['system_stats_get', 'layout_apply_skin'],
    }

    result = asyncio.run(run_case(
        case,
        {},
        {'system_stats_get', 'layout_apply_skin'},
        mode='orchestrated',
    ))

    assert observed_kwargs == [{
        'required_tool_names': {'system_stats_get', 'layout_apply_skin'},
        'orchestration_context': (
            'Este é um pedido composto. Execute no mesmo turno todas as ferramentas '
            'obrigatórias disponíveis: layout_apply_skin, system_stats_get.'
        ),
    }]
    assert result['passed'] is True
    assert result['model_returned'] == ['layout_apply_skin']
    assert result['returned'] == ['system_stats_get', 'layout_apply_skin']
    assert result['required_tools'] == ['layout_apply_skin', 'system_stats_get']
    assert result['remaining_required_tools'] == []
    assert result['contract_modified_calls'] is True


def test_run_case_rejects_both_as_an_individual_mode():
    with pytest.raises(ValueError, match='Modo de avaliação inválido'):
        asyncio.run(run_case({}, {}, mode='both'))
