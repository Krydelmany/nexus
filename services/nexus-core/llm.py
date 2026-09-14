import os
import re
import time
import asyncio
from google import genai
from google.genai import types
from logger import setup_logger
from dotenv import load_dotenv
from prompts.system_prompt import build_full_prompt
from metrics import log_event
from tool_selection import select_tool_schemas
from telemetry_pricing import usage_from_metadata

load_dotenv(os.path.join(os.path.dirname(__file__), '.env'))
logger = setup_logger()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    logger.warning("GEMINI_API_KEY is not set. AI generation will fail.")

client = genai.Client(api_key=GEMINI_API_KEY)

# --- Modelo ativo ---
GEMINI_MODELS: dict[str, str] = {
    'gemini-3.7-flash': '3.7 Flash',
    'gemini-3.6-flash': '3.6 Flash',
    'gemini-3.5-flash': '3.5 Flash',
    'gemini-3.1-pro-preview': '3.1 Pro',
    'gemini-3.1-flash-lite-preview': '3.1 Flash Lite',
    'gemini-3-flash-preview': '3.0 Flash',
    'gemini-2.5-pro': '2.5 Pro',
    'gemini-2.5-flash': '2.5 Flash',
}
# Default de orquestração: modelo GA rápido (não um preview). Gemini 3.6 Flash
# é GA desde 21/jul/2026; o 3.5 Flash permanece como fallback independente.
_DEFAULT_MODEL: str = 'gemini-3.6-flash'
# Fallback automático usado quando o modelo ativo falha/timeout (ver get_action_from_history / stream).
_FALLBACK_MODEL: str = 'gemini-3.5-flash'
_current_model: str = _DEFAULT_MODEL


def get_current_model() -> str:
    return _current_model


def set_current_model(model_id: str) -> bool:
    global _current_model
    if model_id not in GEMINI_MODELS:
        return False
    _current_model = model_id
    return True


# ---------------------------------------------------------------------------
# Defesa contra "tool call vazada como texto" — quirk conhecido do Gemini onde,
# em vez de retornar uma function_call estruturada, o modelo emite a chamada
# como pseudo-código: `tool_code\nprint(default_api.nome_da_tool(...))`. Sem
# esta checagem, o SDK vê function_calls=[] e text preenchido, e o código trata
# isso como "o usuário só quis conversar" — o lixo vaza pro chat do usuário.
# Observado tanto em modelos preview quanto em GA (gemini-2.5-flash).
# ---------------------------------------------------------------------------
_TOOL_CODE_LEAK_RE = re.compile(r'^\s*(```)?\s*tool_code\b', re.IGNORECASE)


def _looks_like_leaked_tool_call(text: str) -> bool:
    """True se `text` parece ser uma tool call vazada como pseudo-código
    (`tool_code` no início + referência a `default_api.` logo em seguida)."""
    if not text:
        return False
    return bool(_TOOL_CODE_LEAK_RE.match(text[:300])) and 'default_api.' in text[:600]


# ---------------------------------------------------------------------------
# Auto-crítica condicional de widgets HTML (chamada por ai_dynamic quando o linter acusa)
# ---------------------------------------------------------------------------

_HTML_REFINE_RULES = (
    "Você é revisor de front-end do Nexus. Recebe o HTML de um widget que um linter "
    "apontou problemas. Corrija APENAS os problemas listados, preservando o design, as "
    "fontes (Google Fonts), as cores e a estrutura. Restrições do device: iframe sandbox "
    "SEM rede (proibido fetch/XMLHttpRequest/localStorage/sessionStorage e <img> com URL "
    "externa); painel de toque FIXO sem rolagem (proibido overflow:auto/scroll — se não "
    "couber, mostre MENOS itens, nunca role); use as CSS vars do design system. "
    "Responda SOMENTE com o HTML corrigido — sem markdown, sem cercas ```, sem comentários."
)


