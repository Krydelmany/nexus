from .base import BasePlugin
import uuid

class TimerPlugin(BasePlugin):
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
                "running": True
            }
            
            self.logger.info(f"[TIMER CREATED]: {label} for {duration}s")
            return {"status": "success", "widget": widget}
            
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
            
        remaining = widget_state.get('remaining', 0)
        mode = widget_state.get('mode', 'countdown')
        
        if remaining > 0:
            widget_state['remaining'] = remaining - 1
        else:
            if mode == 'pomodoro':
                # Switch phases (very basic implementation for MVP)
                # Production would need more complex state tracking
                is_break = 'Break' in widget_state.get('label', '')
                widget_state['label'] = "Focus Time" if is_break else "Break Time"
                widget_state['duration'] = 25 * 60 if is_break else 5 * 60
                widget_state['remaining'] = widget_state['duration']
            else:
                widget_state['running'] = False
                
        return widget_state
