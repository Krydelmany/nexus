import json
from pathlib import Path

import pytest

from tool_selection import select_tool_schemas


GOLDEN_SET = Path(__file__).parent.parent / 'scripts' / 'golden_set.json'


def _schemas(*names: str) -> list[dict]:
    return [
        {
            'name': name,
            'description': f'Schema de teste para {name}',
            'parameters': {'type': 'OBJECT', 'properties': {}},
        }
        for name in names
    ]


def _selected_names(schemas: list[dict], history: list[dict], layout=None) -> set[str]:
    return {
        schema['name']
        for schema in select_tool_schemas(schemas, history, layout)
    }


def test_selector_never_hides_expected_golden_set_tools():
    data = json.loads(GOLDEN_SET.read_text(encoding='utf-8'))
    expected_names = {
        name
        for case in data['cases']
        for name in case.get('expected_tools', []) + case.get('expected_any_of', [])
    }
    all_names = expected_names | {
        'ai_dynamic_create', 'ai_dynamic_html_create', 'controls_deck_create',
        'http_monitor_create', 'layout_apply_skin', 'layout_change_columns',
        'layout_change_weather_city', 'layout_remove_widget',
        'layout_reorder_widget', 'layout_rollback', 'layout_swap_widgets',
        'layout_update_html_widget', 'layout_update_widget', 'media_create',
        'pomodoro_create', 'reminder_create', 'system_stats_get', 'timer_create',
        'weather_get', 'clock_create', 'stopwatch_create', 'battery_get',
    }
    schemas = _schemas(*sorted(all_names))

    for case in data['cases']:
        expected = set(case.get('expected_tools', []))
        any_of = set(case.get('expected_any_of', []))
        forbidden = set(case.get('forbidden_tools', []))
        if not expected and not any_of:
            continue

        layout = data.get('layouts', {}).get(case.get('layout'))
        selected = _selected_names(schemas, case['history'], layout)
        assert expected <= selected, case['id']
        if any_of:
            assert selected & any_of, case['id']
        assert not selected & forbidden, case['id']


def test_media_transport_terms_select_native_player_not_deck():
    schemas = _schemas('media_create', 'controls_deck_create', 'ai_dynamic_html_create')

    selected = _selected_names(
        schemas,
        [{'role': 'user', 'content': 'monta um deck com play/pause, próxima e anterior'}],
    )

    assert selected == {'media_create'}


def test_shortcut_deck_and_media_player_can_be_selected_together():
    schemas = _schemas('media_create', 'controls_deck_create')

    selected = _selected_names(
        schemas,
        [{'role': 'user', 'content': 'adicione controle de mídia e um deck de atalhos'}],
    )

    assert selected == {'media_create', 'controls_deck_create'}


def test_html_downsize_exposes_adaptation_and_geometry_tools():
    schemas = _schemas(
        'ai_dynamic_html_create',
        'layout_change_columns',
        'layout_reorder_widget',
        'layout_update_html_widget',
    )
    layout = {
        'columns': 4,
        'widgets': [{
            'id': 'html-1', 'type': 'html', 'label': 'Estudos', 'size': 'screen',
        }],
    }

    selected = _selected_names(
        schemas,
        [{'role': 'user', 'content': 'diminua ele para ficar 2x2'}],
        layout,
    )

    assert selected == {'layout_reorder_widget', 'layout_update_html_widget'}


def test_explicit_geometry_only_downsize_does_not_offer_regeneration():
    schemas = _schemas(
        'layout_reorder_widget',
        'layout_update_html_widget',
    )
    layout = {
        'columns': 4,
        'widgets': [{
            'id': 'html-1', 'type': 'html', 'label': 'Estudos', 'size': 'screen',
        }],
    }

    selected = _selected_names(
        schemas,
        [{'role': 'user', 'content': 'só diminua ele para 2x2 sem mudar o visual'}],
        layout,
    )

    assert selected == {'layout_reorder_widget'}


def test_rich_larger_version_updates_existing_html_instead_of_creating_another():
    schemas = _schemas(
        'ai_dynamic_html_create',
        'layout_change_columns',
        'layout_remove_widget',
        'layout_reorder_widget',
        'layout_update_html_widget',
    )
    layout = {
        'columns': 4,
        'widgets': [{
            'id': 'html-1', 'type': 'html', 'label': 'Trilha de Estudo LLM',
            'size': 'large',
        }],
    }

    selected = _selected_names(
        schemas,
        [{
            'role': 'user',
            'content': (
                'crie uma versão maior que ocupe toda a tela e me ajude a estudar, '
                'me dê exemplos, tudo'
            ),
        }],
        layout,
    )

    assert selected == {'layout_reorder_widget', 'layout_update_html_widget'}


