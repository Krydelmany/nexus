"""Testes do backend Linux de mídia (MPRIS) e volume — sem CLIs/hardware reais."""
import asyncio
import logging

import pytest

from plugins.media_control import linux_volume
from plugins.media_control import mpris
from plugins.media_control.volume import VolumeMixin


class _Completed:
    def __init__(self, stdout='', returncode=0, stderr=''):
        self.stdout = stdout
        self.returncode = returncode
        self.stderr = stderr


def _no_run(cmd, timeout=mpris._TIMEOUT_S):
    return _Completed()


# ---------------------------------------------------------------------------
# MPRIS — detecção de backend
# ---------------------------------------------------------------------------

def test_detect_backend_prefers_playerctl(monkeypatch):
    monkeypatch.setattr(mpris, '_which',
                        lambda name: '/usr/bin/playerctl' if name == 'playerctl' else None)
    assert isinstance(mpris.detect_backend(), mpris.PlayerctlBackend)


def test_detect_backend_falls_back_to_dbus_send(monkeypatch):
    monkeypatch.setattr(mpris, '_which',
                        lambda name: '/usr/bin/dbus-send' if name == 'dbus-send' else None)
    assert isinstance(mpris.detect_backend(), mpris.DbusSendBackend)


def test_detect_backend_none_without_clis(monkeypatch):
    monkeypatch.setattr(mpris, '_which', lambda name: None)
    assert mpris.detect_backend() is None


# ---------------------------------------------------------------------------
# MPRIS — playerctl (fake de subprocess, sem binário instalado)
# ---------------------------------------------------------------------------

def _playerctl_line(**overrides):
    fields = {
        'status': 'Playing', 'player': 'spotify', 'title': 'Song', 'artist': 'Artist',
        'album': 'Album', 'art_url': 'file:///tmp/cover.jpg', 'length': '210000000',
        'position': '15000000',
    }
    fields.update(overrides)
    return mpris._SEP.join(fields.values()) + '\n'


def test_playerctl_snapshot_parses_metadata(monkeypatch):
    calls = []

    def fake_run(cmd, timeout=mpris._TIMEOUT_S):
        calls.append(cmd)
        return _Completed(stdout=_playerctl_line())

    monkeypatch.setattr(mpris, '_run', fake_run)
    snapshot = mpris.PlayerctlBackend().snapshot()
    assert calls[0][:2] == ['playerctl', 'metadata']
    assert '--format' in calls[0]
    assert snapshot == {
        'player': 'spotify', 'status': 'Playing', 'title': 'Song', 'artist': 'Artist',
        'album': 'Album', 'art_url': 'file:///tmp/cover.jpg',
        'length_us': 210_000_000, 'position_us': 15_000_000,
    }


def test_playerctl_snapshot_returns_none_without_player(monkeypatch):
    monkeypatch.setattr(mpris, '_run', lambda cmd, timeout=mpris._TIMEOUT_S: _Completed(returncode=1))
    assert mpris.PlayerctlBackend().snapshot() is None


def test_playerctl_snapshot_tolerates_empty_position(monkeypatch):
    monkeypatch.setattr(mpris, '_run', lambda cmd, timeout=mpris._TIMEOUT_S:
                        _Completed(stdout=_playerctl_line(position='')))
    snapshot = mpris.PlayerctlBackend().snapshot()
    assert snapshot['position_us'] == 0
    assert snapshot['length_us'] == 210_000_000


def test_playerctl_commands_are_list_args_without_shell(monkeypatch):
    calls = []

    def fake_run(cmd, timeout=mpris._TIMEOUT_S):
        calls.append(cmd)
        return _Completed()

    monkeypatch.setattr(mpris, '_run', fake_run)
    backend = mpris.PlayerctlBackend()
    assert backend.command('play_pause') is True
    assert backend.command('next') is True
    assert backend.command('previous') is True
    assert backend.seek(12_500_000) is True
    assert calls == [
        ['playerctl', 'play-pause'],
        ['playerctl', 'next'],
        ['playerctl', 'previous'],
        ['playerctl', 'position', '12.500000'],
    ]


def test_run_invokes_subprocess_without_shell(monkeypatch):
    captured = {}

    def fake_subprocess_run(cmd, **kwargs):
        captured['cmd'] = cmd
        captured['kwargs'] = kwargs
        return _Completed()

    monkeypatch.setattr(mpris.subprocess, 'run', fake_subprocess_run)
    mpris._run(['playerctl', 'status'])
    assert captured['cmd'] == ['playerctl', 'status']
    assert captured['kwargs'].get('shell', False) is False
    assert 'timeout' in captured['kwargs']


# ---------------------------------------------------------------------------
# MPRIS — dbus-send (fallback)
# ---------------------------------------------------------------------------

