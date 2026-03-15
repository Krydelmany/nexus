import os
import sys
import asyncio
import base64
import time
from .base import BasePlugin


class MediaControlPlugin(BasePlugin):
    """
    Media Control Plugin — Full SMTC integration with real system control.
    
    Uses Windows SMTC (System Media Transport Controls) via WinRT to:
    - Get current track info (title, artist, album)
    - Get album art / thumbnail
    - Control playback (play/pause, next, previous, seek)
    - Control system volume via pycaw
    
    Exposes a single 'media_player' widget type that contains all info.
    """
    
    def __init__(self):
        super().__init__()
        self._cached_thumbnail_b64: str | None = None
        self._cached_thumbnail_title: str | None = None  # cache key
    
    @property
    def namespace(self) -> str:
        return 'media'
    
    # ── SMTC Helpers ─────────────────────────────────────────────

    async def _get_session(self):
        """Get the current SMTC media session, if any."""
        try:
            from winrt.windows.media.control import (
                GlobalSystemMediaTransportControlsSessionManager as MediaManager
            )
            manager = await MediaManager.request_async()
            return manager.get_current_session()
        except Exception as e:
            self.logger.error(f"SMTC session error: {e}")
            return None

    async def _get_media_state(self) -> dict:
        """Read everything from SMTC and return a flat dict."""
        session = await self._get_session()
        if not session:
            return {
                "playing": False,
                "title": "Nenhuma mídia ativa",
                "artist": "",
                "album": "",
                "position_s": 0,
                "duration_s": 0,
                "thumbnail_b64": None,
            }
        
        # Media properties
        info = await session.try_get_media_properties_async()
        title = info.title or "Mídia desconhecida"
        artist = info.artist or ""
        album = info.album_title or ""
        
        # Playback status (5 = Playing)
        playback = session.get_playback_info()
        is_playing = playback.playback_status == 4  # 4 = Playing
        
        # Timeline
        timeline = session.get_timeline_properties()
        position_s = int(timeline.position.total_seconds())
        duration_s = int(timeline.end_time.total_seconds())
        
        # Thumbnail (cached per title to avoid expensive re-reads)
        thumb_b64 = None
        if title != self._cached_thumbnail_title:
            thumb_b64 = await self._read_thumbnail(info.thumbnail)
            self._cached_thumbnail_b64 = thumb_b64
            self._cached_thumbnail_title = title
        else:
            thumb_b64 = self._cached_thumbnail_b64

        return {
            "playing": is_playing,
            "title": title,
            "artist": artist,
            "album": album,
            "position_s": position_s,
            "duration_s": duration_s,
            "thumbnail_b64": thumb_b64,
        }
    
    async def _read_thumbnail(self, thumbnail_ref) -> str | None:
        """Read SMTC thumbnail stream and return base64-encoded JPEG string."""
        if not thumbnail_ref:
            return None
        try:
            from winrt.windows.storage.streams import (
                DataReader, InputStreamOptions
            )
            stream = await thumbnail_ref.open_read_async()
            size = stream.size
            if size == 0:
                return None
            
            reader = DataReader(stream.get_input_stream_at(0))
            await reader.load_async(int(size))
            buffer = bytearray(int(size))
            reader.read_bytes(buffer)
            
            return base64.b64encode(bytes(buffer)).decode('ascii')
        except Exception as e:
            self.logger.error(f"Thumbnail read error: {e}")
            return None
    
    # ── Volume Helper ────────────────────────────────────────────
    
    def _get_volume_interface(self):
        """Get Windows audio endpoint via pycaw."""
        if sys.platform != 'win32':
            return None
        try:
            from ctypes import cast, POINTER
            from comtypes import CLSCTX_ALL
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
            
            devices = AudioUtilities.GetSpeakers()
            if not devices:
                return None
            interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            return cast(interface, POINTER(IAudioEndpointVolume))
        except Exception as e:
            self.logger.error(f"Volume interface error: {e}")
            return None
    
    def _get_current_volume(self) -> int:
        interface = self._get_volume_interface()
        if interface:
            try:
                return int(round(interface.GetMasterVolumeLevelScalar() * 100))
            except:
                pass
        return 50
    
    # ── Tool Schema ──────────────────────────────────────────────
    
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
    
    # ── Execute ──────────────────────────────────────────────────
    
    async def execute(self, action: str, args: dict) -> dict:
        self.logger.info(f"MediaControlPlugin executing -> Action: {action} | Args: {args}")
        
        if action == 'create':
            state = await self._get_media_state()
            volume = self._get_current_volume()
            
            widget = {
                "type": "media_player",
                "id": "media_player_main",
                "label": args.get("label", "Media Player"),
                # Live state from SMTC
                "title": state["title"],
                "artist": state["artist"],
                "album": state["album"],
                "playing": state["playing"],
                "position_s": state["position_s"],
                "duration_s": state["duration_s"],
                "thumbnail_b64": state["thumbnail_b64"],
                "volume": volume,
                # Actions for each button
                "actions": {
                    "play_pause": {"command": "media.play_pause"},
                    "next": {"command": "media.next"},
                    "previous": {"command": "media.previous"},
                    "set_volume": {"command": "media.set_volume"},
                    "seek": {"command": "media.seek"},
                }
            }
            
            self.logger.info(f"[MEDIA PLAYER WIDGET GENERATED]: {state['title']} by {state['artist']}")
            return {"status": "success", "widget": widget}
        
        # Playback controls via SMTC
        elif action == 'play_pause':
            session = await self._get_session()
            if session:
                try:
                    await session.try_toggle_play_pause_async()
                    return {"status": "success", "message": "Toggled play/pause"}
                except Exception as e:
                    return {"status": "error", "message": str(e)}
            # Fallback to media key
            try:
                import pyautogui
                pyautogui.press('playpause')
                return {"status": "success", "message": "Play/Pause via media key"}
            except:
                return {"status": "error", "message": "No media session"}
        
        elif action == 'next':
            session = await self._get_session()
            if session:
                try:
                    await session.try_skip_next_async()
                    return {"status": "success", "message": "Skipped to next"}
                except:
                    pass
            try:
                import pyautogui
                pyautogui.press('nexttrack')
                return {"status": "success", "message": "Next via media key"}
            except:
                return {"status": "error", "message": "Failed"}
        
        elif action == 'previous':
            session = await self._get_session()
            if session:
                try:
                    await session.try_skip_previous_async()
                    return {"status": "success", "message": "Skipped to previous"}
                except:
                    pass
            try:
                import pyautogui
                pyautogui.press('prevtrack')
                return {"status": "success", "message": "Previous via media key"}
            except:
                return {"status": "error", "message": "Failed"}
        
        elif action == 'set_volume':
            value = args.get('value')
            if value is None:
                return {"status": "error", "message": "Missing volume value"}
            interface = self._get_volume_interface()
            if interface:
                try:
                    interface.SetMasterVolumeLevelScalar(float(value) / 100.0, None)
                    return {"status": "success", "message": f"Volume set to {value}%"}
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
                    await session.try_change_playback_position_async(
                        int(timedelta(seconds=int(position)).total_seconds() * 10_000_000)
                    )
                    return {"status": "success", "message": f"Seeked to {position}s"}
                except Exception as e:
                    return {"status": "error", "message": str(e)}
            return {"status": "error", "message": "No media session"}
        
        else:
            return {"status": "error", "message": f"Unknown action '{action}'"}
    
    # ── on_tick: update media state every second ─────────────────
    
    async def on_tick(self, widget: dict) -> dict:
        """Called each second by tick_loop to refresh the media player widget."""
        if widget.get('type') != 'media_player':
            return widget
        
        try:
            state = await self._get_media_state()
            volume = self._get_current_volume()
            
            widget = {**widget}  # shallow copy
            widget["title"] = state["title"]
            widget["artist"] = state["artist"]
            widget["album"] = state["album"]
            widget["playing"] = state["playing"]
            widget["position_s"] = state["position_s"]
            widget["duration_s"] = state["duration_s"]
            widget["volume"] = volume
            # Only update thumbnail if changed
            if state["thumbnail_b64"]:
                widget["thumbnail_b64"] = state["thumbnail_b64"]
            
            return widget
        except Exception as e:
            self.logger.error(f"Media on_tick error: {e}")
            return widget
