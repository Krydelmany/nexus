"""
Testes do ESTÁGIO 2 (geração de HTML/skin) DENTRO do loop de execução
(conversation/executor.py: _execute_function_calls).

O ponto crítico: quando um skin aponta para `__last_added__` (widget criado no
mesmo turno), a geração precisa ver o TIPO real do widget-alvo. Antes, a geração
rodava numa pré-passa, o `__last_added__` não estava resolvido, e o código chutava
'media_player' — então um skin de system_monitor virava um player de mídia morto.
Estes testes travam o comportamento correto.
"""
import asyncio
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest

import llm
import chat_service
from conversation import executor, pipeline, telemetry
from conversation.executor import _execute_function_calls
from nexus_context import NexusContext


def _quiet(monkeypatch):
    """Sem métricas, trace nem diário de atividade nos testes."""
    for module in (executor, telemetry):
        monkeypatch.setattr(module, 'log_event', lambda *a, **k: None)
    monkeypatch.setattr(telemetry, 'write_trace', lambda *a, **k: None)
    monkeypatch.setattr(telemetry.activity_log, 'record_assistant_turn', lambda *a, **k: None)
    monkeypatch.setattr(telemetry.activity_log, 'record_assistant_failure', lambda *a, **k: None)


GENERATED = "<style>body{margin:0}</style><div>GERADO</div>"


class _FakeCreatePlugin:
    """Plugin que cria um widget de tipo fixo (ignora a ação); injeta html se veio nos args."""
    def __init__(self, ns, widget):
        self._ns = ns
        self._widget = widget

    @property
    def namespace(self):
        return self._ns

    @property
    def widget_type(self):
        return self._widget.get('type')

    @property
    def is_singleton(self):
        return False

    def get_actions(self):
        return []

    async def execute(self, action, args):
        w = dict(self._widget)
        if args.get('html'):
            w['html'] = args['html']
            w['_dynamic_html'] = args['html']
        return {'widget': w}


def _sys_widget():
    return {'id': 'sys1', 'type': 'system_monitor', 'label': 'System Monitor',
            'size': 'large', 'cpu_percent': 0, 'ram_used_mb': 0, 'ram_total_mb': 8192}


def _media_widget():
    return {'id': 'media1', 'type': 'media_player', 'label': 'Media Player', 'size': 'large',
            'title': '', 'artist': '', 'album': '', 'playing': False,
            'position_s': 0, 'duration_s': 0, 'volume': 50, 'actions': {}}


def _html_widget():
    return {'id': 'h1', 'type': 'html', 'label': 'Calendário', 'size': 'large',
            'html': '<div>velho</div>', '_dynamic_html': '<div>velho</div>',
            '_dynamic_description': 'calendário mensal minimalista', '_source_plugin': 'ai_dynamic'}


@pytest.fixture
def gen(monkeypatch):
    """Mocka o gerador do estágio 2: grava cada request/kwargs e devolve HTML fixo."""
    calls: list[dict] = []

    async def fake(request, **kwargs):
        calls.append({'request': request, **kwargs})
        return GENERATED, {'t_ms': 1, 'tokens_in': 10, 'tokens_out': 5, 'model': 'fake'}

    monkeypatch.setattr(llm, 'generate_widget_html', fake)
    _quiet(monkeypatch)
    return calls


def _ctx(plugins):
    return NexusContext(logger=logging.getLogger('test'), plugins=plugins)


def _run(fc_list, ctx, layout=None, user_prompt='pedido do usuário'):
    working = layout if layout is not None else {'columns': 4, 'widgets': []}
    return asyncio.run(_execute_function_calls(fc_list, ctx, working, user_prompt=user_prompt))


# ---------------------------------------------------------------------------
# O bug reportado: skin em __last_added__ resolve o TIPO real do widget
# ---------------------------------------------------------------------------

