import copy
import jsonpatch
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

# Namespaces que admitem apenas uma instância no layout (singletons)
SINGLETON_NAMESPACES = {'media', 'system_stats', 'timer'}

# Maps widget types to the plugin namespace that handles their on_tick
WIDGET_TYPE_TO_PLUGIN = {
    'timer': 'timer',
    'stat': 'http_monitor',  # Stats podem ser de http_monitor OU weather
    'media_player': 'media',
    'text': 'system_stats',
}

def _find_widget_by_id(widgets: list, widget_id: str) -> tuple:
    """Retorna (índice, widget) para o widget_id fornecido, ou (-1, None) se não encontrado."""
    for i, w in enumerate(widgets):
        if w.get('id') == widget_id:
            return i, w
    return -1, None


def _resolve_position(position: str, widget_count: int) -> int:
    """
    Converte nome de posição ou índice numérico para índice inteiro do array.
    Posições nomeadas assumem grid de 2 colunas.
    """
    named_positions = {
        'top-left': 0,
        'top-right': 1,
        'bottom-left': 2,
        'bottom-right': 3,
    }
    if position in named_positions:
        return named_positions[position]
    try:
        idx = int(position)
        return max(0, min(idx, widget_count - 1))  # clamp para limites válidos
    except ValueError:
        return 0


def _check_duplicate_in(namespace: str, layout: dict) -> bool:
    """
    Verifica se já existe um widget desse namespace no layout fornecido.
    Apenas namespaces singleton são verificados.
    """
    if namespace not in SINGLETON_NAMESPACES:
        return False
    for w in layout.get('widgets', []):
        source = w.get('_source_plugin') or WIDGET_TYPE_TO_PLUGIN.get(w.get('type', ''))
        if source == namespace:
            return True
    return False


def apply_layout_operation(action: str, args: dict, layout: dict | None = None) -> dict:
    """
    Aplica uma operação de layout (update, remove, reorder) sobre o layout fornecido
    (ou current_layout se não especificado). Trabalha em deep copy.

    Retorna dict com:
        status: "success" | "error"
        operation: nome da operação
        resulting_layout: layout completo após a operação (apenas em success)
        summary: descrição legível para o card de aprovação
        message: mensagem de erro (apenas em error)
    """
    source = layout if layout is not None else current_layout
    if not source:
        return {"status": "error", "message": "Nenhum layout ativo para modificar."}

    layout_copy = copy.deepcopy(source)
    widgets = layout_copy.get('widgets', [])

    if action == 'update_widget':
        widget_id = args.get('widget_id')
        patch = args.get('patch', [])
        idx, widget = _find_widget_by_id(widgets, widget_id)
        if widget is None:
            return {"status": "error", "message": f"Widget '{widget_id}' não encontrado no layout."}
        try:
            # Normaliza o patch: converte 'replace' para 'add' em paths que não existem no widget
            # Evita falha do RFC 6902 onde 'replace' exige que o campo já exista
            normalized_patch = []
            for op in patch:
                if op.get('op') == 'replace':
                    path = op.get('path', '')
                    # Verifica se o campo de nível superior existe no widget
                    top_field = path.lstrip('/').split('/')[0]
                    if top_field and top_field not in widget:
                        op = dict(op, op='add')
                normalized_patch.append(op)

            patched = jsonpatch.apply_patch(widget, normalized_patch)
            # Garante que o id não foi removido/alterado pelo patch
            patched['id'] = widget_id
            # Sincroniza remaining com duration em widgets de timer quando duration muda
            # (evita estado inconsistente onde o timer conta a partir do valor antigo)
            if patched.get('type') == 'timer' and patched.get('duration') != widget.get('duration'):
                patched['remaining'] = patched['duration']
            widgets[idx] = patched
        except Exception as e:
            return {"status": "error", "message": f"Patch inválido: {str(e)}"}
        summary = f"Atualizando '{widget.get('label') or widget_id}'"

    elif action == 'remove_widget':
        widget_id = args.get('widget_id')
        idx, widget = _find_widget_by_id(widgets, widget_id)
        if widget is None:
            return {"status": "error", "message": f"Widget '{widget_id}' não encontrado."}
        widgets.pop(idx)
        summary = f"Removendo '{widget.get('label') or widget_id}'"

    elif action == 'reorder_widget':
        widget_id = args.get('widget_id')
        position = str(args.get('position', '0'))
        idx, widget = _find_widget_by_id(widgets, widget_id)
        if widget is None:
            return {"status": "error", "message": f"Widget '{widget_id}' não encontrado."}
        target = _resolve_position(position, len(widgets))
        widgets.pop(idx)
        widgets.insert(target, widget)
        summary = f"Movendo '{widget.get('label') or widget_id}' para posição {position}"

    else:
        return {"status": "error", "message": f"Operação desconhecida: {action}"}

    layout_copy['widgets'] = widgets
    return {
        "status": "success",
        "operation": action,
        "resulting_layout": {
            "version": "1.0",
            "layout": layout_copy
        },
        "summary": summary
    }


