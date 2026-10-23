"""
Testes das camadas de persistência (as que guardam o estado do TCC):
user_profile_store (perfis + seeds + migração), layout_store (layout + histórico
+ rollback) e skins_store (biblioteca de skins).

Todos redirecionam os arquivos para tmp_path via monkeypatch — nunca tocam nos
JSONs reais do dev.
"""
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest

import layout_store
import skins_store
import user_profile_store as ups


def _years_ago(years: int) -> str:
    """Data ISO de exatamente `years` anos atrás (robusta a 29/02)."""
    today = date.today()
    try:
        return today.replace(year=today.year - years).isoformat()
    except ValueError:
        return today.replace(year=today.year - years, day=28).isoformat()


# ---------------------------------------------------------------------------
# user_profile_store
# ---------------------------------------------------------------------------

@pytest.fixture
def profile_files(tmp_path, monkeypatch):
    pf = tmp_path / "user_profile.json"
    monkeypatch.setattr(ups, "PROFILE_FILE", str(pf))
    monkeypatch.setattr(ups, "PROFILE_BACKUP", str(pf) + ".bak")
    return pf


class TestUserProfileStore:
    def test_primeira_execucao_cria_seeds(self, profile_files):
        state = ups.load_profile_state()
        ids = {p["id"] for p in state["profiles"]}
        assert {"default", "maria-75", "carlos-casual", "joao-8", "ana-pro"} <= ids
        assert state["active_profile_id"] == "default"
        assert state["seed_version"] == ups.SEED_VERSION
        assert profile_files.exists()

    def test_migracao_adiciona_somente_seeds_novos(self, profile_files):
        # Simula instalação antiga: sem carlos-casual e sem seed_version
        old_state = {
            "version": 1,
            "active_profile_id": "default",
            "profiles": [
                {"id": "default", "name": "Padrão"},
                {"id": "meu-perfil", "name": "Meu"},
            ],
        }
        profile_files.write_text(json.dumps(old_state), encoding="utf-8")

        state = ups.load_profile_state()
        ids = {p["id"] for p in state["profiles"]}
        assert "carlos-casual" in ids       # seed novo entrou
        assert "meu-perfil" in ids          # perfil do usuário preservado
        assert state["seed_version"] == ups.SEED_VERSION

    def test_migracao_nao_ressuscita_perfil_apagado_apos_bump(self, profile_files):
        # State JÁ na versão atual, com um seed removido pelo usuário
        state = ups._default_state()
        state["profiles"] = [p for p in state["profiles"] if p["id"] != "joao-8"]
        profile_files.write_text(json.dumps(state), encoding="utf-8")

        loaded = ups.load_profile_state()
        assert "joao-8" not in {p["id"] for p in loaded["profiles"]}

    def test_arquivo_corrompido_cai_no_backup(self, profile_files):
        good = ups._default_state()
        Path(str(profile_files) + ".bak").write_text(json.dumps(good), encoding="utf-8")
        profile_files.write_text("{corrompido###", encoding="utf-8")

        state = ups.load_profile_state()
        assert {p["id"] for p in state["profiles"]} >= {"default"}

    def test_upsert_atualiza_por_id_e_valida(self, profile_files):
        state = ups.load_profile_state()
        state = ups.upsert_profile(state, {"id": "x1", "name": "X", "age_range": "elderly"})
        state = ups.upsert_profile(state, {"id": "x1", "name": "X2"})
        found = [p for p in state["profiles"] if p["id"] == "x1"]
        assert len(found) == 1 and found[0]["name"] == "X2"
        with pytest.raises(ValueError):
            ups.upsert_profile(state, {"id": "", "name": "sem id"})

    def test_delete_protege_default_e_ativo(self, profile_files):
        state = ups.load_profile_state()
        with pytest.raises(ValueError):
            ups.delete_profile(state, "default")
        state = ups.set_active(state, "maria-75")
        with pytest.raises(ValueError):
            ups.delete_profile(state, "maria-75")
        state = ups.delete_profile(state, "joao-8")
        assert "joao-8" not in {p["id"] for p in state["profiles"]}

    def test_set_active_inexistente_levanta(self, profile_files):
        state = ups.load_profile_state()
        with pytest.raises(ValueError):
            ups.set_active(state, "nao-existe")

    def test_save_e_reload_round_trip(self, profile_files):
        state = ups.load_profile_state()
        state = ups.upsert_profile(state, {"id": "rt", "name": "Round Trip"})
        assert ups.save_profile_state(state) is True
        reloaded = ups.load_profile_state()
        assert "rt" in {p["id"] for p in reloaded["profiles"]}

    def test_birthdate_define_a_faixa_etaria(self):
        assert ups.age_range_from_birthdate(_years_ago(12)) == "child"
        assert ups.age_range_from_birthdate(_years_ago(13)) == "teen"
        assert ups.age_range_from_birthdate(_years_ago(17)) == "teen"
        assert ups.age_range_from_birthdate(_years_ago(18)) == "adult"
        assert ups.age_range_from_birthdate(_years_ago(59)) == "adult"
        assert ups.age_range_from_birthdate(_years_ago(60)) == "elderly"
        assert ups.age_range_from_birthdate("") is None
        assert ups.age_range_from_birthdate("31/12/1990") is None

    def test_normalize_compõe_name_e_migra_legado(self):
        legacy = ups._normalize_profile({"id": "m", "name": "Maria, 75 anos", "age_range": "elderly"})
        assert legacy["first_name"] == "Maria"
        assert legacy["last_name"] == ""
        assert legacy["name"] == "Maria"
        assert legacy["age_range"] == "elderly"  # sem birthdate, preserva a faixa

        full = ups._normalize_profile({"id": "g", "first_name": "Giovani", "last_name": "Claro"})
        assert full["name"] == "Giovani Claro"

        dated = ups._normalize_profile({"id": "d", "first_name": "Ana", "birthdate": _years_ago(70)})
        assert dated["birthdate"] == _years_ago(70)
        assert dated["age_range"] == "elderly"

    def test_upsert_com_campos_estruturados(self, profile_files):
        state = ups.load_profile_state()
        state = ups.upsert_profile(state, {
            "id": "novo",
            "first_name": "Joana",
            "last_name": "Alves",
            "birthdate": _years_ago(30),
        })
        found = next(p for p in state["profiles"] if p["id"] == "novo")
        assert found["name"] == "Joana Alves"
        assert found["age_range"] == "adult"