class TestSkinTypeResolution:
    def test_skin_system_monitor_via_last_added_usa_canal_sysmon(self, gen):
        ctx = _ctx({'system_stats': _FakeCreatePlugin('system_stats', _sys_widget())})
        fc_list = [
            {'plugin': 'system_stats', 'action': 'get', 'args': {}},
            {'plugin': 'layout', 'action': 'apply_skin',
             'args': {'widget_id': '__last_added__', 'skin_brief': 'tema terminal verde'}},
        ]
        result = _run(fc_list, ctx)

        assert len(gen) == 1
        req = gen[0]['request']
        assert 'system_monitor' in req      # tipo correto no briefing do gerador
        assert 'nexus_sysmon' in req        # canal de dados correto
        assert 'media_player' not in req    # NÃO caiu no default errado
        sysw = next(w for w in result.working_layout['widgets'] if w['id'] == 'sys1')
        assert sysw['_skin_html'] == GENERATED

    def test_skin_media_via_last_added_usa_canal_media(self, gen):
        ctx = _ctx({'media': _FakeCreatePlugin('media', _media_widget())})
        fc_list = [
            {'plugin': 'media', 'action': 'create', 'args': {}},
            {'plugin': 'layout', 'action': 'apply_skin',
             'args': {'widget_id': '__last_added__', 'skin_brief': 'tema roxo'}},
        ]
        result = _run(fc_list, ctx)

        req = gen[0]['request']
        assert 'media_player' in req
        assert 'nexus_media' in req
        mw = next(w for w in result.working_layout['widgets'] if w['id'] == 'media1')
        assert mw['_skin_html'] == GENERATED

    def test_cenario_reportado_cria_e_skinna_os_dois_sem_trocar_o_tipo(self, gen):
        # Reprodução direta do bug do print: criar monitor+mídia e skinar ambos.
        ctx = _ctx({
            'system_stats': _FakeCreatePlugin('system_stats', _sys_widget()),
            'media': _FakeCreatePlugin('media', _media_widget()),
        })
        fc_list = [
            {'plugin': 'system_stats', 'action': 'get', 'args': {}},
            {'plugin': 'layout', 'action': 'apply_skin', 'args': {'widget_id': '__last_added__', 'skin_brief': 'neon'}},
            {'plugin': 'media', 'action': 'create', 'args': {}},
            {'plugin': 'layout', 'action': 'apply_skin', 'args': {'widget_id': '__last_added__', 'skin_brief': 'roxo'}},
        ]
        _run(fc_list, ctx)

        assert len(gen) == 2
        assert 'system_monitor' in gen[0]['request'] and 'nexus_sysmon' in gen[0]['request']
        assert 'media_player' in gen[1]['request'] and 'nexus_media' in gen[1]['request']

    def test_skin_em_widget_existente_resolve_pelo_id(self, gen):
        ctx = _ctx({})
        layout = {'columns': 4, 'widgets': [_media_widget()]}
        fc_list = [{'plugin': 'layout', 'action': 'apply_skin',
                    'args': {'widget_id': 'media1', 'skin_brief': 'minimal'}}]
        result = _run(fc_list, ctx, layout=layout)
        assert 'media_player' in gen[0]['request']
        assert result.working_layout['widgets'][0]['_skin_html'] == GENERATED

    def test_edicao_de_skin_recebe_html_e_briefing_anteriores(self, gen):
        ctx = _ctx({})
        layout = {
            'columns': 4,
            'widgets': [{
                **_media_widget(),
                '_skin_html': '<div class="old-skin">antigo</div>',
                '_skin_source_prompt': 'tema terminal verde',
            }],
        }
        fc_list = [{'plugin': 'layout', 'action': 'apply_skin', 'args': {
            'widget_id': 'media1', 'skin_brief': 'deixe os destaques em roxo',
        }}]

        _run(fc_list, ctx, layout=layout, user_prompt='deixe a skin roxa')

        request = gen[0]['request']
        assert 'SKIN ATUAL' in request
        assert '<div class="old-skin">antigo</div>' in request
        assert 'tema terminal verde' in request
        assert 'preserve o que não foi pedido' in request


