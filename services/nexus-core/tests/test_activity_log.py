"""Diário de atividade: o que aconteceu no painel, em linguagem humana.

Todos os testes redirecionam o arquivo para tmp_path — nunca tocam em logs/ reais.
"""
import asyncio
import json
import logging

import pytest

import activity_log
import layout_store


@pytest.fixture
def journal(tmp_path, monkeypatch):
    monkeypatch.setattr(activity_log, "_FILE", tmp_path / "activity.jsonl")
    activity_log.reset()
    yield tmp_path / "activity.jsonl"
    activity_log.reset()


class TestRecord:
    def test_stores_a_human_event_with_defaults(self, journal):
        event = activity_log.record("widget_resized", "Widget redimensionado", category="panel",
                                    detail="Timer → grande")

        assert event["kind"] == "widget_resized"
        assert event["title"] == "Widget redimensionado"
        assert event["detail"] == "Timer → grande"
        assert event["category"] == "panel"
        assert event["actor"] == "user"
        assert event["severity"] == "info"
        assert event["id"] and event["ts"].endswith("Z")

    def test_persists_one_json_line_per_event(self, journal):
        activity_log.record("a", "A", category="panel")
        activity_log.record("b", "B", category="system", severity="warning")

        lines = journal.read_text(encoding="utf-8").splitlines()
        assert [json.loads(line)["kind"] for line in lines] == ["a", "b"]

    def test_clips_long_text_so_a_prompt_cannot_flood_the_log(self, journal):
        event = activity_log.record("x", "T" * 500, category="panel", detail="D" * 900)

        assert len(event["title"]) <= 120
        assert len(event["detail"]) <= 240
        assert event["detail"].endswith("…")

    def test_rejects_unknown_labels_instead_of_storing_garbage(self, journal):
        event = activity_log.record("x", "T", category="nope", severity="loud", actor="alien")

        assert (event["category"], event["severity"], event["actor"]) == ("system", "info", "system")

    def test_never_raises_when_the_disk_is_unavailable(self, tmp_path, monkeypatch):
        blocked = tmp_path / "is-a-file"
        blocked.write_text("x")
        monkeypatch.setattr(activity_log, "_FILE", blocked / "activity.jsonl")
        activity_log.reset()

        event = activity_log.record("x", "T", category="panel")

        assert event["title"] == "T"  # ainda devolve o evento (fica só em memória)


class TestActor:
    def test_defaults_to_the_user_and_switches_inside_the_block_only(self, journal):
        with activity_log.acting_as("assistant"):
            inside = activity_log.record("a", "A", category="panel")
        outside = activity_log.record("b", "B", category="panel")

        assert inside["actor"] == "assistant"
        assert outside["actor"] == "user"


class TestListing:
    def test_lists_newest_first_and_filters_by_category(self, journal):
        activity_log.record("1", "um", category="panel")
        activity_log.record("2", "dois", category="device")
        activity_log.record("3", "tres", category="panel")

        everything = activity_log.list_events()
        panel = activity_log.list_events(category="panel")

        assert [e["kind"] for e in everything["events"]] == ["3", "2", "1"]
        assert [e["kind"] for e in panel["events"]] == ["3", "1"]
        assert everything["total"] == 3 and panel["total"] == 2

    def test_problems_are_the_warnings_and_errors(self, journal):
        activity_log.record("ok", "ok", category="panel")
        activity_log.record("w", "w", category="device", severity="warning")
        activity_log.record("e", "e", category="assistant", severity="error")

        problems = activity_log.list_events(problems_only=True)

        assert [e["kind"] for e in problems["events"]] == ["e", "w"]

    def test_pages_backwards_with_before(self, journal):
        ids = [activity_log.record(str(i), str(i), category="panel")["id"] for i in range(5)]

        page = activity_log.list_events(limit=2, before=ids[3])

        assert [e["kind"] for e in page["events"]] == ["2", "1"]

    def test_clamps_the_page_size(self, journal):
        for i in range(3):
            activity_log.record(str(i), str(i), category="panel")

        assert len(activity_log.list_events(limit=0)["events"]) == 1
        assert len(activity_log.list_events(limit=10_000)["events"]) == 3