def _strip_code_fence(text: str) -> str:
    """Remove cercas de markdown (```html ... ```) caso o modelo desobedeça."""
    s = text.strip()
    if not s.startswith("```"):
        return s
    lines = s.splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip().startswith("```"):
        lines = lines[:-1]
    return "\n".join(lines).strip()


async def refine_html_widget(
    html: str, warnings: list[str], timeout: float = 60.0,
) -> tuple[str | None, dict]:
    """
    Pede ao Gemini para corrigir um HTML cujo linter (html_lint) acusou problemas.
    Uma única passada, sem tools. Retorna HTML e telemetria da tentativa; em
    falha o HTML é ``None`` e o chamador mantém o original. Não levanta exceção.
    """
    from prompts.html_guide import HTML_PROMPT_VERSION

    telemetry = {
        "model": _current_model,
        "prompt_version": HTML_PROMPT_VERSION,
        "duration_ms": 0,
        "tokens": usage_from_metadata(None),
        "attempts": 1,
    }
    if not GEMINI_API_KEY or not html or not warnings:
        return None, telemetry
    issues = "\n".join(f"- {w}" for w in warnings)
    prompt = f"PROBLEMAS APONTADOS PELO LINTER:\n{issues}\n\nHTML A CORRIGIR:\n{html}"
    t0 = time.perf_counter()
    try:
        resp = await asyncio.wait_for(
            client.aio.models.generate_content(
                model=_current_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=_HTML_REFINE_RULES,
                    temperature=0.2,
                ),
            ),
            timeout=timeout,
        )
    except Exception as exc:
        telemetry["duration_ms"] = int((time.perf_counter() - t0) * 1000)
        logger.warning(f"[refine_html_widget] falhou: {exc}")
        return None, telemetry
    telemetry["duration_ms"] = int((time.perf_counter() - t0) * 1000)
    telemetry["tokens"] = usage_from_metadata(getattr(resp, "usage_metadata", None))
    out = _strip_code_fence(getattr(resp, "text", None) or "")
    return out or None, telemetry


# ---------------------------------------------------------------------------
# Estágio 2 — gerador de HTML dedicado (dois estágios)
# O orquestrador (estágio 1) escreve um BRIEFING nas tools de HTML; esta chamada
# sem tools transforma o briefing em HTML com o guia de design completo e
# temperatura criativa. Chamada de dentro do loop de execução
# (chat_service._execute_function_calls), com o widget-alvo já resolvido.
# ---------------------------------------------------------------------------

_HTML_GEN_TEMPERATURE = 0.75  # criativo — o orquestrador segue em 0.3 (determinístico)
_HTML_GEN_TIMEOUT = 90.0


def _html_generation_model() -> str:
    """
    Modelo do estágio 2 — NEXUS_HTML_MODEL permite rotear a geração para um modelo
    mais forte que o orquestrador (roadmap "Flash orquestra / Pro gera HTML") sem
    mudar código. Inválido/ausente → usa o modelo ativo.
    """
    override = os.getenv('NEXUS_HTML_MODEL', '').strip()
    if override and override in GEMINI_MODELS:
        return override
    if override:
        logger.warning(f"NEXUS_HTML_MODEL={override!r} não está em GEMINI_MODELS — usando o modelo ativo.")
    return _current_model