def test_full_screen_does_not_offer_redundant_column_change():
    schemas = _schemas(
        'layout_change_columns',
        'layout_reorder_widget',
    )
    layout = {
        'columns': 4,
        'widgets': [{'id': 'html-1', 'type': 'html', 'label': 'Estudos'}],
    }

    selected = _selected_names(
        schemas,
        [{'role': 'user', 'content': 'deixe ele ocupando toda a tela'}],
        layout,
    )

    assert selected == {'layout_reorder_widget'}


def test_show_weather_with_existing_widgets_keeps_creation_tool_available():
    schemas = _schemas(
        'layout_update_widget',
        'weather_get',
    )
    layout = {
        'columns': 2,
        'widgets': [{'id': 'timer-1', 'type': 'timer', 'label': 'Timer'}],
    }

    selected = _selected_names(
        schemas,
        [{'role': 'user', 'content': 'mostre o clima de Curitiba'}],
        layout,
    )

    assert selected == {'weather_get'}


def test_explicit_system_monitor_command_does_not_inherit_generic_offer_tools():
    schemas = _schemas(
        'system_stats_get',
        'http_monitor_create',
        'weather_get',
        'layout_apply_skin',
    )
    history = [
        {'role': 'user', 'content': 'Olá'},
        {
            'role': 'model',
            'content': (
                'Posso adicionar clima, monitor de CPU/RAM ou cotação do dólar. '
                'O que gostaria de adicionar?'
            ),
        },
        {
            'role': 'user',
            'content': 'adiciona o sistrm monitor e cria uma skin do homem de ferro',
        },
    ]
    layout = {
        'columns': 4,
        'widgets': [{'id': 'timer-1', 'type': 'timer', 'label': 'Timer 25 min'}],
    }

    selected = _selected_names(schemas, history, layout)

    assert selected == {'system_stats_get', 'layout_apply_skin'}


def test_new_system_monitor_can_receive_requested_skin_in_same_turn():
    schemas = _schemas(
        'system_stats_get',
        'layout_apply_skin',
    )

    selected = _selected_names(
        schemas,
        [{
            'role': 'user',
            'content': 'adiciona o monitorador do sistema e cria uma skin do gta 6',
        }],
        {'columns': 4, 'widgets': []},
    )

    assert selected == {'system_stats_get', 'layout_apply_skin'}


@pytest.mark.parametrize('prompt', [
    'Quero um monitor do sistema com o tema do Homem de Ferro',
    'Crie um monitor com visual inspirado em GTA 6',
])
def test_new_system_monitor_with_named_theme_exposes_creation_and_skin(prompt):
    schemas = _schemas(
        'system_stats_get',
        'layout_apply_skin',
    )

    selected = _selected_names(
        schemas,
        [{'role': 'user', 'content': prompt}],
        {'columns': 2, 'widgets': []},
    )

    assert selected == {'system_stats_get', 'layout_apply_skin'}


@pytest.mark.parametrize('prompt', [
    'deixe o monitor no modo claro',
    'deixe o monitor no modo escuro',
    'mude a cor do monitor',
])
def test_native_visual_adjustments_do_not_become_skin_requests(prompt):
    schemas = _schemas(
        'layout_apply_skin',
        'layout_update_widget',
    )
    layout = {
        'columns': 2,
        'widgets': [{'id': 'system-1', 'type': 'system_monitor', 'label': 'Monitor'}],
    }

    selected = _selected_names(
        schemas,
        [{'role': 'user', 'content': prompt}],
        layout,
    )

    assert selected == {'layout_update_widget'}


def test_short_confirmation_uses_recent_layout_context():
    schemas = _schemas(
        'layout_change_columns',
        'layout_remove_widget',
        'layout_reorder_widget',
        'layout_update_html_widget',
    )
    layout = {
        'columns': 2,
        'widgets': [
            {'id': 'html-1', 'type': 'html', 'label': 'Calendário'},
            {'id': 'timer-1', 'type': 'timer', 'label': 'Timer'},
        ],
    }
    history = [
        {'role': 'user', 'content': 'deixa o calendário em tela cheia'},
        {'role': 'model', 'content': 'Preciso mudar para 4 colunas e remover o timer. Posso fazer isso?'},
        {'role': 'user', 'content': 'pode sim, remove ele'},
    ]

    selected = _selected_names(schemas, history, layout)

    assert selected == {
        'layout_change_columns',
        'layout_remove_widget',
        'layout_reorder_widget',
    }


