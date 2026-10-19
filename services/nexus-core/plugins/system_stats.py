from .base import BasePlugin
import psutil

class SystemStatsPlugin(BasePlugin):
    @property
    def namespace(self) -> str:
        return 'system_stats'

    @property
    def widget_type(self) -> str:
        return 'system_monitor'

    @property
    def is_singleton(self) -> bool:
        return True

    def should_persist_tick(self, widget: dict) -> bool:
        # CPU/RAM/rede são amostras efêmeras; persistir a cada segundo não traz
        # benefício no próximo boot.
        return False
        
    def get_tool_schema(self) -> dict:
        return {
            "name": "system_stats_get",
            "description": "Retrieves the current CPU, memory, network and disk usage of the host machine. Use this when the user asks for system monitoring, performance stats, resource usage, or anything related to checking the computer's status.",
            "parameters": {
                "type": "OBJECT",
                "properties": {}
            }
        }

    async def execute(self, action: str, args: dict) -> dict:
        self.logger.info('SystemStatsPlugin executing -> Action: %s | Args: %s', action, args)

        if action == 'get':
            widget = {
                "type": "system_monitor",
                "id": "sys_monitor",
                "label": "Monitor do sistema",
                **self._read_stats(cpu_interval=0.5),
            }
            self.logger.info(
                'Widget criado id=%s cpu_pct=%s%% ram_mb=%s/%s', widget['id'], widget['cpu_percent'], widget['ram_used_mb'], widget['ram_total_mb']
            )
            return {"status": "success", "widget": widget}

        else:
            self.logger.warning("SystemStatsPlugin: Unknown action '%s'", action)
            return {"status": "error", "message": f"Unknown action '{action}' in namespace '{self.namespace}'"}

    async def on_tick(self, widget: dict) -> dict:
        """Called each second by tick_loop to refresh system stats."""
        if widget.get('type') != 'system_monitor':
            return widget
        return {**widget, **self._read_stats(cpu_interval=0)}

    def _read_stats(self, cpu_interval: float) -> dict:
        """CPU/RAM/NET/DISK num único snapshot — sempre completo (o card 'large'
        tem espaço de sobra pra mostrar tudo; deixar de fora só desperdiçava a
        tela). NET/DSK vinham atrás de um parâmetro 'detailed' que a maioria dos
        pedidos nunca ligava."""
        cpu_usage = psutil.cpu_percent(interval=cpu_interval)
        mem = psutil.virtual_memory()
        net = psutil.net_io_counters()
        disk = psutil.disk_usage('/')
        return {
            "cpu_percent": cpu_usage,
            "ram_used_mb": int(mem.used / (1024 * 1024)),
            "ram_total_mb": int(mem.total / (1024 * 1024)),
            "net_sent_mb": int(net.bytes_sent / (1024 * 1024)),
            "net_recv_mb": int(net.bytes_recv / (1024 * 1024)),
            "disk_used_gb": round(disk.used / (1024 ** 3), 1),
            "disk_total_gb": round(disk.total / (1024 ** 3), 1),
        }
