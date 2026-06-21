import os
import time
import asyncio
from google import genai
from google.genai import types
from logger import setup_logger
from dotenv import load_dotenv
from prompts.system_prompt import build_full_prompt
from metrics import log_event

load_dotenv(os.path.join(os.path.dirname(__file__), '.env'))
logger = setup_logger()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    logger.warning("GEMINI_API_KEY is not set. AI generation will fail.")

client = genai.Client(api_key=GEMINI_API_KEY)

# --- Modelo ativo ---
GEMINI_MODELS: dict[str, str] = {
    'gemini-3.5-flash': '3.5 Flash',
    'gemini-3.1-pro-preview': '3.1 Pro',
    'gemini-3.1-pro-preview-customtools': '3.1 Pro (Tools)',
    'gemini-3.1-flash-lite-preview': '3.1 Flash Lite',
    'gemini-3-flash-preview': '3.0 Flash',
    'gemini-2.5-pro': '2.5 Pro',
    'gemini-2.5-flash': '2.5 Flash',
}
_current_model: str = 'gemini-3.1-pro-preview'


def get_current_model() -> str:
    return _current_model


def set_current_model(model_id: str) -> bool:
    global _current_model
    if model_id not in GEMINI_MODELS:
        return False
    _current_model = model_id
    return True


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

        # Plugins podem expor schemas extras (ex: AiDynamicPlugin tem create + html_create)
        for extra_schema in getattr(plugin, 'get_extra_schemas', lambda: [])():
            extra_tool_name = extra_schema["name"]
            extra_prefix = namespace + "_"
            if extra_tool_name.startswith(extra_prefix):
                extra_action = extra_tool_name[len(extra_prefix):]
            else:
                extra_action = "execute"
            _tool_name_map[extra_tool_name] = (namespace, extra_action)
            _tool_schemas.append(extra_schema)
            logger.info(f"Registered extra tool: {extra_tool_name} → ({namespace}, {extra_action})")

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
                    "Exemplos: mudar label, ajustar intervalo, mudar cor, ocultar seções. "
                    "NUNCA use para widgets do tipo 'html' — use layout_update_html_widget para isso. "
                    "\n"
                    "CAMPOS ESPECIAIS DISPONÍVEIS:\n"
                    "• display_fields (system_monitor): lista das seções visíveis. Valores: 'cpu', 'ram', 'net', 'disk', 'sparkline'. "
                    "  Ausente = mostra tudo. Ex: patch [{\"op\":\"add\",\"path\":\"/display_fields\",\"value\":[\"ram\"]}] mostra só RAM.\n"
                    "• _style (qualquer widget): dict de CSS custom properties sobrepostas APENAS nesse widget (não vaza para outros). "
                    "  Variáveis de acento por tipo de widget:\n"
                    "    system_monitor → --sysmon-accent  (ex: {\"--sysmon-accent\":\"#a855f7\"} → gauges roxos)\n"
                    "    stat           → --stat-accent    (ex: {\"--stat-accent\":\"#00ff41\"} → verde terminal)\n"
                    "    timer          → --timer-accent   (ex: {\"--timer-accent\":\"#a855f7\"} → anel roxo)\n"
                    "    slider         → --slider-accent  (ex: {\"--slider-accent\":\"#22d3ee\"} → track ciano)\n"
                    "    text           → --text-accent    (ex: {\"--text-accent\":\"#00ff41\"} → relógio verde)\n"
                    "  Variáveis globais que funcionam em escopo do widget (afetam fundo e texto):\n"
                    "    --surface-1 (fundo principal), --text-primary, --text-secondary, --text-tertiary\n"
                    "  Exemplos de temas prontos (use como referência):\n"
                    "    Terminal stat:    {\"--stat-accent\":\"#00ff41\",\"--surface-1\":\"#000000\",\"--text-primary\":\"#00ff41\",\"--text-tertiary\":\"#00cc33\"}\n"
                    "    Roxo timer:       {\"--timer-accent\":\"#a855f7\"}\n"
                    "    Neon ciano stat:  {\"--stat-accent\":\"#22d3ee\"}\n"
                    "    Âmbar slider:     {\"--slider-accent\":\"#f59e0b\"}\n"
                    "    Minimalista dark stat: {\"--stat-accent\":\"#ffffff\",\"--surface-1\":\"#000000\",\"--text-primary\":\"#ffffff\",\"--text-tertiary\":\"#888888\"}\n"
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "widget_id": {
                            "type": "STRING",
                            "description": "O campo 'id' do widget a atualizar (ex: 'timer_abc123'). Use '__last_added__' para o widget recém-criado no mesmo turno."
                        },
                        "patch": {
                            "type": "ARRAY",
                            "description": (
                                "Array JSON Patch (RFC 6902). Cada item é um objeto com "
                                "'op' (replace/add/remove), 'path' ('/campo') e 'value'. "
                                "Exemplos: "
                                "[{\"op\":\"replace\",\"path\":\"/label\",\"value\":\"Pomodoro\"}] renomeia. "
                                "[{\"op\":\"add\",\"path\":\"/_style\",\"value\":{\"--sysmon-accent\":\"#a855f7\"}}] muda cor. "
                                "[{\"op\":\"add\",\"path\":\"/display_fields\",\"value\":[\"ram\"]}] mostra só RAM."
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
                "name": "layout_update_html_widget",
                "description": (
                    "Atualiza o HTML de um widget do tipo 'html' já existente no layout. "
                    "Use quando o usuário pedir para modificar, melhorar, corrigir, atualizar ou regenerar um widget HTML. "
                    "Regenere o HTML COMPLETO com base no feedback do usuário e na descrição original do widget. "
                    "Aplique as mesmas regras de qualidade e design do HTML WIDGET RULES."
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "widget_id": {
                            "type": "STRING",
                            "description": "O campo 'id' do widget HTML a atualizar (ex: 'html_abc123')"
                        },
                        "html": {
                            "type": "STRING",
                            "description": "HTML completo novo do widget (substitui o anterior inteiro)"
                        },
                        "label": {
                            "type": "STRING",
                            "description": "Novo label do widget (opcional — omita para manter o atual)"
                        },
                        "size": {
                            "type": "STRING",
                            "description": "Novo tamanho (opcional): 'small', 'medium', 'tall', 'large', 'screen'. Omita para manter o atual."
                        }
                    },
                    "required": ["widget_id", "html"]
                }
            },
            "layout", "update_html_widget"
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
                "name": "layout_apply_skin",
                "description": (
                    "Aplica um tema visual HTML (skin) em um widget media_player ou system_monitor existente. "
                    "O skin renderiza dados reais recebidos via postMessage. "
                    "Use quando o usuário pedir um tema visual diferente (ex: terminal, minimal, dark, roxo, neon). "
                    "Para REMOVER o skin e voltar ao tema padrão nativo, passe skin_html vazio."
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "widget_id": {
                            "type": "STRING",
                            "description": "ID do widget media_player ou system_monitor. Use '__last_added__' para o widget recém-criado no mesmo turno."
                        },
                        "skin_html": {
                            "type": "STRING",
                            "description": (
                                "HTML completo do skin (sem <html>/<head>/<body> — apenas conteúdo com <style> e <script>). "
                                "Para media_player: window.addEventListener('message', e => { if(e.data?.type==='nexus_media') { const d=e.data.data; /* title,artist,album,playing,position_s,duration_s,volume,thumbnail_b64,ts */ } }). "
                                "Comandos media: window.parent.postMessage({command:'media.play_pause',args:{}}, '*'). "
                                "Para system_monitor: window.addEventListener('message', e => { if(e.data?.type==='nexus_sysmon') { const d=e.data.data; /* cpu_percent,ram_used_mb,ram_total_mb,ram_pct,net_sent_mb,net_recv_mb,disk_used_gb,disk_total_gb,display_fields,ts */ } }). "
                                "Para REMOVER o skin, passe string vazia ''."
                            )
                        },
                    },
                    "required": ["widget_id", "skin_html"]
                }
            },
            "layout", "apply_skin"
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
                                "Tamanho do widget: 'small' (1×1), 'medium' (2×1), 'tall' (1×2), 'large' (2×2), 'full' (4×1), 'screen' (4×4 — tela cheia). "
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
        (
            {
                "name": "layout_rollback",
                "description": (
                    "Desfaz as últimas N operações de layout, restaurando o estado anterior. "
                    "Use quando o usuário disser 'desfaz', 'undo', 'volta', 'reverte', 'não era isso', "
                    "'volte como estava', 'desfaça o que fez', 'quero o anterior', ou qualquer pedido de reverter mudança. "
                    "steps=1 (padrão) desfaz a última operação. steps=2 desfaz as duas últimas, etc. Máximo: 20 passos."
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "steps": {
                            "type": "INTEGER",
                            "description": "Número de operações a desfazer (padrão: 1, máximo: 20)"
                        }
                    },
                    "required": []
                }
            },
            "layout", "rollback"
        ),
    ]

    for schema, namespace, action in META_TOOLS:
        _tool_schemas.append(schema)
        _tool_name_map[schema["name"]] = (namespace, action)
        logger.info(f"Registered meta-tool: {schema['name']} → ({namespace}, {action})")

    return _tool_schemas, _tool_name_map


