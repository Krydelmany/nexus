import os
import time
import asyncio
from google import genai
from google.genai import types
from logger import setup_logger
from dotenv import load_dotenv
from prompts.system_prompt import build_full_prompt

load_dotenv(os.path.join(os.path.dirname(__file__), '.env'))
logger = setup_logger()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    logger.warning("GEMINI_API_KEY is not set. AI generation will fail.")

client = genai.Client(api_key=GEMINI_API_KEY)

# --- Lazy singleton: schemas + tool_name map loaded once on first call ---
_tool_schemas: list | None = None
_tool_name_map: dict[str, tuple[str, str]] | None = None

def _load_tool_schemas():
    """
    Instantiates each plugin once, extracts the tool schema,
    and builds a deterministic tool_name → (namespace, action) map.

    Uses the plugin's own `namespace` property as prefix to split correctly,
    instead of fragile `split('_')` heuristics.

    Example:
        tool_name = "http_monitor_create", namespace = "http_monitor"
        → strips prefix "http_monitor_" → action = "create"
    """
    global _tool_schemas, _tool_name_map

    if _tool_schemas is not None:
        return _tool_schemas, _tool_name_map

    from plugins import AVAILABLE_PLUGINS

    _tool_schemas = []
    _tool_name_map = {}

    for PluginClass in AVAILABLE_PLUGINS:
        plugin = PluginClass()
        schema = plugin.get_tool_schema()
        if not schema:
            continue

        tool_name = schema["name"]
        namespace = plugin.namespace
        prefix = namespace + "_"

        if tool_name.startswith(prefix):
            action = tool_name[len(prefix):]
        else:
            # Fallback: tool_name doesn't follow convention
            action = "execute"
            logger.warning(
                f"Tool '{tool_name}' does not start with namespace prefix '{prefix}'. "
                f"Falling back to action='execute'."
            )

        _tool_name_map[tool_name] = (namespace, action)
        _tool_schemas.append(schema)
        logger.info(f"Registered tool: {tool_name} → ({namespace}, {action})")

    # --- Meta-tools de operações de layout (não são plugins, operam sobre o layout existente) ---
    META_TOOLS = [
        (
            {
                "name": "layout_change_weather_city",
                "description": (
                    "Atualiza a cidade de um widget de clima já existente no layout. "
                    "Use quando o usuário pedir para mudar, trocar ou atualizar a cidade de um widget de temperatura/clima. "
                    "Esta tool substitui o widget antigo pela nova cidade automaticamente — não use layout_remove_widget + weather_get separadamente."
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "widget_id": {
                            "type": "STRING",
                            "description": "O campo 'id' do widget de clima a ser substituído (ex: 'weather_abc123')"
                        },
                        "new_city": {
                            "type": "STRING",
                            "description": "Nome da nova cidade (ex: 'Birigui', 'Campinas', 'Tokyo')"
                        },
                        "label": {
                            "type": "STRING",
                            "description": "Label opcional para o novo widget. Se omitido, usa 'Temp {cidade}'"
                        }
                    },
                    "required": ["widget_id", "new_city"]
                }
            },
            "layout", "change_weather_city"
        ),
        (
            {
                "name": "layout_update_widget",
                "description": (
                    "Atualiza um widget já existente no layout do dispositivo aplicando um JSON Patch (RFC 6902). "
                    "Use quando o usuário quiser renomear, alterar valores ou modificar propriedades de um widget existente. "
                    "Exemplos: mudar o label de um timer, ajustar o intervalo de um monitor HTTP."
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "widget_id": {
                            "type": "STRING",
                            "description": "O campo 'id' do widget a atualizar (ex: 'timer_abc123')"
                        },
                        "patch": {
                            "type": "ARRAY",
                            "description": (
                                "Array JSON Patch (RFC 6902). Cada item é um objeto com "
                                "'op' (replace/add/remove), 'path' ('/campo') e 'value'. "
                                "Exemplo: [{\"op\": \"replace\", \"path\": \"/label\", \"value\": \"Pomodoro\"}]"
                            ),
                            "items": {"type": "OBJECT"}
                        }
                    },
                    "required": ["widget_id", "patch"]
                }
            },
            "layout", "update_widget"
        ),
        (
            {
                "name": "layout_remove_widget",
                "description": (
                    "Remove um widget do layout do dispositivo. "
                    "Use quando o usuário pedir explicitamente para remover, deletar ou dispensar um widget."
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "widget_id": {
                            "type": "STRING",
                            "description": "O campo 'id' do widget a remover"
                        }
                    },
                    "required": ["widget_id"]
                }
            },
            "layout", "remove_widget"
        ),
        (
            {
                "name": "layout_change_columns",
                "description": (
                    "Muda o número de colunas do grid do dispositivo. "
                    "Use quando o usuário pedir para reorganizar a grade, modo foco, 'mais colunas', 'menos colunas', "
                    "ou quando o número de widgets exigir uma disposição diferente. "
                    "2 colunas = widgets maiores/mais legíveis. 3-4 colunas = mais widgets visíveis ao mesmo tempo."
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "columns": {
                            "type": "INTEGER",
                            "description": "Número de colunas: 2 (padrão Pi), 3 ou 4"
                        }
                    },
                    "required": ["columns"]
                }
            },
            "layout", "change_columns"
        ),
        (
            {
                "name": "layout_swap_widgets",
                "description": (
                    "Troca a posição de dois widgets no grid. "
                    "Use quando o usuário pedir para 'trocar de lugar', 'inverter posição', 'colocar X onde está Y', "
                    "'trocar X com Y', 'pôr X no lugar de Y' ou qualquer variação disso. "
                    "Os tamanhos dos widgets também são trocados automaticamente se forem diferentes."
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "widget_id_a": {
                            "type": "STRING",
                            "description": "ID do primeiro widget (o que vai para a posição do segundo)"
                        },
                        "widget_id_b": {
                            "type": "STRING",
                            "description": "ID do segundo widget (o que vai para a posição do primeiro)"
                        }
                    },
                    "required": ["widget_id_a", "widget_id_b"]
                }
            },
            "layout", "swap_widgets"
        ),
        (
            {
                "name": "layout_reorder_widget",
                "description": (
                    "Move um widget para uma posição diferente no grid do dispositivo. "
                    "Prefira usar coordenadas de grid (gridColumn, gridRow) para posicionamento preciso. "
                    "Alternativamente, aceita posições nomeadas ('top-left', etc.) ou índice numérico para compatibilidade."
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "widget_id": {
                            "type": "STRING",
                            "description": "O campo 'id' do widget a mover (ou '__last_added__' para o widget recém-criado)"
                        },
                        "gridColumn": {
                            "type": "INTEGER",
                            "description": "Coluna destino no grid (base 0). Ex: 0 = primeira coluna, 1 = segunda coluna"
                        },
                        "gridRow": {
                            "type": "INTEGER",
                            "description": "Linha destino no grid (base 0). Ex: 0 = primeira linha, 1 = segunda linha"
                        },
                        "position": {
                            "type": "STRING",
                            "description": (
                                "(Legado) Posição destino por nome ou índice. "
                                "'top-left' (0,0), 'top-right' (1,0), 'bottom-left' (0,1), 'bottom-right' (1,1). "
                                "Prefira usar gridColumn/gridRow para maior precisão."
                            )
                        },
                        "size": {
                            "type": "STRING",
                            "description": (
                                "Tamanho do widget: 'small' (1×1), 'medium' (2×1), 'large' (2×2), 'wide' (2×1 esticado), 'tall' (1×2) ou 'full' (4×1). "
                                "Se omitido, mantém o tamanho atual. "
                                "Pode ser combinado com gridColumn/gridRow ou usado sozinho para só redimensionar."
                            )
                        }
                    },
                    "required": ["widget_id"]
                }
            },
            "layout", "reorder_widget"
        ),
    ]

    for schema, namespace, action in META_TOOLS:
        _tool_schemas.append(schema)
        _tool_name_map[schema["name"]] = (namespace, action)
        logger.info(f"Registered meta-tool: {schema['name']} → ({namespace}, {action})")

    return _tool_schemas, _tool_name_map


