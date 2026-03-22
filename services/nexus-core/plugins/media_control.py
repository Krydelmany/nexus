import asyncio
import base64
from .base import BasePlugin


class MediaControlPlugin(BasePlugin):
    """
    Media Control Plugin — SMTC via polling direto.

    Estratégia: chama try_get_media_properties_async() todo tick (barato, IPC local).
    Detecta troca de música comparando título com cache.
    Thumbnail é relida apenas quando o título muda.
    Manager é mantido vivo; recriado apenas em falha.

    Por que polling em vez de eventos:
    - add_media_properties_changed do winrt Python é instável e pode não disparar
    - try_get_media_properties_async() é uma chamada IPC local (~1-5ms), sem overhead real
    - Elimina completamente a race condition "leu antes do SMTC atualizar"
    """

    def __init__(self):
        super().__init__()
        self._manager = None
        self._cached_thumbnail_b64: str | None = None
        self._cached_thumbnail_title: str | None = None
        self._last_state: dict = {
            "playing": False,
            "title": "Nenhuma mídia ativa",
            "artist": "",
            "album": "",
            "position_s": 0,
            "duration_s": 0,
            "thumbnail_b64": None,
        }
        self._volume_iface = None

    @property
    def namespace(self) -> str:
        return 'media'

    # ── SMTC Session ──────────────────────────────────────────

    async def _create_manager(self):
        """Cria manager SMTC. Chamado apenas no startup ou em falha."""
        try:
            from winrt.windows.media.control import (
                GlobalSystemMediaTransportControlsSessionManager as MediaManager
            )
            self._manager = await MediaManager.request_async()
            self.logger.info("SMTC manager criado")
            return self._manager.get_current_session()
        except Exception as e:
            self.logger.error(f"SMTC manager error: {e}")
            self._manager = None
            return None

    async def _get_session(self):
        """Retorna sessão ativa. Recria manager apenas em falha."""
        if self._manager is None:
            return await self._create_manager()
        try:
            return self._manager.get_current_session()
        except Exception:
            self._manager = None
            return await self._create_manager()

    # ── Leitura de estado ──────────────────────────────────────

    async def _read_state(self) -> dict:
        """
        Lê título, artista, timeline e playback do SMTC.
        Thumbnail é relida apenas quando o título muda.
        Retorna o último estado em cache em caso de falha.
        """
        no_media = {
            "playing": False,
            "title": "Nenhuma mídia ativa",
            "artist": "",
            "album": "",
            "position_s": 0,
            "duration_s": 0,
            "thumbnail_b64": None,
        }

        session = await self._get_session()
        if not session:
            return no_media

        # Lê metadados — IPC local, rápido
        info = None
        title = "Mídia desconhecida"
        artist = ""
        album = ""
        try:
            info = await session.try_get_media_properties_async()
            if info:
                title = info.title or title
                artist = info.artist or ""
                album = info.album_title or ""
        except Exception as e:
            self.logger.warning(f"SMTC properties error: {e}")
            # Em caso de erro, preserva estado anterior
            return self._last_state.copy()

        # Timeline e playback
        position_s, duration_s = self._read_timeline(session)
        is_playing = self._read_playback_status(session)

        # Thumbnail — relida apenas quando título muda (operação cara)
        thumb_b64 = self._cached_thumbnail_b64
        if title != self._cached_thumbnail_title:
            self.logger.info(f"Título mudou: '{self._cached_thumbnail_title}' → '{title}' — relendo thumbnail")
            new_thumb = await self._read_thumbnail(info.thumbnail if info else None)
            if new_thumb is not None:
                thumb_b64 = new_thumb
                self._cached_thumbnail_b64 = new_thumb
                self.logger.info(f"Thumbnail atualizado para: {title} ({len(new_thumb)} chars b64)")
            else:
                self.logger.warning(f"Thumbnail falhou para: {title}")
            # Atualiza o título cacheado mesmo que thumbnail falhe
            # para não tentar infinitamente para o mesmo título
            self._cached_thumbnail_title = title

        self._last_state = {
            "playing": is_playing,
            "title": title,
            "artist": artist,
            "album": album,
            "position_s": position_s,
            "duration_s": duration_s,
            "thumbnail_b64": thumb_b64,
        }

        return self._last_state.copy()

    def _read_timeline(self, session) -> tuple[int, int]:
        try:
            timeline = session.get_timeline_properties()
            return (
                int(timeline.position.total_seconds()),
                int(timeline.end_time.total_seconds()),
            )
        except Exception as e:
            self.logger.warning(f"SMTC timeline error: {e}")
            return 0, 0

    def _read_playback_status(self, session) -> bool:
        try:
            playback = session.get_playback_info()
            return playback.playback_status == 4  # 4 = Playing
        except Exception as e:
            self.logger.warning(f"SMTC playback error: {e}")
            return False

    async def _read_thumbnail(self, thumbnail_ref) -> str | None:
        """Lê stream de thumbnail do SMTC → base64."""
        if not thumbnail_ref:
            self.logger.warning("Thumbnail ref is None")
            return None
        try:
            from winrt.windows.storage.streams import DataReader
            stream = await thumbnail_ref.open_read_async()
            size = stream.size
            if size == 0:
                self.logger.warning("Thumbnail stream vazio")
                return None

            reader = DataReader(stream.get_input_stream_at(0))
            await reader.load_async(int(size))
            buf = bytearray(int(size))
            reader.read_bytes(buf)
            return base64.b64encode(bytes(buf)).decode('ascii')
        except Exception as e:
            self.logger.error(f"Thumbnail read error: {type(e).__name__}: {e}")
            return None

    # ── Volume ────────────────────────────────────────────────

    def _get_volume_interface(self):
        if self._volume_iface is not None:
            try:
                self._volume_iface.GetMasterVolumeLevelScalar()
                return self._volume_iface
            except Exception:
                self._volume_iface = None
        try:
            from ctypes import cast, POINTER
            from comtypes import CLSCTX_ALL
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

            devices = AudioUtilities.GetSpeakers()
            if not devices:
                return None
            raw_device = getattr(devices, '_dev', devices)
            interface = raw_device.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            self._volume_iface = cast(interface, POINTER(IAudioEndpointVolume))
            return self._volume_iface
        except Exception as e:
            self.logger.error(f"Volume interface error: {e}")
            return None

    def _get_current_volume(self) -> int:
        interface = self._get_volume_interface()
        if interface:
            try:
                return int(round(interface.GetMasterVolumeLevelScalar() * 100))
            except Exception:
                pass
        return 50

    # ── Tool Schema ───────────────────────────────────────────

    def get_tool_schema(self) -> dict:
        return {
            "name": "media_create",
            "description": (
                "Creates a media control widget on the device screen. "
                "This is a SINGLE rich widget that shows the current playing media "
                "(track name, artist, album art, progress bar, playback controls, and volume). "
                "It auto-updates in real time via SMTC (System Media Transport Controls). "
                "No parameters needed — just call it."
            ),
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "label": {
                        "type": "STRING",
                        "description": "Custom label (optional, defaults to 'Media Player')"
                    }
                },
                "required": []
            }
        }

    # ── Execute ───────────────────────────────────────────────

    async def execute(self, action: str, args: dict) -> dict:
        self.logger.info(f"MediaControl -> {action} | {args}")

        if action == 'create':
            state = await self._read_state()
            volume = self._get_current_volume()

            widget = {
                "type": "media_player",
                "id": "media_player_main",
                "label": args.get("label", "Media Player"),
                "title": state["title"],
                "artist": state["artist"],
                "album": state["album"],
                "playing": state["playing"],
                "position_s": state["position_s"],
                "duration_s": state["duration_s"],
                "thumbnail_b64": state["thumbnail_b64"],
                "volume": volume,
                "actions": {
                    "play_pause": {"command": "media.play_pause"},
                    "next": {"command": "media.next"},
                    "previous": {"command": "media.previous"},
                    "set_volume": {"command": "media.set_volume"},
                    "seek": {"command": "media.seek"},
                }
            }
            return {"status": "success", "widget": widget}

        elif action in ('play_pause', 'next', 'previous'):
            session = await self._get_session()
            if session:
                try:
                    if action == 'play_pause':
                        await session.try_toggle_play_pause_async()
                    elif action == 'next':
                        await session.try_skip_next_async()
                        # Invalida cache de thumbnail para forçar releitura quando título mudar
                        self._cached_thumbnail_title = None
                    elif action == 'previous':
                        await session.try_skip_previous_async()
                        self._cached_thumbnail_title = None
                    return {"status": "success", "message": f"{action} ok"}
                except Exception as e:
                    self.logger.warning(f"SMTC {action} failed: {e}")

            # Fallback: media keys
            try:
                import pyautogui
                key = {'play_pause': 'playpause', 'next': 'nexttrack', 'previous': 'prevtrack'}[action]
                pyautogui.press(key)
                if action in ('next', 'previous'):
                    self._cached_thumbnail_title = None
                return {"status": "success", "message": f"{action} via media key"}
            except Exception:
                return {"status": "error", "message": f"{action} failed"}

        elif action == 'set_volume':
            value = args.get('value')
            if value is None:
                return {"status": "error", "message": "Missing volume value"}
            interface = self._get_volume_interface()
            if interface:
                try:
                    interface.SetMasterVolumeLevelScalar(float(value) / 100.0, None)
                    return {"status": "success", "message": f"Volume {value}%"}
                except Exception as e:
                    return {"status": "error", "message": f"Volume error: {e}"}
            return {"status": "error", "message": "Volume not available"}

        elif action == 'seek':
            position = args.get('position_s')
            if position is None:
                return {"status": "error", "message": "Missing position"}
            session = await self._get_session()
            if session:
                try:
                    from datetime import timedelta
                    ticks = int(timedelta(seconds=int(position)).total_seconds() * 10_000_000)
                    await session.try_change_playback_position_async(ticks)
                    return {"status": "success", "message": f"Seeked to {position}s"}
                except Exception as e:
                    return {"status": "error", "message": str(e)}
            return {"status": "error", "message": "No media session"}

        return {"status": "error", "message": f"Unknown action '{action}'"}

    # ── on_tick ───────────────────────────────────────────────

    async def on_tick(self, widget: dict) -> dict:
        if widget.get('type') != 'media_player':
            return widget

        try:
            state = await self._read_state()
        except Exception as e:
            self.logger.error(f"on_tick error: {e}")
            return widget

        volume = self._get_current_volume()

        return {
            **widget,
            "title": state["title"],
            "artist": state["artist"],
            "album": state["album"],
            "playing": state["playing"],
            "position_s": state["position_s"],
            "duration_s": state["duration_s"],
            "volume": volume,
            "thumbnail_b64": state["thumbnail_b64"] or widget.get("thumbnail_b64"),
        }
