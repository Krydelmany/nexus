"""Conversa principal: tools de layout, laço com resultados e fluxo único do turno."""

import asyncio
import copy
import json
import logging

import llm
from conversation import agent, executor, pipeline, telemetry
from conversation.tools import ARRANGE, EDIT_WIDGET, LAYOUT_TOOLS, UNDO, expand_calls, internal_tool_names
from llm_providers.gemini import _text_turn
from llm_providers.openai_compat import OpenAICompatProvider, _normalize_messages
from nexus_context import NexusContext


def _run(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------------------
# Tools de layout → operações internas
# ---------------------------------------------------------------------------

def _edit(**args):
    return {'plugin': 'layout', 'action': 'edit_widget', 'args': args}


def test_edit_widget_expands_in_a_safe_order():
    calls = expand_calls([_edit(
        widget_id='w1', label='Café', size='tall', gridColumn=0, gridRow=2,
        skin_brief='tema do Cara de Barro', city='Birigui',
    )])

    assert [c['action'] for c in calls] == [
        'update_widget', 'reorder_widget', 'apply_skin', 'change_weather_city',
    ]
    assert calls[0]['args']['patch'] == [{'op': 'replace', 'path': '/label', 'value': 'Café'}]
    assert calls[1]['args'] == {'widget_id': 'w1', 'size': 'tall', 'gridColumn': 0, 'gridRow': 2}
    assert calls[3]['args'] == {'widget_id': 'w1', 'new_city': 'Birigui', 'label': 'Café'}
    assert {c['_origin'] for c in calls} == {0}


def test_html_change_brief_carries_label_and_final_size():
    calls = expand_calls([_edit(widget_id='h1', change_brief='mais compacto', label='Estudos', size='medium')])

    assert [c['action'] for c in calls] == ['update_html_widget', 'reorder_widget']
    assert calls[0]['args'] == {
        'widget_id': 'h1', 'change_brief': 'mais compacto', 'label': 'Estudos', 'size': 'medium',
    }


def test_empty_skin_brief_still_means_remove_the_skin():
    calls = expand_calls([_edit(widget_id='m1', skin_brief='')])

    assert calls == [{'plugin': 'layout', 'action': 'apply_skin',
                      'args': {'widget_id': 'm1', 'skin_brief': ''}, '_origin': 0}]


def test_arrange_and_undo_expand_and_keep_the_model_call_index():
    calls = expand_calls([
        {'plugin': 'timer', 'action': 'create', 'args': {'duration': 60}},
        {'plugin': 'layout', 'action': 'arrange', 'args': {'remove': ['a', 'b'], 'columns': 4, 'swap': ['c', 'd']}},
        {'plugin': 'layout', 'action': 'undo', 'args': {}},
    ])

    assert [(c['action'], c['_origin']) for c in calls] == [
        ('create', 0), ('remove_widget', 1), ('remove_widget', 1),
        ('change_columns', 1), ('swap_widgets', 1), ('rollback', 2),
    ]
    assert internal_tool_names([{'plugin': 'layout', 'action': 'undo', 'args': {'steps': 2}}]) == ['layout_rollback']


def test_the_whole_catalogue_fits_the_opencode_tool_limit():
    schemas, tool_name_map = llm._load_tool_schemas()
    names = [schema['name'] for schema in schemas]

    assert {EDIT_WIDGET, ARRANGE, UNDO} <= set(names)
    assert not any(name in names for name in ('layout_apply_skin', 'layout_reorder_widget', 'layout_rollback'))
    assert len(names) <= llm._MAX_TOOLS_PER_PROVIDER['opencode_go']
    assert tool_name_map[EDIT_WIDGET] == ('layout', 'edit_widget')
    assert len(LAYOUT_TOOLS) == 3


# ---------------------------------------------------------------------------
# Providers: chamadas e resultados no histórico
# ---------------------------------------------------------------------------

def test_openai_messages_carry_tool_calls_results_and_reasoning():
    messages = _normalize_messages('sys', [
        {'role': 'user', 'content': 'cria um timer'},
        {'role': 'model', 'content': '', 'reasoning': 'pensei',
         'tool_calls': [{'id': 'r1_c1', 'name': 'timer_create', 'args': {'duration': 60}}]},
        {'role': 'tool', 'tool_call_id': 'r1_c1', 'name': 'timer_create', 'content': '{"resultado": ["ok"]}'},
    ])

    assert messages[2] == {
        'role': 'assistant', 'content': None, 'reasoning_content': 'pensei',
        'tool_calls': [{'id': 'r1_c1', 'type': 'function',
                        'function': {'name': 'timer_create', 'arguments': '{"duration": 60}'}}],
    }
    assert messages[3] == {'role': 'tool', 'tool_call_id': 'r1_c1', 'content': '{"resultado": ["ok"]}'}


def test_openai_parses_tool_call_ids_and_reasoning():
    response = OpenAICompatProvider(model='m', api_key='k')._parse_completion({
        'choices': [{'message': {
            'content': None, 'reasoning_content': 'r',
            'tool_calls': [{'id': 'abc', 'function': {'name': 'timer_create', 'arguments': '{"duration": 5}'}}],
        }, 'finish_reason': 'tool_calls'}],
        'usage': {'prompt_tokens': 3, 'completion_tokens': 2},
    })

    assert response.tool_calls[0].id == 'abc'
    assert response.tool_calls[0].args == {'duration': 5}
    assert response.reasoning == 'r'


def test_gemini_receives_tool_turns_as_marked_text():
    assert _text_turn({'role': 'tool', 'name': 'timer_create', 'content': 'ok'}) == (
        'user', '[Resultado automático do Nexus para timer_create — não é fala da pessoa]\nok',
    )
    role, text = _text_turn({'role': 'model', 'content': 'Vou criar.',
                             'tool_calls': [{'name': 'timer_create', 'args': {'duration': 60}}]})
    assert role == 'model'
    assert text == 'Vou criar.\n[Ações chamadas: timer_create({"duration": 60})]'


# ---------------------------------------------------------------------------
# O laço: agir, ver o resultado, corrigir, responder
# ---------------------------------------------------------------------------

class _Result:
    def __init__(self, layout, ops_log, text_additions=(), performed=()):
        self.working_layout = layout
        self.ops_log = list(ops_log)
        self.text_additions = list(text_additions)
        self.ops_performed = list(performed)


def _merge(acc, new):
    if acc is None:
        return new
    acc.working_layout = new.working_layout
    acc.ops_log.extend(new.ops_log)
    acc.ops_performed.extend(new.ops_performed)
    acc.text_additions = new.text_additions
    return acc


class _Model:
    """Respostas roteirizadas do modelo; guarda o que recebeu em cada rodada."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.seen = []

    def __call__(self, messages, tool_choice):
        self.seen.append((copy.deepcopy(messages), tool_choice))
        answer = self.answers.pop(0)

        async def events():
            if answer.get('error'):
                yield {'type': 'error', 'content': answer['error']}
                return
            yield {'type': 'complete', 'result': {
                'text_response': answer.get('text'),
                'function_calls': copy.deepcopy(answer.get('calls') or []),
                'tokens_in': 10, 'tokens_out': 2, 't_llm_ms': 5,
            }}
        return events()


def _call(name, plugin, action, **args):
    return {'plugin': plugin, 'action': action, 'args': args, 'id': 'call_1', 'name': name}


async def _drive(model, execute, layout=None):
    events = []
    async for event in agent.run_agent(
        [{'role': 'user', 'content': 'pedido'}],
        current_layout=layout or {'columns': 4, 'widgets': []},
        model_stream=model, execute=execute, merge=_merge,
    ):
        events.append(event)
    return events[-1]['outcome'], events


def test_the_model_sees_the_result_before_answering():
    model = _Model(
        {'text': 'Vou criar o timer.', 'calls': [_call('timer_create', 'timer', 'create', duration=60)]},
        {'text': 'Pronto: timer de 1 minuto no painel.'},
    )

    async def execute(calls, layout):
        return _Result(layout, [{'origin': 0, 'action': 'timer.create', 'status': 'ok', 'summary': "Adicionando 'Timer'"}],
                       performed=['add_widget'])

    outcome, events = _run(_drive(model, execute))

    assert outcome.text == 'Pronto: timer de 1 minuto no painel.'
    assert outcome.rounds == 2 and outcome.usage.calls == 2
    assert [e['type'] for e in events] == ['tool_calls', 'done']
    second_round, tool_choice = model.seen[1]
    assert tool_choice == 'auto'
    assert second_round[-1]['role'] == 'tool' and 'ok' in second_round[-1]['content']


def test_compound_request_done_one_item_per_round_is_finished():
    """O DeepSeek faz um item por vez: o laço deixa ele terminar o pedido."""
    model = _Model(
        {'text': None, 'calls': [_call('clock_create', 'clock', 'create')]},
        {'text': None, 'calls': [_call('battery_get', 'battery', 'get')]},
        {'text': 'Coloquei o relógio e a bateria.'},
    )
    executed = []

    async def execute(calls, layout):
        executed.append(calls[0]['plugin'])
        return _Result(layout, [{'origin': 0, 'action': f"{calls[0]['plugin']}.x", 'status': 'ok', 'summary': 'ok'}],
                       performed=['add_widget'])

    outcome, _ = _run(_drive(model, execute))

    assert executed == ['clock', 'battery']
    assert outcome.text == 'Coloquei o relógio e a bateria.'


def test_rounds_exhausted_right_after_an_action_get_a_text_only_reply():
    model = _Model(
        *[{'text': None, 'calls': [_call('timer_create', 'timer', 'create', duration=60)]}] * agent.MAX_ROUNDS,
        {'text': 'Criei os timers.'},
    )

    async def execute(calls, layout):
        return _Result(layout, [{'origin': 0, 'action': 'timer.create', 'status': 'ok', 'summary': "Adicionando 'Timer'"}],
                       performed=['add_widget'])

    outcome, _ = _run(_drive(model, execute))

    assert outcome.text == 'Criei os timers.'
    reply_messages, tool_choice = model.seen[-1]
    assert tool_choice == 'none'
    # A rodada só de resposta vai em texto: sem tool_calls nem role 'tool' na última
    # troca (com tools ausentes, o DeepSeek escreveria a chamada como texto).
    assert not any(m.get('role') == 'tool' for m in reply_messages[-2:])
    assert 'Resultado automático do Nexus' in reply_messages[-1]['content']


def test_failure_goes_back_to_the_model_which_fixes_it():
    full = {'columns': 4, 'widgets': [{'id': 'deck_media', 'type': 'button_grid', 'label': 'Controle de Mídia'}]}
    model = _Model(
        {'text': None, 'calls': [_call('media_create', 'media', 'create')]},
        {'text': 'Vou trocar o deck pelo player.', 'calls': [
            {'plugin': 'layout', 'action': 'arrange', 'args': {'remove': ['deck_media']},
             'id': 'call_1', 'name': 'layout_arrange'},
            {'plugin': 'media', 'action': 'create', 'args': {}, 'id': 'call_2', 'name': 'media_create'},
        ]},
        {'text': 'Troquei o deck pelo player.'},
    )
    executed = []

    async def execute(calls, layout):
        executed.append([c['action'] for c in calls])
        if len(executed) == 1:
            return _Result(layout, [{'origin': None, 'action': 'geometry_preflight', 'status': 'error',
                                     'error': 'Sem espaço livre para um widget large.'}],
                           text_additions=['não coube'])
        return _Result({'columns': 4, 'widgets': [{'id': 'media_1', 'type': 'media_player'}]},
                       [{'origin': 0, 'action': 'remove_widget', 'status': 'ok', 'summary': 'removido'},
                        {'origin': 1, 'action': 'media.create', 'status': 'ok', 'summary': 'Adicionando mídia'}],
                       performed=['remove_widget', 'add_widget'])

    outcome, _ = _run(_drive(model, execute, layout=full))

    assert executed == [['create'], ['remove_widget', 'create']]
    assert outcome.text == 'Troquei o deck pelo player.'
    assert outcome.warnings == []  # o modelo já viu e respondeu ao erro
    second_round, _ = model.seen[1]
    assistant, observation = second_round[-2], second_round[-1]
    assert assistant['tool_calls'][0]['id'] == observation['tool_call_id'] == 'r1_call_1'
    payload = json.loads(observation['content'])
    assert any('FALHOU' in line and 'Sem espaço' in line for line in payload['resultado'])
    assert 'deck_media' in payload['painel']


def test_the_loop_stops_after_three_rounds_and_shows_what_failed():
    model = _Model(
        *[{'text': 'Tentando.', 'calls': [_call('media_create', 'media', 'create')]}] * agent.MAX_ROUNDS,
        {'text': None},
    )

    async def execute(calls, layout):
        return _Result(layout, [{'origin': 0, 'action': 'media.create', 'status': 'error', 'error': 'grade cheia'}],
                       text_additions=['A grade está cheia.'])

    outcome, _ = _run(_drive(model, execute))

    assert outcome.rounds == agent.MAX_ROUNDS
    assert outcome.text == 'Tentando.'
    assert outcome.warnings == ['A grade está cheia.']


def test_model_error_ends_the_turn_with_the_error():
    model = _Model({'error': 'provider caiu'})

    async def execute(calls, layout):  # pragma: no cover - não deve rodar
        raise AssertionError

    outcome, _ = _run(_drive(model, execute))

    assert outcome.error['content'] == 'provider caiu'
    assert outcome.result is None


def test_memory_keeps_the_theme_that_was_applied():
    internal = expand_calls([_edit(widget_id='m1', skin_brief='tema do Cara de Barro, argila e âmbar')])
    result = _Result({}, [{'origin': 0, 'action': 'apply_skin', 'status': 'ok', 'summary': "Skin aplicado em 'Media Player'"}])

    note = agent.memory_note(internal, result)

    assert note.startswith('[Registro do Nexus')
    assert "Skin aplicado em 'Media Player'" in note and 'Cara de Barro' in note


# ---------------------------------------------------------------------------
# Fluxo único com o executor real
# ---------------------------------------------------------------------------

class _CreatePlugin:
    def __init__(self, namespace, widget):
        self.namespace = namespace
        self._widget = widget

    async def execute(self, action, args):
        return {'status': 'success', 'widget': copy.deepcopy(self._widget)}


def _quiet(monkeypatch, records=None):
    for module in (executor, telemetry):
        monkeypatch.setattr(module, 'log_event', lambda *a, **k: None)
    monkeypatch.setattr(telemetry, 'write_trace', lambda *a, **k: None)
    monkeypatch.setattr(telemetry.activity_log, 'record_assistant_turn', lambda *a, **k: None)
    monkeypatch.setattr(telemetry.activity_log, 'record_assistant_failure', lambda *a, **k: None)
    if records is not None:
        monkeypatch.setattr(pipeline, 'record_llm_call', lambda **kwargs: records.append(kwargs))


def _scripted_llm(monkeypatch, *answers):
    seen = []
    queue = list(answers)

    async def fake(history, current_layout=None, user_profile=None, **kwargs):
        seen.append((copy.deepcopy(history), kwargs.get('tool_choice')))
        answer = queue.pop(0)
        return {'status': 'success', 'layout_context_sent': '', 't_llm_ms': 4,
                'tokens_in': 100, 'tokens_out': 10, 'model': 'fake', 'tools_sent': ['x'], **answer}

    monkeypatch.setattr(pipeline, 'get_action_from_history', fake)
    return seen


def _full_layout():
    return {'columns': 4, 'widgets': [
        {'id': 'media_player_main', 'type': 'media_player', 'label': 'Media Player', 'size': 'large', 'gridColumn': 0, 'gridRow': 0},
        {'id': 'sys_monitor', 'type': 'system_monitor', 'label': 'System Monitor', 'size': 'large', 'gridColumn': 2, 'gridRow': 0},
        {'id': 'deck_1', 'type': 'button_grid', 'label': 'Programas', 'size': 'large', 'gridColumn': 0, 'gridRow': 2},
        {'id': 'clock_1', 'type': 'clock', 'label': 'Relógio', 'size': 'large', 'gridColumn': 2, 'gridRow': 2},
    ]}


def test_skin_on_a_full_panel_uses_the_whole_request_and_is_remembered(monkeypatch):
    records = []
    _quiet(monkeypatch, records)
    requests = []

    async def fake_generate(request, **kwargs):
        requests.append(request)
        return '<div>argila</div>', {'duration_ms': 1, 'tokens': {}, 'model': 'gen'}

    monkeypatch.setattr(llm, 'generate_widget_html', fake_generate)
    _scripted_llm(monkeypatch, {
        'text_response': None,
        'function_calls': [{'plugin': 'layout', 'action': 'edit_widget', 'id': 'c1', 'name': EDIT_WIDGET,
                            'args': {'widget_id': 'media_player_main',
                                     'skin_brief': 'Cara de Barro: argila, marrom e âmbar'}}],
    }, {'text_response': 'Apliquei o tema do Cara de Barro no Media Player.', 'function_calls': []})
    ctx = NexusContext(logger=logging.getLogger('test'), plugins={}, current_layout=_full_layout())
    history = [
        {'role': 'user', 'content': 'cria uma skin com o tema do cara de barro'},
        {'role': 'model', 'content': 'Em qual cartão: Media Player ou System Monitor?'},
        {'role': 'user', 'content': 'adiciona no widget do media player'},
    ]

    payload = _run(pipeline.process_chat_request(history, ctx))

    skinned = next(w for w in payload['resulting_layout']['layout']['widgets'] if w['id'] == 'media_player_main')
    assert skinned['_skin_html'] == '<div>argila</div>'
    assert payload['auto_approve'] is True
    assert 'cara de barro' in requests[0].lower()
    assert 'Registro do Nexus' in payload['history_entry'] and 'Cara de Barro' in payload['history_entry']
    assert payload['text_response'] == 'Apliquei o tema do Cara de Barro no Media Player.'
    assert len(records) == 1 and records[0]['llm_calls'] == 2 and records[0]['agent_rounds'] == 2


def _skin_call(brief: str, call_id: str = 'c1') -> dict:
    return {'plugin': 'layout', 'action': 'edit_widget', 'id': call_id, 'name': EDIT_WIDGET,
            'args': {'widget_id': 'media_player_main', 'skin_brief': brief}}


def _collect_turn(history, ctx):
    async def collect():
        return [event async for event in pipeline.chat_turn(history, ctx, stream=False, route='chat')]
    return _run(collect())


def test_html_generation_progress_reaches_the_person_as_thinking_steps(monkeypatch):
    _quiet(monkeypatch)

    async def fake_generate(request, **kwargs):
        report = llm.HTML_PROGRESS.get()
        report('Pensando no visual... 40 s')
        report('Escrevendo o código... 3 mil caracteres')
        return '<div>grama</div>', {'duration_ms': 1, 'tokens': {}, 'model': 'gen'}

    monkeypatch.setattr(llm, 'generate_widget_html', fake_generate)
    _scripted_llm(monkeypatch,
                  {'text_response': None, 'function_calls': [_skin_call('bloco de grama do Minecraft')]},
                  {'text_response': 'Pronto, o player ficou com o bloco de grama.', 'function_calls': []})
    ctx = NexusContext(logger=logging.getLogger('test'), plugins={}, current_layout=_full_layout())

    events = _collect_turn([{'role': 'user', 'content': 'skin de minecraft no player'}], ctx)

    steps = [e['content'] for e in events if e['type'] == 'thinking']
    assert 'Pensando no visual... 40 s' in steps
    assert 'Escrevendo o código... 3 mil caracteres' in steps
    assert steps.index('Pensando no visual... 40 s') < steps.index('Escrevendo o código... 3 mil caracteres')
    assert events[-1]['type'] == 'complete'


def test_a_failed_html_generation_is_not_retried_in_the_same_request(monkeypatch):
    _quiet(monkeypatch)
    calls = []

    async def failing_generate(request, **kwargs):
        calls.append(request)
        return None, {'duration_ms': 90_000, 'tokens': {}, 'model': 'gen'}

    monkeypatch.setattr(llm, 'generate_widget_html', failing_generate)
    seen = _scripted_llm(
        monkeypatch,
        {'text_response': None, 'function_calls': [_skin_call('bloco de grama detalhado')]},
        {'text_response': None, 'function_calls': [_skin_call('bloco de grama simples', 'c2')]},
        {'text_response': 'Não consegui desenhar o tema agora.', 'function_calls': []},
    )
    ctx = NexusContext(logger=logging.getLogger('test'), plugins={}, current_layout=_full_layout())

    payload = _run(pipeline.process_chat_request([{'role': 'user', 'content': 'skin de minecraft no player'}], ctx))

    assert len(calls) == 1  # a segunda tentativa do modelo nem chegou ao gerador
    assert payload['text_response'] == 'Não consegui desenhar o tema agora.'
    # O modelo soube da falha pela tentativa pulada, com o motivo verdadeiro.
    assert len(seen) == 3
    assert 'desenhar o tema' in seen[2][0][-1]['content']


def test_each_request_gets_a_fresh_chance_to_generate(monkeypatch):
    _quiet(monkeypatch)
    calls = []

    async def failing_generate(request, **kwargs):
        calls.append(request)
        return None, {'duration_ms': 1, 'tokens': {}, 'model': 'gen'}

    monkeypatch.setattr(llm, 'generate_widget_html', failing_generate)
    _scripted_llm(
        monkeypatch,
        {'text_response': None, 'function_calls': [_skin_call('grama')]},
        {'text_response': 'Falhou.', 'function_calls': []},
        {'text_response': None, 'function_calls': [_skin_call('grama', 'c2')]},
        {'text_response': 'Falhou de novo.', 'function_calls': []},
    )
    ctx = NexusContext(logger=logging.getLogger('test'), plugins={}, current_layout=_full_layout())

    _run(pipeline.process_chat_request([{'role': 'user', 'content': 'skin de minecraft'}], ctx))
    _run(pipeline.process_chat_request([{'role': 'user', 'content': 'tenta de novo'}], ctx))

    assert len(calls) == 2  # a trava vale só dentro de um pedido


def test_removal_still_waits_for_a_person(monkeypatch):
    _quiet(monkeypatch)
    seen = _scripted_llm(monkeypatch, {
        'text_response': None,
        'function_calls': [{'plugin': 'layout', 'action': 'arrange', 'id': 'c1', 'name': ARRANGE,
                            'args': {'remove': ['clock_1']}}],
    }, {'text_response': 'Preparei a remoção do relógio; falta você aprovar.', 'function_calls': []})
    ctx = NexusContext(logger=logging.getLogger('test'), plugins={}, current_layout=_full_layout())

    payload = _run(pipeline.process_chat_request([{'role': 'user', 'content': 'tira o relógio'}], ctx))

    # O modelo soube, pelo resultado, que a remoção espera aprovação.
    assert 'aprovacao' in seen[1][0][-1]['content']
    assert payload['auto_approve'] is False
    assert payload['proposal_id']
    assert ctx.current_layout == _full_layout()  # nada foi salvo antes da decisão
    # A memória não pode dizer que já foi feito: depende do clique da pessoa.
    assert 'aguardando a aprovação' in payload['history_entry']
    assert 'aprovado pela pessoa' in payload['history_entry_approved']
    assert 'recusado pela pessoa' in payload['history_entry_rejected']


def test_no_space_is_reported_to_the_model_before_answering(monkeypatch):
    _quiet(monkeypatch)
    seen = _scripted_llm(
        monkeypatch,
        {'text_response': None, 'function_calls': [
            {'plugin': 'weather', 'action': 'get', 'id': 'c1', 'name': 'weather_get', 'args': {'city': 'Birigui'}}]},
        {'text_response': 'O painel está cheio. Posso tirar o Relógio para colocar o clima?', 'function_calls': []},
    )
    ctx = NexusContext(
        logger=logging.getLogger('test'),
        plugins={'weather': _CreatePlugin('weather', {'id': 'weather_1', 'type': 'weather', 'label': 'Clima'})},
        current_layout=_full_layout(),
    )

    payload = _run(pipeline.process_chat_request([{'role': 'user', 'content': 'coloca o clima de Birigui'}], ctx))

    assert payload['text_response'].startswith('O painel está cheio')
    assert 'resulting_layout' not in payload and 'warnings' not in payload
    second_round, _ = seen[1]
    assert second_round[-1]['role'] == 'tool' and 'FALHOU' in second_round[-1]['content']


def test_stream_announces_the_effective_operations_and_ends_with_the_payload(monkeypatch):
    _quiet(monkeypatch)

    rounds = []

    async def fake_stream(messages, **kwargs):
        rounds.append(kwargs.get('tool_choice'))
        if len(rounds) == 1:
            yield {'type': 'text', 'content': 'Mudando o nome...'}
            yield {'type': 'complete', 'result': {
                'status': 'success', 'text_response': 'Mudando o nome...', 'layout_context_sent': '',
                't_llm_ms': 3, 'tokens_in': 10, 'tokens_out': 2, 'model': 'fake',
                'function_calls': [{'plugin': 'layout', 'action': 'edit_widget', 'id': 'c1', 'name': EDIT_WIDGET,
                                    'args': {'widget_id': 'clock_1', 'label': 'Hora'}}],
            }}
            return
        yield {'type': 'text', 'content': 'O relógio agora se chama Hora.'}
        yield {'type': 'complete', 'result': {
            'status': 'success', 'text_response': 'O relógio agora se chama Hora.', 'layout_context_sent': '',
            't_llm_ms': 3, 'tokens_in': 10, 'tokens_out': 2, 'model': 'fake', 'function_calls': [],
        }}

    monkeypatch.setattr(pipeline, 'stream_llm_response', fake_stream)
    ctx = NexusContext(logger=logging.getLogger('test'), plugins={}, current_layout=_full_layout())

    async def collect():
        return [chunk async for chunk in pipeline.stream_chat_request(
            [{'role': 'user', 'content': 'renomeia o relógio para Hora'}], ctx)]

    events = [json.loads(chunk.removeprefix('data: ')) for chunk in _run(collect())]

    assert [e['type'] for e in events] == ['thinking', 'text', 'tool_call', 'text', 'complete']
    assert events[2]['action'] == 'update_widget'
    assert events[-1]['result']['text_response'] == 'O relógio agora se chama Hora.'
    renamed = next(w for w in events[-1]['result']['resulting_layout']['layout']['widgets'] if w['id'] == 'clock_1')
    assert renamed['label'] == 'Hora'


def test_last_added_points_to_a_widget_created_in_an_earlier_round(monkeypatch):
    """Log 4.0.0 (B02/B03): criar numa rodada e editar o "recém-criado" na seguinte."""
    _quiet(monkeypatch)
    _scripted_llm(
        monkeypatch,
        {'text_response': None, 'function_calls': [
            {'plugin': 'clock', 'action': 'create', 'id': 'c1', 'name': 'clock_create', 'args': {}}]},
        {'text_response': None, 'function_calls': [
            {'plugin': 'layout', 'action': 'edit_widget', 'id': 'c1', 'name': EDIT_WIDGET,
             'args': {'widget_id': '__last_added__', 'size': 'large'}}]},
        {'text_response': 'Relógio grande no painel.', 'function_calls': []},
    )
    ctx = NexusContext(
        logger=logging.getLogger('test'),
        plugins={'clock': _CreatePlugin('clock', {'id': 'clock_9', 'type': 'clock', 'label': 'Relógio'})},
        current_layout={'columns': 4, 'widgets': []},
    )

    payload = _run(pipeline.process_chat_request([{'role': 'user', 'content': 'um relógio grande'}], ctx))

    clock = next(w for w in payload['resulting_layout']['layout']['widgets'] if w['id'] == 'clock_9')
    assert clock['size'] == 'large'
    assert payload['text_response'] == 'Relógio grande no painel.'


def test_resolve_last_added_stops_at_the_first_creation_of_the_batch():
    calls = executor.resolve_last_added([
        {'plugin': 'layout', 'action': 'reorder_widget', 'args': {'widget_id': '__last_added__', 'size': 'large'}},
        {'plugin': 'timer', 'action': 'create', 'args': {}},
        {'plugin': 'layout', 'action': 'reorder_widget', 'args': {'widget_id': '__last_added__'}},
    ], 'clock_9')

    assert calls[0]['args']['widget_id'] == 'clock_9'
    assert calls[2]['args']['widget_id'] == '__last_added__'


def test_request_context_brings_the_previous_messages():
    context = pipeline.request_context([
        {'role': 'user', 'content': 'cria uma skin do cara de barro'},
        {'role': 'model', 'content': 'Em qual cartão?'},
        {'role': 'user', 'content': 'no media player'},
    ])

    assert context.startswith('no media player')
    assert 'cria uma skin do cara de barro' in context