_MAX_RETRIES = 1  # tentativas extras após primeira falha sem output

_FINISH_REASON_MESSAGES: dict[str, str] = {
    "SAFETY": "Solicitação bloqueada pelos filtros de segurança do modelo. Tente reformular o comando.",
    "RECITATION": "Solicitação bloqueada por filtros de reprodução de conteúdo. Tente reformular.",
}


async def get_action_from_history(history: list, current_layout: dict | None = None) -> dict:
    """
    Calls Gemini API with the available plugin schemas as tools,
    using a conversation history to maintain context.
    Returns the resolved function call data and any text response without executing it.
    """
    if not GEMINI_API_KEY:
        raise ValueError("Gemini API key is not configured.")

    schemas, tool_name_map = _load_tool_schemas()

    gemini_tools = [types.Tool(function_declarations=schemas)] if schemas else None

    full_system_prompt, layout_context = build_full_prompt(current_layout)

    contents = []
    for msg in history:
        role = msg.get('role', 'user')
        text = msg.get('content', '')
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=text)]))

    response = None
    t_llm_ms = 0
    tokens_in = 0
    tokens_out = 0
    text_response = None

    for attempt in range(_MAX_RETRIES + 1):
        t0 = time.perf_counter()
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=full_system_prompt,
                temperature=0.3,
                tools=gemini_tools,
                # força o modelo a sempre chamar uma tool quando há tools disponíveis,
                # evitando respostas vazias com finish_reason=STOP
                tool_config=types.ToolConfig(
                    function_calling_config=types.FunctionCallingConfig(mode="ANY")
                ) if gemini_tools else None,
            ),
        )
        t_llm_ms += int((time.perf_counter() - t0) * 1000)

        usage = response.usage_metadata
        tokens_in = getattr(usage, 'prompt_token_count', 0) or 0
        tokens_out = getattr(usage, 'candidates_token_count', 0) or 0

        text_response = response.text if response.text else None

        # resposta válida — sair do loop
        if response.function_calls or text_response:
            break

        # sem output — diagnosticar e decidir se tenta de novo
        finish_reason = str(response.candidates[0].finish_reason) if response.candidates else "NO_CANDIDATES"
        logger.warning(
            f"[tentativa {attempt + 1}/{_MAX_RETRIES + 1}] Gemini retornou output vazio. "
            f"finish_reason={finish_reason} | tokens_in={tokens_in} | tokens_out={tokens_out}"
        )

        # bloqueio de segurança — não adianta tentar de novo
        for key, msg in _FINISH_REASON_MESSAGES.items():
            if key in finish_reason:
                text_response = msg
                break

        if text_response:
            break

        if attempt < _MAX_RETRIES:
            logger.info(f"Repetindo chamada ao Gemini em 1s... (tentativa {attempt + 2}/{_MAX_RETRIES + 1})")
            await asyncio.sleep(1)
        else:
            text_response = f"Não consegui processar essa solicitação. (finish_reason={finish_reason})"

    fc_list = []

    if response and response.function_calls:
        for fc in response.function_calls:
            mapping = tool_name_map.get(fc.name)
            if not mapping:
                logger.warning(f"Gemini returned unknown tool name: '{fc.name}'. Ignoring.")
                continue
            namespace, action = mapping
            fc_list.append({
                "plugin": namespace,
                "action": action,
                "args": dict(fc.args) if fc.args else {}
            })
            logger.info(f"Gemini chose tool: {fc.name} with args: {fc.args}")
    elif text_response:
        logger.info(f"Gemini responded with text only: {text_response}")

    return {
        "status": "success",
        "text_response": text_response,
        "function_calls": fc_list,
        "function_call": fc_list[0] if fc_list else None,  # compat
        "t_llm_ms": t_llm_ms,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "layout_context_sent": layout_context,
    }
