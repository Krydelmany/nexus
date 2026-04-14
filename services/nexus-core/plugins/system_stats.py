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
        
    def get_tool_schema(self) -> dict:
        return {
            "name": "system_stats_get",
            "description": "Retrieves the current CPU and Memory usage of the host machine. Use this when the user asks for system monitoring, performance stats, resource usage, or anything related to checking the computer's status.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "detailed": {
                        "type": "BOOLEAN",
                        "description": "If true, includes network and disk information."
                    }
                }
            }
        }
        
    async def execute(self, action: str, args: dict) -> dict:
        self.logger.info(f"SystemStatsPlugin executing -> Action: {action} | Args: {args}")
        
        if action == 'get':
            detailed = args.get('detailed', False)
            
            cpu_usage = psutil.cpu_percent(interval=0.5)
            mem = psutil.virtual_memory()
            mem_usage_mb = int(mem.used / (1024 * 1024))
            mem_total_mb = int(mem.total / (1024 * 1024))
            
            widget = {
                "type": "system_monitor",
                "id": "sys_monitor",
                "label": "System Monitor",
                "cpu_percent": cpu_usage,
                "ram_used_mb": mem_usage_mb,
                "ram_total_mb": mem_total_mb,
                "detailed": detailed,
            }

            if detailed:
                net = psutil.net_io_counters()
                disk = psutil.disk_usage('/')
                widget["net_sent_mb"] = int(net.bytes_sent / (1024 * 1024))
                widget["net_recv_mb"] = int(net.bytes_recv / (1024 * 1024))
                widget["disk_used_gb"] = round(disk.used / (1024 ** 3), 1)
                widget["disk_total_gb"] = round(disk.total / (1024 ** 3), 1)

            self.logger.info(f"[SYSTEM MONITOR]: CPU {cpu_usage}% | RAM {mem_usage_mb}/{mem_total_mb}MB")
            return {"status": "success", "widget": widget}
            
        else:
            self.logger.warning(f"SystemStatsPlugin: Unknown action '{action}'")
            return {"status": "error", "message": f"Unknown action '{action}' in namespace '{self.namespace}'"}

    async def on_tick(self, widget: dict) -> dict:
        """Called each second by tick_loop to refresh system stats."""
        if widget.get('type') != 'system_monitor':
            return widget

        detailed = widget.get('detailed', False)

        cpu_usage = psutil.cpu_percent(interval=0)
        mem = psutil.virtual_memory()
        mem_usage_mb = int(mem.used / (1024 * 1024))
        mem_total_mb = int(mem.total / (1024 * 1024))

        new_widget = {
            **widget,
            "cpu_percent": cpu_usage,
            "ram_used_mb": mem_usage_mb,
            "ram_total_mb": mem_total_mb,
        }

        if detailed:
            net = psutil.net_io_counters()
            disk = psutil.disk_usage('/')
            new_widget["net_sent_mb"] = int(net.bytes_sent / (1024 * 1024))
            new_widget["net_recv_mb"] = int(net.bytes_recv / (1024 * 1024))
            new_widget["disk_used_gb"] = round(disk.used / (1024 ** 3), 1)
            new_widget["disk_total_gb"] = round(disk.total / (1024 ** 3), 1)

        return new_widget
