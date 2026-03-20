import socketio
import uvicorn
import asyncio
from fastapi import FastAPI
from typing import List
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
from logger import setup_logger
from plugins import AVAILABLE_PLUGINS
from llm import get_action_from_history
from layout_store import load_layout, save_layout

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

current_layout = None

# Maps widget types to the plugin namespace that handles their on_tick
WIDGET_TYPE_TO_PLUGIN = {
    'timer': 'timer',
    'stat': 'http_monitor',  # Stats podem ser de http_monitor OU weather
    'media_player': 'media',
    'text': 'system_stats',
}

async def tick_loop():
    while True:
        await asyncio.sleep(1)
        if current_layout and 'widgets' in current_layout:
            changed = False
            for i, widget in enumerate(current_layout['widgets']):
                widget_type = widget.get('type')
                
                # Determina qual plugin deve atualizar este widget
                # Prioridade: campo _source_plugin > mapeamento por tipo
                plugin_namespace = widget.get('_source_plugin') or WIDGET_TYPE_TO_PLUGIN.get(widget_type)
                
                if plugin_namespace and plugin_namespace in plugins and hasattr(plugins[plugin_namespace], 'on_tick'):
                    try:
                        new_state = await plugins[plugin_namespace].on_tick(widget)
                        if new_state is not widget:  # Identity check — plugin returns same obj if no change
                            current_layout['widgets'][i] = new_state
                            changed = True
                    except Exception as e:
                        logger.error(f"Error in on_tick for {plugin_namespace}: {str(e)}")
            
            if changed:
                await sio.emit('config_update', {'layout': current_layout})

@app.on_event("startup")
async def startup_event():
    global current_layout
    
    # Carrega layout salvo do disco (se existir)
    loaded_layout = load_layout()
    if loaded_layout:
        current_layout = loaded_layout
        logger.info(f"Layout restaurado: {len(current_layout.get('widgets', []))} widgets")
        # Broadcast para clientes que já estiverem conectados
        await sio.emit('config_update', {'layout': current_layout})
    else:
        logger.info("Nenhum layout salvo encontrado. Iniciando com layout vazio.")
    
    logger.info("Starting background tick loop...")
    asyncio.create_task(tick_loop())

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
        
        # Envia o layout atual para o cliente recém-conectado
        if current_layout:
            logger.info(f"Enviando layout atual para {client_type} (SID: {sid})")
            await sio.emit('config_update', {'layout': current_layout}, to=sid)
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
            
            if result and result.get("status") == "widget_update":
                updated_widget = result.get("widget")
                if current_layout and updated_widget:
                    for i, w in enumerate(current_layout['widgets']):
                        if w['id'] == updated_widget['id']:
                            current_layout['widgets'][i] = updated_widget
                            await sio.emit('config_update', {'layout': current_layout})
                            break
        except Exception as e:
            logger.error(f"Plugin Execution Failed: {str(e)}")
    else:
        logger.warning(f"No plugin found for namespace: {namespace}")

@app.post("/api/update_config")
async def update_config(payload: dict):
    # This REST endpoint allows the Desktop to trigger an approved global layout update to the Devices
    global current_layout
    logger.info("Broadcasting config_update to devices...")
    current_layout = payload.get('layout')
    
    # Persiste o layout no disco
    save_layout(current_layout)
    
    await sio.emit('config_update', payload)
    return {"status": "ok", "message": "Broadcast sent"}

class ChatMessage(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    history: List[ChatMessage]

@app.post("/api/chat")
async def process_chat(req: ChatRequest):
    logger.info(f"Received LLM chat history with {len(req.history)} messages")
    try:
        # LLM decides which plugin and what arguments based on history
        history_dicts = [msg.dict() for msg in req.history]
        action_data = await get_action_from_history(history_dicts)
        
        if action_data.get("status") == "success":
            text_response = action_data.get("text_response")
            fc_data = action_data.get("function_call")
            
            result_payload = {
                "status": "success",
                "text_response": text_response
            }
            
            if fc_data:
                namespace = fc_data["plugin"]
                action = fc_data["action"]
                args = fc_data["args"]
                
                # Now we ask the matching plugin to convert this action info into a Widget architecture
                if namespace in plugins:
                    plugin_result = await plugins[namespace].execute(action, args)
                    
                    # Check if the plugin returned an error
                    if plugin_result.get("status") == "error":
                        error_msg = plugin_result.get("message", "Plugin execution failed.")
                        logger.warning(f"Plugin {namespace} returned error: {error_msg}")
                        # Send the error as a text response so the user sees it in chat
                        existing_text = result_payload.get("text_response", "") or ""
                        result_payload["text_response"] = f"{existing_text}\n⚠️ {error_msg}".strip()
                    else:
                        # Support plugins that return multiple widgets (e.g. media preset='complete')
                        generated_widgets = plugin_result.get("widgets")  # plural
                        generated_widget = plugin_result.get("widget")    # singular

                        if generated_widgets:
                            # Multiple widgets — bundle into one approval action
                            result_payload.update({
                                "plugin_namespace": namespace,
                                "action": action,
                                "generated_widgets": generated_widgets,
                                "plugin_response": plugin_result
                            })
                        elif generated_widget:
                            # Single widget — existing flow
                            result_payload.update({
                                "plugin_namespace": namespace,
                                "action": action,
                                "generated_widget": generated_widget,
                                "plugin_response": plugin_result
                            })
                else:
                    return {"error": f"Plugin {namespace} not found."}
                    
            return result_payload
        else:
            return {"error": action_data.get("message", "Unknown error")}
            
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
