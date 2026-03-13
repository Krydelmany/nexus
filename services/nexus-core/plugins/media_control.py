from .base import BasePlugin

class MediaControlPlugin(BasePlugin):
    @property
    def namespace(self) -> str:
        return 'media'
        
    def get_tool_schema(self) -> dict:
        return {
            "name": "media_create_widget",
            "description": "Creates a widget to control media playback (play/pause, next, previous) or adjust the system volume.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "type": {
                        "type": "STRING",
                        "description": "The type of media control: 'volume_slider', 'play_pause', 'next', 'previous'",
                        "enum": ["volume_slider", "play_pause", "next", "previous"]
                    },
                    "label": {
                        "type": "STRING",
                        "description": "Optional label for the media control widget"
                    }
                },
                "required": ["type"]
            }
        }
        
    async def execute(self, action: str, args: dict) -> dict:
        self.logger.info(f"MediaControlPlugin executing -> Action: {action} | Args: {args}")
        
        control_type = args.get('type')
        label = args.get('label', "Media Control")
        
        if action == 'create_widget':
            if control_type == 'volume_slider':
                widget = {
                    "type": "slider",
                    "id": "slider_volume",
                    "label": label if label != "Media Control" else "System Volume",
                    "min": 0,
                    "max": 100,
                    "value": 50,
                    "action": {
                        "command": "media.set_volume"
                    }
                }
            else:
                icons = {
                    "play_pause": "⏯️",
                    "next": "⏭️",
                    "previous": "⏮️"
                }
                widget = {
                    "type": "button",
                    "id": f"btn_{control_type}",
                    "label": label if label != "Media Control" else control_type.replace('_', ' ').capitalize(),
                    "icon": icons.get(control_type, "🎵"),
                    "action": {
                        "command": f"media.{control_type}"
                    }
                }
                
            self.logger.info(f"[MEDIA WIDGET GENERATED]: {control_type}")
            return {"status": "success", "widget": widget}
            
        elif action in ['set_volume', 'play_pause', 'next', 'previous']:
            # Normal command execution handling when the widget is clicked (Tier 1 execution)
            self.logger.info(f"Executed media command: {action} on host OS")
            return {"status": "success", "message": f"Media command '{action}' processed."}
            
        else:
            self.logger.warning(f"MediaControlPlugin: Unknown action '{action}'")
            return {"status": "error", "message": f"Unknown action '{action}' in namespace '{self.namespace}'"}
