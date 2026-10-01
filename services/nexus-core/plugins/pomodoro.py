"""
PomodoroPlugin — Técnica Pomodoro completa com ciclos de foco/pausa.

Ciclo padrão (configurável):
  25min foco → 5min pausa curta → [repete N vezes] → 15min pausa longa → recomeça

Fases:
  focus       → work_duration segundos de foco
  short_break → short_break_duration segundos de pausa curta
  long_break  → long_break_duration segundos de pausa longa

Transição automática:
  focus ends      → short_break (se sessions_completed < total_sessions-1)
                    long_break  (se sessions_completed == total_sessions-1)
  short_break ends → focus  (incrementa sessions_completed)
  long_break ends  → focus  (reset sessions_completed = 0)

Se auto_advance=False: o timer para ao fim da fase, aguardando o usuário iniciar a próxima.
Se auto_advance=True:  avança e inicia a próxima fase automaticamente.
"""

import uuid
from .base import BasePlugin


_DEFAULT_WORK_DURATION       = 1500   # 25 min
_DEFAULT_SHORT_BREAK         = 300    # 5 min
_DEFAULT_LONG_BREAK          = 900    # 15 min
_DEFAULT_TOTAL_SESSIONS      = 4      # pomodoros antes da pausa longa


def _next_phase(widget: dict) -> dict:
    """
    Avança para a próxima fase do ciclo e retorna o widget atualizado.
    Não muda `running` — o chamador decide se auto_advance inicia a fase.
    """
    phase = widget.get('phase', 'focus')
    sessions = widget.get('sessions_completed', 0)
    total = widget.get('total_sessions', _DEFAULT_TOTAL_SESSIONS)
    w = dict(widget)

    if phase == 'focus':
        new_sessions = sessions + 1
        w['sessions_completed'] = new_sessions
        if new_sessions >= total:
            w['phase'] = 'long_break'
            w['remaining'] = widget.get('long_break_duration', _DEFAULT_LONG_BREAK)
        else:
            w['phase'] = 'short_break'
            w['remaining'] = widget.get('short_break_duration', _DEFAULT_SHORT_BREAK)

    elif phase == 'short_break':
        w['phase'] = 'focus'
        w['remaining'] = widget.get('work_duration', _DEFAULT_WORK_DURATION)

    elif phase == 'long_break':
        w['phase'] = 'focus'
        w['sessions_completed'] = 0
        w['remaining'] = widget.get('work_duration', _DEFAULT_WORK_DURATION)

    return w


