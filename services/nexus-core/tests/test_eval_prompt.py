from scripts.eval_prompt import check_case, summarize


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