# ---------------------------------------------------------------------------
# Remoção de skin não chama o gerador
# ---------------------------------------------------------------------------

class TestSkinRemoval:
    def test_skin_brief_vazio_remove_sem_gerar(self, gen):
        ctx = _ctx({})
        w = {**_media_widget(), '_skin_html': '<div>antigo</div>'}
        layout = {'columns': 4, 'widgets': [w]}
        fc_list = [{'plugin': 'layout', 'action': 'apply_skin',
                    'args': {'widget_id': 'media1', 'skin_brief': ''}}]
        result = _run(fc_list, ctx, layout=layout)
        assert gen == []  # remoção não gera nada
        assert '_skin_html' not in result.working_layout['widgets'][0]


# ---------------------------------------------------------------------------
# ai_dynamic html_create gera o HTML do briefing
# ---------------------------------------------------------------------------

class TestHtmlCreate:
    def test_brief_vira_html(self, gen):
        ctx = _ctx({'ai_dynamic': _FakeCreatePlugin(
            'ai_dynamic', {'id': 'h1', 'type': 'html', 'label': 'Relógio', 'size': 'large'})})
        fc_list = [{'plugin': 'ai_dynamic', 'action': 'html_create',
                    'args': {'brief': 'relógio analógico retrô', 'label': 'Relógio',
                             'description': 'relógio', 'intent': 'standard', 'size': 'large'}}]
        result = _run(fc_list, ctx)
        assert len(gen) == 1
        assert 'relógio analógico retrô' in gen[0]['request']
        assert result.working_layout['widgets'][0]['html'] == GENERATED

    def test_brief_vazio_descarta_com_aviso(self, gen):
        ctx = _ctx({'ai_dynamic': _FakeCreatePlugin(
            'ai_dynamic', {'id': 'h1', 'type': 'html', 'label': 'X', 'size': 'large'})})
        fc_list = [{'plugin': 'ai_dynamic', 'action': 'html_create',
                    'args': {'brief': '', 'label': 'X', 'description': 'x', 'intent': 'standard'}}]
        result = _run(fc_list, ctx)
        assert gen == []
        assert result.working_layout['widgets'] == []
        assert any('descrição' in t.lower() for t in result.text_additions)

    def test_confirmacao_remove_ocupante_e_conclui_criacao_fullscreen(self, gen):
        ctx = _ctx({'ai_dynamic': _FakeCreatePlugin(
            'ai_dynamic', {'id': 'study-1', 'type': 'html', 'label': 'TypeScript em Foco', 'size': 'large'})})
        layout = {
            'columns': 4,
            'widgets': [{
                'id': 'reminder-1', 'type': 'reminder', 'label': 'Beber água',
                'size': 'large', 'gridColumn': 0, 'gridRow': 0,
            }],
        }
        fc_list = [
            {'plugin': 'layout', 'action': 'remove_widget',
             'args': {'widget_id': 'reminder-1'}},
            {'plugin': 'ai_dynamic', 'action': 'html_create', 'args': {
                'brief': 'microaprendizado de TypeScript acessível para TDAH e dislexia',
                'label': 'TypeScript em Foco', 'description': 'tutorial em cards curtos',
                'intent': 'immersive', 'size': 'screen',
            }},
            {'plugin': 'layout', 'action': 'reorder_widget', 'args': {
                'widget_id': '__last_added__', 'size': 'screen',
                'gridColumn': 0, 'gridRow': 0,
            }},
        ]

        result = _run(fc_list, ctx, layout=layout, user_prompt='sim, remova')

        assert len(gen) == 1
        assert result.ops_performed == ['remove_widget', 'add_widget', 'reorder_widget']
        assert len(result.working_layout['widgets']) == 1
        widget = result.working_layout['widgets'][0]
        assert widget['id'] == 'study-1'
        assert widget['size'] == 'screen'
        assert (widget['gridColumn'], widget['gridRow']) == (0, 0)


