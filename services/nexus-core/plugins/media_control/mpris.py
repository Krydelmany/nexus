"""
Nexus Core — media control no Linux via MPRIS (D-Bus).

Estratégia de detecção (sem dependência pip nova, tudo stdlib):
  1. playerctl (preferido; presente no Raspberry Pi OS / instalável);
  2. dbus-send (presente no Pi OS) falando direto com org.mpris.MediaPlayer2.<player>;
  3. nenhum dos dois -> MprisMixin._get_session() devolve None e o plugin responde
     erro estruturado.

Todas as chamadas usam subprocess com argumentos em lista (nunca shell) e timeout.
A sessão MPRIS expõe a MESMA forma que a sessão SMTC usada por state.py/plugin.py
(try_get_media_properties_async, get_timeline_properties, get_playback_info, ...),
então StateMixin/cache/should_persist_tick/on_tick seguem intocados.
"""
import re
import shutil
import subprocess
from datetime import timedelta
from types import SimpleNamespace

_TIMEOUT_S = 3.0
_SEP = '\x1f'  # unit separator: campos de metadata não colidem com '|' de títulos

_PLAYING = 4  # SystemMediaTransportControlsPlaybackStatus.PLAYING
_PAUSED = 5
_STOPPED = 3

_STRING_VALUE = r'string\s+"((?:[^"\\]|\\.)*)"'
_INT_VALUE = r'(?:int64|uint64|int32|uint32)\s+(\d+)'
_OBJECT_PATH = r'object path\s+"((?:[^"\\]|\\.)*)"'
_MPRIS_NAME_RE = re.compile(r'"(org\.mpris\.MediaPlayer2\.[A-Za-z0-9_.\-]+)"')


def _which(name: str) -> str | None:
    try:
        return shutil.which(name)
    except Exception:
        return None


def _run(cmd: list[str], timeout: float = _TIMEOUT_S) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.SubprocessError):
        return None


def _stdout(proc: subprocess.CompletedProcess | None) -> str:
    if proc is None or proc.returncode != 0:
        return ''
    return proc.stdout or ''


def _string_value(text: str) -> str | None:
    match = re.search(_STRING_VALUE, text or '')
    return match.group(1) if match else None


def _value_after(text: str, key: str, pattern: str) -> str | None:
    """Primeiro valor do tipo `pattern` que aparece depois da chave `key`."""
    if not text:
        return None
    pos = text.find(f'"{key}"')
    if pos < 0:
        return None
    match = re.search(pattern, text[pos:])
    return match.group(1) if match else None


def _int_or_zero(value: str | None) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0


def _int_value(text: str) -> int:
    match = re.search(_INT_VALUE, text or '')
    return int(match.group(1)) if match else 0


class PlayerctlBackend:
    """Backend preferido: playerctl cuida da descoberta do player ativo."""

    name = 'playerctl'

    @staticmethod
    def available() -> bool:
        return _which('playerctl') is not None

    def snapshot(self) -> dict | None:
        fmt = _SEP.join((
            '{{status}}', '{{playerName}}', '{{title}}', '{{artist}}', '{{album}}',
            '{{mpris:artUrl}}', '{{mpris:length}}', '{{position}}',
        ))
        out = _stdout(_run(['playerctl', 'metadata', '--format', fmt]))
        if not out:
            return None
        parts = out.rstrip('\n').split(_SEP)
        if len(parts) < 8:
            return None
        status, player, title, artist, album, art_url, length, position = parts[:8]
        return {
            'player': player,
            'status': status or 'Stopped',
            'title': title,
            'artist': artist,
            'album': album,
            'art_url': art_url,
            'length_us': _int_or_zero(length),
            'position_us': _int_or_zero(position),
        }

    def command(self, action: str) -> bool:
        cmd = {'play_pause': 'play-pause', 'next': 'next', 'previous': 'previous'}.get(action)
        if not cmd:
            return False
        proc = _run(['playerctl', cmd])
        return proc is not None and proc.returncode == 0

    def seek(self, position_us: int) -> bool:
        seconds = max(0, int(position_us)) / 1_000_000
        proc = _run(['playerctl', 'position', f'{seconds:.6f}'])
        return proc is not None and proc.returncode == 0


