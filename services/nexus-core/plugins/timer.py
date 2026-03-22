from .base import BasePlugin
import uuid

class TimerPlugin(BasePlugin):
    def __init__(self):
        super().__init__()
        self.push_notification_callback = None  # Injetado pelo main.py

    @property
    def namespace(self) -> str:
        return 'timer'
        
    def get_tool_schema(self) -> dict:
        return {
            "name": "timer_create",
            "description": "Creates a timer, alarm, or pomodoro session.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "mode": {
                        "type": "STRING",
                        "description": "The mode of the timer: 'countdown', 'pomodoro', or 'alarm'",
                        "enum": ["countdown", "pomodoro", "alarm"]
                    },
                    "duration": {
                        "type": "INTEGER",
                        "description": "The duration of the timer in seconds"
                    },
                    "label": {
                        "type": "STRING",
                        "description": "An optional label for the timer"
                    }
                },
                "required": ["mode", "duration"]
            }
        }
        
    async def execute(self, action: str, args: dict) -> dict:
        self.logger.info(f"TimerPlugin executing -> Action: {action} | Args: {args}")
        
        if action == 'create':
            mode = args.get('mode', 'countdown')
            duration = args.get('duration', 60)
            label = args.get('label', f"{mode.capitalize()} Timer")
            
            widget_id = f"timer_{str(uuid.uuid4())[:8]}"
            
            widget = {
                "type": "timer",
                "id": widget_id,
                "label": label,
                "mode": mode,
                "duration": duration,
                "remaining": duration,
                "running": False
            }
            
            self.logger.info(f"[TIMER CREATED]: {label} for {duration}s")
            return {"status": "success", "widget": widget}
            
        elif action == 'toggle':
            widget_state = args.get('widget_state')
            if widget_state:
                # Toggle the running state
                widget_state['running'] = not widget_state.get('running', False)
                return {"status": "widget_update", "widget": widget_state}
            return {"status": "error", "message": "No widget state provided"}
            
        else:
            self.logger.warning(f"TimerPlugin: Unknown action '{action}'")
            return {"status": "error", "message": f"Unknown action '{action}' in namespace '{self.namespace}'"}

    async def on_tick(self, widget_state: dict) -> dict:
        """
        Decrements the timer and returns the updated state.
        To be called by the core 1-second interval loop.
        """
        if not widget_state.get('running', False):
            return widget_state

        new_state = widget_state.copy()
        remaining = new_state.get('remaining', 0)
        mode = new_state.get('mode', 'countdown')

        if remaining > 0:
            new_state['remaining'] = remaining - 1
        else:
            if mode == 'pomodoro':
                is_break = 'Break' in new_state.get('label', '')
                new_state['label'] = "Focus Time" if is_break else "Break Time"
                new_state['duration'] = 25 * 60 if is_break else 5 * 60
                new_state['remaining'] = new_state['duration']
            else:
                new_state['running'] = False

            # Dispara notificação quando o timer termina
            if self.push_notification_callback:
                label = new_state.get('label', 'Timer')
                await self.push_notification_callback(
                    title="Timer Concluído",
                    message=f"{label} terminou!",
                    ttl=10,
                    level="success"
                )

        return new_state