_MAX_RETRIES = 2  # tentativas extras após primeira falha sem output

_FINISH_REASON_MESSAGES: dict[str, str] = {
    "SAFETY": "Solicitação bloqueada pelos filtros de segurança do modelo. Tente reformular o comando.",
    "RECITATION": "Solicitação bloqueada por filtros de reprodução de conteúdo. Tente reformular.",
}


async def get_action_from_history(
    history: list,
    current_layout: dict | None = None,
    user_profile: dict | None = None,
) -> dict:
    """
    Calls Gemini API with the available plugin schemas as tools,
    using a conversation history to maintain context.
    Returns the resolved function call data and any text response without executing it.

    user_profile (opcional): perfil ativo do usuário; quando não-neutro, é injetado
    no fim do system prompt para adaptar decisões estéticas dos widgets gerados.
    """
    if not GEMINI_API_KEY:
        raise ValueError("Gemini API key is not configured.")

    schemas, tool_name_map = _load_tool_schemas()

    gemini_tools = [types.Tool(function_declarations=schemas)] if schemas else None

    full_system_prompt, layout_context = build_full_prompt(current_layout, user_profile)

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

    _LLM_TIMEOUT = 150.0  # segundos — HTML screen widgets podem levar 90s+ para gerar

    for attempt in range(_MAX_RETRIES + 1):
        t0 = time.perf_counter()
        try:
            # Usa cliente async para não bloquear o event loop do Socket.IO durante a chamada.
            # Sem isso, o backend trava enquanto o Gemini processa e os clientes desconectam.
            response = await asyncio.wait_for(
                client.aio.models.generate_content(
                    model=_current_model,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=full_system_prompt,
                        temperature=0.3,
                        tools=gemini_tools,
                        # força o modelo a sempre chamar uma tool quando há tools disponíveis,
                        # evitando respostas vazias com finish_reason=STOP
                        tool_config=types.ToolConfig(
                            function_calling_config=types.FunctionCallingConfig(mode="AUTO")
                        ) if gemini_tools else None,
                    ),
                ),
                timeout=_LLM_TIMEOUT,
            )
        except asyncio.TimeoutError:
            logger.warning(
                f"[tentativa {attempt + 1}/{_MAX_RETRIES + 1}] Timeout na chamada ao Gemini "
                f"({_LLM_TIMEOUT}s excedido)"
            )
            if attempt < _MAX_RETRIES:
                logger.info(f"Repetindo chamada ao Gemini em 1s... (tentativa {attempt + 2}/{_MAX_RETRIES + 1})")
                log_event('llm_retry', attempt=attempt + 1, reason='TIMEOUT', delay_s=1)
                await asyncio.sleep(1)
                continue
            text_response = "A geração demorou mais que o esperado e foi cancelada. Tente novamente."
            response = None
            break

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
            log_event('llm_retry', attempt=attempt + 1, reason=finish_reason, delay_s=1)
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