def test_fullscreen_creation_survives_clarification_and_removal_confirmation():
    schemas = _schemas(
        'ai_dynamic_create',
        'ai_dynamic_html_create',
        'layout_remove_widget',
        'layout_reorder_widget',
        'layout_update_widget',
        'reminder_create',
    )
    layout = {
        'columns': 4,
        'widgets': [{
            'id': 'reminder-1',
            'type': 'reminder',
            'label': 'Beber água',
            'size': 'large',
        }],
    }
    history = [
        {
            'role': 'user',
            'content': 'Consegue me dar um código em TS para estudar e coloque um widget para me ensinar?',
        },
        {
            'role': 'model',
            'content': 'Você prefere trilha, checklist ou consulta rápida? E qual tamanho?',
        },
        {
            'role': 'user',
            'content': 'Escolha o melhor para TDAH e dislexia, e quero que seja tela cheia.',
        },
        {
            'role': 'model',
            'content': "Recomendo microaprendizado. Posso remover o lembrete 'Beber água' para liberar a tela?",
        },
        {'role': 'user', 'content': 'sim, remova'},
    ]

    after_briefing = _selected_names(schemas, history[:3], layout)
    after_confirmation = _selected_names(schemas, history, layout)

    assert {
        'ai_dynamic_html_create',
        'layout_remove_widget',
        'layout_reorder_widget',
    } <= after_briefing
    assert {
        'ai_dynamic_html_create',
        'layout_remove_widget',
        'layout_reorder_widget',
    } <= after_confirmation
    assert 'reminder_create' not in after_briefing
    assert 'reminder_create' not in after_confirmation


def test_resize_after_completed_creation_does_not_offer_duplicate_creation():
    schemas = _schemas(
        'ai_dynamic_html_create',
        'layout_remove_widget',
        'layout_reorder_widget',
    )
    layout = {
        'columns': 4,
        'widgets': [{'id': 'html-1', 'type': 'html', 'label': 'Calendário'}],
    }
    history = [
        {'role': 'user', 'content': 'crie um calendário'},
        {'role': 'model', 'content': 'Criei o calendário em 2×2. Quer ajustar o tamanho?'},
        {'role': 'user', 'content': 'sim, deixe em tela cheia'},
    ]

    selected = _selected_names(schemas, history, layout)

    assert selected == {'layout_reorder_widget'}


def test_unknown_request_preserves_complete_fallback():
    schemas = _schemas('timer_create', 'weather_get', 'layout_update_widget')

    selected = select_tool_schemas(
        schemas,
        [{'role': 'user', 'content': 'preciso de uma ajuda bem diferente'}],
    )

    assert selected == schemas


def test_clear_conversation_sends_no_tools():
    schemas = _schemas('timer_create', 'weather_get')

    selected = select_tool_schemas(
        schemas,
        [{'role': 'user', 'content': 'bom dia! tudo bem por aí?'}],
    )

    assert selected == []


def test_greeting_after_completed_turn_never_reopens_old_widget_tools():
    schemas = _schemas('pomodoro_create', 'system_stats_get', 'timer_create')
    history = [
        {'role': 'user', 'content': 'crie um timer de 10 minutos'},
        {'role': 'model', 'content': 'Criei o timer. Posso ajustar conteúdo ou tamanho.'},
        {'role': 'user', 'content': 'olá'},
    ]

    assert _selected_names(schemas, history) == set()


@pytest.mark.parametrize('prompt', [
    'adicione um controle de mídia',
    'quero um player para o Spotify',
])
def test_unavailable_platform_capability_does_not_fall_back_to_wrong_tool(prompt):
    schemas = _schemas('ai_dynamic_html_create', 'controls_deck_create')

    selected = select_tool_schemas(schemas, [{'role': 'user', 'content': prompt}])

    assert selected == []


def test_exact_compound_log_routes_every_available_item_and_recommendation():
    schemas = _schemas(
        'ai_dynamic_html_create',
        'pomodoro_create',
        'system_stats_get',
    )
    history = [{
        'role': 'user',
        'content': (
            'adicione um controle de mídia, um monitor de CPU e mais um '
            'widget que você recomenda'
        ),
    }]

    selected = _selected_names(schemas, history)

    # media_create não existe neste runtime; os outros dois itens não podem sumir
    # nem virar um HTML falso para imitar a integração ausente.
    assert selected == {'system_stats_get', 'pomodoro_create'}