async def generate_widget_html(
    request: str,
    *,
    current_layout: dict | None = None,
    user_profile: dict | None = None,
    columns_override: int | None = None,
    brief_for_examples: str = "",
) -> tuple[str | None, dict]:
    """
    Gera o HTML de um widget/skin a partir de um pedido em linguagem natural
    (briefing montado pelo chamador). Retorna (html | None, telemetria) — None em
    qualquer falha/timeout; nunca levanta exceção.
    """
    from prompts.system_prompt import build_html_generation_prompt

    from prompts.html_guide import HTML_PROMPT_VERSION

    telemetry: dict = {
        'duration_ms': 0,
        'tokens': usage_from_metadata(None),
        'model': _html_generation_model(),
        'prompt_version': HTML_PROMPT_VERSION,
        'attempts': 1,
    }
    if not GEMINI_API_KEY or not request.strip():
        return None, telemetry

    system = build_html_generation_prompt(
        current_layout, user_profile,
        brief=brief_for_examples or request,
        columns_override=columns_override,
    )

    t0 = time.perf_counter()
    try:
        resp = await asyncio.wait_for(
            client.aio.models.generate_content(
                model=telemetry['model'],
                contents=request,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    temperature=_HTML_GEN_TEMPERATURE,
                ),
            ),
            timeout=_HTML_GEN_TIMEOUT,
        )
    except Exception as exc:
        telemetry['duration_ms'] = int((time.perf_counter() - t0) * 1000)
        logger.warning(f"[generate_widget_html] falhou ({telemetry['model']}): {type(exc).__name__} — {str(exc)[:150]}")
        return None, telemetry

    telemetry['duration_ms'] = int((time.perf_counter() - t0) * 1000)
    usage = getattr(resp, 'usage_metadata', None)
    telemetry['tokens'] = usage_from_metadata(usage)

    html = _strip_code_fence(getattr(resp, 'text', None) or "")
    return (html or None), telemetry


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
                    "• buttons (button_grid): cada item JÁ ARMAZENADO tem o comando embrulhado em 'action' — "
                    "{\"label\":\"...\", \"icon\":\"...\", \"action\":{\"command\":\"...\", \"args\":{...}}}. "
                    "Isso é DIFERENTE do formato plano de controls_deck_create (que embrulha internamente só na "
                    "criação). Pra adicionar um botão a um deck existente: "
                    "[{\"op\":\"add\",\"path\":\"/buttons/-\",\"value\":{\"label\":\"Brave\",\"icon\":\"🌐\","
                    "\"action\":{\"command\":\"app.open\",\"args\":{\"app\":\"brave\"}}}}]. "
                    "NUNCA solte command/args fora de 'action' num patch de buttons — vira botão morto."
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
                    "Atualiza um widget do tipo 'html' já existente no layout. "
                    "Use quando o usuário pedir para modificar conteúdo, interação ou visual, melhorar, corrigir ou regenerar um widget HTML. "
                    "Também use ao REDUZIR ou mudar fortemente a proporção do widget, para recompor o conteúdo sem escala ilegível; "
                    "um aumento puramente geométrico usa apenas layout_reorder_widget. "
                    "Pedidos por uma 'versão maior/menor' do HTML existente atualizam o mesmo widget, não criam outro. "
                    "Você NÃO escreve o HTML: descreva as mudanças em 'change_brief' — um gerador dedicado "
                    "regenera o HTML completo a partir do HTML atual + descrição original do widget + seu briefing."
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "widget_id": {
                            "type": "STRING",
                            "description": "O campo 'id' do widget HTML a atualizar (ex: 'html_abc123')"
                        },
                        "change_brief": {
                            "type": "STRING",
                            "description": (
                                "Briefing das mudanças, em português: o que mudar (dados, textos, cores, layout, "
                                "interações) E o que preservar. Seja específico — o gerador não vê a conversa; "
                                "inclua tudo que o usuário pediu neste briefing."
                            )
                        },
                        "label": {
                            "type": "STRING",
                            "description": "Novo label do widget (opcional — omita para manter o atual)"
                        },
                        "size": {
                            "type": "STRING",
                            "description": "Novo tamanho final (opcional): 'small', 'medium', 'tall', 'large', 'full', 'screen'. Em update + reorder, repita aqui o size final para o gerador projetar nas dimensões corretas."
                        }
                    },
                    "required": ["widget_id", "change_brief"]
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
                    "Aplica um tema visual HTML (skin) em um widget media_player, system_monitor ou "
                    "button_grid (deck) existente. O skin renderiza dados reais recebidos via postMessage. "
                    "Use quando o usuário pedir um tema visual diferente (ex: terminal, minimal, dark, roxo, neon). "
                    "Você NÃO escreve o HTML: descreva o tema em 'skin_brief' — um gerador dedicado cria o skin. "
                    "Para REMOVER o skin e voltar ao tema padrão nativo, passe skin_brief vazio ('')."
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "widget_id": {
                            "type": "STRING",
                            "description": "ID do widget media_player, system_monitor ou button_grid. Use '__last_added__' para o widget recém-criado no mesmo turno."
                        },
                        "skin_brief": {
                            "type": "STRING",
                            "description": (
                                "Briefing do tema, em português: direção estética (terminal, minimal, retrô...), "
                                "cores, tipografia, o que destacar (capa, título, barras) e quais controles mostrar. "
                                "Seja específico — o gerador não vê a conversa. String vazia '' = remover o skin."
                            )
                        },
                    },
                    "required": ["widget_id", "skin_brief"]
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


