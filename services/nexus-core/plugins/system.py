from .base import BasePlugin

class SystemPlugin(BasePlugin):
    @property
    def namespace(self) -> str:
        return 'system'
        
    def get_tool_schema(self) -> dict:
        return {
            "name": "system_echo",
            "description": "Echoes a message back to the user or system logs.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "msg": {
                        "type": "STRING",
                        "description": "The message to echo"
                    }
                },
                "required": ["msg"]
            }
        }
        
    async def execute(self, action: str, args: dict) -> dict:
        self.logger.info(f"SystemPlugin executing -> Action: {action} | Args: {args}")
        
        if action == 'echo':
            msg = args.get('msg', 'No message provided')
            self.logger.info(f"[SYSTEM ECHO]: {msg}")
            
            widget = {
                "type": "text",
                "id": "sys_message",
                "label": "Aviso do Sistema",
                "content": msg,
                "action": {
                    "command": "system.ping"
                }
            }
            
            return {"status": "success", "message": msg, "widget": widget}
            
        elif action == 'ping':
            return {"status": "success", "message": "pong"}
            
        else:
            self.logger.warning(f"SystemPlugin: Unknown action '{action}'")
            return {"status": "error", "message": f"Unknown action '{action}' in namespace '{self.namespace}'"}