def test_short_yes_keeps_assistant_recommendation_without_reopening_removed_widget():
    schemas = _schemas(
        'ai_dynamic_html_create',
        'pomodoro_create',
        'reminder_create',
        'system_stats_get',
    )
    history = [
        {'role': 'user', 'content': 'adicione mídia e CPU e mais um que recomenda'},
        {
            'role': 'model',
            'content': (
                'A mídia está indisponível. Posso adicionar o monitor e recomendo '
                'um Pomodoro. Também preciso remover o lembrete atual?'
            ),
        },
        {'role': 'user', 'content': 'sim'},
    ]

    selected = _selected_names(schemas, history)

    assert {'system_stats_get', 'pomodoro_create'} <= selected
    assert 'reminder_create' not in selected


def test_briefing_after_recommendation_does_not_authorize_extra_pomodoro():
    schemas = _schemas('ai_dynamic_html_create', 'pomodoro_create')
    history = [
        {'role': 'user', 'content': 'quero ajuda para estudar'},
        {
            'role': 'model',
            'content': 'Posso criar um checklist ou um Pomodoro. Qual formato e tamanho você prefere?',
        },
        {'role': 'user', 'content': 'quero um checklist interativo com progresso, em 2x2'},
    ]

    assert _selected_names(schemas, history) == {'ai_dynamic_html_create'}


def test_regenere_tela_toda_targets_existing_html_instead_of_creating_another():
    schemas = _schemas(
        'ai_dynamic_html_create',
        'layout_change_columns',
        'layout_remove_widget',
        'layout_reorder_widget',
        'layout_update_html_widget',
    )
    layout = {
        'columns': 2,
        'widgets': [
            {'id': 'html-audio', 'type': 'html', 'label': 'Física do Áudio', 'size': 'large'},
            {'id': 'timer-1', 'type': 'timer', 'label': 'Timer', 'size': 'large'},
        ],
    }

    selected = _selected_names(
        schemas,
        [{
            'role': 'user',
            'content': 'regenere a explicação de física do áudio e deixe na tela toda',
        }],
        layout,
    )

    assert selected == {
        'layout_change_columns',
        'layout_remove_widget',
        'layout_reorder_widget',
        'layout_update_html_widget',
    }
    assert 'ai_dynamic_html_create' not in selected


def test_plain_widget_recommendation_does_not_authorize_creation():
    schemas = _schemas('ai_dynamic_html_create', 'pomodoro_create')

    selected = _selected_names(
        schemas,
        [{'role': 'user', 'content': 'me recomenda um widget para produtividade'}],
    )

    assert selected == set()


@pytest.mark.parametrize('prompt', [
    'não adicione clima e pomodoro',
    'qual é a temperatura ideal da CPU?',
    'explique a diferença entre timer e pomodoro',
    'quero saber qual a temperatura ideal da CPU',
    'você recomenda adicionar clima e pomodoro?',
])
def test_creation_keywords_in_negation_or_information_do_not_enable_tools(prompt):
    schemas = _schemas(
        'pomodoro_create',
        'system_stats_get',
        'timer_create',
        'weather_get',
    )

    selected = select_tool_schemas(schemas, [{'role': 'user', 'content': prompt}])

    assert selected == []


@pytest.mark.parametrize('prompt', [
    'adicione CPU, mas não clima',
    'adicione CPU sem clima',
    'adicione CPU, tudo menos clima',
])
def test_partial_negation_excludes_only_the_negated_capability(prompt):
    schemas = _schemas('system_stats_get', 'weather_get')

    selected = _selected_names(
        schemas,
        [{'role': 'user', 'content': prompt}],
    )

    assert selected == {'system_stats_get'}