# ---------------------------------------------------------------------------
# update_html_widget regenera a partir do change_brief + HTML atual
# ---------------------------------------------------------------------------

class TestHtmlUpdate:
    def test_change_brief_regenera_com_html_e_descricao_atuais(self, gen):
        ctx = _ctx({})
        layout = {'columns': 4, 'widgets': [_html_widget()]}
        fc_list = [{'plugin': 'layout', 'action': 'update_html_widget',
                    'args': {'widget_id': 'h1', 'change_brief': 'deixa verde'}}]
        result = _run(fc_list, ctx, layout=layout)
        assert len(gen) == 1
        req = gen[0]['request']
        assert '<div>velho</div>' in req                 # HTML atual foi ao gerador
        assert 'calendário mensal minimalista' in req    # descrição original também
        assert 'deixa verde' in req
        assert result.working_layout['widgets'][0]['html'] == GENERATED

    def test_resize_puro_preserva_html_sem_chamar_gerador(self, gen):
        ctx = _ctx({})
        layout = {'columns': 4, 'widgets': [_html_widget()]}
        fc_list = [
            {'plugin': 'layout', 'action': 'reorder_widget', 'args': {
                'widget_id': 'h1', 'size': 'screen', 'gridColumn': 0, 'gridRow': 0,
            }},
            {'plugin': 'layout', 'action': 'update_html_widget', 'args': {
                'widget_id': 'h1', 'size': 'screen',
                'change_brief': 'expandir o calendário para preencher a tela',
            }},
        ]

        result = _run(
            fc_list, ctx, layout=layout,
            # Confirmação de um turno anterior não repete "tela cheia"; o briefing
            # geométrico da tool ainda permite suprimir a regeneração redundante.
            user_prompt='pode sim, remove eles',
        )

        widget = result.working_layout['widgets'][0]
        assert gen == []
        assert widget['size'] == 'screen'
        assert widget['html'] == '<div>velho</div>'
        assert result.ops_performed == ['reorder_widget']
        assert any(
            entry['action'] == 'update_html_widget' and entry['status'] == 'skipped'
            for entry in result.ops_log
        )

    def test_resize_com_mudanca_visual_ainda_regenera(self, gen):
        ctx = _ctx({})
        layout = {'columns': 4, 'widgets': [_html_widget()]}
        fc_list = [
            {'plugin': 'layout', 'action': 'reorder_widget', 'args': {
                'widget_id': 'h1', 'size': 'screen', 'gridColumn': 0, 'gridRow': 0,
            }},
            {'plugin': 'layout', 'action': 'update_html_widget', 'args': {
                'widget_id': 'h1', 'size': 'screen',
                'change_brief': 'usar toda a tela e trocar o tema para modo claro',
            }},
        ]

        result = _run(
            fc_list, ctx, layout=layout,
            user_prompt='deixe em tela cheia e no modo claro',
        )

        assert len(gen) == 1
        assert result.working_layout['widgets'][0]['html'] == GENERATED
        assert result.ops_performed == ['update_html_widget', 'reorder_widget']

    def test_versao_maior_rica_usa_size_final_e_preserva_variante_original(self, gen):
        ctx = _ctx({})
        original = _html_widget()
        original['_state'] = {'version': 1, 'completed': ['intro']}
        original['_config'] = {'level': 'beginner'}
        layout = {'columns': 4, 'widgets': [original]}
        fc_list = [
            # Ordem reproduzida do log real: update sem size, depois reorder screen.
            {'plugin': 'layout', 'action': 'update_html_widget', 'args': {
                'widget_id': 'h1',
                'change_brief': (
                    'Expandir para uma trilha completa, com módulos, seções, exemplos '
                    'práticos de prompts e técnicas avançadas.'
                ),
            }},
            {'plugin': 'layout', 'action': 'reorder_widget', 'args': {
                'widget_id': 'h1', 'size': 'screen', 'gridColumn': 0, 'gridRow': 0,
            }},
        ]

        result = _run(
            fc_list,
            ctx,
            layout=layout,
            user_prompt=(
                'crie uma versão maior que ocupe toda a tela e me ajude a estudar, '
                'me dê exemplos, tudo'
            ),
        )

        assert len(gen) == 1
        request = gen[0]['request']
        assert 'size: screen' in request
        assert 'módulos' in request
        assert 'exemplos práticos' in request
        assert 'contrato existente de configuração e estado persistente' in request

        widget = result.working_layout['widgets'][0]
        assert widget['size'] == 'screen'
        assert widget['html'] == GENERATED
        assert widget['_html_variants'] == {
            'large': '<div>velho</div>',
            'screen': GENERATED,
        }
        assert widget['_html_variant_active'] == 'screen'
        assert widget['_state'] == {'version': 1, 'completed': ['intro']}
        assert widget['_config'] == {'level': 'beginner'}
        assert result.ops_performed == ['update_html_widget', 'reorder_widget']

    def test_reducao_sem_variante_injeta_adaptacao_compacta(self, gen):
        ctx = _ctx({})
        widget = _html_widget()
        widget['size'] = 'screen'
        widget['_html_variant_active'] = 'screen'
        widget['_html_variants'] = {'screen': '<div>velho</div>'}
        layout = {'columns': 4, 'widgets': [widget]}

        result = _run(
            [{'plugin': 'layout', 'action': 'reorder_widget', 'args': {
                'widget_id': 'h1', 'size': 'large',
            }}],
            ctx,
            layout=layout,
            user_prompt='diminua ele para 2x2',
        )

        assert len(gen) == 1
        assert 'size: large' in gen[0]['request']
        assert 'simplifique conteúdo, controles e tipografia' in gen[0]['request']
        final_widget = result.working_layout['widgets'][0]
        assert final_widget['size'] == 'large'
        assert final_widget['html'] == GENERATED
        assert final_widget['_html_variants'] == {
            'screen': '<div>velho</div>',
            'large': GENERATED,
        }
        assert result.ops_performed == ['update_html_widget', 'reorder_widget']

    def test_upsize_semantico_injeta_update_se_orquestrador_enviar_so_reorder(self, gen):
        ctx = _ctx({})
        layout = {'columns': 4, 'widgets': [_html_widget()]}

        result = _run(
            [{'plugin': 'layout', 'action': 'reorder_widget', 'args': {
                'widget_id': 'h1', 'size': 'screen',
            }}],
            ctx,
            layout=layout,
            user_prompt='coloque em tela cheia com módulos completos e exemplos práticos',
        )

        assert len(gen) == 1
        assert 'size: screen' in gen[0]['request']
        assert 'módulos completos e exemplos práticos' in gen[0]['request']
        final_widget = result.working_layout['widgets'][0]
        assert final_widget['size'] == 'screen'
        assert final_widget['html'] == GENERATED
        assert final_widget['_html_variants']['large'] == '<div>velho</div>'
        assert final_widget['_html_variants']['screen'] == GENERATED
        assert result.ops_performed == ['update_html_widget', 'reorder_widget']

    def test_reducao_explicitamente_geometrica_nao_regenera(self, gen):
        ctx = _ctx({})
        widget = _html_widget()
        widget['size'] = 'screen'
        widget['_html_variant_active'] = 'screen'
        widget['_html_variants'] = {'screen': '<div>velho</div>'}
        layout = {'columns': 4, 'widgets': [widget]}

        result = _run(
            [{'plugin': 'layout', 'action': 'reorder_widget', 'args': {
                'widget_id': 'h1', 'size': 'large',
            }}],
            ctx,
            layout=layout,
            user_prompt='só diminua para 2x2, sem mudar o visual',
        )

        assert gen == []
        final_widget = result.working_layout['widgets'][0]
        assert final_widget['size'] == 'large'
        assert final_widget['html'] == '<div>velho</div>'
        assert final_widget['_html_variant_active'] == 'screen'
        assert result.ops_performed == ['reorder_widget']


