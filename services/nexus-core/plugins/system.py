from .base import BasePlugin

class SystemPlugin(BasePlugin):
    @property
    def namespace(self) -> str:
        return 'system'
        
    async def execute(self, action: str, args: dict) -> dict:
        self.logger.info(f"SystemPlugin executing -> Action: {action} | Args: {args}")
        
        if action == 'echo':
            msg = args.get('msg', 'No message provided')
            self.logger.info(f"[SYSTEM ECHO]: {msg}")
            return {"status": "success", "message": msg}
            
        elif action == 'ping':
            return {"status": "success", "message": "pong"}
            
        else:
            self.logger.warning(f"SystemPlugin: Unknown action '{action}'")
            return {"status": "error", "message": f"Unknown action '{action}' in namespace '{self.namespace}'"}
