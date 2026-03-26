import os
import time
from google import genai
from google.genai import types
from logger import setup_logger
from dotenv import load_dotenv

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
                                "Tamanho do widget: 'small' (1×1), 'medium' (2×1), 'large' (2×2). "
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

    system_prompt = """
    You are the central intelligence coordinator for the Nexus IoT system.
    Your task is to determine which of the provided tools (plugins) best satisfies the user's intent, based on the conversation history.
    
    CRITICAL RULES:
    1. You MUST NOT assume or guess default values for critical parameters that require absolute precision (e.g., the specific duration of a timer). If a critical parameter is missing, ask the user in plain text.
    2. However, for generic or broad requests (e.g., "create a media control", "show my system stats"), you SHOULD assume the best default configuration (like a "volume_slider" or a generic "pomodoro" timer) instead of asking overly specific clarifying questions.
    3. You MAY respond with plain text to converse with the user, clarify requests, or explain an action you are about to take.
    4. You MAY call a tool if the user's intent is clear and you have enough information to form a useful default widget.
    5. You MAY do both: respond with text AND call a tool simultaneously.
    6. PROACTIVE ASSUMPTION RULE: whenever you act on a generic request using default parameters (rule 2), you MUST ALSO send a short text response alongside the tool call explaining: what you created, what assumption you made, and an offer to adjust. Keep it natural and concise — one or two sentences max. Examples:
       - "Criei um timer Pomodoro de 25 minutos — padrão pra sessões de foco. Quer ajustar a duração ou o modo?"
       - "Adicionei o monitor de mídia completo com controles de volume e navegação. Prefere uma versão mais simples?"
       - "Busquei a temperatura atual de São Paulo. Quer mudar a cidade ou o intervalo de atualização?"
    
    KNOWN WORKING PUBLIC APIs for http_monitor (USE THESE, they are verified):
    - Bitcoin (USD): url="https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd", json_path="bitcoin.usd", unit="USD"
    - Ethereum (USD): url="https://api.coingecko.com/api/v3/simple/price?ids=ethereum&vs_currencies=usd", json_path="ethereum.usd", unit="USD"
    - Any crypto: CoinGecko pattern → https://api.coingecko.com/api/v3/simple/price?ids={coin_id}&vs_currencies={currency}, json_path="{coin_id}.{currency}"
    - USD/BRL (Dólar): url="https://economia.awesomeapi.com.br/json/last/USD-BRL", json_path="USDBRL.bid", unit="BRL"
    - EUR/BRL (Euro): url="https://economia.awesomeapi.com.br/json/last/EUR-BRL", json_path="EURBRL.bid", unit="BRL"
    - Any currency pair: AwesomeAPI pattern → https://economia.awesomeapi.com.br/json/last/{FROM}-{TO}, json_path="{FROM}{TO}.bid"
    - Weather/Temperature for any city: url="https://wttr.in/{city}?format=j1", json_path="current_condition[0].temp_C", unit="°C"
    - Weather humidity: url="https://wttr.in/{city}?format=j1", json_path="current_condition[0].humidity", unit="%"
    
    IMPORTANT: Use ONLY free public APIs that require NO authentication.
    NEVER use: OpenWeatherMap (requires API key), api.coindesk.com (discontinued), open-notify.org (discontinued), or ANY API with {API_KEY}, YOUR_API_KEY, or token placeholders in the URL.

    LAYOUT MANAGEMENT RULES:
    - Para MODIFICAR um widget que já existe no layout, use layout_update_widget.
    - Para REMOVER um widget que o usuário não quer mais, use layout_remove_widget.
    - Para MOVER um widget de posição, use layout_reorder_widget.
    - Para ADICIONAR um tipo de widget completamente novo, use as tools de plugin (timer_create, http_monitor_create, etc.).
    - NUNCA chame uma tool de plugin para recriar um widget que já existe — use layout_update_widget.
    - ATENÇÃO widgets de clima (weather): para mudar a CIDADE use SOMENTE layout_change_weather_city.
      NUNCA use layout_remove_widget + weather_get separadamente para isso — use a tool dedicada.
    - NUNCA peça ao usuário um widget_id. Você já tem os IDs de todos os widgets existentes em CURRENT LAYOUT WIDGETS.
      Quando o usuário referenciar um widget pelo tipo ou label (ex: "remove o timer", "muda o pomodoro"), identifique
      o ID correspondente no layout e use-o diretamente na tool call, sem perguntar nada ao usuário.
    - POSICIONAMENTO AO CRIAR: Se o usuário pedir para criar um widget em uma posição específica OU com tamanho específico
      (ex: "adiciona em cima na direita um monitor de clima grande"), chame a tool de criação do plugin E EM SEGUIDA
      chame layout_reorder_widget com widget_id: "__last_added__", a posição e/ou tamanho desejados.
      O token "__last_added__" é resolvido automaticamente para o ID do widget recém-criado.
      Nunca deixe de fazer esse segundo call quando uma posição ou tamanho for solicitado.

    SIZE MANAGEMENT RULES:
    - Tamanhos disponíveis: 'small'=1×1, 'medium'=2×1 (padrão sliders/text/media), 'large'=2×2.
    - Padrão por tipo: button/stat/timer → small; text/slider/media_player → medium.
    - Para mudar tamanho de um widget existente, use layout_reorder_widget com 'size' (sozinho ou combinado com gridColumn/gridRow).
    - Use 'large' quando o usuário pedir "grande", "destaque", "principal", ou para media player como foco único.
    - Não mude tamanho sem intenção explícita do usuário.
    - AO CRIAR com tamanho específico: siga o padrão acima de POSICIONAMENTO AO CRIAR.
    """

    # Injeta contexto do layout atual para que o LLM saiba os IDs dos widgets existentes
    import json as _json
    from layout_ops import get_widget_size, DEFAULT_COLUMNS, DEFAULT_ROWS

    layout_context = ""
    if current_layout:
        columns = current_layout.get('columns', DEFAULT_COLUMNS)
        rows = current_layout.get('rows', DEFAULT_ROWS)
        widgets = current_layout.get('widgets', [])

        if widgets:
            widgets_summary = []
            for w in widgets:
                summary = {
                    "id": w.get("id"),
                    "type": w.get("type"),
                    "label": w.get("label"),
                }
                # Inclui posição se disponível
                if w.get("gridColumn") is not None and w.get("gridRow") is not None:
                    summary["position"] = f"({w['gridColumn']}, {w['gridRow']})"
                # Inclui tamanho
                summary["size"] = get_widget_size(w)
                widgets_summary.append(summary)

            layout_context = (
                f"\n\nCURRENT LAYOUT (grid: {columns} columns × {rows} rows):\n"
                f"Widgets:\n{_json.dumps(widgets_summary, ensure_ascii=False, indent=2)}\n"
                f"Use these IDs for update/remove/reorder operations."
            )
        else:
            layout_context = f"\n\nCURRENT LAYOUT: Empty grid ({columns} columns × {rows} rows). No widgets present."

    full_system_prompt = system_prompt + layout_context

    contents = []
    for msg in history:
        role = msg.get('role', 'user')
        text = msg.get('content', '')
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=text)]))
        
    t0 = time.perf_counter()
    response = client.models.generate_content(
        model='gemini-2.5-flash',
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=full_system_prompt,
            temperature=0.3,
            tools=gemini_tools
        ),
    )
    t_llm_ms = int((time.perf_counter() - t0) * 1000)

    usage = response.usage_metadata
    tokens_in = getattr(usage, 'prompt_token_count', 0) or 0
    tokens_out = getattr(usage, 'candidates_token_count', 0) or 0

    text_response = response.text if response.text else None
    fc_list = []

    if response.function_calls:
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
    else:
        if text_response:
            logger.info(f"Gemini responded with text only: {text_response}")
        else:
            logger.warning("Gemini failed to return a function call or text.")
            text_response = "Não consegui processar essa solicitação."

    return {
        "status": "success",
        "text_response": text_response,
        "function_calls": fc_list,
        "function_call": fc_list[0] if fc_list else None,  # compat
        "t_llm_ms": t_llm_ms,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
    }