# ---------------------------------------------------------------------------
# Falha de geração = honesta (widget não quebra, aviso ao usuário)
# ---------------------------------------------------------------------------

class TestGenerationFailure:
    def test_falha_do_gerador_reverte_o_turno_composto(self, monkeypatch):
        async def failing(request, **kwargs):
            return None, {'t_ms': 1, 'tokens_in': 0, 'tokens_out': 0, 'model': 'fake'}
        monkeypatch.setattr(llm, 'generate_widget_html', failing)
        _quiet(monkeypatch)

        ctx = _ctx({'system_stats': _FakeCreatePlugin('system_stats', _sys_widget())})
        fc_list = [
            {'plugin': 'system_stats', 'action': 'get', 'args': {}},
            {'plugin': 'layout', 'action': 'apply_skin',
             'args': {'widget_id': '__last_added__', 'skin_brief': 'neon'}},
        ]
        result = _run(fc_list, ctx)
        assert result.working_layout['widgets'] == []
        assert any('revertido por inteiro' in text for text in result.text_additions)
        assert result.ops_log[-1]['status'] == 'rolled_back'

    def test_falha_da_adaptacao_cancela_reducao_para_nao_esmagar_html(self, monkeypatch):
        async def failing(request, **kwargs):
            return None, {'t_ms': 1, 'tokens_in': 0, 'tokens_out': 0, 'model': 'fake'}

        monkeypatch.setattr(llm, 'generate_widget_html', failing)
        _quiet(monkeypatch)

        widget = _html_widget()
        widget['size'] = 'screen'
        layout = {'columns': 4, 'widgets': [widget]}
        result = _run(
            [{'plugin': 'layout', 'action': 'reorder_widget', 'args': {
                'widget_id': 'h1', 'size': 'large',
            }}],
            _ctx({}),
            layout=layout,
            user_prompt='diminua para 2x2',
        )

        final_widget = result.working_layout['widgets'][0]
        assert final_widget['size'] == 'screen'
        assert final_widget['html'] == '<div>velho</div>'
        assert result.ops_performed == []
        assert any('Não consegui regenerar' in warning for warning in result.text_additions)
        assert any(
            entry['action'] == 'reorder_widget' and entry['status'] == 'skipped'
            for entry in result.ops_log
        )


