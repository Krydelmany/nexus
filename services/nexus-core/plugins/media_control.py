import os
import sys
import asyncio
from .base import BasePlugin

class MediaControlPlugin(BasePlugin):
    @property
    def namespace(self) -> str:
        return 'media'
        
    def _get_volume_interface(self):
        """Helper to get the Windows Audio interface via pycaw."""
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
            self.logger.error(f"Failed to get volume interface: {e}")
            return None

    def get_current_volume(self) -> int:
        """Returns the current system volume (0-100)."""
        interface = self._get_volume_interface()
        if interface:
            try:
                return int(round(interface.GetMasterVolumeLevelScalar() * 100))
            except:
                pass
        return 50

    def get_tool_schema(self) -> dict:
        return {
            "name": "media_create",
            "description": (
                "Creates media control widgets for the device. "
                "Use preset='complete' to create a full dashboard (Volume + Playback controls). "
                "Use preset='single' for specific controls."
            ),
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "preset": {
                        "type": "STRING",
                        "description": "The layout preset: 'complete' (full panel) or 'single' (specific widget).",
                        "enum": ["complete", "single"]
                    },
                    "type": {
                        "type": "STRING",
                        "description": "Specific control (only if preset='single'): 'volume_slider', 'play_pause', 'next', 'previous'",
                        "enum": ["volume_slider", "play_pause", "next", "previous"]
                    },
                    "label": {
                        "type": "STRING",
                        "description": "Custom label for the widget."
                    }
                },
                "required": []
            }
        }
        
    async def execute(self, action: str, args: dict) -> dict:
        self.logger.info(f"MediaControlPlugin executing -> Action: {action} | Args: {args}")
        
        # 1. Widget Creation Logic
        if action == 'create':
            preset = args.get('preset', 'single')
            control_type = args.get('type', 'volume_slider')
            label = args.get('label', '')
            curr_vol = self.get_current_volume()
            
            if preset == 'complete':
                widgets = [
                    {
                        "type": "slider",
                        "id": "slider_volume",
                        "label": "Volume do Sistema",
                        "min": 0,
                        "max": 100,
                        "value": curr_vol,
                        "action": { "command": "media.set_volume" }
                    },
                    {
                        "type": "button",
                        "id": "btn_previous",
                        "label": "Anterior",
                        "icon": "⏮️",
                        "action": { "command": "media.previous" }
                    },
                    {
                        "type": "button",
                        "id": "btn_play_pause",
                        "label": "Play / Pause",
                        "icon": "⏯️",
                        "action": { "command": "media.play_pause" }
                    },
                    {
                        "type": "button",
                        "id": "btn_next",
                        "label": "Próxima",
                        "icon": "⏭️",
                        "action": { "command": "media.next" }
                    }
                ]
                self.logger.info("[MEDIA COMPLETE DASHBOARD GENERATED]")
                return {"status": "success", "widgets": widgets}
            
            else:
                if control_type == 'volume_slider':
                    widget = {
                        "type": "slider",
                        "id": "slider_volume",
                        "label": label or "Volume do Sistema",
                        "min": 0,
                        "max": 100,
                        "value": curr_vol,
                        "action": { "command": "media.set_volume" }
                    }
                else:
                    icons = {"play_pause": "⏯️", "next": "⏭️", "previous": "⏮️"}
                    labels = {"play_pause": "Play / Pause", "next": "Próxima", "previous": "Anterior"}
                    widget = {
                        "type": "button",
                        "id": f"btn_{control_type}",
                        "label": label or labels.get(control_type, control_type.capitalize()),
                        "icon": icons.get(control_type, "🎵"),
                        "action": { "command": f"media.{control_type}" }
                    }
                return {"status": "success", "widget": widget}

        # 2. Real Execution Logic (Tier 1 Control)
        elif action == 'set_volume':
            # Value comes from the slider in args
            value = args.get('value')
            if value is None:
                return {"status": "error", "message": "Missing volume value"}
                
            interface = self._get_volume_interface()
            if interface:
                try:
                    interface.SetMasterVolumeLevelScalar(float(value) / 100.0, None)
                    return {"status": "success", "message": f"Volume set to {value}%"}
                except Exception as e:
                    return {"status": "error", "message": f"Volume control error: {e}"}
            return {"status": "error", "message": "Volume control not available on this system"}

        elif action in ['play_pause', 'next', 'previous']:
            try:
                import pyautogui
                key_map = {
                    'play_pause': 'playpause',
                    'next': 'nexttrack',
                    'previous': 'prevtrack'
                }
                pyautogui.press(key_map.get(action))
                return {"status": "success", "message": f"Media {action} executed"}
            except Exception as e:
                self.logger.error(f"PyAutoGUI error: {e}")
                return {"status": "error", "message": "Failed to execute media key"}
            
        else:
            self.logger.warning(f"MediaControlPlugin: Unknown action '{action}'")
            return {"status": "error", "message": f"Unknown action '{action}'"}