_DBUS_NAMES = '   string "org.freedesktop.DBus"\n   string "org.mpris.MediaPlayer2.spotify"\n'


def test_dbus_send_snapshot_parses_properties(monkeypatch):
    responses = {
        'ListNames': _Completed(stdout=_DBUS_NAMES),
        'PlaybackStatus': _Completed(stdout='   variant       string "Playing"\n'),
        'Metadata': _Completed(stdout=(
            '   array [\n'
            '      dict entry(\n'
            '         string "mpris:trackid"\n'
            '         variant             object path "/org/mpris/MediaPlayer2/Track/7"\n'
            '      )\n'
            '      dict entry(\n'
            '         string "mpris:length"\n'
            '         variant             int64 210000000\n'
            '      )\n'
            '      dict entry(\n'
            '         string "xesam:title"\n'
            '         variant             string "Song"\n'
            '      )\n'
            '      dict entry(\n'
            '         string "xesam:artist"\n'
            '         variant             array [\n'
            '               string "Artist"\n'
            '            ]\n'
            '      )\n'
            '   ]\n'
        )),
        'Position': _Completed(stdout='   variant       int64 15000000\n'),
    }

    def fake_run(cmd, timeout=mpris._TIMEOUT_S):
        if any('ListNames' in part for part in cmd):
            return responses['ListNames']
        prop = cmd[-1].split(':', 1)[1]
        return responses[prop]

    monkeypatch.setattr(mpris, '_run', fake_run)
    snapshot = mpris.DbusSendBackend().snapshot()
    assert snapshot['player'] == 'org.mpris.MediaPlayer2.spotify'
    assert snapshot['status'] == 'Playing'
    assert snapshot['title'] == 'Song'
    assert snapshot['artist'] == 'Artist'
    assert snapshot['length_us'] == 210_000_000
    assert snapshot['position_us'] == 15_000_000


def test_dbus_send_seek_requires_track_id(monkeypatch):
    metadata = (
        '      dict entry(\n'
        '         string "mpris:trackid"\n'
        '         variant             object path "/org/mpris/MediaPlayer2/Track/7"\n'
        '      )\n'
    )
    calls = []

    def fake_run(cmd, timeout=mpris._TIMEOUT_S):
        calls.append(cmd)
        if any('ListNames' in part for part in cmd):
            return _Completed(stdout=_DBUS_NAMES)
        if cmd[-1] == 'string:Metadata':
            return _Completed(stdout=metadata)
        return _Completed(stdout='   variant       string "Playing"\n')

    monkeypatch.setattr(mpris, '_run', fake_run)
    backend = mpris.DbusSendBackend()
    assert backend.seek(12_500_000) is True
    assert calls[-1][-2:] == ['objpath:/org/mpris/MediaPlayer2/Track/7', 'int64:12500000']


# ---------------------------------------------------------------------------
# MPRIS — sessão com a mesma forma da sessão SMTC
# ---------------------------------------------------------------------------

class _RecordingBackend:
    def __init__(self, snapshot, commands_ok=True):
        self._snapshot = snapshot
        self.calls = []
        self._commands_ok = commands_ok

    def snapshot(self):
        return self._snapshot

    def command(self, action):
        self.calls.append(('command', action))
        return self._commands_ok

    def seek(self, position_us):
        self.calls.append(('seek', position_us))
        return self._commands_ok


def _snapshot(**overrides):
    snap = {
        'player': 'spotify', 'status': 'Playing', 'title': 'Song', 'artist': 'Artist',
        'album': 'Album', 'art_url': '', 'length_us': 210_000_000, 'position_us': 15_000_000,
    }
    snap.update(overrides)
    return snap


def test_mpris_session_exposes_smtc_shaped_state():
    snap = _snapshot()
    session = mpris.MprisSession(_RecordingBackend(snap), snap)
    info = asyncio.run(session.try_get_media_properties_async())
    assert (info.title, info.artist, info.album_title) == ('Song', 'Artist', 'Album')
    assert session.source_app_user_model_id == 'spotify'
    timeline = session.get_timeline_properties()
    assert timeline.start_time.total_seconds() == 0
    assert timeline.end_time.total_seconds() == 210
    assert timeline.position.total_seconds() == 15
    assert session.get_playback_info().playback_status == 4


def test_mpris_session_paused_and_stopped_statuses():
    paused = _snapshot(status='Paused')
    assert mpris.MprisSession(_RecordingBackend(paused), paused).get_playback_info().playback_status == 5
    stopped = _snapshot(status='Stopped')
    assert mpris.MprisSession(_RecordingBackend(stopped), stopped).get_playback_info().playback_status == 3