# ---------------------------------------------------------------------------
# process_chat_request: avisos de sistema saem em result['warnings'],
# nunca misturados no text_response (voz do assistente separada)
# ---------------------------------------------------------------------------

class TestPayloadSeparation:
    def test_warnings_em_campo_proprio_e_texto_limpo(self, monkeypatch):
        async def failing(request, **kwargs):
            return None, {'t_ms': 1, 'tokens_in': 0, 'tokens_out': 0, 'model': 'fake'}

        async def fake_llm(history, current_layout=None, user_profile=None, **kwargs):
            return {
                'status': 'success',
                'text_response': 'Vou desenhar isso pra você!',
                'function_calls': [{
                    'plugin': 'ai_dynamic', 'action': 'html_create',
                    'id': 'c1', 'name': 'ai_dynamic_html_create',
                    'args': {'brief': 'um relógio', 'label': 'Relógio',
                             'description': 'relógio', 'intent': 'standard'},
                }],
                'layout_context_sent': '', 't_llm_ms': 1,
                'tokens_in': 1, 'tokens_out': 1, 'model': 'fake',
            }

        monkeypatch.setattr(llm, 'generate_widget_html', failing)
        monkeypatch.setattr(pipeline, 'get_action_from_history', fake_llm)
        _quiet(monkeypatch)

        ctx = NexusContext(
            logger=logging.getLogger('test'),
            plugins={'ai_dynamic': _FakeCreatePlugin('ai_dynamic', {'id': 'h1', 'type': 'html', 'label': 'R', 'size': 'large'})},
        )
        result = asyncio.run(chat_service.process_chat_request(
            [{'role': 'user', 'content': 'faz um relógio'}], ctx,
        ))

        assert result['text_response'] == 'Vou desenhar isso pra você!'
        assert '⚠️' not in result['text_response']
        assert len(result['warnings']) == 1
        assert 'desenhar' in result['warnings'][0].lower()

    def test_sem_avisos_nao_ha_campo_warnings(self, monkeypatch):
        async def fake_llm(history, current_layout=None, user_profile=None, **kwargs):
            return {
                'status': 'success', 'text_response': 'Oi! Como posso ajudar?',
                'function_calls': [], 'layout_context_sent': '',
                't_llm_ms': 1, 'tokens_in': 1, 'tokens_out': 1, 'model': 'fake',
            }

        monkeypatch.setattr(pipeline, 'get_action_from_history', fake_llm)
        _quiet(monkeypatch)

        ctx = NexusContext(logger=logging.getLogger('test'), plugins={})
        result = asyncio.run(chat_service.process_chat_request(
            [{'role': 'user', 'content': 'oi'}], ctx,
        ))
        assert 'warnings' not in result


