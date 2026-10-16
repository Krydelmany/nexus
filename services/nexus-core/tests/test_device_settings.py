import asyncio
import logging

import api_routes
import device_settings_store as store
import pytest
from fastapi import FastAPI
from nexus_context import NexusContext


class _Socket:
    def __init__(self):
        self.events: list[tuple[str, dict]] = []

    async def emit(self, event: str, payload: dict, **_kwargs) -> None:
        self.events.append((event, payload))


@pytest.fixture(autouse=True)
def isolated_file(tmp_path, monkeypatch):
    monkeypatch.setattr(store, '_SETTINGS_FILE', str(tmp_path / 'device_settings.json'))


def test_defaults_follow_the_desktop_with_the_aura_on():
    assert store.device_settings_payload() == {
        'appearance': 'follow', 'desktop_mode': 'dark', 'aura': True,
        'background': 'plain', 'night_dim': False, 'mode': 'dark',
    }


def test_follow_mirrors_the_mode_the_desktop_reports():
    store.update_device_settings({'desktop_mode': 'light'})

    assert store.device_settings_payload()['mode'] == 'light'


def test_an_explicit_choice_ignores_the_desktop():
    store.update_device_settings({'appearance': 'dark', 'desktop_mode': 'light'})

    payload = store.device_settings_payload()
    assert payload['mode'] == 'dark'
    assert payload['desktop_mode'] == 'light'  # lembrado para quando voltar a "igual ao desktop"


def test_partial_updates_keep_the_other_fields():
    store.update_device_settings({'aura': False})
    store.update_device_settings({'appearance': 'light'})

    assert store.load_device_settings() == {
        'appearance': 'light', 'desktop_mode': 'dark', 'aura': False, 'background': 'plain', 'night_dim': False,
    }


@pytest.mark.parametrize('patch', [
    {'appearance': 'sepia'}, {'desktop_mode': 'auto'}, {'aura': 'sim'},
    {'background': 'xadrez'}, {'night_dim': 'talvez'},
])
def test_invalid_values_are_rejected(patch):
    with pytest.raises(ValueError):
        store.update_device_settings(patch)


def test_a_corrupted_file_falls_back_to_defaults(tmp_path, monkeypatch):
    path = tmp_path / 'broken.json'
    path.write_text('{nao é json', encoding='utf-8')
    monkeypatch.setattr(store, '_SETTINGS_FILE', str(path))

    assert store.load_device_settings() == store.DEFAULTS


def test_put_route_saves_and_tells_the_device_at_once():
    socket = _Socket()
    app = FastAPI()
    ctx = NexusContext(logger=logging.getLogger('test'), plugins={}, current_layout={'columns': 2, 'widgets': []})
    api_routes.register_api_routes(app, socket, ctx)
    endpoint = next(
        route.endpoint for route in app.routes
        if route.path == '/api/device/settings' and 'PUT' in getattr(route, 'methods', set())
    )

    response = asyncio.run(endpoint(api_routes.DeviceSettingsRequest(appearance='light')))

    assert response['status'] == 'ok'
    assert response['mode'] == 'light'
    assert socket.events == [('device_settings', {
        'appearance': 'light', 'desktop_mode': 'dark', 'aura': True,
        'background': 'plain', 'night_dim': False, 'mode': 'light',
    })]
    assert store.load_device_settings()['appearance'] == 'light'


def test_background_style_and_night_dim_are_stored():
    store.update_device_settings({'background': 'aurora', 'night_dim': True})

    payload = store.device_settings_payload()
    assert payload['background'] == 'aurora'
    assert payload['night_dim'] is True
