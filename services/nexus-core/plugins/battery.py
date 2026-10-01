import uuid

import psutil

from .base import BasePlugin

_POWER_TIME_UNKNOWN = getattr(psutil, 'POWER_TIME_UNKNOWN', -1)
_POWER_TIME_UNLIMITED = getattr(psutil, 'POWER_TIME_UNLIMITED', -2)


class BatteryPlugin(BasePlugin):
    """Bateria do host (psutil). Sem bateria física o widget mostra 'sem bateria'."""

    @property
    def namespace(self) -> str:
        return 'battery'

    @property
    def widget_type(self) -> str:
        return 'battery'

    @property
    def is_singleton(self) -> bool:
        return True

    def should_tick(self, widget: dict) -> bool:
        return bool(widget.get('present', True))

    def should_persist_tick(self, widget: dict) -> bool:
        # Telemetria ao vivo — transmite, mas não desgasta o disco do device.
        return False

    def get_widget_sizes(self) -> dict[str, str]:
        return {
            'small': 'Percentual e ícone',
            'medium': 'Percentual, estado e tempo restante',
            'large': 'Bateria detalhada com barra e estimativa',
        }

    def get_tool_schema(self) -> dict:
        return {
            "name": "battery_get",
            "description": (
                "Creates a battery status widget for the host machine (percentage, "
                "charging state and estimated time left). Use it when the user asks "
                "about battery level or charging status."
            ),
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "label": {
                        "type": "STRING",
                        "description": "Custom label (optional, defaults to 'Bateria')"
                    }
                },
                "required": []
            }
        }

    async def execute(self, action: str, args: dict) -> dict:
        self.logger.info('BatteryPlugin executing -> Action: %s | Args: %s', action, args)

        if action != 'get':
            self.logger.warning("BatteryPlugin: ação desconhecida '%s'", action)
            return {'status': 'error', 'message': f"Ação desconhecida '{action}' no namespace '{self.namespace}'"}

        widget = {
            "type": "battery",
            "id": f"battery_{str(uuid.uuid4())[:8]}",
            "label": args.get('label', 'Bateria'),
            **self._read_battery(),
        }
        return {"status": "success", "widget": widget}

    async def on_tick(self, widget: dict) -> dict:
        if widget.get('type') != 'battery':
            return widget
        return {**widget, **self._read_battery()}

    def _read_battery(self) -> dict:
        try:
            battery = psutil.sensors_battery()
        except Exception as exc:
            self.logger.warning('Battery read failed: %s', exc)
            battery = None

        if battery is None:
            return {
                "present": False,
                "percent": 0.0,
                "plugged": False,
                "time_left_min": None,
            }

        time_left_min = None
        secsleft = getattr(battery, 'secsleft', _POWER_TIME_UNKNOWN)
        if isinstance(secsleft, (int, float)) and secsleft > 0:
            time_left_min = int(round(secsleft / 60))

        return {
            "present": True,
            "percent": round(float(battery.percent), 1),
            "plugged": bool(battery.power_plugged),
            "time_left_min": time_left_min,
        }
