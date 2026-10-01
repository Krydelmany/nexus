"""
ReminderPlugin — lembrete recorrente diário NATIVO (remédio, água, tarefa).

Por que nativo (e não HTML do ai_dynamic): o estado vive no backend (no layout),
então PERSISTE e DISPARA de verdade — diferente do HTML sandboxed, cujo botão não
guarda nada nem agenda. Mesmo padrão do timer/pomodoro: `on_tick` 1s atualiza o
estado; o `button_press` ('reminder.mark_done') marca como feito e persiste.

Estado:
  - done: marcado como feito HOJE (reseta sozinho à meia-noite, via _last_reset)
  - due:  chegou a hora (now >= time) e ainda não foi feito → o device destaca
"""
import uuid
from datetime import datetime

from .base import BasePlugin


class ReminderPlugin(BasePlugin):

    @property
    def namespace(self) -> str:
        return 'reminder'

    @property
    def widget_type(self) -> str:
        return 'reminder'

    @property
    def is_singleton(self) -> bool:
        # Vários lembretes coexistem (remédio, água, tarefa...).
        return False

    # -- helpers de tempo (métodos para serem facilmente mockados em teste) --
    def _today(self) -> str:
        return datetime.now().strftime('%Y-%m-%d')

    def _now_hhmm(self) -> str:
        return datetime.now().strftime('%H:%M')

    @staticmethod
    def _normalize_time(raw) -> str | None:
        """Aceita '8h', '8', '8:00', '08:00' → '08:00'. None se inválido."""
        s = (raw or '').strip().lower().replace('h', ':')
        if ':' not in s:
            s = s + ':00'
        parts = s.split(':')
        try:
            hh = int(parts[0])
            mm = int(parts[1]) if len(parts) > 1 and parts[1] != '' else 0
        except (ValueError, IndexError):
            return None
        if not (0 <= hh <= 23 and 0 <= mm <= 59):
            return None
        return f'{hh:02d}:{mm:02d}'

    def get_tool_schema(self) -> dict:
        return {
            "name": "reminder_create",
            "description": (
                "Cria um LEMBRETE recorrente diário NATIVO (tomar remédio, beber água, tarefa da "
                "aula, etc.). USE SEMPRE isto para lembretes — NÃO use ai_dynamic_html_create: o HTML "
                "não persiste o estado nem dispara no horário. O lembrete destaca 'na hora' quando o "
                "horário chega, deixa marcar como feito (persiste) e reseta sozinho a cada dia."
            ),
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "title": {"type": "STRING", "description": "O que lembrar (ex: 'Remédio', 'Beber água', 'Tarefa de casa')"},
                    "time":  {"type": "STRING", "description": "Horário no formato HH:MM (24h), ex: '08:00'"},
                    "label": {"type": "STRING", "description": "Rótulo do widget (opcional; default = title)"},
                },
                "required": ["title", "time"],
            },
        }

    def get_actions(self) -> list[dict]:
        # scope='instance': operam sobre o {widget_state} do lembrete-alvo.
        return [
            {'action': 'mark_done', 'label': 'Marcar como feito', 'scope': 'instance'},
            {'action': 'reset',     'label': 'Desmarcar lembrete', 'scope': 'instance'},
        ]

    async def execute(self, action: str, args: dict) -> dict:
        self.logger.info('ReminderPlugin -> %s | %s', action, args)

        if action == 'create':
            title = (args.get('title') or 'Lembrete').strip()
            time_str = self._normalize_time(args.get('time'))
            if not time_str:
                return {'status': 'error', 'message': f"Horário inválido: {args.get('time')!r}. Use HH:MM (ex: '08:00')."}
            widget = {
                'type': 'reminder',
                'id': f"reminder_{uuid.uuid4().hex[:8]}",
                'label': (args.get('label') or title).strip(),
                'size': 'large',
                'title': title,
                'time': time_str,
                'done': False,
                'due': False,
                '_last_reset': self._today(),
            }
            self.logger.info('Widget criado id=%s title=%r time=%s', widget['id'], title, time_str)
            return {'status': 'success', 'widget': widget}

        if action == 'mark_done':
            ws = args.get('widget_state')
            if not ws:
                return {'status': 'error', 'message': 'widget_state não fornecido.'}
            w = dict(ws)
            w['done'] = True
            w['due'] = False
            return {'status': 'widget_update', 'widget': w}

        if action == 'reset':
            ws = args.get('widget_state')
            if not ws:
                return {'status': 'error', 'message': 'widget_state não fornecido.'}
            w = dict(ws)
            w['done'] = False
            w['due'] = (self._now_hhmm() >= w.get('time', '23:59'))
            return {'status': 'widget_update', 'widget': w}

        return {'status': 'error', 'message': f"Ação desconhecida '{action}' no namespace '{self.namespace}'"}

    async def on_tick(self, widget: dict) -> dict:
        """
        A cada segundo: faz reset diário (vira o dia → done=False) e recomputa `due`
        (hora chegou e ainda não feito). Só devolve cópia se algo mudou (o tick_loop
        só faz broadcast quando o estado muda).
        """
        today = self._today()
        now = self._now_hhmm()

        done = widget.get('done', False)
        last_reset = widget.get('_last_reset')
        if last_reset != today:
            done = False
            last_reset = today

        due = (not done) and (now >= widget.get('time', '23:59'))

        if (done == widget.get('done', False)
                and due == widget.get('due', False)
                and last_reset == widget.get('_last_reset')):
            return widget

        w = dict(widget)
        w['done'] = done
        w['due'] = due
        w['_last_reset'] = last_reset
        return w
