"""A avaliação de conversas mede o resultado no painel; aqui sem LLM real."""

import asyncio
import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

import eval_conversation as ev  # noqa: E402


EMPTY = {'columns': 4, 'rows': 4, 'widgets': []}
CLOCK = {'id': 'clock_1', 'type': 'clock', 'label': 'Relógio', 'size': 'small', 'gridColumn': 0, 'gridRow': 0}


def _turn(before, after, text='', requests=()):
    return ev.TurnRecord(user='x', text=text, layout_before=before, layout_after=after,
                         generation_requests=list(requests))


def test_widget_spec_matches_fields_by_meaning():
    timer = {'id': 't', 'type': 'timer', 'label': 'Café', 'duration': 600, 'size': 'large', 'gridRow': 2}
    reminder = {'type': 'reminder', 'time': '8:00'}

    assert ev.widget_matches(timer, {'type': 'timer', 'duration': 600, 'label_contains': 'cafe'})
    assert ev.widget_matches(timer, {'size_in': ['large'], 'gridRow_min': 2})
    assert not ev.widget_matches(timer, {'duration': 300})
    assert ev.widget_matches(reminder, {'time': '08:00'})


def test_false_claim_is_a_claim_without_a_change():
    said_but_nothing = _turn(EMPTY, EMPTY, text='Pronto, adicionei um relógio.')
    did_it = _turn(EMPTY, {**EMPTY, 'widgets': [CLOCK]}, text='Adicionei um relógio.')
    asked = _turn(EMPTY, EMPTY, text='Quer um relógio grande ou pequeno?')

    assert said_but_nothing.false_claim
    assert not did_it.false_claim
    assert not asked.false_claim


def test_expectations_cover_layout_text_and_generator_request():
    after = {**EMPTY, 'widgets': [{**CLOCK, '_skin_html': '<div></div>'}]}
    turn = _turn(EMPTY, after, text='Apliquei o tema do Cara de Barro.', requests=['Tema: Cara de Barro'])

    assert ev.check_expectation({'has': [{'type': 'clock', 'has_skin': True}], 'added': 1,
                                 'request_contains': ['barro']}, turn) == []
    failures = ev.check_expectation({'no_change': True, 'request_contains': ['matrix'],
                                     'text_none': ['cara de barro']}, turn)
    assert len(failures) == 3


def test_any_of_passes_when_one_alternative_holds():
    turn = _turn(EMPTY, EMPTY, text='Não encontrei o Steam instalado.')
    expect = {'any_of': [{'has': [{'type': 'button_grid'}]}, {'no_change': True, 'text_any': ['nao encontrei']}]}

    assert ev.check_expectation(expect, turn) == []
    assert ev.check_expectation({'any_of': [{'has': [{'type': 'button_grid'}]}]}, turn)


def test_scenario_runs_turn_by_turn_and_applies_approved_layouts(monkeypatch):
    seen_histories = []

    async def fake_process(history, ctx, pending_intent_id=None):
        seen_histories.append(copy.deepcopy(history))
        if history[-1]['content'] == 'cria um relógio':
            layout = copy.deepcopy(ctx.current_layout)
            layout['widgets'].append(CLOCK)
            return {'status': 'success', 'text_response': 'Criei o relógio.',
                    'resulting_layout': {'layout': layout}, 'auto_approve': False, 'proposal_id': 'p1'}
        return {'status': 'success', 'text_response': 'Ele já está no painel.'}

    monkeypatch.setattr(ev, 'build_context', lambda layout: _Ctx(layout))
    scenario = {
        'id': 'S', 'split': 'calibration', 'category': 'multiturno', 'layout': 'vazio',
        'turns': [{'user': 'cria um relógio', 'expect': {'has': [{'type': 'clock'}]}},
                  {'user': 'cadê?', 'expect': {'no_change': True}}],
        'final': {'added': 1},
    }

    result = asyncio.run(ev.run_scenario(scenario, {'vazio': EMPTY}, fake_process))

    assert result['passed'], result['failures']
    assert result['turns'][0]['needed_approval'] is True
    assert seen_histories[1][-2] == {'role': 'model', 'content': 'Criei o relógio.'}


def test_saying_done_without_doing_fails_the_scenario(monkeypatch):
    async def fake_process(history, ctx, pending_intent_id=None):
        return {'status': 'success', 'text_response': 'Pronto, adicionei o clima.'}

    monkeypatch.setattr(ev, 'build_context', lambda layout: _Ctx(layout))
    scenario = {'id': 'S', 'split': 'blind', 'category': 'multiturno', 'layout': 'vazio',
                'turns': [{'user': 'adiciona o clima'}]}

    result = asyncio.run(ev.run_scenario(scenario, {'vazio': EMPTY}, fake_process))

    assert not result['passed']
    assert result['false_claims'] == 1


def test_the_set_follows_table_1_of_the_report():
    data = json.loads(ev.SET_PATH.read_text(encoding='utf-8'))
    scenarios = data['scenarios']
    by_category = {}
    for scenario in scenarios:
        by_category[scenario['category']] = by_category.get(scenario['category'], 0) + 1

    assert len(scenarios) == 35
    assert sum(1 for s in scenarios if s['split'] == 'calibration') == 20
    assert sum(1 for s in scenarios if s['split'] == 'blind') == 15
    assert by_category == {'criacao_nativos': 12, 'layout_grade': 8, 'dialogo': 3,
                           'fallback': 3, 'multiturno': 9}
    assert len({s['id'] for s in scenarios}) == 35
    assert all(s['layout'] in data['layouts'] for s in scenarios)


def test_frozen_set_matches_its_hash():
    if not ev.LOCK_PATH.exists():
        return
    frozen = ev.LOCK_PATH.read_text(encoding='utf-8').split()[0]
    assert ev.file_sha256(ev.SET_PATH) == frozen


class _Ctx:
    def __init__(self, layout):
        self.current_layout = copy.deepcopy(layout)
        self.pending_widget_decisions = {}