# ---------------------------------------------------------------------------
# layout_store
# ---------------------------------------------------------------------------

@pytest.fixture
def layout_files(tmp_path, monkeypatch):
    lf = tmp_path / "layout.json"
    monkeypatch.setattr(layout_store, "LAYOUT_FILE", str(lf))
    monkeypatch.setattr(layout_store, "LAYOUT_BACKUP", str(lf) + ".bak")
    monkeypatch.setattr(layout_store, "LAYOUT_HISTORY_FILE", str(tmp_path / "layout_history.json"))
    monkeypatch.setattr(layout_store, "LAYOUT_REDO_FILE", str(tmp_path / "layout_redo.json"))
    return lf


def _layout(n_widgets: int) -> dict:
    return {
        "columns": 2,
        "widgets": [
            {"id": f"w{i}", "type": "text", "label": f"W{i}",
             "content": "x", "gridColumn": i % 2, "gridRow": i // 2}
            for i in range(n_widgets)
        ],
    }


class TestLayoutStore:
    def test_save_e_load_round_trip(self, layout_files):
        assert layout_store.save_layout(_layout(2), summary="t") is True
        loaded = layout_store.load_layout()
        assert len(loaded["widgets"]) == 2

    def test_nomes_padrao_em_ingles_viram_portugues_e_os_escolhidos_ficam(self, layout_files):
        layout = {"columns": 4, "widgets": [
            {"id": "m", "type": "media_player", "label": "Media Player", "gridColumn": 0, "gridRow": 0},
            {"id": "s", "type": "system_monitor", "label": "System Monitor", "gridColumn": 2, "gridRow": 0},
            {"id": "h", "type": "stat", "label": "HTTP Monitor", "gridColumn": 0, "gridRow": 2},
            {"id": "c", "type": "system_monitor", "label": "Meu PC", "gridColumn": 2, "gridRow": 2},
        ]}
        layout_store.save_layout(layout, summary="t")

        labels = {w["id"]: w["label"] for w in layout_store.load_layout()["widgets"]}

        assert labels == {"m": "Mídia", "s": "Monitor do sistema", "h": "Monitor web", "c": "Meu PC"}

    def test_save_invalido_recusa(self, layout_files):
        assert layout_store.save_layout({}) is False
        assert layout_store.save_layout({"columns": 2}) is False  # sem 'widgets'

    def test_corrompido_cai_no_backup(self, layout_files):
        layout_store.save_layout(_layout(1))
        layout_store.save_layout(_layout(3))  # gera .bak com o layout de 1 widget
        layout_files.write_text("###corrompido", encoding="utf-8")
        loaded = layout_store.load_layout()
        assert loaded is not None  # recuperou do backup (estado anterior)
        assert len(loaded["widgets"]) == 1

    def test_historico_e_rollback(self, layout_files):
        layout_store.save_layout(_layout(1), summary="v1")
        layout_store.save_layout(_layout(2), summary="v2")   # histórico guarda v1
        layout_store.save_layout(_layout(3), summary="v3")   # histórico guarda v2

        entries = layout_store.load_history()
        assert len(entries) == 2
        assert all("layout" not in e for e in entries)  # metadados apenas

        restored = layout_store.rollback_layout(1)      # volta para v2
        assert len(restored["widgets"]) == 2
        restored = layout_store.rollback_layout(1)      # volta para v1
        assert len(restored["widgets"]) == 1
        assert layout_store.rollback_layout(1) is None  # histórico esgotado

    def test_historico_respeita_limite_fifo(self, layout_files):
        for i in range(layout_store.MAX_HISTORY_ENTRIES + 5):
            layout_store.save_layout(_layout(i + 1), summary=f"v{i}")
        entries = layout_store.load_history()
        assert len(entries) == layout_store.MAX_HISTORY_ENTRIES

    def test_redo_restaura_estado_desfeito_e_nova_edicao_o_limpa(self, layout_files):
        layout_store.save_layout(_layout(1))
        layout_store.save_layout(_layout(2))
        layout_store.save_layout(_layout(3))

        restored = layout_store.rollback_layout()
        assert len(restored["widgets"]) == 2
        assert layout_store.redo_count() == 1
        layout_store.save_layout(restored, _skip_history=True)

        redone = layout_store.redo_layout()
        assert len(redone["widgets"]) == 3
        layout_store.save_layout(redone, _skip_history=True)

        layout_store.save_layout(_layout(4))
        assert layout_store.redo_count() == 0

    def test_normalizacao_de_posicoes_na_carga(self, layout_files):
        # Widget sem gridColumn/gridRow deve receber auto-posicionamento no load
        raw = {"version": "1.0", "layout": {"columns": 2, "widgets": [
            {"id": "solto", "type": "text", "content": "x"},
        ]}}
        layout_files.write_text(json.dumps(raw), encoding="utf-8")
        loaded = layout_store.load_layout()
        w = loaded["widgets"][0]
        assert w.get("gridColumn") is not None and w.get("gridRow") is not None


# ---------------------------------------------------------------------------
# skins_store
# ---------------------------------------------------------------------------

@pytest.fixture
def skins_file(tmp_path, monkeypatch):
    sf = tmp_path / "skins.json"
    monkeypatch.setattr(skins_store, "_SKINS_FILE", str(sf))
    return sf


class TestSkinsStore:
    def test_save_list_get_delete_round_trip(self, skins_file):
        meta = skins_store.save_skin("Terminal", "media_player", "<div>skin</div>", "tema terminal")
        assert meta["id"].startswith("skin_")
        assert "html" not in meta  # metadados não vazam o corpo

        listed = skins_store.list_skins()
        assert len(listed) == 1
        assert listed[0]["html_length"] == len("<div>skin</div>")
        assert "html" not in listed[0]

        full = skins_store.get_skin(meta["id"])
        assert full["html"] == "<div>skin</div>"

        assert skins_store.delete_skin(meta["id"]) is True
        assert skins_store.get_skin(meta["id"]) is None
        assert skins_store.delete_skin("skin_inexistente") is False

    def test_filtro_por_widget_type(self, skins_file):
        skins_store.save_skin("A", "media_player", "<a>")
        skins_store.save_skin("B", "system_monitor", "<b>")
        assert len(skins_store.list_skins("media_player")) == 1
        assert len(skins_store.list_skins()) == 2

    def test_save_once_reuses_identical_skin(self, skins_file):
        first, first_created = skins_store.save_skin_once(
            "Terminal", "media_player", "<div>skin</div>"
        )
        duplicate, duplicate_created = skins_store.save_skin_once(
            "Outro nome", "media_player", "<div>skin</div>"
        )

        assert first_created is True
        assert duplicate_created is False
        assert duplicate["id"] == first["id"]
        assert len(skins_store.list_skins()) == 1

    def test_find_matching_skin_requires_same_type_and_html(self, skins_file):
        saved = skins_store.save_skin("Terminal", "media_player", "<div>skin</div>")

        match = skins_store.find_matching_skin("media_player", "<div>skin</div>")

        assert match is not None
        assert match["id"] == saved["id"]
        assert skins_store.find_matching_skin("system_monitor", "<div>skin</div>") is None
        assert skins_store.find_matching_skin("media_player", "<div>outra</div>") is None

    def test_arquivo_corrompido_degrada_para_vazio(self, skins_file):
        skins_file.write_text("###", encoding="utf-8")
        assert skins_store.list_skins() == []
