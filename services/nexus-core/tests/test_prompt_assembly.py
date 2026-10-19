"""
Testes da montagem dos prompts (arquitetura em dois estágios):
- estágio 1 (orquestrador): spans no grid ASCII, gating de apps, composição SEM guia HTML
- estágio 2 (gerador): build_html_generation_prompt com guia/dimensões/perfil
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest

import app_discovery
from prompts.system_prompt import (
    PROMPT_VERSION,
    build_layout_context,
    build_apps_context,
    build_full_prompt,
    build_html_generation_prompt,
)


def _layout(widgets, columns=2, rows=4):
    return {"columns": columns, "rows": rows, "widgets": widgets}


HTML_WIDGET = {
    "id": "html_abc", "type": "html", "label": "Calendário",
    "gridColumn": 0, "gridRow": 0, "size": "large", "html": "<div></div>",
}
TIMER_WIDGET = {
    "id": "timer_a", "type": "timer", "label": "Timer",
    "gridColumn": 0, "gridRow": 0, "size": "small",
}


# ---------------------------------------------------------------------------
# build_layout_context — pintura de spans
# ---------------------------------------------------------------------------

class TestLayoutContextSpans:
    def test_widget_large_pinta_quatro_celulas(self):
        ctx = build_layout_context(_layout([HTML_WIDGET]))
        # âncora + 3 continuações marcadas com '·'
        assert "Calendá" in ctx
        assert ctx.count("·Calend") == 3

    def test_widget_small_pinta_uma_celula(self):
        ctx = build_layout_context(_layout([TIMER_WIDGET]))
        assert "Timer" in ctx
        assert "·Timer" not in ctx

    def test_medium_pinta_duas_colunas(self):
        w = {**TIMER_WIDGET, "size": "medium", "label": "Barra"}
        ctx = build_layout_context(_layout([w]))
        assert ctx.count("·Barra") == 1

    def test_span_nao_estoura_grade(self):
        w = {**HTML_WIDGET, "gridColumn": 1, "gridRow": 3}  # large no canto → cortado pela grade
        ctx = build_layout_context(_layout([w]))
        assert ctx.count("·Calend") == 0  # só a âncora cabe (col 1 row 3 em 2×4)

    def test_layout_vazio(self):
        assert "Nenhum widget" in build_layout_context(_layout([]))
        assert build_layout_context(None) == ""


# ---------------------------------------------------------------------------
# build_apps_context — gating por keyword OU nome de app
# ---------------------------------------------------------------------------

class TestAppsContextGate:
    @pytest.fixture(autouse=True)
    def fake_catalog(self, monkeypatch):
        monkeypatch.setattr(
            app_discovery, "list_apps",
            lambda: [{"name": "Spotify", "target": "spotify.exe"},
                     {"name": "Visual Studio Code", "target": "code.exe"}],
        )

    def test_keyword_injeta_catalogo(self):
        assert "Spotify" in build_apps_context("abre alguma coisa aí")

    def test_nome_de_app_sem_keyword_injeta(self):
        assert "Spotify" in build_apps_context("coloca o spotify aí")

    def test_nome_composto_sem_keyword_injeta(self):
        assert "Visual Studio Code" in build_apps_context("quero o visual studio code na tela")

    def test_sem_keyword_e_sem_nome_nao_injeta(self):
        assert build_apps_context("cria um timer de 5 minutos") == ""


# ---------------------------------------------------------------------------
# build_full_prompt — orquestrador (estágio 1)
# ---------------------------------------------------------------------------

class TestOrchestratorPrompt:
    def test_identidade_e_regras_sempre_presentes(self):
        p, _ = build_full_prompt(None, None, "pausa a música")
        assert "# IDENTIDADE" in p
        assert "# COMO VOCÊ TRABALHA" in p

    def test_guia_html_nunca_entra_no_orquestrador(self):
        # nem em turno visual — o orquestrador só escreve briefings
        for msg in ("pausa a música", "faz um relógio analógico bonito"):
            p, _ = build_full_prompt(_layout([HTML_WIDGET]), None, msg)
            assert "GUIA DE DESIGN" not in p
            assert "WIDGET EXAMPLE LIBRARY" not in p
            assert "RESTRIÇÕES INEGOCIÁVEIS" not in p

    def test_orquestrador_instrui_briefing(self):
        p, _ = build_full_prompt(None, None, "faz um relógio bonito")
        assert "brief" in p  # roteamento manda descrever no campo brief

    def test_widget_personalizado_vago_exige_esclarecimento(self):
        p, _ = build_full_prompt(None, None, "widget para estudar ciência de dados")
        assert "PERGUNTAR" in p
        assert "widget personalizado vago" in p
        assert "Uma pergunta só" in p
        assert "Checklist/jogo com finalidade" in p

    def test_resposta_final_diz_o_que_aconteceu_de_verdade(self):
        p, _ = build_full_prompt(None, None, "cria um calendário")
        assert "RESPONDA O QUE ACONTECEU" in p
        assert "Nunca diga criei/apliquei/removi/mudei sem o resultado" in p

    def test_o_modelo_sabe_que_ve_o_resultado_e_le_o_registro(self):
        p, _ = build_full_prompt(None, None, "sim")
        assert "VOCÊ VÊ O RESULTADO" in p
        assert "Registro do Nexus" in p
        assert "Nunca escreva esse registro" in p

    def test_respostas_curtas_completam_o_pedido_anterior(self):
        p, _ = build_full_prompt(None, None, "no media player")
        assert "ENTENDA O PEDIDO INTEIRO" in p
        assert '"no media player"' in p

    def test_tema_nao_ocupa_espaco_e_briefing_e_completo(self):
        p, _ = build_full_prompt(None, None, "skin do cara de barro")
        assert "Um tema NÃO ocupa espaço" in p
        assert "skin_brief é tudo que o gerador recebe" in p

    def test_reducao_de_html_pede_composicao_compacta(self):
        p, _ = build_full_prompt(None, None, "deixe a trilha menor")
        assert "Reduzir muito um widget HTML" in p
        assert "change_brief" in p

    def test_so_as_tools_novas_de_layout_aparecem(self):
        p, _ = build_full_prompt(None, None, "muda o relógio de lugar")
        for tool in ("layout_edit_widget", "layout_arrange", "layout_undo"):
            assert tool in p
        for old in ("layout_reorder_widget", "layout_apply_skin", "layout_swap_widgets", "layout_rollback"):
            assert old not in p

    def test_perfil_vai_no_fim(self):
        profile = {
            "id": "maria-75", "name": "Maria", "age_range": "elderly",
            "visual_needs": "low_vision", "tech_familiarity": "low",
            "interaction_style": "balanced", "context": "cozinha", "notes": "",
        }
        p, _ = build_full_prompt(None, profile, "oi")
        # '## ' distingue o bloco real da menção a ele no texto da identidade
        assert "## CONTEXTO DO USUÁRIO ATIVO" in p
        assert p.index("## CONTEXTO DO USUÁRIO ATIVO") > p.index("# COMO VOCÊ TRABALHA")

    def test_tratamento_usa_primeiro_nome(self):
        base = {
            "id": "m", "name": "Maria Souza", "first_name": "Maria", "last_name": "Souza",
            "age_range": "elderly", "visual_needs": "standard",
            "tech_familiarity": "medium", "interaction_style": "balanced",
            "context": "casa", "notes": "",
        }
        p, _ = build_full_prompt(None, base, "oi")
        assert "primeiro nome ('Maria')" in p
        assert "tom respeitoso" in p
        assert "Sr./Sra." not in p

        adult = {**base, "age_range": "adult"}
        p2, _ = build_full_prompt(None, adult, "oi")
        assert "primeiro nome ('Maria')" in p2
        assert "tom respeitoso" not in p2

    def test_notes_nao_tem_precedencia_total(self):
        profile = {
            "id": "x", "name": "X", "age_range": "adult",
            "visual_needs": "standard", "tech_familiarity": "high",
            "interaction_style": "minimal", "context": "dev",
            "notes": "prefere tudo verde",
        }
        p, _ = build_full_prompt(None, profile, "oi")
        assert "PRECEDÊNCIA TOTAL" not in p
        assert "NUNCA anulam as regras de segurança" in p

    def test_versao_do_prompt(self):
        assert PROMPT_VERSION == "4.1.0"

    def test_dimensoes_listam_os_doze_presets(self):
        p, _ = build_full_prompt(_layout([TIMER_WIDGET], columns=4), None, "oi")
        for size in (
            'small', 'medium', 'wide', 'full', 'tall', 'large',
            'big', 'banner', 'column', 'portrait', 'hero', 'screen',
        ):
            assert f"  {size:<9} →" in p
        assert "hero      → 780×320px" in p
        assert "portrait  → 385×320px" in p

    def test_capacidades_refletem_as_tools_reais_da_plataforma(self):
        p, _ = build_full_prompt(
            None,
            None,
            'adicione mídia e CPU',
            available_tool_names={'system_stats_get'},
        )
        assert 'Disponíveis agora: monitor de CPU/RAM.' in p
        assert 'controle de mídia' in p
        assert 'Indisponíveis nesta plataforma:' in p
        assert 'nunca a omita em silêncio' in p

    def test_plano_confirmado_e_injetado_sem_reabrir_pergunta(self):
        p, _ = build_full_prompt(
            None,
            None,
            'sim',
            orchestration_context=(
                'O usuário confirmou. Ferramentas obrigatórias: '
                'layout_remove_widget, ai_dynamic_html_create.'
            ),
        )
        assert 'PLANO DE ORQUESTRAÇÃO ATIVO' in p
        assert 'layout_remove_widget, ai_dynamic_html_create' in p

    def test_layout_context_retornado_em_separado(self):
        p, layout_ctx = build_full_prompt(_layout([TIMER_WIDGET]), None, "oi")
        assert "CURRENT LAYOUT" in layout_ctx
        assert layout_ctx in p


# ---------------------------------------------------------------------------
# build_html_generation_prompt — gerador (estágio 2)
# ---------------------------------------------------------------------------

class TestHtmlGenerationPrompt:
    def test_contem_papel_restricoes_e_guia(self):
        p = build_html_generation_prompt(_layout([TIMER_WIDGET]), None, brief="relógio")
        assert "# PAPEL" in p
        assert "RESTRIÇÕES INEGOCIÁVEIS" in p
        assert "GUIA DE DESIGN" in p
        assert "WIDGET EXAMPLE LIBRARY" in p
        assert "ACTUAL WIDGET DIMENSIONS" in p
        assert "AVAILABLE COMMANDS" in p

    def test_nao_contem_identidade_do_chat(self):
        p = build_html_generation_prompt(None, None, brief="relógio")
        assert "# COMO DECIDIR" not in p  # regras do orquestrador não entram

    def test_columns_override_muda_dimensoes(self):
        p2 = build_html_generation_prompt(_layout([], columns=2), None, brief="x")
        p4 = build_html_generation_prompt(_layout([], columns=2), None, brief="x", columns_override=4)
        assert "grid ATUAL = 2 colunas" in p2
        assert "grid ATUAL = 4 colunas" in p4

    def test_sem_layout_usa_default(self):
        p = build_html_generation_prompt(None, None, brief="x")
        assert "ACTUAL WIDGET DIMENSIONS" in p  # não pode vir vazio

    def test_perfil_entra_no_gerador(self):
        profile = {
            "id": "maria-75", "name": "Maria", "age_range": "elderly",
            "visual_needs": "low_vision", "tech_familiarity": "low",
            "interaction_style": "balanced", "context": "cozinha", "notes": "",
        }
        p = build_html_generation_prompt(None, profile, brief="lembrete")
        assert "## CONTEXTO DO USUÁRIO ATIVO" in p

    def test_estado_interativo_usa_ponte_persistente_sem_liberar_storage(self):
        p = build_html_generation_prompt(None, None, brief="checklist interativo")
        assert "nexus_state_save" in p
        assert "nexus_state_restore" in p
        assert "e.source !== window.parent" in p
        assert "máximo 128 KiB" in p
        assert "PROIBIDO fetch()" in p
        assert "localStorage" in p

    def test_gerador_recompoe_para_size_final_sem_escala_global(self):
        p = build_html_generation_prompt(None, None, brief="reduza uma trilha para 2x2")
        assert "Adaptação entre tamanhos" in p
        assert "não apenas aumente/reduza o mesmo CSS" in p
        assert "Variantes de tamanho compartilham" in p

    def test_gerador_exige_viewport_estavel_para_abas(self):
        p = build_html_generation_prompt(None, None, brief="crie um devtools com abas")
        assert "Abas e viewport estável" in p
        assert "trocar de aba NUNCA pode mudar a escala" in p
        assert "não dependa do `event` global" in p
