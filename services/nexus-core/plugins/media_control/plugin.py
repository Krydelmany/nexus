import asyncio
import sys
from pathlib import Path

from ..base import BasePlugin
from .state import StateMixin
from .volume import VolumeMixin

if sys.platform.startswith('linux'):
    # Linux: MPRIS via playerctl/dbus-send + capa por mpris:artUrl.
    from .mpris import MprisMixin as SessionMixin
    from .thumbnail_linux import LinuxThumbnailMixin as ThumbnailMixin
else:
    # Windows: SMTC/WinRT (comportamento inalterado).
    from .session import SMTCMixin as SessionMixin
    from .thumbnail import ThumbnailMixin as ThumbnailMixin

# Título-sentinela do estado ocioso. O frontend espelha este literal em
# shared-types/MEDIA_IDLE_TITLE (device e previews usam para não exibir capa
# de sessão encerrada).
_IDLE_TITLE = 'Nenhuma mídia ativa'


class MediaControlPlugin(StateMixin, ThumbnailMixin, VolumeMixin, SessionMixin, BasePlugin):
    """
    Media Control Plugin — sessão de mídia do sistema via polling direto.

    Backend por plataforma (mesma fachada/estado):
    - Windows: SMTC/WinRT (try_get_media_properties_async a cada tick).
    - Linux: MPRIS via playerctl (preferido) ou dbus-send (fallback).

    Estratégia:
    - Lê metadados/timeline todo tick.
    - Detecta troca de música comparando título com cache interno.
    - Thumbnail é baixada em background numa thread separada quando o título muda.
    """

    @property
    def widget_type(self) -> str:
        return 'media_player'

    @property
    def is_singleton(self) -> bool:
        return True

    def should_persist_tick(self, widget: dict) -> bool:
        # Posição/faixa/volume são lidos novamente do SMTC ao iniciar.
        return False

    def __init__(self):
        super().__init__()
        self._manager = None
        self._thumb_cache_dir = Path.home() / '.nexus' / 'thumbs'
        self._thumb_cache_dir.mkdir(parents=True, exist_ok=True)
        self._cleanup_cache()
        self._cached_thumbnail_b64: str | None = None
        self._cached_thumbnail_title: str | None = None
        self._fetching_thumb = False
        self._last_source_app: str | None = None
        self._last_sent_thumb: str | None = None
        self._last_state: dict = {
            "playing": False,
            "title": _IDLE_TITLE,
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

    # ── Tool Schema ───────────────────────────────────────────

    def get_tool_schema(self) -> dict:
        return {
            "name": "media_create",
            "description": (
                "Creates a media control widget on the device screen. "
                "This is a SINGLE rich widget that shows the current playing media "
                "(track name, artist, album art, progress bar, playback controls, and volume). "
                "It auto-updates in real time from the system media session. "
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

    # ── Actions (comandos chamáveis por botões/decks) ─────────

    def get_actions(self) -> list[dict]:
        # Todas globais: controlam o SMTC do sistema, sem precisar de widget-alvo.
        return [
            {'action': 'play_pause', 'label': 'Play / Pausar',  'scope': 'global'},
            {'action': 'next',       'label': 'Próxima faixa',  'scope': 'global'},
            {'action': 'previous',   'label': 'Faixa anterior', 'scope': 'global'},
            {'action': 'set_volume', 'label': 'Definir volume', 'scope': 'global',
             'args_schema': {'value': 'int 0-100'}},
            {'action': 'seek',       'label': 'Ir para posição', 'scope': 'global',
             'args_schema': {'position_s': 'int (segundos)'}},
        ]

    # ── Execute ───────────────────────────────────────────────

    async def execute(self, action: str, args: dict) -> dict:
        self.logger.info('MediaControl -> %s | %s', action, args)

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
                        self._cached_thumbnail_title = None
                        asyncio.create_task(self._prefetch_after_skip())
                    elif action == 'previous':
                        await session.try_skip_previous_async()
                        self._cached_thumbnail_title = None
                        asyncio.create_task(self._prefetch_after_skip())
                    return {"status": "success", "message": f"{action} ok"}
                except Exception as e:
                    self.logger.warning('Media session %s failed: %s', action, e)

            if sys.platform == 'win32':
                # Fallback: media keys (pyautogui vem de requirements-windows)
                try:
                    import pyautogui
                    key = {'play_pause': 'playpause', 'next': 'nexttrack', 'previous': 'prevtrack'}[action]
                    pyautogui.press(key)
                    if action in ('next', 'previous'):
                        self._cached_thumbnail_title = None
                        asyncio.create_task(self._prefetch_after_skip())
                    return {"status": "success", "message": f"{action} via media key"}
                except Exception:
                    return {"status": "error", "message": f"{action} failed"}

            return {"status": "error",
                    "message": f"{action} falhou: nenhum player de mídia ativo"}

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
                    timeline = session.get_timeline_properties()
                    start_sec = int(timeline.start_time.total_seconds()) if timeline else 0
                    
                    # Convert to absolute time by adding start_time
                    absolute_pos = start_sec + int(position)
                    
                    ticks = int(timedelta(seconds=absolute_pos).total_seconds() * 10_000_000)
                    await session.try_change_playback_position_async(ticks)
                    
                    # Atualiza o state local p/ diminuir delay
                    self._last_state['position_s'] = int(position)
                    self._cached_thumbnail_title = None

                    return {"status": "success", "message": f"Seeked to {position}s"}
                except Exception as e:
                    return {"status": "error", "message": str(e)}
            return {"status": "error", "message": "No media session"}

        return {"status": "error", "message": f"Unknown action '{action}'"}

    # ── Pre-fetch ─────────────────────────────────────────────

    async def _prefetch_after_skip(self):
        """Espera SMTC atualizar e dispara download da thumbnail cedo."""
        await asyncio.sleep(0.5)
        try:
            await self._read_state()
        except Exception:
            pass

    # ── on_tick ───────────────────────────────────────────────

    async def on_tick(self, widget: dict) -> dict:
        if widget.get('type') != 'media_player':
            return widget

        try:
            state = await self._read_state()
        except Exception as e:
            self.logger.error('on_tick error: %s', e)
            return widget

        volume = self._get_current_volume()

        # Mantém thumbnail anterior apenas se há mídia ativa (evita mostrar capa de sessão encerrada)
        has_active_media = state["title"] != _IDLE_TITLE
        thumbnail = state["thumbnail_b64"] or (widget.get("thumbnail_b64") if has_active_media else None)

        # Só envia thumbnail_b64 quando mudou (evita ~200KB/s redundante).
        # ATENÇÃO: com thumbnail calculado None, o que está no layout é lixo de
        # sessão encerrada (ex: sobrou de antes de um restart do backend, quando
        # _last_sent_thumb volta a None) — precisa ser LIMPO, não preservado.
        last_sent = getattr(self, '_last_sent_thumb', None)
        if thumbnail == last_sent:
            thumb_to_send = widget.get("thumbnail_b64") if thumbnail else None
        else:
            self._last_sent_thumb = thumbnail
            thumb_to_send = thumbnail

        return {
            **widget,
            "title": state["title"],
            "artist": state["artist"],
            "album": state["album"],
            "playing": state["playing"],
            "position_s": state["position_s"],
            "duration_s": state["duration_s"],
            "volume": volume,
            "thumbnail_b64": thumb_to_send,
        }
