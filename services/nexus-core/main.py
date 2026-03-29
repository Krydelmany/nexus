import socketio
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api_routes import register_api_routes
from nexus_context import NexusContext
from logger import setup_logger
from plugins import AVAILABLE_PLUGINS
from runtime import create_lifespan
from socket_handlers import register_socket_handlers
from layout_ops import register_plugins

logger = setup_logger()

# Initialize all plugins
plugins = {}
for PluginClass in AVAILABLE_PLUGINS:
    plugin_instance = PluginClass()
    plugins[plugin_instance.namespace] = plugin_instance
    logger.info(f"Loaded Plugin: {plugin_instance.namespace}")

sio = socketio.AsyncServer(cors_allowed_origins='*', async_mode='asgi')
ctx = NexusContext(logger=logger, plugins=plugins, current_layout=None)

# Popula ctx.widget_type_to_plugin e ctx.singleton_namespaces a partir dos plugins carregados
register_plugins(ctx)

# Create a FastAPI app and SocketIO server
app = FastAPI(title="Nexus Core", lifespan=create_lifespan(sio, ctx))

# Enable CORS for the REST endpoints
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

socket_app = socketio.ASGIApp(sio, other_asgi_app=app)

register_socket_handlers(sio, ctx)
register_api_routes(app, sio, ctx)

if __name__ == '__main__':
    logger.info("Starting Nexus Core ASGI Server on port 8000...")
    uvicorn.run(socket_app, host="0.0.0.0", port=8000)
