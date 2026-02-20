from .base import BasePlugin
from sandbox import execute_safely, SecurityError

class AiDynamicPlugin(BasePlugin):
    @property
    def namespace(self) -> str:
        return 'ai'
        
    async def execute(self, action: str, args: dict) -> dict:
        self.logger.info(f"AiDynamicPlugin executing -> Action: {action} | Args: {args}")
        
        if action == 'execute':
            code = args.get('code')
            if not code:
                return {"status": "error", "message": "No python code provided in 'code' argument."}
                
            try:
                # To support IoT automation inside the blind Sandbox, we provide a bridge 
                # to call registered System plugins safely from inside the generated script.
                def plugin_bridge(namespace_action: str, plugin_args: dict = None):
                    import asyncio
                    # Late import to avoid circular dependency — main.py is
                    # guaranteed to be fully loaded by the time this executes
                    from main import plugins
                    ns, act = namespace_action.split('.')
                    if ns in plugins:
                        plugin = plugins[ns]
                        # Because execute is async and sandbox is sync, we run it in the current loop
                        loop = asyncio.get_event_loop()
                        if loop.is_running():
                            import nest_asyncio
                            nest_asyncio.apply()
                        return loop.run_until_complete(plugin.execute(act, plugin_args or {}))
                    raise ValueError(f"Plugin namespace '{ns}' not found or action '{act}' invalid.")

                sandbox_args = args.copy()
                sandbox_args['call_plugin'] = plugin_bridge

                # Execute the dynamically generated AST-Validated Python code
                local_env = execute_safely(code, sandbox_args)
                
                # If the script defines a generic 'output' variable, return it, otherwise return success
                output_val = local_env.get('output', 'Executing code succeeded with no specific \'output\' variable returned.')
                self.logger.info(f"[AI DYNAMIC EXECUTION RESULT]: {output_val}")
                return {"status": "success", "result": output_val}
            except SecurityError as e:
                # Caught an AST sandbox violation
                self.logger.error(f"Security Sandbox blocked the AI script: {str(e)}")
                return {"status": "error", "error_type": "SecurityError", "message": str(e)}
            except Exception as e:
                # Caught a standard python runtime error inside the sandbox
                self.logger.error(f"AI script crashed during execution: {str(e)}")
                return {"status": "error", "error_type": "RuntimeError", "message": str(e)}
                
        else:
            self.logger.warning(f"AiDynamicPlugin: Unknown action '{action}'")
            return {"status": "error", "message": f"Unknown action '{action}' in namespace '{self.namespace}'"}
