"""
Testes do ESTÁGIO 2 (geração de HTML/skin) DENTRO do loop de execução
(chat_service._execute_function_calls).

O ponto crítico: quando um skin aponta para `__last_added__` (widget criado no
mesmo turno), a geração precisa ver o TIPO real do widget-alvo. Antes, a geração
rodava numa pré-passa, o `__last_added__` não estava resolvido, e o código chutava
'media_player' — então um skin de system_monitor virava um player de mídia morto.
Estes testes travam o comportamento correto.
"""
import asyncio
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest

import llm
import chat_service
from chat_service import _execute_function_calls
from nexus_context import NexusContext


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
    monkeypatch.setattr(chat_service, 'log_event', lambda *a, **k: None)
    return calls


def _ctx(plugins):
    return NexusContext(logger=logging.getLogger('test'), plugins=plugins)


def _run(fc_list, ctx, layout=None):
    working = layout if layout is not None else {'columns': 4, 'widgets': []}
    return asyncio.run(_execute_function_calls(fc_list, ctx, working, user_prompt='pedido do usuário'))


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


# ---------------------------------------------------------------------------
# Falha de geração = honesta (widget não quebra, aviso ao usuário)
# ---------------------------------------------------------------------------

class TestGenerationFailure:
    def test_falha_do_gerador_nao_quebra_o_monitor(self, monkeypatch):
        async def failing(request, **kwargs):
            return None, {'t_ms': 1, 'tokens_in': 0, 'tokens_out': 0, 'model': 'fake'}
        monkeypatch.setattr(llm, 'generate_widget_html', failing)
        monkeypatch.setattr(chat_service, 'log_event', lambda *a, **k: None)

        ctx = _ctx({'system_stats': _FakeCreatePlugin('system_stats', _sys_widget())})
        fc_list = [
            {'plugin': 'system_stats', 'action': 'get', 'args': {}},
            {'plugin': 'layout', 'action': 'apply_skin',
             'args': {'widget_id': '__last_added__', 'skin_brief': 'neon'}},
        ]
        result = _run(fc_list, ctx)
        sysw = next(w for w in result.working_layout['widgets'] if w['id'] == 'sys1')
        assert '_skin_html' not in sysw                    # monitor intacto, sem skin morto
        assert any('tema' in t.lower() for t in result.text_additions)


# ---------------------------------------------------------------------------
# process_chat_request: avisos de sistema saem em result['warnings'],
# nunca misturados no text_response (voz do assistente separada)
# ---------------------------------------------------------------------------

class TestPayloadSeparation:
    def test_warnings_em_campo_proprio_e_texto_limpo(self, monkeypatch):
        async def failing(request, **kwargs):
            return None, {'t_ms': 1, 'tokens_in': 0, 'tokens_out': 0, 'model': 'fake'}

        async def fake_llm(history, current_layout=None, user_profile=None):
            return {
                'status': 'success',
                'text_response': 'Vou desenhar isso pra você!',
                'function_calls': [{
                    'plugin': 'ai_dynamic', 'action': 'html_create',
                    'args': {'brief': 'um relógio', 'label': 'Relógio',
                             'description': 'relógio', 'intent': 'standard'},
                }],
                'layout_context_sent': '', 't_llm_ms': 1,
                'tokens_in': 1, 'tokens_out': 1, 'model': 'fake',
            }

        monkeypatch.setattr(llm, 'generate_widget_html', failing)
        monkeypatch.setattr(chat_service, 'get_action_from_history', fake_llm)
        monkeypatch.setattr(chat_service, 'log_event', lambda *a, **k: None)
        monkeypatch.setattr(chat_service, 'write_trace', lambda *a, **k: None)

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
        async def fake_llm(history, current_layout=None, user_profile=None):
            return {
                'status': 'success', 'text_response': 'Oi! Como posso ajudar?',
                'function_calls': [], 'layout_context_sent': '',
                't_llm_ms': 1, 'tokens_in': 1, 'tokens_out': 1, 'model': 'fake',
            }

        monkeypatch.setattr(chat_service, 'get_action_from_history', fake_llm)
        monkeypatch.setattr(chat_service, 'log_event', lambda *a, **k: None)
        monkeypatch.setattr(chat_service, 'write_trace', lambda *a, **k: None)

        ctx = NexusContext(logger=logging.getLogger('test'), plugins={})
        result = asyncio.run(chat_service.process_chat_request(
            [{'role': 'user', 'content': 'oi'}], ctx,
        ))
        assert 'warnings' not in result