def get_available_tool_names() -> set[str]:
    """Nomes das tools realmente registradas nesta plataforma/runtime."""
    schemas, _ = _load_tool_schemas()
    return {schema['name'] for schema in schemas}


_MAX_RETRIES = 2  # tentativas extras após primeira falha sem output
_ORCHESTRATION_TEMPERATURE = 0.0

_FINISH_REASON_MESSAGES: dict[str, str] = {
    "SAFETY": "Solicitação bloqueada pelos filtros de segurança do modelo. Tente reformular o comando.",
    "RECITATION": "Solicitação bloqueada por filtros de reprodução de conteúdo. Tente reformular.",
}


async def get_action_from_history(
    history: list,
    current_layout: dict | None = None,
    user_profile: dict | None = None,
    required_tool_names: set[str] | None = None,
    forced_tool_names: set[str] | None = None,
    orchestration_context: str = "",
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
    available_names = {schema['name'] for schema in schemas}
    if forced_tool_names is not None:
        wanted = forced_tool_names & available_names
        selected_schemas = [schema for schema in schemas if schema['name'] in wanted]
    else:
        selected_schemas = select_tool_schemas(schemas, history, current_layout)
        required = (required_tool_names or set()) & available_names
        selected_names = {schema['name'] for schema in selected_schemas}
        if required - selected_names:
            selected_schemas = [
                schema for schema in schemas
                if schema['name'] in selected_names | required
            ]
    selected_tool_names = [schema['name'] for schema in selected_schemas]
    gemini_tools = [types.Tool(function_declarations=selected_schemas)] if selected_schemas else None
    forced_names = sorted((forced_tool_names or set()) & available_names)
    function_calling_config = (
        types.FunctionCallingConfig(
            mode="ANY",
            allowed_function_names=forced_names,
        )
        if forced_names else types.FunctionCallingConfig(mode="AUTO")
    )
    logger.info(
        f"Tool selection: {len(selected_schemas)}/{len(schemas)} schemas → "
        f"{selected_tool_names or ['(nenhuma)']}"
    )

    last_user_msg = next((m.get('content', '') for m in reversed(history) if m.get('role') == 'user'), '')
    full_system_prompt, layout_context = build_full_prompt(
        current_layout,
        user_profile,
        user_prompt=last_user_msg,
        available_tool_names=available_names,
        orchestration_context=orchestration_context,
    )

    contents = []
    for msg in history:
        role = msg.get('role', 'user')
        text = msg.get('content', '')
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=text)]))

    response = None
    t_llm_start = time.perf_counter()
    tokens_in = 0
    tokens_out = 0
    text_response = None
    terminal_error: str | None = None

    _LLM_TIMEOUT = 90.0  # segundos — com o flash GA, 90s é folga (o pro-preview é que levava 90s+)

    initial_model = _current_model
    model = initial_model  # pode cair para _FALLBACK_MODEL em falha/timeout (fallback automático)
    retry_count = 0
    for attempt in range(_MAX_RETRIES + 1):
        try:
            # Usa cliente async para não bloquear o event loop do Socket.IO durante a chamada.
            # Sem isso, o backend trava enquanto o Gemini processa e os clientes desconectam.
            response = await asyncio.wait_for(
                client.aio.models.generate_content(
                    model=model,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=full_system_prompt,
                        temperature=(
                            _ORCHESTRATION_TEMPERATURE
                            if required_tool_names or forced_names else 0.3
                        ),
                        tools=gemini_tools,
                        # O reparo recebe uma lista fechada de funções e precisa
                        # retornar uma delas. Nos demais turnos, AUTO preserva a
                        # conversa natural e perguntas de esclarecimento.
                        tool_config=types.ToolConfig(
                            function_calling_config=function_calling_config
                        ) if gemini_tools else None,
                    ),
                ),
                timeout=_LLM_TIMEOUT,
            )
        except Exception as exc:
            is_timeout = isinstance(exc, asyncio.TimeoutError)
            reason = 'TIMEOUT' if is_timeout else type(exc).__name__
            logger.warning(
                f"[tentativa {attempt + 1}/{_MAX_RETRIES + 1}] Falha no modelo '{model}': "
                f"{reason} — {str(exc)[:150]}"
            )
            if attempt < _MAX_RETRIES:
                # Fallback automático: se o modelo ativo falhou/travou, cai para o GA rápido.
                if model != _FALLBACK_MODEL:
                    logger.info(f"Fallback de modelo: '{model}' → '{_FALLBACK_MODEL}'")
                    model = _FALLBACK_MODEL
                retry_count += 1
                log_event(
                    'llm_retry',
                    attempt=attempt + 1,
                    retry_count=retry_count,
                    reason=reason,
                    initial_model=initial_model,
                    model=model,
                    fallback_used=model != initial_model,
                    delay_s=1,
                )
                await asyncio.sleep(1)
                continue
            # Mensagem ao usuário SEM internals (modelo/config/exceção) — detalhes já
            # estão no log/telemetria acima.
            text_response = (
                "Isso demorou mais que o normal e eu cancelei. Pode tentar de novo?" if is_timeout
                else "Não consegui concluir agora — tive um problema ao gerar a resposta. Tente de novo em instantes."
            )
            terminal_error = reason
            response = None
            break

        usage = response.usage_metadata
        tokens_in = getattr(usage, 'prompt_token_count', 0) or 0
        tokens_out = getattr(usage, 'candidates_token_count', 0) or 0

        text_response = response.text if response.text else None

        # Tool call vazada como pseudo-código em vez de function_call estruturada
        # (ver _looks_like_leaked_tool_call) — trata como falha, NUNCA como resposta válida.
        if not response.function_calls and text_response and _looks_like_leaked_tool_call(text_response):
            logger.warning(
                f"[tentativa {attempt + 1}/{_MAX_RETRIES + 1}] Tool call vazada como texto pelo "
                f"modelo '{model}' (padrão tool_code/default_api) — descartando e tentando de novo."
            )
            if attempt < _MAX_RETRIES:
                if model != _FALLBACK_MODEL:
                    model = _FALLBACK_MODEL
                retry_count += 1
                log_event(
                    'llm_retry',
                    attempt=attempt + 1,
                    retry_count=retry_count,
                    reason='TOOL_CODE_LEAK',
                    initial_model=initial_model,
                    model=model,
                    fallback_used=model != initial_model,
                    delay_s=1,
                )
                text_response = None
                await asyncio.sleep(1)
                continue
            text_response = "Não consegui montar essa ação direito. Pode reformular o pedido?"
            terminal_error = 'TOOL_CODE_LEAK'
            response = None
            break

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
            # Output vazio (ex: finish_reason=STOP): tenta de novo, caindo pro GA rápido.
            if model != _FALLBACK_MODEL:
                model = _FALLBACK_MODEL
            retry_count += 1
            log_event(
                'llm_retry',
                attempt=attempt + 1,
                retry_count=retry_count,
                reason=finish_reason,
                initial_model=initial_model,
                model=model,
                fallback_used=model != initial_model,
                delay_s=1,
            )
            await asyncio.sleep(1)
        else:
            # finish_reason fica no log (warning acima) — nunca no chat do usuário.
            text_response = "Não consegui processar essa solicitação agora. Tente reformular o pedido."
            terminal_error = finish_reason

    fc_list = []

    if response and response.function_calls:
        for fc in response.function_calls:
            mapping = tool_name_map.get(fc.name)
            if not mapping or fc.name not in selected_tool_names:
                logger.warning(f"Gemini returned a tool not offered in this turn: '{fc.name}'. Rejecting batch.")
                terminal_error = 'UNSELECTED_TOOL'
                text_response = 'Não consegui montar esse pedido corretamente. Pode reformular o que deseja fazer?'
                fc_list = []
                break
            namespace, action = mapping
            fc_list.append({
                "plugin": namespace,
                "action": action,
                "args": dict(fc.args) if fc.args else {}
            })
            logger.info(f"Gemini chose tool: {fc.name} with args: {fc.args}")
    elif text_response:
        logger.info(f"Gemini responded with text only: {text_response}")

    t_llm_ms = int((time.perf_counter() - t_llm_start) * 1000)
    result = {
        "status": "error" if terminal_error else "success",
        "text_response": text_response,
        "function_calls": fc_list,
        "function_call": fc_list[0] if fc_list else None,  # compat
        "t_llm_ms": t_llm_ms,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "layout_context_sent": layout_context,
        "initial_model": initial_model,
        "model": model,
        "fallback_used": model != initial_model,
        "retry_count": retry_count,
        "tools_sent": selected_tool_names,
    }
    if terminal_error:
        result["message"] = text_response
        result["error_reason"] = terminal_error
    return result


