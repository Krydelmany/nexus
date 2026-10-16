import importlib.util
from pathlib import Path

import pytest

import skins_store

_SPEC = importlib.util.spec_from_file_location(
    "seed_skins", Path(__file__).resolve().parent.parent / "scripts" / "seed_skins.py"
)
seed_skins = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(seed_skins)

HEADER = "<!-- nexus-skin\nname: Teste\nwidget_type: media_player\ndescription: Skin de teste.\n-->\n"


@pytest.fixture(autouse=True)
def isolated_store(tmp_path, monkeypatch):
    monkeypatch.setattr(skins_store, "_SKINS_FILE", str(tmp_path / "skins.json"))


def test_parse_skin_file_splits_metadata_from_html():
    skin = seed_skins.parse_skin_file(HEADER + "<div>oi</div>\n")

    assert skin == {
        "name": "Teste",
        "widget_type": "media_player",
        "description": "Skin de teste.",
        "html": "<div>oi</div>",
    }


@pytest.mark.parametrize(
    "text",
    [
        "<div>sem cabeçalho</div>",
        "<!-- nexus-skin\nname: X\n-->\n<div/>",
        "<!-- nexus-skin\nname: X\nwidget_type: timer\n-->\n<div/>",
        "<!-- nexus-skin\nname: X\nwidget_type: media_player\n-->\n",
    ],
)
def test_parse_skin_file_rejects_incomplete_files(text):
    with pytest.raises(ValueError):
        seed_skins.parse_skin_file(text)


def test_upsert_creates_then_updates_in_place_then_reports_unchanged():
    created, outcome = skins_store.upsert_skin("Teste", "media_player", "<p>v1</p>", "d")
    assert outcome == "created"

    updated, outcome = skins_store.upsert_skin("Teste", "media_player", "<p>v2</p>", "d")
    assert outcome == "updated"
    assert updated["id"] == created["id"]
    assert skins_store.get_skin(created["id"])["html"] == "<p>v2</p>"

    _, outcome = skins_store.upsert_skin("Teste", "media_player", "<p>v2</p>", "d")
    assert outcome == "unchanged"
    assert len(skins_store.list_skins()) == 1


def test_same_name_for_another_widget_type_is_a_separate_skin():
    skins_store.upsert_skin("Neon", "button_grid", "<p>a</p>")
    skins_store.upsert_skin("Neon", "system_monitor", "<p>b</p>")

    assert len(skins_store.list_skins()) == 2


def test_reference_skins_are_valid_and_pass_the_html_lint():
    from html_lint import lint_html

    results = seed_skins.seed()

    assert len(results) >= 6
    assert {outcome for _, _, outcome in results} == {"created"}
    for entry in skins_store.list_skins():
        html = skins_store.get_skin(entry["id"])["html"]
        assert lint_html(html) == [], f"{entry['name']}: {lint_html(html)}"
        assert "<!--" not in html.split("<style>")[0], "metadados não devem ir para o HTML da skin"