@pytest.mark.parametrize('prompt', [
    'então crie uma skin para o Monitor de Sistema, mas qual vc sugere',
    'então crie uma skin para o Monitor de Sistema, mas qual vc sugere?',
    'qual skin vc sugere para o monitor de sistema?',
    'me sugere uma skin para o monitor de sistema',
])
def test_skin_suggestion_question_sends_no_tools(prompt):
    """Pergunta de sugestão de skin deve responder só com texto (log 2026-09-11).

    Antes do fix, o "sugere" autorizava o default de Pomodoro e o "crie"
    disparava skin com o briefing eco da frase do usuário.
    """
    schemas = _schemas(
        'pomodoro_create',
        'system_stats_get',
        'layout_apply_skin',
        'weather_get',
    )
    layout = {
        'columns': 4,
        'widgets': [
            {'id': 'sys_monitor', 'type': 'system_monitor', 'label': 'System Monitor'},
            {'id': 'weather_1', 'type': 'weather', 'label': 'Temp Birigui'},
        ],
    }

    selected = _selected_names(schemas, [{'role': 'user', 'content': prompt}], layout)

    assert selected == set()


def test_incomplete_utterance_faz_o_sends_no_tools():
    """'faz o' truncado deve pedir clarificação em texto, nunca chutar opção."""
    schemas = _schemas('pomodoro_create', 'system_stats_get', 'layout_apply_skin')
    history = [
        {'role': 'user', 'content': 'qual skin sugere para o monitor?'},
        {'role': 'model', 'content': 'Sugiro 1 Cyberpunk, 2 Terminal, 3 Minimal. Qual prefere?'},
        {'role': 'user', 'content': 'faz o'},
    ]
    layout = {
        'columns': 4,
        'widgets': [{'id': 'sys_monitor', 'type': 'system_monitor', 'label': 'System Monitor'}],
    }

    assert _selected_names(schemas, history, layout) == set()


def test_faz_o_2_still_falls_back_to_full_schemas():
    """'faz o 2' é uma escolha completa e não pode ser bloqueada."""
    schemas = _schemas('pomodoro_create', 'system_stats_get', 'layout_apply_skin')

    selected = select_tool_schemas(schemas, [{'role': 'user', 'content': 'faz o 2'}])

    assert selected == schemas


def test_deck_clarification_answer_keeps_deck_tool_and_skips_media_and_skin():
    """Regressão (log 2026-09-17 18:27 UTC).

    O usuário respondeu ao briefing do deck listando apps. Como a resposta
    começava com "Coloca" (verbo de criação), o contexto "deck de atalhos" era
    descartado e a tool certa (controls_deck_create) não era oferecida; além
    disso, "Visual Studio Code" era lido como pedido de skin ("visual ..."),
    expondo layout_apply_skin. O modelo aplicou skin no Media Player.
    """
    schemas = _schemas(
        'controls_deck_create',
        'media_create',
        'layout_apply_skin',
    )
    history = [
        {'role': 'user', 'content': 'O que você pode fazer?'},
        {
            'role': 'model',
            'content': (
                'Dá uma olhada no que dá pra fazer: Deck de Atalhos e Automações, '
                'Controle de Mídia, Widgets personalizados...'
            ),
        },
        {'role': 'user', 'content': 'Adiciona o deck de atalhos então'},
        {
            'role': 'model',
            'content': 'Quais atalhos entram no deck? Pode listar os seus.',
        },
        {
            'role': 'user',
            'content': 'Coloca Steam, Visual Studio Code, Discord, Spotify e o terminal',
        },
    ]
    layout = {
        'columns': 4,
        'widgets': [{
            'id': 'media_player_main', 'type': 'media_player',
            'label': 'Media Player', 'size': 'large',
        }],
    }

    selected = _selected_names(schemas, history, layout)

    assert selected == {'controls_deck_create'}


def test_visual_studio_is_not_a_skin_request():
    from tool_selection import is_skin_request

    assert not is_skin_request('coloca steam visual studio code discord spotify e o terminal')
    # Um pedido real de skin continua sendo reconhecido.
    assert is_skin_request('aplica um visual inspirado em GTA 6 no monitor')
    assert is_skin_request('deixa o monitor com tema terminal')


FULL_LAYOUT = {
    'columns': 4,
    'rows': 4,
    'widgets': [
        {'id': 'w1', 'type': 'timer', 'label': 'Timer', 'size': 'large', 'gridColumn': 0, 'gridRow': 0},
        {'id': 'w2', 'type': 'system_monitor', 'label': 'Sistema', 'size': 'large', 'gridColumn': 2, 'gridRow': 0},
        {'id': 'w3', 'type': 'button_grid', 'label': 'Mídia', 'size': 'large', 'gridColumn': 0, 'gridRow': 2},
        {'id': 'w4', 'type': 'button_grid', 'label': 'Atalhos', 'size': 'large', 'gridColumn': 2, 'gridRow': 2},
    ],
}


