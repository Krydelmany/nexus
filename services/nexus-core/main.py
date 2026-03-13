import socketio
import uvicorn
from fastapi import FastAPI
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
from logger import setup_logger
from plugins import AVAILABLE_PLUGINS
from llm import get_action_from_prompt

logger = setup_logger()

# Initialize all plugins
plugins = {}
for PluginClass in AVAILABLE_PLUGINS:
    plugin_instance = PluginClass()
    plugins[plugin_instance.namespace] = plugin_instance
    logger.info(f"Loaded Plugin: {plugin_instance.namespace}")

# Create a Fastapi app and SocketIO server
app = FastAPI(title="Nexus Core")

# Enable CORS for the REST endpoints
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

sio = socketio.AsyncServer(cors_allowed_origins='*', async_mode='asgi')
socket_app = socketio.ASGIApp(sio, other_asgi_app=app)

@sio.event
async def connect(sid, environ):
    logger.info(f"Client connected. Awaiting registration. SID: {sid}")

@sio.event
async def register(sid, data):
    client_type = data.get('type')
    if client_type in ['device', 'desktop']:
        async with sio.session(sid) as session:
            session['role'] = client_type
        
        logger.info(f"Client registered as [{client_type}]. SID: {sid}")
        await sio.emit('hello', {'msg': f'Bem vindo ao Nexus, {client_type}!'}, to=sid)
    else:
        logger.warning(f"Invalid registration type from {sid}: {client_type}")

@sio.event
async def button_press(sid, data):
    async with sio.session(sid) as session:
        role = session.get('role')
        if role != 'device':
            logger.warning(f"Unauthorized button_press from non-device. SID: {sid}")
            return
            
    logger.info(f"ActionButton Pressed -> {data}")
    command = data.get('command')
    args = data.get('args', {})
    
    if not command or '.' not in command:
        logger.warning(f"Invalid command format: {command}")
        return
        
    namespace, action = command.split('.', 1)
    
    if namespace in plugins:
        try:
            result = await plugins[namespace].execute(action, args)
            logger.info(f"Plugin Output -> {result}")
        except Exception as e:
            logger.error(f"Plugin Execution Failed: {str(e)}")
    else:
        logger.warning(f"No plugin found for namespace: {namespace}")

@app.post("/api/update_config")
async def update_config(payload: dict):
    # This REST endpoint allows the Desktop to trigger an approved global layout update to the Devices
    logger.info("Broadcasting config_update to devices...")
    await sio.emit('config_update', payload)
    return {"status": "ok", "message": "Broadcast sent"}

class PromptRequest(BaseModel):
    prompt: str

@app.post("/api/chat")
async def process_chat(req: PromptRequest):
    logger.info(f"Received LLM chat prompt: {req.prompt}")
    try:
        # LLM decides which plugin and what arguments
        action_data = await get_action_from_prompt(req.prompt)
        
        if action_data.get("status") == "success":
            namespace = action_data["plugin"]
            action = action_data["action"]
            args = action_data["args"]
            
            # Now we ask the matching plugin to convert this action info into a Widget architecture
            if namespace in plugins:
                result = await plugins[namespace].execute(action, args)
                # We return this widget payload to the Desktop app for manual Approval (Pending View)
                return {
                    "status": "success",
                    "plugin_namespace": namespace,
                    "action": action,
                    "generated_widget": result.get("widget", None),
                    "plugin_response": result
                }
            else:
                return {"error": f"Plugin {namespace} not found."}
        else:
            return {"error": action_data.get("message")}
            
    except Exception as e:
        logger.error(f"Failed to process chat: {str(e)}")
        return {"error": str(e)}

@sio.event
async def disconnect(sid):
    async with sio.session(sid) as session:
        role = session.get('role', 'unknown')
        logger.info(f"Client disconnected [{role}]. SID: {sid}")

if __name__ == '__main__':
    logger.info("Starting Nexus Core ASGI Server on port 8000...")
    uvicorn.run(socket_app, host="0.0.0.0", port=8000)