async def stream_llm_response(
    history: list,
    current_layout: dict | None = None,
    user_profile: dict | None = None,
):
    """
    Async generator — versão streaming de get_action_from_history.
    Produz dicts com type='text' (chunk de texto) e type='complete' (resultado final com function_calls).
    Usado pelo endpoint /api/chat/stream para SSE.
    """
    if not GEMINI_API_KEY:
        yield {"type": "error", "content": "Gemini API key não configurada."}
        return

    schemas, tool_name_map = _load_tool_schemas()
    gemini_tools = [types.Tool(function_declarations=schemas)] if schemas else None
    full_system_prompt, layout_context = build_full_prompt(current_layout, user_profile)

    contents = [
        types.Content(role=msg.get('role', 'user'), parts=[types.Part.from_text(text=msg.get('content', ''))])
        for msg in history
    ]

    accumulated_text = ""
    accumulated_fc: list[dict] = []
    tokens_in = 0
    tokens_out = 0

    _STREAM_TIMEOUT = 90.0  # segundos — timeout para o Gemini iniciar o stream

    t0 = time.perf_counter()
    try:
        stream = await asyncio.wait_for(
            client.aio.models.generate_content_stream(
                model=_current_model,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=full_system_prompt,
                    temperature=0.3,
                    tools=gemini_tools,
                    tool_config=types.ToolConfig(
                        function_calling_config=types.FunctionCallingConfig(mode="AUTO")
                    ) if gemini_tools else None,
                ),
            ),
            timeout=_STREAM_TIMEOUT,
        )
        async for chunk in stream:
            # usage_metadata costuma vir no chunk final (às vezes sem candidates) —
            # capturar antes do early-continue. Mantém o último valor não-zero.
            usage = getattr(chunk, 'usage_metadata', None)
            if usage:
                tokens_in = getattr(usage, 'prompt_token_count', 0) or tokens_in
                tokens_out = getattr(usage, 'candidates_token_count', 0) or tokens_out
            if not chunk.candidates:
                continue
            content = chunk.candidates[0].content
            if not content or not getattr(content, 'parts', None):
                continue
            for part in content.parts:
                text = getattr(part, 'text', None)
                fc = getattr(part, 'function_call', None)
                if text:
                    accumulated_text += text
                    yield {"type": "text", "content": text}
                elif fc and getattr(fc, 'name', None):
                    mapping = tool_name_map.get(fc.name)
                    if mapping:
                        ns, action = mapping
                        entry = {"plugin": ns, "action": action, "args": dict(fc.args) if fc.args else {}}
                        if entry not in accumulated_fc:
                            accumulated_fc.append(entry)
                            logger.info(f"[stream] tool call: {fc.name} → {ns}.{action}")

    except asyncio.TimeoutError:
        logger.warning(f"[stream] Timeout na chamada ao Gemini ({_STREAM_TIMEOUT}s excedido)")
        yield {"type": "error", "content": "O modelo demorou demais para responder. Tente novamente."}
        return
    except Exception as e:
        err_str = str(e)
        logger.error(f"[stream] Erro na chamada ao Gemini: {err_str}")
        # 503 de alta demanda — mensagem amigável em vez de JSON cru
        if "503" in err_str or "high demand" in err_str or "UNAVAILABLE" in err_str:
            yield {"type": "error", "content": "O modelo Gemini está com alta demanda no momento. Aguarde alguns segundos e tente novamente."}
        else:
            yield {"type": "error", "content": err_str}
        return

    t_llm_ms = int((time.perf_counter() - t0) * 1000)
    yield {
        "type": "complete",
        "result": {
            "status": "success",
            "text_response": accumulated_text or None,
            "function_calls": accumulated_fc,
            "layout_context_sent": layout_context,
            "t_llm_ms": t_llm_ms,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
        },
    }