class TestStreamingFeedback:
    def test_resize_puro_nao_anuncia_geracao_html_e_preserva_texto_final(
        self,
        monkeypatch,
    ):
        calls_made = []

        async def fake_stream(*args, **kwargs):
            calls_made.append(kwargs.get('tool_choice'))
            if len(calls_made) > 1:
                # Depois de ver o resultado, o modelo só confirma.
                yield {'type': 'complete', 'result': {
                    'status': 'success', 'text_response': 'Deixei o calendário em tela cheia.',
                    'function_calls': [], 'layout_context_sent': '', 't_llm_ms': 1,
                    'tokens_in': 1, 'tokens_out': 1, 'model': 'fake',
                }}
                return
            yield {
                'type': 'complete',
                'result': {
                    'status': 'success',
                    'text_response': 'Deixei o calendário em tela cheia.',
                    'function_calls': [
                        {'plugin': 'layout', 'action': 'edit_widget', 'id': 'c1',
                         'name': 'layout_edit_widget', 'args': {
                             'widget_id': 'h1', 'size': 'screen',
                             'gridColumn': 0, 'gridRow': 0,
                             'change_brief': 'ocupar toda a tela',
                         }},
                    ],
                    'layout_context_sent': '',
                    't_llm_ms': 1,
                    'tokens_in': 1,
                    'tokens_out': 1,
                    'model': 'fake',
                },
            }

        async def collect():
            return [
                chunk
                async for chunk in chat_service.stream_chat_request(
                    [{'role': 'user', 'content': 'faça ocupar toda a tela'}],
                    ctx,
                )
            ]

        monkeypatch.setattr(pipeline, 'stream_llm_response', fake_stream)
        _quiet(monkeypatch)

        layout = {'columns': 4, 'widgets': [_html_widget()]}
        ctx = NexusContext(logger=logging.getLogger('test'), plugins={}, current_layout=layout)
        events = [json.loads(chunk.removeprefix('data: ')) for chunk in asyncio.run(collect())]

        assert [
            event['action'] for event in events if event['type'] == 'tool_call'
        ] == ['reorder_widget']
        assert not any(
            event.get('content') == 'Desenhando o widget...'
            for event in events[1:]
        )

        complete = next(event['result'] for event in events if event['type'] == 'complete')
        assert complete['text_response'] == 'Deixei o calendário em tela cheia.'
        final_widget = complete['resulting_layout']['layout']['widgets'][0]
        assert final_widget['size'] == 'screen'
        assert final_widget['html'] == '<div>velho</div>'
