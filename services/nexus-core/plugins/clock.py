from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import uuid

from .base import BasePlugin


class ClockPlugin(BasePlugin):
    """Relógio com data — renderizado localmente no device (sem tick do servidor)."""

    @property
    def namespace(self) -> str:
        return 'clock'

    @property
    def widget_type(self) -> str:
        return 'clock'

    @property
    def is_singleton(self) -> bool:
        return True

    def should_tick(self, widget: dict) -> bool:
        # O device calcula o horário localmente; nenhum dado do servidor muda.
        return False

    def get_widget_sizes(self) -> dict[str, str]:
        return {
            'small': 'Hora grande apenas',
            'medium': 'Hora + data',
            'large': 'Hora, data e segundos',
            'wide': 'Hora + data na horizontal',
            'screen': 'Relógio de parede com data completa',
        }

    def get_tool_schema(self) -> dict:
        return {
            "name": "clock_create",
            "description": (
                "Creates a clock widget showing the current time and date on the device. "
                "Use it when the user asks for a clock, a watch, or a date display. "
                "The time is rendered locally by the device."
            ),
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "timezone": {
                        "type": "STRING",
                        "description": "IANA timezone (e.g. 'America/Sao_Paulo'). Defaults to the device's local timezone."
                    },
                    "use_24h": {
                        "type": "BOOLEAN",
                        "description": "Use 24-hour format (default true)"
                    },
                    "show_seconds": {
                        "type": "BOOLEAN",
                        "description": "Show seconds (default false)"
                    },
                    "show_date": {
                        "type": "BOOLEAN",
                        "description": "Show the date below the time (default true)"
                    },
                    "label": {
                        "type": "STRING",
                        "description": "Custom label (optional, defaults to 'Relógio')"
                    }
                },
                "required": []
            }
        }

    async def execute(self, action: str, args: dict) -> dict:
        self.logger.info('ClockPlugin executing -> Action: %s | Args: %s', action, args)

        if action != 'create':
            self.logger.warning("ClockPlugin: ação desconhecida '%s'", action)
            return {'status': 'error', 'message': f"Ação desconhecida '{action}' no namespace '{self.namespace}'"}

        timezone = args.get('timezone')
        if timezone is not None:
            if not isinstance(timezone, str) or not timezone.strip():
                return {'status': 'error', 'message': f"timezone deve ser uma string IANA. Recebido: {timezone!r}"}
            try:
                ZoneInfo(timezone)
            except (ZoneInfoNotFoundError, ValueError):
                return {'status': 'error', 'message': f"timezone '{timezone}' não é uma zona IANA válida."}

        widget = {
            "type": "clock",
            "id": f"clock_{str(uuid.uuid4())[:8]}",
            "label": args.get('label', 'Relógio'),
            "timezone": timezone,
            "use_24h": bool(args.get('use_24h', True)),
            "show_seconds": bool(args.get('show_seconds', False)),
            "show_date": bool(args.get('show_date', True)),
        }

        self.logger.info(f"Widget criado id={widget['id']} label={widget['label']!r} tz={timezone or 'local'}")
        return {"status": "success", "widget": widget}
