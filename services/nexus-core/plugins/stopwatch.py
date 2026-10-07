import uuid

from .base import BasePlugin

_MAX_LAPS = 20


class StopwatchPlugin(BasePlugin):
    """Cronômetro com start/pause, voltas e reset.

    O device interpola os centésimos localmente entre ticks; o backend é a
    fonte de verdade (elapsed_cs avança 100 a cada tick de 1s com running=True).
    """

    @property
    def namespace(self) -> str:
        return 'stopwatch'

    @property
    def widget_type(self) -> str:
        return 'stopwatch'

    @property
    def is_singleton(self) -> bool:
        return True

    def should_tick(self, widget: dict) -> bool:
        return bool(widget.get('running'))

    def get_widget_sizes(self) -> dict[str, str]:
        return {
            'small': 'Tempo e toque para iniciar/pausar',
            'medium': 'Tempo com botões de iniciar/zerar',
            'large': 'Tempo, botões e lista de voltas',
            'hero': 'Cronômetro completo com histórico de voltas',
        }

    def get_tool_schema(self) -> dict:
        return {
            "name": "stopwatch_create",
            "description": (
                "Creates a stopwatch widget (counts up) with start/pause, lap and reset. "
                "Use it when the user asks for a stopwatch or cronômetro. "
                "For a countdown use timer_create; for focus cycles use pomodoro_create."
            ),
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "label": {
                        "type": "STRING",
                        "description": "Custom label (optional, defaults to 'Cronômetro')"
                    },
                    "auto_start": {
                        "type": "BOOLEAN",
                        "description": "Start counting immediately (default false)"
                    }
                },
                "required": []
            }
        }

    def get_actions(self) -> list[dict]:
        return [
            {'action': 'toggle', 'label': 'Iniciar / Pausar cronômetro', 'scope': 'instance'},
            {'action': 'lap',    'label': 'Marcar volta',               'scope': 'instance'},
            {'action': 'reset',  'label': 'Zerar cronômetro',           'scope': 'instance'},
        ]

    async def execute(self, action: str, args: dict) -> dict:
        self.logger.info('StopwatchPlugin executing -> Action: %s | Args: %s', action, args)

        if action == 'create':
            auto_start = bool(args.get('auto_start', False))
            widget = {
                "type": "stopwatch",
                "id": f"stopwatch_{str(uuid.uuid4())[:8]}",
                "label": args.get('label', 'Cronômetro'),
                "running": auto_start,
                "elapsed_cs": 0,
                "laps": [],
            }
            self.logger.info('Widget criado id=%s label=%r', widget['id'], widget['label'])
            return {"status": "success", "widget": widget}

        widget_state = args.get('widget_state')
        if not widget_state:
            return {"status": "error", "message": "widget_state não fornecido."}
        w = dict(widget_state)
        elapsed = int(w.get('elapsed_cs', 0) or 0)

        if action == 'toggle':
            w['running'] = not w.get('running', False)
            return {"status": "widget_update", "widget": w}

        if action == 'reset':
            w['running'] = False
            w['elapsed_cs'] = 0
            w['laps'] = []
            return {"status": "widget_update", "widget": w}

        if action == 'lap':
            laps = list(w.get('laps') or [])
            next_index = (laps[-1].get('index', len(laps)) + 1) if laps else 1
            laps.append({
                "index": next_index,
                "total_cs": elapsed,
            })
            w['laps'] = laps[-_MAX_LAPS:]
            return {"status": "widget_update", "widget": w}

        self.logger.warning("StopwatchPlugin: ação desconhecida '%s'", action)
        return {"status": "error", "message": f"Ação desconhecida '{action}' no namespace '{self.namespace}'"}

    async def on_tick(self, widget_state: dict) -> dict:
        if not widget_state.get('running', False):
            return widget_state

        new_state = dict(widget_state)
        new_state['elapsed_cs'] = int(new_state.get('elapsed_cs', 0) or 0) + 100
        return new_state