async def change_weather_city(args: dict, layout: dict | None = None) -> dict:
    """
    Substitui um widget de clima existente por um novo com outra cidade.
    Remove o widget antigo e cria um novo via WeatherPlugin atomicamente.

    # TODO: tornar esta operação invisível ao usuário (sem card de aprovação)
    #       quando o sistema de operações confiáveis estiver maduro.
    #       Por enquanto aparece como auto_approve=True (sem confirmação manual).
    """
    source = layout if layout is not None else current_layout
    widget_id = args.get('widget_id')
    new_city = args.get('new_city')
    label = args.get('label')

    if not widget_id or not new_city:
        return {"status": "error", "message": "widget_id e new_city são obrigatórios."}

    if not source:
        return {"status": "error", "message": "Nenhum layout ativo."}

    layout_copy = copy.deepcopy(source)
    widgets = layout_copy.get('widgets', [])

    idx, old_widget = _find_widget_by_id(widgets, widget_id)
    if old_widget is None:
        return {"status": "error", "message": f"Widget '{widget_id}' não encontrado."}

    # Remove widget antigo mantendo a posição para inserir o novo no mesmo lugar
    widgets.pop(idx)

    # Cria novo widget de clima via plugin
    weather_plugin = plugins.get('weather')
    if not weather_plugin:
        return {"status": "error", "message": "Plugin weather não está disponível."}

    plugin_result = await weather_plugin.execute('get', {'city': new_city, 'label': label})
    if plugin_result.get('status') == 'error':
        return {"status": "error", "message": plugin_result.get('message', 'Erro ao buscar clima.')}

    new_widget = plugin_result.get('widget')
    if not new_widget:
        return {"status": "error", "message": "Plugin weather não retornou widget."}

    # Insere novo widget na mesma posição do antigo
    widgets.insert(idx, new_widget)
    layout_copy['widgets'] = widgets

    return {
        "status": "success",
        "operation": "change_weather_city",
        "resulting_layout": {"version": "1.0", "layout": layout_copy},
        "summary": f"Atualizando clima para {new_city}"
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

class QuickActionRequest(BaseModel):
    namespace: str
    action: str
    args: dict = {}

@app.post("/api/quick_action")
async def quick_action(req: QuickActionRequest):
    """Executa um plugin diretamente, sem passar pelo LLM."""
    global current_layout

    if req.namespace not in plugins:
        return {"status": "error", "message": f"Plugin '{req.namespace}' não encontrado."}

    layout_ref = current_layout or {"columns": 2, "widgets": []}

    if _check_duplicate_in(req.namespace, layout_ref):
        return {"status": "duplicate", "message": f"Já existe um widget de '{req.namespace}' no layout."}

    try:
        result = await plugins[req.namespace].execute(req.action, req.args)
    except Exception as e:
        logger.error(f"quick_action plugin error: {e}")
        return {"status": "error", "message": str(e)}

    if result.get("status") == "error":
        return result

    new_widgets = result.get("widgets") or ([result["widget"]] if result.get("widget") else [])
    if not new_widgets:
        return {"status": "error", "message": "Plugin não retornou widgets."}

    if current_layout is None:
        current_layout = {"columns": 2, "widgets": []}

    current_layout["widgets"] = current_layout.get("widgets", []) + new_widgets
    save_layout(current_layout)
    await sio.emit("config_update", {"layout": current_layout})

    return {"status": "success", "layout": current_layout}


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
        action_data = await get_action_from_history(history_dicts, current_layout=current_layout)
        
        if action_data.get("status") == "success":
            text_response = action_data.get("text_response")
            fc_list = action_data.get("function_calls") or []

            result_payload = {
                "status": "success",
                "text_response": text_response
            }

            if fc_list:
                # Layout de trabalho: acumula mudanças de múltiplas operações em sequência
                working_layout = copy.deepcopy(current_layout) if current_layout else {"columns": 2, "widgets": []}
                ops_performed = []   # rastreia tipos de operação para decidir auto_approve
                last_new_widgets = []
                last_summary = None

                for fc_data in fc_list:
                    namespace = fc_data["plugin"]
                    action = fc_data["action"]
                    args = fc_data["args"]

                    # --- Branch A: meta-tools de layout ---
                    if namespace == "layout":
                        # Resolve token especial __last_added__ para o ID do widget recém-criado
                        if action == "reorder_widget" and args.get("widget_id") == "__last_added__":
                            if last_new_widgets:
                                args = {**args, "widget_id": last_new_widgets[-1]["id"]}
                            else:
                                existing = result_payload.get("text_response", "") or ""
                                result_payload["text_response"] = f"{existing}\n⚠️ Nenhum widget foi adicionado para reposicionar.".strip()
                                continue

                        # change_weather_city é assíncrono (chama o plugin internamente)
                        if action == "change_weather_city":
                            op_result = await change_weather_city(args, layout=working_layout)
                        else:
                            op_result = apply_layout_operation(action, args, layout=working_layout)

                        if op_result["status"] == "error":
                            existing = result_payload.get("text_response", "") or ""
                            result_payload["text_response"] = f"{existing}\n⚠️ {op_result['message']}".strip()
                        else:
                            working_layout = op_result["resulting_layout"]["layout"]
                            ops_performed.append(action)
                            last_summary = op_result["summary"]
                        continue

                    # --- Branch B: verificação de duplicata para ADD ---
                    if _check_duplicate_in(namespace, working_layout):
                        label_map = {
                            'media': 'mídia',
                            'system_stats': 'monitoramento de sistema',
                            'timer': 'timer',
                        }
                        label = label_map.get(namespace, namespace)
                        existing = result_payload.get("text_response", "") or ""
                        result_payload["text_response"] = (
                            f"{existing}\nJá existe um widget de {label} no layout. "
                            "Para modificá-lo, peça para atualizar o widget existente."
                        ).strip()
                        continue

                    # --- Branch C: plugin (ADD novo widget) ---
                    if namespace not in plugins:
                        logger.warning(f"Plugin {namespace} not found — skipping.")
                        continue

                    plugin_result = await plugins[namespace].execute(action, args)

                    if plugin_result.get("status") == "error":
                        error_msg = plugin_result.get("message", "Plugin execution failed.")
                        logger.warning(f"Plugin {namespace} returned error: {error_msg}")
                        existing_text = result_payload.get("text_response", "") or ""
                        result_payload["text_response"] = f"{existing_text}\n⚠️ {error_msg}".strip()
                        continue

                    new_widgets = plugin_result.get("widgets") or (
                        [plugin_result["widget"]] if plugin_result.get("widget") else []
                    )
                    if new_widgets:
                        working_layout["widgets"] = working_layout.get("widgets", []) + new_widgets
                        ops_performed.append("add_widget")
                        last_new_widgets = new_widgets
                        first = new_widgets[0]
                        last_summary = f"Adicionando '{first.get('label') or first.get('type', 'widget')}'"
                        result_payload.update({
                            "plugin_namespace": namespace,
                            "action": action,
                            "generated_widgets": plugin_result.get("widgets"),
                            "generated_widget": plugin_result.get("widget"),
                        })

                # --- Monta resposta final se houve operações com sucesso ---
                if ops_performed:
                    # Operação composta (ex: remove + add) → usa "compound" como label
                    final_op = ops_performed[-1] if len(ops_performed) == 1 else "compound"

                    # Auto-aprova ADD, UPDATE e operações compostas de substituição
                    # Pede confirmação apenas para REMOVE e REORDER isolados (destrutivos sem compensação)
                    has_remove = "remove_widget" in ops_performed
                    has_reorder = "reorder_widget" in ops_performed
                    has_add = "add_widget" in ops_performed
                    has_compound_replace = "change_weather_city" in ops_performed
                    auto_approve = (
                        not (has_remove or has_reorder)
                        or (has_remove and has_add)
                        or has_compound_replace
                    )

                    result_payload.update({
                        "operation": final_op,
                        "operation_summary": last_summary,
                        "resulting_layout": {"version": "1.0", "layout": working_layout},
                        "auto_approve": auto_approve,
                    })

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
