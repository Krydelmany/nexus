from .base import BasePlugin
import uuid

class NotificationPlugin(BasePlugin):
    """
    Plugin para notificações temporárias que são enviadas diretamente ao device.
    Não gera widgets — apenas estruturas de notificação com TTL.
    """

    @property
    def namespace(self) -> str:
        return 'notification'

    def get_tool_schema(self) -> dict:
        # Este plugin não é exposto ao LLM — apenas usado internamente por outros plugins
        return {
            "name": "notification_push",
            "description": "Internal-only: sends temporary notifications to the device",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "title": {
                        "type": "STRING",
                        "description": "Notification title"
                    },
                    "message": {
                        "type": "STRING",
                        "description": "Notification message"
                    },
                    "ttl": {
                        "type": "INTEGER",
                        "description": "Time to live in seconds (default 5)"
                    },
                    "level": {
                        "type": "STRING",
                        "description": "Notification level: info, warning, error, success",
                        "enum": ["info", "warning", "error", "success"]
                    }
                },
                "required": ["title", "message"]
            }
        }

    async def execute(self, action: str, args: dict) -> dict:
        """
        Cria uma notificação temporária.
        Retorna estrutura de notificação para ser gerenciada pelo main.py.
        """
        self.logger.info(f"NotificationPlugin executing -> Action: {action} | Args: {args}")

        if action == 'push':
            title = args.get('title', 'Notificação')
            message = args.get('message', '')
            ttl = max(args.get('ttl', 5), 1)  # Mínimo 1 segundo
            level = args.get('level', 'info')

            notification_id = f"notif_{str(uuid.uuid4())[:8]}"

            notification = {
                "id": notification_id,
                "title": title,
                "message": message,
                "level": level,
                "ttl": ttl,
                "remaining_ttl": ttl
            }

            self.logger.info(f"[NOTIFICATION CREATED]: {title} - {message} (TTL: {ttl}s)")
            return {"status": "success", "notification": notification}

        else:
            self.logger.warning(f"NotificationPlugin: Unknown action '{action}'")
            return {"status": "error", "message": f"Unknown action '{action}' in namespace '{self.namespace}'"}