async def stream_llm_response(
    history: list,
    current_layout: dict | None = None,
    user_profile: dict | None = None,
    required_tool_names: set[str] | None = None,
    forced_tool_names: set[str] | None = None,
    orchestration_context: str = "",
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
    available_names = {schema['name'] for schema in schemas}
    if forced_tool_names is not None:
        wanted = forced_tool_names & available_names
        selected_schemas = [schema for schema in schemas if schema['name'] in wanted]
    else:
        selected_schemas = select_tool_schemas(schemas, history, current_layout)
        required = (required_tool_names or set()) & available_names
        selected_names = {schema['name'] for schema in selected_schemas}
        if required - selected_names:
            selected_schemas = [
                schema for schema in schemas
                if schema['name'] in selected_names | required
            ]
    selected_tool_names = [schema['name'] for schema in selected_schemas]
    gemini_tools = [types.Tool(function_declarations=selected_schemas)] if selected_schemas else None
    forced_names = sorted((forced_tool_names or set()) & available_names)
    function_calling_config = (
        types.FunctionCallingConfig(
            mode="ANY",
            allowed_function_names=forced_names,
        )
        if forced_names else types.FunctionCallingConfig(mode="AUTO")
    )
    logger.info(
        f"[stream] Tool selection: {len(selected_schemas)}/{len(schemas)} schemas → "
        f"{selected_tool_names or ['(nenhuma)']}"
    )
    last_user_msg = next((m.get('content', '') for m in reversed(history) if m.get('role') == 'user'), '')
    full_system_prompt, layout_context = build_full_prompt(
        current_layout,
        user_profile,
        user_prompt=last_user_msg,
        available_tool_names=available_names,
        orchestration_context=orchestration_context,
    )

    contents = [
        types.Content(role=msg.get('role', 'user'), parts=[types.Part.from_text(text=msg.get('content', ''))])
        for msg in history
    ]

    accumulated_text = ""
    accumulated_fc: list[dict] = []
    tokens_in = 0
    tokens_out = 0

    _STREAM_TIMEOUT = 90.0    # segundos — timeout para o Gemini iniciar o stream
    _MAX_STREAM_ATTEMPTS = 2  # modelo ativo + 1 fallback (cobre falha ao conectar E tool-call vazada)
    _LEAK_BUFFER_MIN = 40     # chars retidos antes de emitir, aguardando decidir se é leak

    t0 = time.perf_counter()
    initial_model = _current_model
    model = initial_model  # pode cair para _FALLBACK_MODEL em falha/leak
    retry_count = 0

    def _stream_error_chunk(content: str, reason: str) -> dict:
        return {
            "type": "error",
            "content": content,
            "error_reason": reason,
            "t_llm_ms": int((time.perf_counter() - t0) * 1000),
            "initial_model": initial_model,
            "model": model,
            "fallback_used": model != initial_model,
            "retry_count": retry_count,
            "tools_sent": selected_tool_names,
        }

    for attempt in range(_MAX_STREAM_ATTEMPTS):
        accumulated_text = ""
        accumulated_fc = []
        # Buffer de texto retido enquanto decidimos se é uma resposta normal ou uma
        # tool call vazada como pseudo-código (ver _looks_like_leaked_tool_call). Só
        # emitimos ao cliente ('type': 'text') depois de resolver — nunca chunk a chunk
        # cegamente, senão o lixo do leak já teria vazado pro chat antes de detectarmos.
        pending_text = ""
        leak_check_resolved = False
        leak_detected = False

        try:
            stream = await asyncio.wait_for(
                client.aio.models.generate_content_stream(
                    model=model,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=full_system_prompt,
                        temperature=(
                            _ORCHESTRATION_TEMPERATURE
                            if required_tool_names or forced_names else 0.3
                        ),
                        tools=gemini_tools,
                        # No reparo, ANY limita o retorno às funções faltantes;
                        # no fluxo normal AUTO mantém respostas conversacionais.
                        tool_config=types.ToolConfig(
                            function_calling_config=function_calling_config
                        ) if gemini_tools else None,
                    ),
                ),
                timeout=_STREAM_TIMEOUT,
            )
        except Exception as e:
            is_timeout = isinstance(e, asyncio.TimeoutError)
            logger.warning(f"[stream] falha ao iniciar no modelo '{model}': {type(e).__name__} — {str(e)[:150]}")
            if attempt < _MAX_STREAM_ATTEMPTS - 1:
                if model != _FALLBACK_MODEL:
                    logger.info(f"[stream] fallback de modelo: '{model}' → '{_FALLBACK_MODEL}'")
                    model = _FALLBACK_MODEL
                retry_count += 1
                log_event(
                    'llm_retry',
                    attempt=attempt + 1,
                    retry_count=retry_count,
                    reason='TIMEOUT' if is_timeout else type(e).__name__,
                    initial_model=initial_model,
                    model=model,
                    fallback_used=model != initial_model,
                    delay_s=0,
                )
                continue
            # Mensagens ao usuário SEM internals — o erro cru já foi logado acima.
            err_str = str(e)
            if is_timeout:
                yield _stream_error_chunk(
                    "Isso demorou mais que o normal. Pode tentar de novo?",
                    'TIMEOUT',
                )
            elif "503" in err_str or "high demand" in err_str or "UNAVAILABLE" in err_str:
                yield _stream_error_chunk(
                    "Estou com alta demanda neste momento. Aguarde alguns segundos e tente novamente.",
                    type(e).__name__,
                )
            else:
                yield _stream_error_chunk(
                    "Tive um problema inesperado ao gerar a resposta. Tente novamente.",
                    type(e).__name__,
                )
            return

        stream_exception: Exception | None = None
        try:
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

                    if fc and getattr(fc, 'name', None):
                        if fc.name not in selected_tool_names or fc.name not in tool_name_map:
                            logger.warning(f"[stream] tool not offered in this turn: '{fc.name}'. Rejecting batch.")
                            yield _stream_error_chunk(
                                'Não consegui montar esse pedido corretamente. Pode reformular o que deseja fazer?',
                                'UNSELECTED_TOOL',
                            )
                            return
                        # Tool call estruturada de verdade chegou — não é cenário de leak.
                        # Libera qualquer texto retido (ex: texto + tool call no mesmo turno,
                        # ver PROACTIVE ASSUMPTION RULE do prompt).
                        if pending_text and not leak_check_resolved:
                            accumulated_text += pending_text
                            yield {"type": "text", "content": pending_text}
                            pending_text = ""
                        leak_check_resolved = True
                        mapping = tool_name_map.get(fc.name)
                        if mapping:
                            ns, action = mapping
                            entry = {"plugin": ns, "action": action, "args": dict(fc.args) if fc.args else {}}
                            if entry not in accumulated_fc:
                                accumulated_fc.append(entry)
                                logger.info(f"[stream] tool call: {fc.name} → {ns}.{action}")
                        continue

                    if not text:
                        continue

                    if leak_check_resolved:
                        accumulated_text += text
                        yield {"type": "text", "content": text}
                        continue

                    # Ainda decidindo: acumula sem emitir ao cliente.
                    pending_text += text
                    if len(pending_text) < _LEAK_BUFFER_MIN and 'default_api.' not in pending_text:
                        continue  # espera mais texto antes de decidir

                    if _looks_like_leaked_tool_call(pending_text):
                        leak_detected = True
                        break
                    leak_check_resolved = True
                    accumulated_text += pending_text
                    yield {"type": "text", "content": pending_text}
                    pending_text = ""

                if leak_detected:
                    break

            # Fim natural do stream: texto retido no buffer que nunca cresceu o
            # suficiente para decidir (ex: resposta curta tipo "Ok!") — resolve agora.
            if pending_text and not leak_check_resolved and not leak_detected:
                if _looks_like_leaked_tool_call(pending_text):
                    leak_detected = True
                else:
                    accumulated_text += pending_text
                    yield {"type": "text", "content": pending_text}
                    pending_text = ""

        except Exception as e:
            stream_exception = e
            logger.error(f"[stream] erro durante o streaming: {e}")

        if stream_exception is not None:
            # Mesmo que algum texto/tool call já tenha chegado, a tentativa é
            # incompleta. Nunca transforme um stream interrompido em ``complete``:
            # isso poderia executar apenas parte de um lote composto.
            accumulated_text = ""
            accumulated_fc = []
            yield _stream_error_chunk(
                "Tive um problema no meio da resposta. Pode tentar de novo?",
                type(stream_exception).__name__,
            )
            return

        if leak_detected:
            logger.warning(
                f"[stream] tool call vazada como texto pelo modelo '{model}' "
                f"(padrão tool_code/default_api) — descartando tentativa."
            )
            if attempt < _MAX_STREAM_ATTEMPTS - 1:
                if model != _FALLBACK_MODEL:
                    logger.info(f"[stream] fallback de modelo (tool_code leak): '{model}' → '{_FALLBACK_MODEL}'")
                    model = _FALLBACK_MODEL
                retry_count += 1
                log_event(
                    'llm_retry',
                    attempt=attempt + 1,
                    retry_count=retry_count,
                    reason='TOOL_CODE_LEAK',
                    initial_model=initial_model,
                    model=model,
                    fallback_used=model != initial_model,
                    delay_s=1,
                )
                await asyncio.sleep(1)
                continue
            yield _stream_error_chunk(
                "Não consegui montar essa ação direito. Pode reformular o pedido?",
                'TOOL_CODE_LEAK',
            )
            return

        break  # tentativa concluída sem leak — segue pro 'complete'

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
            "initial_model": initial_model,
            "model": model,
            "fallback_used": model != initial_model,
            "retry_count": retry_count,
            "tools_sent": selected_tool_names,
        },
    }