def test_mpris_session_commands_and_tick_seek_conversion():
    snap = _snapshot()
    backend = _RecordingBackend(snap)
    session = mpris.MprisSession(backend, snap)
    asyncio.run(session.try_toggle_play_pause_async())
    asyncio.run(session.try_skip_next_async())
    asyncio.run(session.try_skip_previous_async())
    asyncio.run(session.try_change_playback_position_async(125_000_000))
    assert backend.calls == [
        ('command', 'play_pause'), ('command', 'next'), ('command', 'previous'),
        ('seek', 12_500_000),
    ]


def test_mpris_session_raises_when_command_fails():
    snap = _snapshot()
    session = mpris.MprisSession(_RecordingBackend(snap, commands_ok=False), snap)
    with pytest.raises(RuntimeError):
        asyncio.run(session.try_toggle_play_pause_async())


def test_mpris_mixin_without_backend_returns_none_session(monkeypatch):
    class _Stub(mpris.MprisMixin):
        pass

    stub = _Stub()
    monkeypatch.setattr(mpris, 'detect_backend', lambda: None)
    assert asyncio.run(stub._get_session()) is None
    # backend ausente não é reprocurado a cada tick
    monkeypatch.setattr(mpris, 'detect_backend', lambda: pytest.fail('re-probe'))
    assert stub._mpris_backend() is None


# ---------------------------------------------------------------------------
# Volume — detecção em ordem e comandos
# ---------------------------------------------------------------------------

def test_volume_prefers_pactl_over_others(monkeypatch):
    monkeypatch.setattr(linux_volume, '_which', lambda name: f'/usr/bin/{name}')
    interface = linux_volume.create_volume_interface()
    assert isinstance(interface, linux_volume.PactlVolume)


def test_volume_falls_back_to_wpctl(monkeypatch):
    monkeypatch.setattr(linux_volume, '_which',
                        lambda name: '/usr/bin/wpctl' if name == 'wpctl' else None)
    interface = linux_volume.create_volume_interface()
    assert isinstance(interface, linux_volume.WpctlVolume)
    monkeypatch.setattr(linux_volume, '_run', lambda cmd, timeout=linux_volume._TIMEOUT_S:
                        _Completed(stdout='Volume: 0.65\n'))
    assert interface.GetMasterVolumeLevelScalar() == pytest.approx(0.65)


def test_volume_falls_back_to_amixer(monkeypatch):
    monkeypatch.setattr(linux_volume, '_which',
                        lambda name: '/usr/bin/amixer' if name == 'amixer' else None)
    interface = linux_volume.create_volume_interface()
    assert isinstance(interface, linux_volume.AmixerVolume)
    monkeypatch.setattr(linux_volume, '_run', lambda cmd, timeout=linux_volume._TIMEOUT_S:
                        _Completed(stdout='Front Left: Playback 75% [..] [on]\n'))
    assert interface.GetMasterVolumeLevelScalar() == pytest.approx(0.75)


def test_volume_none_when_no_cli(monkeypatch):
    monkeypatch.setattr(linux_volume, '_which', lambda name: None)
    assert linux_volume.create_volume_interface() is None


def test_pactl_get_and_set_use_list_args(monkeypatch):
    calls = []

    def fake_run(cmd, timeout=linux_volume._TIMEOUT_S):
        calls.append(cmd)
        if cmd[1] == 'get-sink-volume':
            return _Completed(stdout='Volume: front-left: 32768 /  50% / -18.06 dB\n')
        return _Completed()

    monkeypatch.setattr(linux_volume, '_which',
                        lambda name: '/usr/bin/pactl' if name == 'pactl' else None)
    monkeypatch.setattr(linux_volume, '_run', fake_run)
    interface = linux_volume.create_volume_interface()
    assert interface.GetMasterVolumeLevelScalar() == pytest.approx(0.5)
    interface.SetMasterVolumeLevelScalar(0.42, None)
    interface.SetMasterVolumeLevelScalar(1.5, None)
    assert calls[-2] == ['pactl', 'set-sink-volume', '@DEFAULT_SINK@', '42%']
    assert calls[-1] == ['pactl', 'set-sink-volume', '@DEFAULT_SINK@', '100%']


def test_pactl_missing_percent_raises(monkeypatch):
    monkeypatch.setattr(linux_volume, '_run',
                        lambda cmd, timeout=linux_volume._TIMEOUT_S: _Completed(returncode=1))
    with pytest.raises(RuntimeError):
        linux_volume.PactlVolume().GetMasterVolumeLevelScalar()


class _FakeVolume:
    def __init__(self, value):
        self.value = value

    def GetMasterVolumeLevelScalar(self):
        return self.value


class _VolumeStub(VolumeMixin):
    def __init__(self, interface):
        self._volume_iface = interface
        self.logger = logging.getLogger('test')