def test_full_grid_creation_request_becomes_text_only():
    """Grade cheia: criação vira conversa (propor remover/trocar), sem tools."""
    schemas = _schemas('media_create', 'layout_update_widget', 'layout_remove_widget')

    selected = _selected_names(
        schemas,
        [{'role': 'user', 'content': 'muda o controle de mídia para o widget de mídia pronto'}],
        FULL_LAYOUT,
    )

    assert selected == set()


def test_full_grid_creation_passes_when_turn_frees_space():
    """Remover/trocar no MESMO turno libera espaço — a criação não é bloqueada."""
    schemas = _schemas('media_create', 'layout_remove_widget', 'layout_reorder_widget')

    selected = _selected_names(
        schemas,
        [{'role': 'user', 'content': 'remove o timer e cria um controle de mídia'}],
        FULL_LAYOUT,
    )

    assert 'layout_remove_widget' in selected
    assert 'media_create' in selected


def test_full_grid_gate_ignores_follow_up_confirmation():
    """O gate olha a fala ATUAL: um 'sim' de follow-up não muda de resultado por a
    grade estar cheia (o plano pendente é injetado pelo chat_service, não aqui)."""
    schemas = _schemas('layout_remove_widget', 'layout_reorder_widget', 'ai_dynamic_html_create')
    history = [
        {'role': 'user', 'content': 'crie um widget para estudar áudio na tela toda'},
        {'role': 'model', 'content': 'Posso remover os outros cartões para liberar a tela?'},
        {'role': 'user', 'content': 'sim'},
    ]
    partial = {**FULL_LAYOUT, 'widgets': FULL_LAYOUT['widgets'][:1]}

    assert _selected_names(schemas, history, FULL_LAYOUT) == _selected_names(schemas, history, partial)


def test_removal_governed_mention_does_not_offer_creation():
    """Bug real: 'remove o widget de cronometro' oferecia stopwatch_create e o
    modelo caía no remove+recria no mesmo turno. A menção regida por remoção
    autoriza excluir, nunca criar."""
    schemas = _schemas('layout_remove_widget', 'stopwatch_create')

    selected = _selected_names(
        schemas,
        [{'role': 'user', 'content': 'remove o widget de cronometro'}],
    )

    assert selected == {'layout_remove_widget'}


def test_removal_compound_keeps_creation_of_other_widget():
    """'remove X e adiciona Y' mantém Y: só a menção regida por remoção perde a
    tool de criação; o composto continua funcionando."""
    schemas = _schemas('layout_remove_widget', 'stopwatch_create', 'media_create')

    selected = _selected_names(
        schemas,
        [{'role': 'user', 'content': 'remove o cronometro e adiciona o controle de midia'}],
    )

    assert selected == {'layout_remove_widget', 'media_create'}


def test_substitution_still_offers_creation_of_replacement():
    """'troque X por Y' não é remoção pura: a criação de Y continua oferecida."""
    schemas = _schemas('layout_remove_widget', 'timer_create', 'stopwatch_create')

    selected = _selected_names(
        schemas,
        [{'role': 'user', 'content': 'troque o timer por um cronometro'}],
    )

    assert 'stopwatch_create' in selected


def test_incident_remove_after_pending_media_keeps_only_media_creation():
    """Reprodução do log 2026-09-25: com 'adiciona midia' pendente e 'remove o
    cronometro' no turno, o seletor oferecia as 3 tools. Agora só remove+mídia."""
    schemas = _schemas('layout_remove_widget', 'stopwatch_create', 'media_create')
    history = [
        {'role': 'user', 'content': 'adiciona o widget'},
        {'role': 'user', 'content': 'adiciona o widget de midia'},
        {'role': 'model', 'content': (
            'O controle de mídia é 2×2 e não há um bloco livre desse tamanho na '
            'grade agora; posso subir o "Cronômetro" e o "Relógio" para o topo '
            'para abrir espaço para ele embaixo? Confirma?'
        )},
        {'role': 'user', 'content': 'remove o widget de cronometro'},
    ]
    layout = {
        'columns': 4,
        'rows': 4,
        'widgets': [
            {'id': 'sw', 'type': 'stopwatch', 'label': 'Cronômetro', 'size': 'large',
             'gridColumn': 0, 'gridRow': 1},
            {'id': 'cl', 'type': 'clock', 'label': 'Relógio', 'size': 'large',
             'gridColumn': 2, 'gridRow': 1},
        ],
    }

    assert _selected_names(schemas, history, layout) == {'layout_remove_widget', 'media_create'}