class DbusSendBackend:
    """Fallback: dbus-send direto no MPRIS (presente no Raspberry Pi OS)."""

    name = 'dbus-send'

    @staticmethod
    def available() -> bool:
        return _which('dbus-send') is not None

    def _player_name(self) -> str | None:
        out = _stdout(_run([
            'dbus-send', '--session', '--dest=org.freedesktop.DBus', '--type=method_call',
            '--print-reply', '/org/freedesktop/DBus', 'org.freedesktop.DBus.ListNames',
        ]))
        names = _MPRIS_NAME_RE.findall(out or '')
        return names[0] if names else None

    def _get(self, player: str, prop: str) -> str:
        return _stdout(_run([
            'dbus-send', '--session', '--print-reply', f'--dest={player}',
            '/org/mpris/MediaPlayer2', 'org.freedesktop.DBus.Properties.Get',
            'string:org.mpris.MediaPlayer2.Player', f'string:{prop}',
        ]))

    def snapshot(self) -> dict | None:
        player = self._player_name()
        if not player:
            return None
        status_text = self._get(player, 'PlaybackStatus')
        if not status_text:
            return None
        meta = self._get(player, 'Metadata')
        position_text = self._get(player, 'Position')
        return {
            'player': player,
            'status': _string_value(status_text) or 'Stopped',
            'title': _value_after(meta, 'xesam:title', _STRING_VALUE) or '',
            'artist': _value_after(meta, 'xesam:artist', _STRING_VALUE) or '',
            'album': _value_after(meta, 'xesam:album', _STRING_VALUE) or '',
            'art_url': _value_after(meta, 'mpris:artUrl', _STRING_VALUE) or '',
            'length_us': _int_or_zero(_value_after(meta, 'mpris:length', _INT_VALUE)),
            'position_us': _int_value(position_text),
        }

    def command(self, action: str) -> bool:
        player = self._player_name()
        method = {'play_pause': 'PlayPause', 'next': 'Next', 'previous': 'Previous'}.get(action)
        if not player or not method:
            return False
        proc = _run([
            'dbus-send', '--session', '--print-reply', f'--dest={player}',
            '/org/mpris/MediaPlayer2', f'org.mpris.MediaPlayer2.Player.{method}',
        ])
        return proc is not None and proc.returncode == 0

    def seek(self, position_us: int) -> bool:
        player = self._player_name()
        if not player:
            return False
        track_id = _value_after(self._get(player, 'Metadata'), 'mpris:trackid', _OBJECT_PATH)
        if not track_id:
            return False
        proc = _run([
            'dbus-send', '--session', '--print-reply', f'--dest={player}',
            '/org/mpris/MediaPlayer2', 'org.mpris.MediaPlayer2.Player.SetPosition',
            f'objpath:{track_id}', f'int64:{max(0, int(position_us))}',
        ])
        return proc is not None and proc.returncode == 0


def detect_backend() -> PlayerctlBackend | DbusSendBackend | None:
    """Melhor backend MPRIS disponível (playerctl > dbus-send > nenhum)."""
    for factory in (PlayerctlBackend, DbusSendBackend):
        try:
            backend = factory()
            if backend.available():
                return backend
        except Exception:
            continue
    return None


def get_art_url() -> str | None:
    """URL da capa do player ativo (usada pelo thumbnail_linux)."""
    backend = detect_backend()
    if backend is None:
        return None
    snapshot = backend.snapshot()
    return (snapshot or {}).get('art_url') or None


class MprisSession:
    """Sessão MPRIS com a mesma forma da sessão SMTC usada pelo StateMixin."""

    def __init__(self, backend: PlayerctlBackend | DbusSendBackend, snapshot: dict):
        self._backend = backend
        self._snapshot = snapshot
        self.source_app_user_model_id = snapshot.get('player') or ''

    async def try_get_media_properties_async(self):
        return SimpleNamespace(
            title=self._snapshot.get('title') or '',
            artist=self._snapshot.get('artist') or '',
            album_title=self._snapshot.get('album') or '',
            thumbnail=None,
        )

    def get_timeline_properties(self):
        return SimpleNamespace(
            start_time=timedelta(0),
            end_time=timedelta(microseconds=max(0, int(self._snapshot.get('length_us') or 0))),
            position=timedelta(microseconds=max(0, int(self._snapshot.get('position_us') or 0))),
        )

    def get_playback_info(self):
        status = self._snapshot.get('status') or ''
        value = _PLAYING if status == 'Playing' else (_PAUSED if status == 'Paused' else _STOPPED)
        return SimpleNamespace(playback_status=value)

    async def try_toggle_play_pause_async(self) -> None:
        if not self._backend.command('play_pause'):
            raise RuntimeError('play_pause failed')

    async def try_skip_next_async(self) -> None:
        if not self._backend.command('next'):
            raise RuntimeError('next failed')

    async def try_skip_previous_async(self) -> None:
        if not self._backend.command('previous'):
            raise RuntimeError('previous failed')

    async def try_change_playback_position_async(self, ticks: int) -> None:
        # ticks SMTC = unidades de 100ns; MPRIS/playerctl usa microssegundos.
        position_us = max(0, int(ticks)) // 10
        if not self._backend.seek(position_us):
            raise RuntimeError('seek failed')


class MprisMixin:
    async def _get_session(self) -> MprisSession | None:
        """Sessão do player MPRIS ativo (snapshot do tick) ou None."""
        backend = self._mpris_backend()
        if backend is None:
            return None
        snapshot = backend.snapshot()
        if not snapshot:
            return None
        return MprisSession(backend, snapshot)

    def _mpris_backend(self):
        backend = getattr(self, '_mpris_backend_cache', None)
        if backend is None:
            backend = detect_backend()
            # False = já procuramos e não há backend; evita re-probe a cada tick.
            self._mpris_backend_cache = backend if backend is not None else False
        return backend or None