def test_current_volume_is_percent_and_defaults_to_50_when_broken():
    assert _VolumeStub(_FakeVolume(0.37))._get_current_volume() == 37

    class _Broken(VolumeMixin):
        def __init__(self):
            self._volume_iface = None
            self.logger = logging.getLogger('test')

        def _get_volume_interface(self):
            return None

    assert _Broken()._get_current_volume() == 50


# ---------------------------------------------------------------------------
# Integração: MediaControlPlugin no Linux com MPRIS fake
# ---------------------------------------------------------------------------

def test_media_plugin_linux_widget_state_with_fake_mpris(monkeypatch, tmp_path):
    from pathlib import Path

    from plugins.media_control import linux_volume as linux_volume_module
    from plugins.media_control import plugin as media_plugin

    monkeypatch.setattr(Path, 'home', staticmethod(lambda: tmp_path))
    snapshot = _snapshot(position_us=0)
    backend = _RecordingBackend(snapshot)
    monkeypatch.setattr(mpris, 'detect_backend', lambda: backend)
    monkeypatch.setattr(linux_volume_module, 'create_volume_interface', lambda: None)

    async def _noop(self, *args, **kwargs):
        return None

    monkeypatch.setattr(media_plugin.MediaControlPlugin, '_fetch_and_cache_thumbnail', _noop)
    plugin = media_plugin.MediaControlPlugin()

    result = asyncio.run(plugin.execute('create', {}))
    assert result['status'] == 'success'
    widget = result['widget']
    assert widget['type'] == 'media_player'
    assert widget['title'] == 'Song'
    assert widget['artist'] == 'Artist'
    assert widget['album'] == 'Album'
    assert widget['playing'] is True
    assert widget['duration_s'] == 210
    assert widget['volume'] == 50

    snapshot['position_us'] = 15_000_000
    ticked = asyncio.run(plugin.on_tick({'type': 'media_player', 'thumbnail_b64': None}))
    assert ticked['title'] == 'Song'
    assert ticked['playing'] is True
    assert ticked['position_s'] == 15

    assert asyncio.run(plugin.execute('play_pause', {}))['status'] == 'success'
    assert ('command', 'play_pause') in backend.calls


def test_media_plugin_linux_without_backend_returns_structured_error(monkeypatch, tmp_path):
    from pathlib import Path

    from plugins.media_control import plugin as media_plugin

    monkeypatch.setattr(Path, 'home', staticmethod(lambda: tmp_path))
    monkeypatch.setattr(mpris, 'detect_backend', lambda: None)
    plugin = media_plugin.MediaControlPlugin()
    result = asyncio.run(plugin.execute('play_pause', {}))
    assert result['status'] == 'error'
    assert result['message']


def test_run_in_linux_volume_invokes_subprocess_without_shell(monkeypatch):
    captured = {}

    def fake_subprocess_run(cmd, **kwargs):
        captured['cmd'] = cmd
        captured['kwargs'] = kwargs
        return _Completed()

    monkeypatch.setattr(linux_volume.subprocess, 'run', fake_subprocess_run)
    linux_volume._run(['pactl', 'get-sink-volume', '@DEFAULT_SINK@'])
    assert captured['cmd'] == ['pactl', 'get-sink-volume', '@DEFAULT_SINK@']
    assert captured['kwargs'].get('shell', False) is False
    assert 'timeout' in captured['kwargs']


# ---------------------------------------------------------------------------
# on_tick — capa de sessão encerrada não pode sobreviver a um restart
# ---------------------------------------------------------------------------

def test_on_tick_limpa_thumbnail_obsoleto_apos_restart(monkeypatch):
    """Bug real: com _last_sent_thumb vazio (backend recém-reiniciado), o branch
    "mantém o que já tem" preservava para sempre a capa da sessão anterior —
    o device dizia "Nenhuma mídia ativa" exibindo a arte antiga."""
    from plugins.media_control.plugin import _IDLE_TITLE, MediaControlPlugin

    plugin = MediaControlPlugin()

    async def fake_read_state():
        return {
            'title': _IDLE_TITLE, 'artist': '', 'album': '',
            'playing': False, 'position_s': 0, 'duration_s': 0,
            'thumbnail_b64': None,
        }

    monkeypatch.setattr(plugin, '_read_state', fake_read_state)
    monkeypatch.setattr(plugin, '_get_current_volume', lambda: 40)

    widget = {
        'type': 'media_player', 'id': 'media_player_main',
        'title': _IDLE_TITLE, 'artist': '', 'album': '', 'playing': False,
        'position_s': 0, 'duration_s': 0, 'volume': 40,
        'thumbnail_b64': 'AAABBBBCCCC',
    }

    out = asyncio.run(plugin.on_tick(widget))

    assert out['thumbnail_b64'] is None