class TestRetention:
    def test_keeps_only_the_most_recent_events(self, journal, monkeypatch):
        monkeypatch.setattr(activity_log, "MAX_EVENTS", 5)
        monkeypatch.setattr(activity_log, "_COMPACT_EVERY", 2)
        activity_log.reset()
        for i in range(12):
            activity_log.record(str(i), str(i), category="panel")

        kinds = [e["kind"] for e in activity_log.list_events(limit=200)["events"]]

        assert kinds == ["11", "10", "9", "8", "7"]
        # O arquivo não cresce sem limite: compactado em lotes.
        assert len(journal.read_text(encoding="utf-8").splitlines()) <= 5 + 2

    def test_reloads_history_from_disk_after_a_restart(self, journal):
        activity_log.record("before-restart", "antes", category="panel")
        activity_log.reset()

        events = activity_log.list_events()["events"]

        assert [e["kind"] for e in events] == ["before-restart"]

    def test_skips_corrupt_lines_when_loading(self, journal):
        journal.write_text('{"id":"a","ts":"2026-01-01T00:00:00Z","kind":"ok","title":"ok","category":"panel",'
                           '"actor":"user","severity":"info"}\nnot json\n', encoding="utf-8")
        activity_log.reset()

        assert [e["kind"] for e in activity_log.list_events()["events"]] == ["ok"]

    def test_clear_empties_memory_and_disk(self, journal):
        activity_log.record("x", "x", category="panel")

        activity_log.clear()

        assert activity_log.list_events()["events"] == []
        assert journal.read_text(encoding="utf-8") == ""


class TestBroadcast:
    def test_pushes_each_new_event_to_connected_clients(self, journal):
        sent = []

        class Socket:
            async def emit(self, event, payload):
                sent.append((event, payload))

        async def scenario():
            activity_log.configure_broadcast(Socket())
            activity_log.record("live", "ao vivo", category="panel")
            await asyncio.sleep(0)  # deixa a task de emit rodar

        asyncio.run(scenario())

        assert sent and sent[0][0] == "activity_event"
        assert sent[0][1]["kind"] == "live"
        activity_log.configure_broadcast(None)


class TestLayoutHook:
    @pytest.fixture
    def layout_files(self, tmp_path, monkeypatch):
        monkeypatch.setattr(layout_store, "LAYOUT_FILE", str(tmp_path / "layout.json"))
        monkeypatch.setattr(layout_store, "LAYOUT_BACKUP", str(tmp_path / "layout.json.bak"))
        monkeypatch.setattr(layout_store, "LAYOUT_HISTORY_FILE", str(tmp_path / "history.json"))
        monkeypatch.setattr(layout_store, "LAYOUT_REDO_FILE", str(tmp_path / "redo.json"))

    LAYOUT = {"columns": 2, "widgets": []}

    def test_a_named_layout_change_becomes_a_panel_event(self, journal, layout_files):
        layout_store.save_layout(self.LAYOUT, summary="Redimensionando 'Timer' para large",
                                 operation="resize_widget")

        event = activity_log.list_events()["events"][0]
        assert event["category"] == "panel"
        assert event["kind"] == "resize_widget"
        assert event["title"] == "Widget redimensionado"
        assert event["detail"] == "Redimensionando 'Timer' para large"

    def test_tick_checkpoints_and_interactive_state_are_not_noise(self, journal, layout_files):
        layout_store.save_layout(self.LAYOUT, _skip_history=True)  # checkpoint do runtime
        layout_store.save_layout(self.LAYOUT, summary="estado", operation="html_widget_state",
                                 _skip_history=True)

        assert activity_log.list_events()["events"] == []

    def test_undo_and_redo_are_recorded_even_though_they_skip_history(self, journal, layout_files):
        layout_store.save_layout(self.LAYOUT, summary="Última operação desfeita", operation="rollback",
                                 _skip_history=True)

        assert activity_log.list_events()["events"][0]["title"] == "Alteração desfeita"

    def test_an_unknown_operation_still_gets_a_readable_title(self, journal, layout_files):
        layout_store.save_layout(self.LAYOUT, summary="algo novo", operation="swap_widgets")

        assert activity_log.list_events()["events"][0]["title"] == "Painel atualizado"

    def test_the_actor_comes_from_whoever_is_acting(self, journal, layout_files):
        with activity_log.acting_as("device"):
            layout_store.save_layout(self.LAYOUT, summary="Botão atualizou widget x", operation="button_press")

        assert activity_log.list_events()["events"][0]["actor"] == "device"

    def test_a_failed_save_records_nothing(self, journal, layout_files):
        assert layout_store.save_layout({}, summary="x", operation="resize_widget") is False
        assert activity_log.list_events()["events"] == []


def test_module_logger_is_namespaced():
    assert logging.getLogger("nexus.activity_log").name == "nexus.activity_log"