class PomodoroPlugin(BasePlugin):

    @property
    def namespace(self) -> str:
        return 'pomodoro'

    @property
    def widget_type(self) -> str:
        return 'pomodoro'

    @property
    def is_singleton(self) -> bool:
        return True

    def should_tick(self, widget: dict) -> bool:
        return bool(widget.get('running'))

    def get_tool_schema(self) -> dict:
        return {
            "name": "pomodoro_create",
            "description": (
                "Cria um widget Pomodoro completo com ciclos de foco e pausa. "
                "Use quando o usuário pedir um pomodoro, timer pomodoro, ou sessão de foco com pausa. "
                "NÃO use para timers simples sem ciclos — para isso use timer_create."
            ),
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "label": {
                        "type": "STRING",
                        "description": "Nome do pomodoro (padrão: 'Pomodoro')"
                    },
                    "work_duration": {
                        "type": "INTEGER",
                        "description": "Duração do foco em segundos (padrão: 1500 = 25min)"
                    },
                    "short_break_duration": {
                        "type": "INTEGER",
                        "description": "Duração da pausa curta em segundos (padrão: 300 = 5min)"
                    },
                    "long_break_duration": {
                        "type": "INTEGER",
                        "description": "Duração da pausa longa em segundos (padrão: 900 = 15min)"
                    },
                    "total_sessions": {
                        "type": "INTEGER",
                        "description": "Número de sessões de foco antes da pausa longa (padrão: 4)"
                    },
                    "auto_advance": {
                        "type": "BOOLEAN",
                        "description": "Avança automaticamente para a próxima fase ao terminar (padrão: false)"
                    },
                },
                "required": []
            }
        }

    def get_widget_sizes(self) -> dict:
        return {"default": "large"}

    def get_actions(self) -> list[dict]:
        # scope='instance': operam sobre o {widget_state} do pomodoro-alvo.
        return [
            {'action': 'toggle', 'label': 'Iniciar / Pausar pomodoro', 'scope': 'instance'},
            {'action': 'skip',   'label': 'Pular fase',                'scope': 'instance'},
            {'action': 'reset',  'label': 'Resetar fase',              'scope': 'instance'},
        ]

    async def execute(self, action: str, args: dict) -> dict:
        self.logger.info('PomodoroPlugin executing -> Action: %s | Args: %s', action, args)

        if action == 'create':
            work   = int(args.get('work_duration', _DEFAULT_WORK_DURATION))
            short  = int(args.get('short_break_duration', _DEFAULT_SHORT_BREAK))
            long_  = int(args.get('long_break_duration', _DEFAULT_LONG_BREAK))
            total  = int(args.get('total_sessions', _DEFAULT_TOTAL_SESSIONS))
            auto   = bool(args.get('auto_advance', False))
            label  = args.get('label', 'Pomodoro')

            if work <= 0 or short <= 0 or long_ <= 0:
                return {'status': 'error', 'message': 'Durações devem ser positivas.'}
            if not (1 <= total <= 12):
                return {'status': 'error', 'message': 'total_sessions deve ser entre 1 e 12.'}

            widget = {
                "type": "pomodoro",
                "id": f"pomodoro_{str(uuid.uuid4())[:8]}",
                "label": label,
                "size": "large",
                "phase": "focus",
                "remaining": work,
                "running": False,
                "sessions_completed": 0,
                "total_sessions": total,
                "work_duration": work,
                "short_break_duration": short,
                "long_break_duration": long_,
                "auto_advance": auto,
            }
            self.logger.info(
                f"Widget criado id={widget['id']} label={label!r} "
                f"focus_min={work//60} break_min={short//60} sessions={total}"
            )
            return {"status": "success", "widget": widget}

        elif action == 'toggle':
            widget_state = args.get('widget_state')
            if not widget_state:
                return {"status": "error", "message": "widget_state não fornecido."}
            w = dict(widget_state)
            w['running'] = not w.get('running', False)
            return {"status": "widget_update", "widget": w}

        elif action == 'skip':
            widget_state = args.get('widget_state')
            if not widget_state:
                return {"status": "error", "message": "widget_state não fornecido."}
            w = _next_phase(widget_state)
            w['running'] = False  # pausa ao pular — usuário decide continuar
            return {"status": "widget_update", "widget": w}

        elif action == 'reset':
            widget_state = args.get('widget_state')
            if not widget_state:
                return {"status": "error", "message": "widget_state não fornecido."}
            w = dict(widget_state)
            phase = w.get('phase', 'focus')
            if phase == 'focus':
                w['remaining'] = w.get('work_duration', _DEFAULT_WORK_DURATION)
            elif phase == 'short_break':
                w['remaining'] = w.get('short_break_duration', _DEFAULT_SHORT_BREAK)
            else:
                w['remaining'] = w.get('long_break_duration', _DEFAULT_LONG_BREAK)
            w['running'] = False
            return {"status": "widget_update", "widget": w}

        else:
            return {"status": "error", "message": f"Ação desconhecida '{action}' no namespace '{self.namespace}'"}

    async def on_tick(self, widget_state: dict) -> dict:
        """
        Decrementa o timer e gerencia a transição de fase.
        """
        if not widget_state.get('running', False):
            return widget_state

        w = dict(widget_state)
        remaining = w.get('remaining', 0)

        if remaining > 0:
            w['remaining'] = remaining - 1
            return w

        # remaining == 0 → fase concluída
        if w.get('auto_advance', False):
            w = _next_phase(w)
            w['running'] = True   # auto-inicia próxima fase
        else:
            # Avança fase mas para — usuário deve iniciar manualmente
            w = _next_phase(w)
            w['running'] = False

        return w
