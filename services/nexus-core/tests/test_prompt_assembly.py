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
        assert "# COMO DECIDIR" in p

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

    def test_perfil_vai_no_fim(self):
        profile = {
            "id": "maria-75", "name": "Maria", "age_range": "elderly",
            "visual_needs": "low_vision", "tech_familiarity": "low",
            "interaction_style": "balanced", "context": "cozinha", "notes": "",
        }
        p, _ = build_full_prompt(None, profile, "oi")
        # '## ' distingue o bloco real da menção a ele no texto da identidade
        assert "## CONTEXTO DO USUÁRIO ATIVO" in p
        assert p.index("## CONTEXTO DO USUÁRIO ATIVO") > p.index("# COMO DECIDIR")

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
        assert PROMPT_VERSION == "3.4.1"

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
