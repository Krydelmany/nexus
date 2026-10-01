from .base import BasePlugin
import uuid


class TimerPlugin(BasePlugin):
    @property
    def namespace(self) -> str:
        return 'timer'

    @property
    def widget_type(self) -> str:
        return 'timer'

    @property
    def is_singleton(self) -> bool:
        return True

    def should_tick(self, widget: dict) -> bool:
        return bool(widget.get('running'))

    def get_tool_schema(self) -> dict:
        return {
            "name": "timer_create",
            "description": (
                "Cria um timer de contagem regressiva simples. "
                "Use para timers de duração fixa sem ciclos (ex: timer de cozinha, tempo de estudo pontual). "
                "Para sessões Pomodoro com ciclos de foco+pausa, use pomodoro_create."
            ),
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "duration": {
                        "type": "INTEGER",
                        "description": "Duração do timer em segundos (ex: 300 = 5min, 3600 = 1h)"
                    },
                    "label": {
                        "type": "STRING",
                        "description": "Nome do timer (ex: 'Macarrão', 'Reunião', 'Descanso')"
                    }
                },
                "required": ["duration"]
            }
        }

    def get_actions(self) -> list[dict]:
        # scope='instance': operam sobre o {widget_state} do timer-alvo (ver TimerWidget.tsx).
        return [
            {'action': 'toggle', 'label': 'Iniciar / Pausar timer', 'scope': 'instance'},
            {'action': 'reset',  'label': 'Resetar timer',          'scope': 'instance'},
            {'action': 'restart', 'label': 'Reiniciar timer',       'scope': 'instance'},
        ]

    async def execute(self, action: str, args: dict) -> dict:
        self.logger.info('TimerPlugin executing -> Action: %s | Args: %s', action, args)

        if action == 'create':
            duration = args.get('duration', 60)
            if not isinstance(duration, (int, float)) or duration <= 0:
                return {'status': 'error', 'message': f"duration deve ser um inteiro positivo. Recebido: {duration!r}"}
            duration = int(duration)
            label = args.get('label', 'Timer')

            widget = {
                "type": "timer",
                "id": f"timer_{str(uuid.uuid4())[:8]}",
                "label": label,
                "mode": "countdown",
                "duration": duration,
                "remaining": duration,
                "running": False,
            }

            self.logger.info('Widget criado id=%s label=%r duration_s=%s', widget['id'], label, duration)
            return {"status": "success", "widget": widget}

        elif action == 'toggle':
            widget_state = args.get('widget_state')
            if not widget_state:
                return {"status": "error", "message": "widget_state não fornecido."}
            w = dict(widget_state)
            w['running'] = not w.get('running', False)
            return {"status": "widget_update", "widget": w}

        elif action == 'reset':
            widget_state = args.get('widget_state')
            if not widget_state:
                return {"status": "error", "message": "widget_state não fornecido."}
            w = dict(widget_state)
            w['remaining'] = w.get('duration', 0)
            w['running'] = False
            return {"status": "widget_update", "widget": w}

        elif action == 'restart':
            widget_state = args.get('widget_state')
            if not widget_state:
                return {"status": "error", "message": "widget_state não fornecido."}
            duration = widget_state.get('duration')
            if not isinstance(duration, (int, float)) or duration <= 0:
                return {"status": "error", "message": "duration do timer deve ser positiva."}
            w = dict(widget_state)
            w['remaining'] = int(duration)
            w['running'] = True
            return {"status": "widget_update", "widget": w}

        else:
            self.logger.warning("TimerPlugin: ação desconhecida '%s'", action)
            return {"status": "error", "message": f"Ação desconhecida '{action}' no namespace '{self.namespace}'"}

    async def on_tick(self, widget_state: dict) -> dict:
        """
        Decrements the timer and returns the updated state.
        To be called by the core 1-second interval loop.
        """
        if not widget_state.get('running', False):
            return widget_state
            
        new_state = widget_state.copy()
        remaining = new_state.get('remaining', 0)
        
        if remaining > 0:
            new_remaining = max(0, remaining - 1)
            new_state['remaining'] = new_remaining
            if new_remaining == 0:
                new_state['running'] = False
        else:
            new_state['remaining'] = 0
            new_state['running'] = False
                
        return new_state
