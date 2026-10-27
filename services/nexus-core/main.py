import socketio
import uvicorn
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from action_routes import create_action_registry, create_candidate_store, register_action_routes
from agent_link import AgentHub, register_agent_namespace, wrap_plugins
from api_routes import register_api_routes
from nexus_context import NexusContext
from logger import setup_logger
from plugins import AVAILABLE_PLUGINS
from runtime import create_lifespan
from socket_handlers import register_socket_handlers
from layout_ops import register_plugins
from command_registry import build_command_registry
from nexus_auth import allowed_origins, require_token

logger = setup_logger()

# Initialize all plugins
plugins = {}
for PluginClass in AVAILABLE_PLUGINS:
    plugin_instance = PluginClass()
    plugins[plugin_instance.namespace] = plugin_instance
    logger.info('Loaded Plugin: %s', plugin_instance.namespace)

sio = socketio.AsyncServer(cors_allowed_origins=allowed_origins(), async_mode='asgi')
# Mídia, programas e CPU/RAM do PC vão para o Nexus Agent quando ele está conectado.
agent_hub = AgentHub()
wrap_plugins(plugins, agent_hub)
register_agent_namespace(sio, agent_hub)
ctx = NexusContext(logger=logger, plugins=plugins, current_layout=None, agent_hub=agent_hub)
action_store = create_candidate_store()
action_registry = create_action_registry(sio, action_store, ctx)

# Popula ctx.widget_type_to_plugin e ctx.singleton_namespaces a partir dos plugins carregados
register_plugins(ctx)

# Convenção opcional (como on_tick): plugins que precisam de acesso ao runtime
# (perfis, outros plugins, broadcast) recebem ctx+sio depois que ambos existem.
for plugin_instance in plugins.values():
    if hasattr(plugin_instance, 'attach_runtime'):
        plugin_instance.attach_runtime(ctx, sio)

# Agrega os comandos chamáveis (get_actions) num registro único — fonte de verdade
# para a IA e a validação, evitando botões ligados a comandos inexistentes.
_command_registry = build_command_registry(plugins)
logger.info(f"Command registry: {len(_command_registry)} comandos — {sorted(_command_registry)}")

# Create a FastAPI app and SocketIO server.
# require_token é dependency GLOBAL: roda em toda rota /api. Quando NEXUS_API_TOKEN
# não está definido, ela sempre passa (zero impacto no dev local).
app = FastAPI(
    title="Nexus Core",
    lifespan=create_lifespan(sio, ctx, action_registry=action_registry),
    dependencies=[Depends(require_token)],
)

# CORS restrito por env (default: localhost dev). CORSMiddleware fica por fora,
# então respostas 401 do token ainda recebem os headers CORS corretos.
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

socket_app = socketio.ASGIApp(sio, other_asgi_app=app)

register_socket_handlers(sio, ctx)
register_api_routes(app, sio, ctx)
register_action_routes(app, action_registry, sio, ctx, store=action_store)

if __name__ == '__main__':
    logger.info("Starting Nexus Core ASGI Server on port 8000...")
    # log_config=None: uvicorn não reconfigura os loggers dele por cima do
    # setup_logging() (que já aponta uvicorn/socket.io para o formatter do Nexus).
    uvicorn.run(socket_app, host="0.0.0.0", port=8000, log_config=None)
