import os
import re
import sys
import time
import asyncio
import activity_log
from logger import get_logger, setup_logger
from dotenv import load_dotenv
from prompts.system_prompt import build_full_prompt
from metrics import log_event
from tool_selection import full_grid_creation_blocked, select_tool_schemas
from typesafe_router import judge_turn
from telemetry_pricing import usage_from_metadata
from llm_health import provider_health
from llm_providers import LLMProvider, LLMProviderError, LLMResponse, ToolSpec, get_provider
from llm_providers.config import normalize_provider_name, resolve_api_key
from llm_settings_store import load_settings, save_settings

load_dotenv(os.path.join(os.path.dirname(__file__), '.env'))
logger = setup_logger()
# O caminho de streaming tem logger proprio: o caminho nao-streaming loga a
# mesma "Tool selection", e sem isso as duas linhas ficam indistinguiveis.
_stream_logger = get_logger("llm.stream")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    logger.warning("GEMINI_API_KEY is not set. AI generation will fail when provider=gemini.")

# --- Provider ativo (selecionado por NEXUS_LLM_PROVIDER; default gemini) ---
_PROVIDER_NAME: str = normalize_provider_name(os.getenv("NEXUS_LLM_PROVIDER"))
_provider: LLMProvider | None = None


def get_llm_provider() -> LLMProvider:
    """Provider ativo, construído sob demanda a partir do ambiente."""
    global _provider
    if _provider is None:
        _provider = get_provider(
            _PROVIDER_NAME,
            api_key=GEMINI_API_KEY if _PROVIDER_NAME == 'gemini' else None,
        )
    return _provider


def set_llm_provider(provider: LLMProvider | None) -> None:
    """Seam de injeção (testes / troca em runtime). None volta ao provider do ambiente."""
    global _provider
    _provider = provider


def get_active_provider_name() -> str:
    return _PROVIDER_NAME


# Persistência da escolha (provider/modelo). Desativada sob pytest para os testes
# não sobrescreverem a escolha real do usuário; NEXUS_LLM_PERSIST=0 também desliga.
_PERSIST_ENABLED = 'pytest' not in sys.modules


def _persist_settings() -> None:
    """Grava provider/modelo atuais para sobreviver a reinícios do Core."""
    if not _PERSIST_ENABLED or os.getenv('NEXUS_LLM_PERSIST') == '0':
        return
    save_settings(_PROVIDER_NAME, _current_model)


# Rótulos humanos por provider (front / telemetria).
PROVIDER_LABELS: dict[str, str] = {
    'gemini': 'Gemini',
    'opencode_go': 'OpenCode Go',
    'openai_compatible': 'OpenAI-compatible',
}


def get_active_provider_label() -> str:
    return PROVIDER_LABELS.get(_PROVIDER_NAME, _PROVIDER_NAME)


def _provider_missing_key() -> bool:
    """True quando provider=gemini e não há key (mantém a mensagem histórica)."""
    return _provider is None and _PROVIDER_NAME == 'gemini' and not GEMINI_API_KEY


def _fallback_provider_name() -> str | None:
    """Provider de fallback configurado (NEXUS_LLM_FALLBACK_PROVIDER), se houver."""
    raw = os.getenv('NEXUS_LLM_FALLBACK_PROVIDER', '').strip()
    if not raw:
        return None
    name = normalize_provider_name(raw)
    if name == _PROVIDER_NAME:
        return None
    return name


def get_fallback_provider() -> LLMProvider | None:
    """Provider secundário para quando o ativo falhar de vez. None = sem fallback.

    Usa NEXUS_LLM_FALLBACK_PROVIDER_MODEL / _API_KEY / _BASE_URL quando definidos;
    cada provider resolve suas próprias variáveis para não herdar por engano a
    configuração do primário. Não é cacheado (trocar .env não deixa estado velho).
    """
    name = _fallback_provider_name()
    if not name:
        return None
    try:
        return get_provider(
            name,
            model=_fallback_provider_model(),
            api_key=os.getenv('NEXUS_LLM_FALLBACK_PROVIDER_API_KEY') or None,
            base_url=os.getenv('NEXUS_LLM_FALLBACK_PROVIDER_BASE_URL') or None,
        )
    except Exception as exc:
        logger.warning("Fallback provider '%s' indisponível: %s", name, exc)
        return None


def get_fallback_provider_name() -> str | None:
    return _fallback_provider_name()


def _fallback_provider_model() -> str | None:
    return os.getenv('NEXUS_LLM_FALLBACK_PROVIDER_MODEL') or None


# --- Modelo ativo ---
GEMINI_MODELS: dict[str, str] = {
    'gemini-3.8-flash': '3.8 Flash',
    'gemini-3.7-flash': '3.7 Flash',
    'gemini-3.6-flash': '3.6 Flash',
    'gemini-3.5-flash': '3.5 Flash',
    'gemini-3.1-pro-preview': '3.1 Pro',
    'gemini-3.1-flash-lite-preview': '3.1 Flash Lite',
    'gemini-3-flash-preview': '3.0 Flash',
    'gemini-2.5-pro': '2.5 Pro',
    'gemini-2.5-flash': '2.5 Flash',
}
# Modelos do OpenCode Go/Zen (endpoint OpenAI-compatible). Lista curada; o Go
# aceita outros ids da tabela oficial sem validação local.
GO_MODELS: dict[str, str] = {
    'deepseek-v4.1-flash': 'DeepSeek V4.1 Flash',
    'deepseek-v4-flash': 'DeepSeek V4 Flash',
    'deepseek-v4-pro': 'DeepSeek V4 Pro',
    'glm-5.3-flash': 'GLM-5.3 Flash',
    'glm-5.3': 'GLM-5.3',
    'kimi-k3': 'Kimi K3',
    'kimi-k2.7-code': 'Kimi K2.7 Code',
    'minimax-m3': 'MiniMax M3',
    'qwen3.8-flash': 'Qwen3.8 Flash',
    'longcat-2.0': 'LongCat 2.0',
    'mimo-v2.5': 'MiMo V2.5',
}
PROVIDER_MODELS: dict[str, dict[str, str]] = {
    'gemini': GEMINI_MODELS,
    'opencode_go': GO_MODELS,
    'openai_compatible': {},  # ids livres — sem validação local
}
_PROVIDER_DEFAULT_MODEL: dict[str, str] = {
    'gemini': 'gemini-3.8-flash',
    'opencode_go': 'deepseek-v4.1-flash',
    'openai_compatible': '',
}

# Default de orquestração: modelo GA rápido (não um preview). Gemini 3.8 Flash é
# o GA mais atual; o 3.5 Flash permanece como fallback independente.
_DEFAULT_MODEL: str = 'gemini-3.8-flash'
# Fallback automático usado quando o modelo ativo falha/timeout (ver get_action_from_history / stream).
_FALLBACK_MODEL: str = 'gemini-3.5-flash'
# NEXUS_LLM_MODEL tem prioridade (permite rodar Go/OpenAI-compatible pelo .env).
_current_model: str = (
    os.getenv('NEXUS_LLM_MODEL')
    or _PROVIDER_DEFAULT_MODEL.get(_PROVIDER_NAME, _DEFAULT_MODEL)
)


def _active_models() -> dict[str, str]:
    return PROVIDER_MODELS.get(_PROVIDER_NAME, {})


def get_available_models() -> dict[str, str]:
    """Registro de modelos do provider ativo (id → label). Vazio = ids livres."""
    return dict(_active_models())


def get_current_model() -> str:
    return _current_model


def set_current_model(model_id: str) -> bool:
    global _current_model
    registry = _active_models()
    if registry and model_id not in registry:
        return False
    _current_model = model_id
    provider_health.reset(_PROVIDER_NAME)  # trocar de modelo é um novo começo para o circuito
    _persist_settings()
    return True


# Providers que a tela de Configurações pode alternar em runtime.
SELECTABLE_PROVIDERS: tuple[str, ...] = ('gemini', 'opencode_go')


def _provider_available(provider_name: str) -> bool:
    """Se o provider tem API key configurada no ambiente do Core.

    Usa a mesma resolução de chave de `get_provider` (llm_providers.config), para a
    tela nunca marcar como indisponível um provider que o Core conseguiria criar.
    """
    if provider_name == 'gemini':
        return bool(GEMINI_API_KEY or resolve_api_key(provider_name))
    return bool(resolve_api_key(provider_name))


def list_selectable_providers() -> list[dict]:
    """Catálogo de providers para o front (id/label/disponível/modelo default)."""
    return [
        {
            'id': name,
            'label': PROVIDER_LABELS.get(name, name),
            'available': _provider_available(name),
            'default_model': _PROVIDER_DEFAULT_MODEL.get(name, ''),
        }
        for name in SELECTABLE_PROVIDERS
    ]


def set_active_provider(provider_id: str) -> bool:
    """Troca o provider ativo em runtime e persiste a escolha (llm_settings.json).

    No boot, `apply_persisted_settings` a restaura; NEXUS_LLM_PERSIST=0 desliga isso e
    o provider volta a ser o de NEXUS_LLM_PROVIDER. Só ativa se o provider tiver API
    key; ao trocar, o modelo volta ao default dele e o circuito dele é zerado.
    """
    global _PROVIDER_NAME, _provider, _current_model
    name = normalize_provider_name(provider_id, default='')
    if name not in SELECTABLE_PROVIDERS:
        return False
    if name == _PROVIDER_NAME and _provider is not None:
        return True
    if not _provider_available(name):
        logger.warning("Provider '%s' selecionado sem API key configurada no Core.", name)
        return False
    try:
        new_provider = get_provider(
            name,
            api_key=GEMINI_API_KEY if name == 'gemini' else None,
        )
    except Exception as exc:
        logger.warning("Falha ao ativar provider '%s': %s", name, exc)
        return False
    _PROVIDER_NAME = name
    _provider = new_provider
    _current_model = _PROVIDER_DEFAULT_MODEL.get(name) or _DEFAULT_MODEL
    provider_health.reset(name)
    logger.info("Provider ativo alterado para '%s' (modelo %s).", name, _current_model)
    _persist_settings()
    return True


def apply_persisted_settings() -> None:
    """Restaura provider/modelo escolhidos na UI (chamado no startup do Core).

    Best-effort: qualquer item ausente, inválido ou sem API key é ignorado e o
    valor do ambiente permanece. Nunca lança.
    """
    if os.getenv('NEXUS_LLM_PERSIST') == '0':
        return
    stored = load_settings()
    if not stored:
        return
    provider = normalize_provider_name(stored.get('provider'), default='')
    if provider in SELECTABLE_PROVIDERS and _provider_available(provider):
        global _PROVIDER_NAME, _provider, _current_model
        try:
            _provider = get_provider(
                provider,
                api_key=GEMINI_API_KEY if provider == 'gemini' else None,
            )
        except Exception as exc:
            logger.warning("Não foi possível restaurar provider '%s': %s", provider, exc)
        else:
            _PROVIDER_NAME = provider
            _current_model = _PROVIDER_DEFAULT_MODEL.get(provider) or _DEFAULT_MODEL
            logger.info("Provider restaurado do disco: '%s'.", provider)
    elif stored.get('provider'):
        logger.warning(
            "Provider persistido '%s' indisponível (sem API key?). Mantendo '%s'.", stored['provider'], _PROVIDER_NAME
        )
    model = stored.get('model')
    registry = _active_models()
    if model and (not registry or model in registry):
        _current_model = model
        logger.info("Modelo restaurado do disco: '%s'.", model)
    elif model:
        logger.warning("Modelo persistido '%s' não pertence a '%s'. Usando o default.", model, _PROVIDER_NAME)


def _provider_default_model(provider_name: str) -> str:
    return _PROVIDER_DEFAULT_MODEL.get(provider_name, _DEFAULT_MODEL)


def _fallback_model_for(provider_name: str) -> str | None:
    """Fallback de MODELO dentro do mesmo provider. Gemini usa o Flash rápido;
    os demais só caem para outro modelo se NEXUS_LLM_FALLBACK_MODEL existir."""
    if provider_name == 'gemini':
        return _FALLBACK_MODEL
    return os.getenv('NEXUS_LLM_FALLBACK_MODEL') or None


def _fallback_model() -> str | None:
    return _fallback_model_for(_PROVIDER_NAME)


def get_model_catalogue() -> dict:
    """Visão do provider/modelos para o front: o que está rodando e o que dá
    para escolher agora (inclui o provider de fallback, se configurado)."""
    registry = _active_models()
    fallback_name = _fallback_provider_name()
    fallback_models = PROVIDER_MODELS.get(fallback_name or '', {})
    return {
        'provider': _PROVIDER_NAME,
        'provider_label': get_active_provider_label(),
        'current_model': _current_model,
        'current_label': registry.get(_current_model, _current_model),
        'available': [{'id': k, 'label': v} for k, v in registry.items()],
        'fallback_provider': fallback_name,
        'fallback_provider_label': (
            PROVIDER_LABELS.get(fallback_name, fallback_name) if fallback_name else None
        ),
        'fallback_models': [{'id': k, 'label': v} for k, v in fallback_models.items()],
    }


def _usage_from_response(response: LLMResponse | None) -> dict[str, int | None]:
    """Telemetria de tokens normalizada. Preserva os contadores finos do Gemini
    (cached/thinking) quando o provider expõe a metadata crua naquele formato;
    para metadata OpenAI-compatible (dict), usa as chaves correspondentes."""
    if response is None:
        return usage_from_metadata(None)
    raw = getattr(response, 'raw_usage', None)
    # Gemini: objeto com atributos prompt_token_count/candidates_token_count.
    if raw is not None and hasattr(raw, 'prompt_token_count'):
        return usage_from_metadata(raw)
    # OpenAI-compatible: dict de usage com prompt_tokens/completion_tokens.
    if isinstance(raw, dict) and raw:
        details = raw.get('prompt_tokens_details')
        cached = details.get('cached_tokens') if isinstance(details, dict) else None
        if cached is None:
            cached = raw.get('prompt_cache_hit_tokens')
        total = raw.get('total_tokens')
        if total is None and (response.tokens_in or response.tokens_out):
            total = response.tokens_in + response.tokens_out
        return {
            "input_tokens": raw.get('prompt_tokens') or response.tokens_in or None,
            "cached_input_tokens": cached,
            "output_tokens": raw.get('completion_tokens') or response.tokens_out or None,
            "thinking_tokens": None,
            "total_tokens": total,
        }
    total = None
    if response.tokens_in or response.tokens_out:
        total = response.tokens_in + response.tokens_out
    return {
        "input_tokens": response.tokens_in or None,
        "cached_input_tokens": None,
        "output_tokens": response.tokens_out or None,
        "thinking_tokens": None,
        "total_tokens": total,
    }


# ---------------------------------------------------------------------------
# Defesa contra "tool call vazada como texto" — quirk conhecido do Gemini onde,
# em vez de retornar uma function_call estruturada, o modelo emite a chamada
# como pseudo-código: `tool_code\nprint(default_api.nome_da_tool(...))`. Sem
# esta checagem, o SDK vê function_calls=[] e text preenchido, e o código trata
# isso como "o usuário só quis conversar" — o lixo vaza pro chat do usuário.
# Observado tanto em modelos preview quanto em GA (gemini-2.5-flash).
# ---------------------------------------------------------------------------
_TOOL_CODE_LEAK_RE = re.compile(r'^\s*(```)?\s*tool_code\b', re.IGNORECASE)
# Provider openai-compat às vezes emite a invocação como TEXTO num formato de
# pipe fullwidth (bloco "DSML"/invoke com atributo name) em vez de function_call
# estruturada. Detectado em turnos sem tools: o texto vazaria para o chat com o
# usuário. O pipe fullwidth é raro em prosa normal, então exigimos pipe + palavra
# de invocação para reduzir falso positivo.
_DSML_PIPE = '\uff5c'
_DSML_PIPE_RE = re.compile(_DSML_PIPE)
_DSML_TOOL_WORD_RE = re.compile(r'\b(?:DSML|invoke|function_calls|parameter)\b', re.IGNORECASE)
_XML_INVOKE_LEAK_RE = re.compile(r'<\s*(?:function_calls|invoke)\b[^>]{0,80}\bname\s*=', re.IGNORECASE)

# Turno sem tools PORQUE a grade está cheia: o modelo, sem saber o motivo, tende
# a inventar a chamada (inclusive como texto). Este aviso explica a ausência e
# pede a proposta de remoção/troca — ver full_grid_creation_blocked().
_FULL_GRID_TEXT_ONLY_NOTE = (
    "\n\n## TURNO SEM FERRAMENTAS (grade cheia)\n\n"
    "A grade está 100% ocupada e o pedido é de criação, então NENHUMA ferramenta foi "
    "liberada neste turno. Não chame ferramenta alguma, nem escreva a chamada como "
    "texto. Responda em 1–2 frases: diga que não há espaço e proponha a menor mudança "
    "concreta (remover ou trocar um cartão existente, citando o label) e pergunte se "
    "pode aplicar."
)


def _looks_like_leaked_tool_call(text: str) -> bool:
    """True se `text` parece ser uma tool call vazada como texto.

    Cobre dois formatos já observados: pseudo-código (`tool_code` + `default_api.`)
    e o bloco de invocação com pipes fullwidth ("DSML"/invoke) que o provider
    openai-compat emite quando não consegue usar function_call estruturada.
    """
    if not text:
        return False
    head = text[:600]
    if _TOOL_CODE_LEAK_RE.match(text[:300]) and 'default_api.' in head:
        return True
    if _DSML_PIPE_RE.search(head) and _DSML_TOOL_WORD_RE.search(head):
        return True
    return bool(_XML_INVOKE_LEAK_RE.search(head))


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


# --- Saúde e failover entre providers -----------------------------------------

def _note_outcome(provider_name: str, *, ok: bool) -> None:
    """Alimenta o circuito do provider; ao abri-lo, avisa o log e o diário de atividade."""
    if ok:
        provider_health.record_success(provider_name)
        return
    if not provider_health.record_failure(provider_name):
        return
    label = PROVIDER_LABELS.get(provider_name, provider_name)
    has_fallback = _fallback_provider_name() is not None
    logger.warning(
        "Circuito do provider '%s' aberto após %s falhas seguidas (%s).",
        provider_name, provider_health.threshold,
        "fallback assume" if has_fallback else "sem fallback configurado",
    )
    detail = f"{label} falhou {provider_health.threshold} vezes seguidas."
    if has_fallback:
        detail += f" O provedor de reserva assume por {int(provider_health.cooldown_s)}s."
    activity_log.record(
        'provider_unstable', 'Provedor de IA instável',
        category='system', severity='warning', detail=detail,
    )


def _plan_failover(stage: str) -> tuple[LLMProvider | None, bool]:
    """(provider de reserva, pular_primário).

    O primário só é pulado com o circuito aberto E um fallback disponível; sem
    alternativa ele continua sendo tentado. O fallback só é instanciado com o
    circuito aberto, então o caminho feliz não paga por isso.
    """
    if not provider_health.is_open(_PROVIDER_NAME):
        return None, False
    fallback = get_fallback_provider()
    if fallback is None:
        return None, False
    logger.warning(
        "Provider '%s' com circuito aberto; indo direto ao fallback '%s' (%s).",
        _PROVIDER_NAME, get_fallback_provider_name(), stage,
    )
    log_event(
        'llm_circuit_skip',
        stage=stage,
        provider=_PROVIDER_NAME,
        fallback_provider=get_fallback_provider_name() or fallback.name,
    )
    return fallback, True


def _note_attempt(provider_name: str, result: dict) -> None:
    """Resultado de `_run_action_attempt` → circuito. Só conta falha do provider
    (exceção/timeout) ou sucesso; vazamento de tool call, bloqueio de segurança e
    afins são problema do modelo/pedido, não do provider, e não mexem no circuito."""
    if result.get('provider_error'):
        _note_outcome(provider_name, ok=False)
    elif result.get('status') != 'error':
        _note_outcome(provider_name, ok=True)


async def _generate_plain(
    *, model: str, system: str, messages: list[dict], temperature: float, timeout: float,
) -> tuple[LLMResponse, str]:
    """Chamada sem tools (geração/refino de HTML) com o mesmo failover do orquestrador.

    Tenta o provider ativo e, se falhar, o de reserva (ordem invertida com o circuito
    aberto). Devolve (resposta, modelo usado); quando nada funciona levanta a exceção
    do provider ativo (ou a última, se ele nem chegou a ser tentado).
    """
    async def attempt(provider: LLMProvider, call_model: str) -> LLMResponse:
        return await asyncio.wait_for(
            provider.generate(
                model=call_model, system=system, messages=messages, temperature=temperature,
            ),
            timeout=timeout,
        )

    fallback, skip_primary = _plan_failover('text')
    primary_exc: Exception | None = None
    last_exc: Exception | None = None

    if not skip_primary:
        try:
            response = await attempt(get_llm_provider(), model)
        except Exception as exc:
            primary_exc = exc
            _note_outcome(_PROVIDER_NAME, ok=False)
        else:
            _note_outcome(_PROVIDER_NAME, ok=True)
            return response, model
        fallback = get_fallback_provider()

    if fallback is not None:
        fb_name = get_fallback_provider_name() or fallback.name
        fb_model = _fallback_provider_model() or _provider_default_model(fb_name)
        try:
            return await attempt(fallback, fb_model), fb_model
        except Exception as exc:
            last_exc = exc

    if skip_primary:  # o primário foi pulado e o reserva falhou: tenta o primário mesmo assim
        try:
            response = await attempt(get_llm_provider(), model)
        except Exception as exc:
            primary_exc = exc
            _note_outcome(_PROVIDER_NAME, ok=False)
        else:
            _note_outcome(_PROVIDER_NAME, ok=True)
            return response, model

    raise primary_exc or last_exc or LLMProviderError("Nenhum provider de LLM disponível.")


async def refine_html_widget(
    html: str, warnings: list[str], timeout: float = 60.0,
) -> tuple[str | None, dict]:
    """
    Pede ao LLM (provider ativo, com o failover de `_generate_plain`) para corrigir um
    HTML cujo linter (html_lint) acusou problemas. Usa o mesmo modelo do gerador
    (`_html_generation_model`). Uma única passada, sem tools. Retorna HTML e
    telemetria da tentativa; em falha o HTML é ``None`` e o chamador mantém o
    original. Não levanta exceção.
    """
    from prompts.html_guide import HTML_PROMPT_VERSION

    telemetry = {
        "model": _html_generation_model(),
        "prompt_version": HTML_PROMPT_VERSION,
        "duration_ms": 0,
        "tokens": usage_from_metadata(None),
        "attempts": 1,
    }
    if not html or not warnings:
        return None, telemetry
    issues = "\n".join(f"- {w}" for w in warnings)
    prompt = f"PROBLEMAS APONTADOS PELO LINTER:\n{issues}\n\nHTML A CORRIGIR:\n{html}"
    t0 = time.perf_counter()
    try:
        resp, telemetry["model"] = await _generate_plain(
            model=telemetry["model"],
            system=_HTML_REFINE_RULES,
            messages=[{'role': 'user', 'content': prompt}],
            temperature=0.2,
            timeout=timeout,
        )
    except Exception as exc:
        telemetry["duration_ms"] = int((time.perf_counter() - t0) * 1000)
        logger.warning('refine_html_widget falhou: %s', exc)
        return None, telemetry
    telemetry["duration_ms"] = int((time.perf_counter() - t0) * 1000)
    telemetry["tokens"] = _usage_from_response(resp)
    out = _strip_code_fence(resp.text or "")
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
    registry = _active_models()
    if override and (not registry or override in registry):
        return override
    if override:
        logger.warning(
            "NEXUS_HTML_MODEL=%r não pertence ao provider '%s' — usando o modelo ativo.",
            override, _PROVIDER_NAME,
        )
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
    if not request.strip():
        return None, telemetry

    system = build_html_generation_prompt(
        current_layout, user_profile,
        brief=brief_for_examples or request,
        columns_override=columns_override,
    )

    t0 = time.perf_counter()
    try:
        resp, telemetry['model'] = await _generate_plain(
            model=telemetry['model'],
            system=system,
            messages=[{'role': 'user', 'content': request}],
            temperature=_HTML_GEN_TEMPERATURE,
            timeout=_HTML_GEN_TIMEOUT,
        )
    except Exception as exc:
        telemetry['duration_ms'] = int((time.perf_counter() - t0) * 1000)
        logger.warning(
            'generate_widget_html falhou (%s): %s — %s',
            telemetry['model'], type(exc).__name__, str(exc)[:150],
        )
        # Falha da CONTA (créditos/chave/cota): o chamador mostra isto no lugar do
        # genérico "tente de novo em instantes", que aqui seria enganoso.
        failure = _provider_failure(exc) if not isinstance(exc, asyncio.TimeoutError) else None
        if failure is not None:
            telemetry['failure_reason'], telemetry['failure_message'] = failure
        return None, telemetry

    telemetry['duration_ms'] = int((time.perf_counter() - t0) * 1000)
    telemetry['tokens'] = _usage_from_response(resp)

    html = _strip_code_fence(resp.text or "")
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
                "Tool '%s' does not start with namespace prefix '%s'. Falling back to action='execute'.", tool_name, prefix
            )

        _tool_name_map[tool_name] = (namespace, action)
        _tool_schemas.append(schema)
        logger.info('Registered tool: %s -> (%s, %s)', tool_name, namespace, action)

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
            logger.info('Registered extra tool: %s -> (%s, %s)', extra_tool_name, namespace, extra_action)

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
        logger.info('Registered meta-tool: %s -> (%s, %s)', schema['name'], namespace, action)

    return _tool_schemas, _tool_name_map


def get_available_tool_names() -> set[str]:
    """Nomes das tools realmente registradas nesta plataforma/runtime."""
    schemas, _ = _load_tool_schemas()
    return {schema['name'] for schema in schemas}


_MAX_RETRIES = 2  # tentativas extras após primeira falha sem output


def _seconds_from_env(name: str, default: float) -> float:
    try:
        value = float(os.getenv(name, ''))
    except ValueError:
        return default
    return value if value > 0 else default


# Prazos. Sem eles, um provider que trava segura o turno (o streaming não tinha
# nenhum) e um provider fora do ar demora minutos até o fallback entrar.
_LLM_TIMEOUT = 90.0  # por tentativa, sem streaming — com o flash GA é folga (o pro-preview levava 90s+)
# Teto de TODAS as tentativas de um turno contra UM provider (e de cada stream).
_TURN_BUDGET_S = _seconds_from_env('NEXUS_LLM_TURN_BUDGET_S', 150.0)
# Máximo de espera por qualquer evento do stream (inclui o primeiro token).
_EVENT_TIMEOUT_S = _seconds_from_env('NEXUS_LLM_EVENT_TIMEOUT_S', 45.0)
_RETRY_BACKOFF_BASE_S = 1.0
_RETRY_BACKOFF_MAX_S = 4.0
_MIN_ATTEMPT_WINDOW_S = 1.0  # menos que isto de orçamento restante não vale uma nova tentativa


def _retry_delay(attempt: int) -> float:
    """Espera antes da próxima tentativa após falha do provider: 1s, 2s, 4s (teto)."""
    return min(_RETRY_BACKOFF_MAX_S, _RETRY_BACKOFF_BASE_S * (2 ** attempt))


async def _with_stream_deadlines(events, *, event_timeout: float, total_timeout: float):
    """Itera `events` limitando a espera por cada evento e a duração total do stream.

    Estoura `asyncio.TimeoutError` — o mesmo sinal que o tratamento de falhas do
    streaming já classifica como TIMEOUT.
    """
    loop = asyncio.get_running_loop()
    deadline = loop.time() + total_timeout
    iterator = events.__aiter__()
    try:
        while True:
            limit = min(event_timeout, deadline - loop.time())
            if limit <= 0:
                raise asyncio.TimeoutError()
            try:
                event = await asyncio.wait_for(iterator.__anext__(), timeout=limit)
            except StopAsyncIteration:
                return
            yield event
    finally:
        aclose = getattr(iterator, 'aclose', None)
        if aclose is not None:
            await aclose()

_BILLING_MARKERS = ('402', 'payment required', 'credits are depleted', 'insufficient_quota', 'insufficient balance', 'billing')
_AUTH_MARKERS = ('401', 'unauthorized', 'api key not valid', 'invalid api key', 'api_key_invalid', 'permission_denied')
_RATE_LIMIT_MARKERS = ('429', 'resource_exhausted', 'rate limit', 'too many requests')


def _provider_failure(exc: BaseException) -> tuple[str, str] | None:
    """Falhas da CONTA do provider (créditos, chave, cota): nenhuma nova tentativa
    ou troca de modelo resolve. Devolve (reason, mensagem ao usuário) ou None."""
    text = str(exc).lower()
    if any(marker in text for marker in _BILLING_MARKERS):
        return 'BILLING', (
            "Os créditos do provedor de IA acabaram, então não consigo responder agora. "
            "Recarregue os créditos ou troque o provedor em Configurações → Modelo de IA."
        )
    if any(marker in text for marker in _AUTH_MARKERS):
        return 'AUTH', (
            "O provedor de IA recusou a chave de acesso. "
            "Confira a chave ou troque o provedor em Configurações → Modelo de IA."
        )
    if any(marker in text for marker in _RATE_LIMIT_MARKERS):
        return 'RATE_LIMIT', (
            "Atingi o limite de uso do provedor de IA por agora. "
            "Espere um minuto e tente de novo, ou troque o provedor em Configurações → Modelo de IA."
        )
    return None
_ORCHESTRATION_TEMPERATURE = 0.0

# Alguns backends do OpenCode Go rejeitam requisições com muitas tools
# (deepseek-v4-flash: HTTP 400 acima de ~16 — issue anomalyco/opencode#43378).
# O Nexus registra 19 tools; o seletor normalmente reduz, mas isto garante o teto.
_MAX_TOOLS_PER_PROVIDER: dict[str, int] = {'opencode_go': 16}


def _cap_tool_schemas(
    schemas: list[dict],
    provider_name: str,
    *priority_sets: set[str] | None,
) -> tuple[list[dict], list[str]]:
    """Limita o número de schemas enviados ao teto do provider.

    Mantém primeiro as tools obrigatórias/forçadas (prioridade) e depois na ordem
    do seletor. Retorna (schemas, nomes_omitidos).
    """
    limit = _MAX_TOOLS_PER_PROVIDER.get(provider_name)
    if not limit or len(schemas) <= limit:
        return schemas, []
    priority: set[str] = set()
    for names in priority_sets:
        priority |= set(names or ())
    ordered = (
        [schema for schema in schemas if schema['name'] in priority]
        + [schema for schema in schemas if schema['name'] not in priority]
    )
    return ordered[:limit], [schema['name'] for schema in ordered[limit:]]

_FINISH_REASON_MESSAGES: dict[str, str] = {
    "SAFETY": "Solicitação bloqueada pelos filtros de segurança do modelo. Tente reformular o comando.",
    "RECITATION": "Solicitação bloqueada por filtros de reprodução de conteúdo. Tente reformular.",
}


async def _run_action_attempt(
    provider: LLMProvider,
    provider_name: str,
    initial_model: str,
    history: list,
    current_layout: dict | None = None,
    user_profile: dict | None = None,
    required_tool_names: set[str] | None = None,
    forced_tool_names: set[str] | None = None,
    orchestration_context: str = "",
    typesafe_signals=None,
    use_full_selection: bool = False,
) -> dict:
    """
    Um ciclo completo de orquestração contra UM provider (com retry e fallback de
    modelo dentro dele). `get_action_from_history` chama isto para o provider
    ativo e, se falhar de vez, uma segunda vez para o provider de fallback.

    user_profile (opcional): perfil ativo do usuário; quando não-neutro, é injetado
    no fim do system prompt para adaptar decisões estéticas dos widgets gerados.

    use_full_selection: ignora o seletor e envia TODAS as tools do registry (ainda
    limitadas pelo teto do provider). Usado como recuperação quando o modelo tentou
    uma tool que o seletor escondeu — segurança preservada, pois só entram tools
    registradas.
    """
    schemas, tool_name_map = _load_tool_schemas()
    available_names = {schema['name'] for schema in schemas}
    if forced_tool_names is not None:
        wanted = forced_tool_names & available_names
        selected_schemas = [schema for schema in schemas if schema['name'] in wanted]
    elif use_full_selection:
        selected_schemas = list(schemas)
    else:
        selected_schemas = select_tool_schemas(
            schemas, history, current_layout, typesafe=typesafe_signals,
        )
        required = (required_tool_names or set()) & available_names
        selected_names = {schema['name'] for schema in selected_schemas}
        if required - selected_names:
            selected_schemas = [
                schema for schema in schemas
                if schema['name'] in selected_names | required
            ]
    selected_schemas, dropped_tools = _cap_tool_schemas(
        selected_schemas, provider_name, required_tool_names, forced_tool_names,
    )
    if dropped_tools:
        logger.warning(
            f"Provider '{provider_name}' aceita até {_MAX_TOOLS_PER_PROVIDER[provider_name]} tools; "
            f"omitindo {len(dropped_tools)}: {dropped_tools}"
        )
    selected_tool_names = [schema['name'] for schema in selected_schemas]
    provider_tools = [ToolSpec.from_schema_dict(schema) for schema in selected_schemas] or None
    forced_names = sorted((forced_tool_names or set()) & available_names)
    # O reparo recebe uma lista fechada de funções e precisa retornar uma delas
    # ("required"). Nos demais turnos, "auto" preserva a conversa natural e
    # perguntas de esclarecimento.
    tool_choice = 'required' if forced_names else 'auto'
    logger.info(
        f"Tool selection: {len(selected_schemas)}/{len(schemas)} schemas -> "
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
    if not selected_schemas and full_grid_creation_blocked(history, current_layout):
        full_system_prompt += _FULL_GRID_TEXT_ONLY_NOTE

    response: LLMResponse | None = None
    t_llm_start = time.perf_counter()
    tokens_in = 0
    tokens_out = 0
    text_response = None
    terminal_error: str | None = None

    fallback_model = _fallback_model_for(provider_name)  # pode ser None: sem fallback de modelo
    model = initial_model
    retry_count = 0
    provider_error = False  # a falha terminal veio do provider (exceção/timeout), não do modelo

    t_budget_start = time.monotonic()  # relógio próprio: t_llm_ms usa perf_counter

    def _turn_time_left() -> float:
        return _TURN_BUDGET_S - (time.monotonic() - t_budget_start)

    for attempt in range(_MAX_RETRIES + 1):
        try:
            # Provider async para não bloquear o event loop do Socket.IO durante a chamada.
            # Sem isso, o backend trava enquanto o LLM processa e os clientes desconectam.
            response = await asyncio.wait_for(
                provider.generate(
                    model=model,
                    system=full_system_prompt,
                    messages=history,
                    tools=provider_tools,
                    temperature=(
                        _ORCHESTRATION_TEMPERATURE
                        if required_tool_names or forced_names else 0.3
                    ),
                    tool_choice=tool_choice,
                ),
                timeout=max(_MIN_ATTEMPT_WINDOW_S, min(_LLM_TIMEOUT, _turn_time_left())),
            )
        except Exception as exc:
            is_timeout = isinstance(exc, asyncio.TimeoutError) or 'timeout' in str(exc).lower()
            reason = 'TIMEOUT' if is_timeout else type(exc).__name__
            logger.warning(
                f"Tentativa {attempt + 1}/{_MAX_RETRIES + 1} falhou no modelo '{model}': "
                f"{reason} — {str(exc)[:150]}"
            )
            account_failure = None if is_timeout else _provider_failure(exc)
            if account_failure is not None:
                terminal_error, text_response = account_failure
                provider_error = True
                response = None
                break
            if attempt < _MAX_RETRIES and _turn_time_left() > _MIN_ATTEMPT_WINDOW_S:
                # Fallback automático: se o modelo ativo falhou/travou, cai para o GA rápido.
                if fallback_model and model != fallback_model:
                    logger.info("Fallback de modelo: '%s' -> '%s'", model, fallback_model)
                    model = fallback_model
                retry_count += 1
                delay = _retry_delay(attempt)
                log_event(
                    'llm_retry',
                    attempt=attempt + 1,
                    retry_count=retry_count,
                    reason=reason,
                    initial_model=initial_model,
                    model=model,
                    fallback_used=model != initial_model,
                    delay_s=delay,
                )
                await asyncio.sleep(delay)
                continue
            # Mensagem ao usuário SEM internals (modelo/config/exceção) — detalhes já
            # estão no log/telemetria acima.
            text_response = (
                "Isso demorou mais que o normal e eu cancelei. Pode tentar de novo?" if is_timeout
                else "Não consegui concluir agora — tive um problema ao gerar a resposta. Tente de novo em instantes."
            )
            terminal_error = reason
            provider_error = True
            response = None
            break

        tokens_in = response.tokens_in or 0
        tokens_out = response.tokens_out or 0

        text_response = response.text

        # Tool call vazada como pseudo-código em vez de function_call estruturada
        # (ver _looks_like_leaked_tool_call) — trata como falha, NUNCA como resposta válida.
        if not response.tool_calls and text_response and _looks_like_leaked_tool_call(text_response):
            logger.warning(
                f"Tentativa {attempt + 1}/{_MAX_RETRIES + 1}: tool call vazada como texto pelo "
                f"modelo '{model}' (padrão tool_code/default_api) — descartando e tentando de novo."
            )
            if attempt < _MAX_RETRIES:
                if fallback_model and model != fallback_model:
                    model = fallback_model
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
        if response.tool_calls or text_response:
            break

        # sem output — diagnosticar e decidir se tenta de novo
        finish_reason = response.finish_reason or "NO_CANDIDATES"
        logger.warning(
            f"Tentativa {attempt + 1}/{_MAX_RETRIES + 1}: provider retornou output vazio. "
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
            if fallback_model and model != fallback_model:
                model = fallback_model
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

    if response and response.tool_calls:
        for call in response.tool_calls:
            mapping = tool_name_map.get(call.name)
            if not mapping or call.name not in selected_tool_names:
                logger.warning("Provider returned a tool not offered in this turn: '%s'. Rejecting batch.", call.name)
                terminal_error = 'UNSELECTED_TOOL'
                text_response = 'Não consegui montar esse pedido corretamente. Pode reformular o que deseja fazer?'
                fc_list = []
                break
            namespace, action = mapping
            fc_list.append({
                "plugin": namespace,
                "action": action,
                "args": call.args or {},
            })
            logger.info('Provider chose tool: %s with args: %s', call.name, call.args)
    elif text_response:
        logger.info('Provider responded with text only: %s', text_response)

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
        "provider": provider_name,
        "fallback_used": model != initial_model,
        "retry_count": retry_count,
        "tools_sent": selected_tool_names,
    }
    if terminal_error:
        result["message"] = text_response
        result["error_reason"] = terminal_error
        if provider_error:
            result["provider_error"] = True
    return result


async def get_action_from_history(
    history: list,
    current_layout: dict | None = None,
    user_profile: dict | None = None,
    required_tool_names: set[str] | None = None,
    forced_tool_names: set[str] | None = None,
    orchestration_context: str = "",
) -> dict:
    """
    Orquestra com o provider ativo e, se ele falhar de vez, tenta uma vez o
    provider de fallback (NEXUS_LLM_FALLBACK_PROVIDER). Retorna os function calls
    resolvidos e o texto, sem executá-los. Contrato inalterado para o chat_service.
    """
    if _provider_missing_key():
        raise ValueError("Gemini API key is not configured.")

    typesafe_signals = None
    if forced_tool_names is None:
        typesafe_signals = await judge_turn(history, current_layout)

    async def run_primary(**extra) -> dict:
        outcome = await _run_action_attempt(
            get_llm_provider(), _PROVIDER_NAME, _current_model,
            history, current_layout, user_profile,
            required_tool_names, forced_tool_names, orchestration_context,
            typesafe_signals, **extra,
        )
        outcome.setdefault('provider', _PROVIDER_NAME)
        outcome['fallback_provider_used'] = False
        _note_attempt(_PROVIDER_NAME, outcome)
        return outcome

    # Circuito aberto + fallback disponível: não paga o timeout do primário de novo.
    fallback_provider, skip_primary = _plan_failover('action')
    if skip_primary:
        result = {
            'status': 'error', 'error_reason': 'CIRCUIT_OPEN', 't_llm_ms': 0,
            'retry_count': 0, 'initial_model': _current_model,
        }
    else:
        result = await run_primary()

    # O seletor pode ter escondido exatamente a tool que o modelo precisava
    # (ex.: "grandão" sem palavra de geometria reconhecida). Em vez de derrubar o
    # turno, refaz UMA vez com todas as tools do registry — o teto do provider
    # continua valendo e nenhuma tool fora do registry entra.
    if result.get('status') == 'error' and result.get('error_reason') == 'UNSELECTED_TOOL':
        logger.warning("Tool fora da seleção; refazendo o turno com todas as tools do registry.")
        log_event(
            'llm_selection_recovery',
            tools_sent=result.get('tools_sent'),
        )
        recovered = await run_primary(use_full_selection=True)
        recovered['t_llm_ms'] = int(result.get('t_llm_ms') or 0) + int(recovered.get('t_llm_ms') or 0)
        recovered['retry_count'] = int(result.get('retry_count') or 0) + 1 + int(recovered.get('retry_count') or 0)
        recovered['selection_recovered'] = True
        if recovered.get('status') != 'error':
            return recovered
        result = recovered

    if result.get('status') != 'error':
        return result

    fallback_provider = fallback_provider or get_fallback_provider()
    if fallback_provider is None:
        return result

    fb_name = get_fallback_provider_name() or fallback_provider.name
    fb_model = _fallback_provider_model() or _provider_default_model(fb_name)
    logger.warning(
        f"Provider '{_PROVIDER_NAME}' falhou ({result.get('error_reason')}); "
        f"tentando fallback '{fb_name}'."
    )
    fb_result = await _run_action_attempt(
        fallback_provider, fb_name, fb_model,
        history, current_layout, user_profile,
        required_tool_names, forced_tool_names, orchestration_context,
        typesafe_signals,
    )
    primary_ms = int(result.get('t_llm_ms') or 0)
    fb_result['t_llm_ms'] = primary_ms + int(fb_result.get('t_llm_ms') or 0)
    fb_result['retry_count'] = (
        int(result.get('retry_count') or 0) + 1 + int(fb_result.get('retry_count') or 0)
    )
    fb_result['initial_model'] = result.get('initial_model') or _current_model
    fb_result['initial_provider'] = _PROVIDER_NAME
    fb_result['fallback_used'] = True
    fb_result['fallback_provider_used'] = True
    if fb_result.get('status') == 'error':
        logger.error(
            f"Fallback provider '{fb_name}' também falhou: {fb_result.get('error_reason')}"
        )
        if skip_primary:
            # O primário foi pulado e o reserva falhou: tenta o primário mesmo assim
            # (o circuito pode estar velho) e devolve o erro DELE, o provider escolhido.
            last = await run_primary()
            last['t_llm_ms'] = int(fb_result.get('t_llm_ms') or 0) + int(last.get('t_llm_ms') or 0)
            last['retry_count'] = int(fb_result.get('retry_count') or 0) + int(last.get('retry_count') or 0)
            return last
    return fb_result


async def _stream_with_provider(
    provider: LLMProvider,
    provider_name: str,
    initial_model: str,
    history: list,
    current_layout: dict | None = None,
    user_profile: dict | None = None,
    required_tool_names: set[str] | None = None,
    forced_tool_names: set[str] | None = None,
    orchestration_context: str = "",
    typesafe_signals=None,
    use_full_selection: bool = False,
):
    """
    Streaming contra UM provider (com retry e fallback de modelo dentro dele).
    Emite 'text' e, ao final, 'complete'; em falha terminal emite 'error' e encerra.

    use_full_selection: mesma recuperação do caminho não-streaming — reenvia todas
    as tools do registry quando o modelo tenta uma tool que o seletor escondeu.
    """
    schemas, tool_name_map = _load_tool_schemas()
    available_names = {schema['name'] for schema in schemas}
    if forced_tool_names is not None:
        wanted = forced_tool_names & available_names
        selected_schemas = [schema for schema in schemas if schema['name'] in wanted]
    elif use_full_selection:
        selected_schemas = list(schemas)
    else:
        selected_schemas = select_tool_schemas(
            schemas, history, current_layout, typesafe=typesafe_signals,
        )
        required = (required_tool_names or set()) & available_names
        selected_names = {schema['name'] for schema in selected_schemas}
        if required - selected_names:
            selected_schemas = [
                schema for schema in schemas
                if schema['name'] in selected_names | required
            ]
    selected_schemas, dropped_tools = _cap_tool_schemas(
        selected_schemas, provider_name, required_tool_names, forced_tool_names,
    )
    if dropped_tools:
        logger.warning(
            f"Provider '{provider_name}' aceita até {_MAX_TOOLS_PER_PROVIDER[provider_name]} tools; "
            f"omitindo {len(dropped_tools)}: {dropped_tools}"
        )
    selected_tool_names = [schema['name'] for schema in selected_schemas]
    provider_tools = [ToolSpec.from_schema_dict(schema) for schema in selected_schemas] or None
    forced_names = sorted((forced_tool_names or set()) & available_names)
    # No reparo, "required" limita o retorno às funções faltantes;
    # no fluxo normal "auto" mantém respostas conversacionais.
    tool_choice = 'required' if forced_names else 'auto'
    _stream_logger.info(
        f"Tool selection: {len(selected_schemas)}/{len(schemas)} schemas -> "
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
    if not selected_schemas and full_grid_creation_blocked(history, current_layout):
        full_system_prompt += _FULL_GRID_TEXT_ONLY_NOTE

    accumulated_text = ""
    accumulated_fc: list[dict] = []
    tokens_in = 0
    tokens_out = 0

    _MAX_STREAM_ATTEMPTS = 2  # modelo ativo + 1 fallback (cobre falha ao conectar E tool-call vazada)
    _LEAK_BUFFER_MIN = 40     # chars retidos antes de emitir, aguardando decidir se é leak

    t0 = time.perf_counter()
    fallback_model = _fallback_model_for(provider_name)
    model = initial_model  # pode cair para fallback_model em falha/leak
    retry_count = 0

    def _stream_error_chunk(content: str, reason: str, *, provider_error: bool = False) -> dict:
        chunk = {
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
        if provider_error:  # falha do provider (exceção/timeout) — alimenta o circuito
            chunk["provider_error"] = True
        return chunk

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

        received_output = False
        stream_exception: Exception | None = None
        try:
            async for event in _with_stream_deadlines(
                provider.stream(
                    model=model,
                    system=full_system_prompt,
                    messages=history,
                    tools=provider_tools,
                    temperature=(
                        _ORCHESTRATION_TEMPERATURE
                        if required_tool_names or forced_names else 0.3
                    ),
                    tool_choice=tool_choice,
                ),
                event_timeout=_EVENT_TIMEOUT_S,
                total_timeout=_TURN_BUDGET_S,
            ):
                if event['type'] == 'complete':
                    final_response = event['response']
                    tokens_in = final_response.tokens_in or tokens_in
                    tokens_out = final_response.tokens_out or tokens_out
                    for call in final_response.tool_calls:
                        received_output = True
                        mapping = tool_name_map.get(call.name)
                        if not mapping or call.name not in selected_tool_names:
                            _stream_logger.warning("tool not offered in this turn: '%s'.", call.name)
                            if not use_full_selection:
                                log_event(
                                    'llm_selection_recovery',
                                    tools_sent=selected_tool_names,
                                    stream=True,
                                )
                                recovered = await _run_action_attempt(
                                    provider, provider_name, model,
                                    history, current_layout, user_profile,
                                    required_tool_names, forced_tool_names,
                                    orchestration_context, typesafe_signals,
                                    use_full_selection=True,
                                )
                                if recovered.get('status') != 'error':
                                    recovered['selection_recovered'] = True
                                    yield {"type": "complete", "result": recovered}
                                    return
                            yield _stream_error_chunk(
                                'Não consegui montar esse pedido corretamente. Pode reformular o que deseja fazer?',
                                'UNSELECTED_TOOL',
                            )
                            return
                        if mapping:
                            ns, action = mapping
                            entry = {"plugin": ns, "action": action, "args": call.args or {}}
                            if entry not in accumulated_fc:
                                accumulated_fc.append(entry)
                                _stream_logger.info('tool call: %s -> %s.%s', call.name, ns, action)
                    continue

                if event['type'] != 'text':
                    continue

                text = event['content']
                received_output = True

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
            _stream_logger.exception('erro durante o streaming')

        if stream_exception is not None:
            account_failure = None if received_output else _provider_failure(stream_exception)
            if account_failure is not None:
                reason, message = account_failure
                _stream_logger.warning("falha da conta do provider no modelo '%s': %s — sem novas tentativas", model, reason)
                yield _stream_error_chunk(message, reason, provider_error=True)
                return
            if not received_output and attempt < _MAX_STREAM_ATTEMPTS - 1:
                # Falha antes de qualquer saída (equivale ao antigo "falha ao iniciar"):
                # tenta de novo, caindo para o fallback de modelo.
                is_timeout = isinstance(stream_exception, asyncio.TimeoutError) or 'timeout' in str(stream_exception).lower()
                reason = 'TIMEOUT' if is_timeout else type(stream_exception).__name__
                _stream_logger.warning(
                    "falha ao iniciar no modelo '%s': %s — %s",
                    model, reason, str(stream_exception)[:150],
                )
                if fallback_model and model != fallback_model:
                    _stream_logger.info("fallback de modelo: '%s' -> '%s'", model, fallback_model)
                    model = fallback_model
                retry_count += 1
                log_event(
                    'llm_retry',
                    attempt=attempt + 1,
                    retry_count=retry_count,
                    reason=reason,
                    initial_model=initial_model,
                    model=model,
                    fallback_used=model != initial_model,
                    delay_s=0,
                )
                continue

            if not received_output:
                # Tentativas esgotadas sem nenhuma saída — erro amigável, sem internals.
                err_str = str(stream_exception)
                if isinstance(stream_exception, asyncio.TimeoutError) or 'timeout' in err_str.lower():
                    yield _stream_error_chunk(
                        "Isso demorou mais que o normal. Pode tentar de novo?",
                        'TIMEOUT',
                        provider_error=True,
                    )
                elif "503" in err_str or "high demand" in err_str or "UNAVAILABLE" in err_str:
                    yield _stream_error_chunk(
                        "Estou com alta demanda neste momento. Aguarde alguns segundos e tente novamente.",
                        type(stream_exception).__name__,
                        provider_error=True,
                    )
                else:
                    yield _stream_error_chunk(
                        "Tive um problema inesperado ao gerar a resposta. Tente novamente.",
                        type(stream_exception).__name__,
                        provider_error=True,
                    )
                return

            # Mesmo que algum texto/tool call já tenha chegado, a tentativa é
            # incompleta. Nunca transforme um stream interrompido em ``complete``:
            # isso poderia executar apenas parte de um lote composto.
            accumulated_text = ""
            accumulated_fc = []
            yield _stream_error_chunk(
                "Tive um problema no meio da resposta. Pode tentar de novo?",
                type(stream_exception).__name__,
                provider_error=True,
            )
            return

        if leak_detected:
            _stream_logger.warning(
                "tool call vazada como texto pelo modelo '%s' (padrão tool_code/default_api) — descartando tentativa.", model
            )
            if attempt < _MAX_STREAM_ATTEMPTS - 1:
                if fallback_model and model != fallback_model:
                    _stream_logger.info("fallback de modelo (tool_code leak): '%s' -> '%s'", model, fallback_model)
                    model = fallback_model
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
            "provider": provider_name,
            "fallback_used": model != initial_model,
            "retry_count": retry_count,
            "tools_sent": selected_tool_names,
        },
    }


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
    Produz dicts com type='text' (chunk de texto) e type='complete' (resultado final).

    Se o provider ativo falhar de vez ANTES de emitir qualquer saída, tenta uma
    vez o provider de fallback. Uma vez emitido texto, não há troca (evita juntar
    duas respostas) — a falha continua sendo terminal.
    """
    if _provider_missing_key():
        yield {"type": "error", "content": "Gemini API key não configurada."}
        return

    typesafe_signals = None
    if forced_tool_names is None:
        typesafe_signals = await judge_turn(history, current_layout)

    def primary_stream():
        return _stream_with_provider(
            get_llm_provider(), _PROVIDER_NAME, _current_model,
            history, current_layout, user_profile,
            required_tool_names, forced_tool_names, orchestration_context,
            typesafe_signals,
        )

    # Circuito aberto + fallback disponível: não paga o timeout do primário de novo.
    fallback_provider, skip_primary = _plan_failover('stream')
    emitted = False
    primary_error: dict | None = None
    if skip_primary:
        primary_error = {
            'type': 'error', 'content': '', 'error_reason': 'CIRCUIT_OPEN',
            'initial_model': _current_model,
        }
    else:
        async for event in primary_stream():
            if event['type'] == 'error':
                primary_error = event
                break
            emitted = True
            yield event
            if event['type'] == 'complete':
                _note_outcome(_PROVIDER_NAME, ok=True)
                return
        if primary_error is not None and primary_error.get('provider_error'):
            _note_outcome(_PROVIDER_NAME, ok=False)

    if emitted:
        fallback_provider = None
    elif fallback_provider is None:
        fallback_provider = get_fallback_provider()
    if primary_error is None or fallback_provider is None:
        if primary_error is not None:
            yield primary_error
        return

    fb_name = get_fallback_provider_name() or fallback_provider.name
    fb_model = _fallback_provider_model() or _provider_default_model(fb_name)
    _stream_logger.warning(
        f"provider '{_PROVIDER_NAME}' falhou ({primary_error.get('error_reason')}); "
        f"tentando fallback '{fb_name}'."
    )
    fb_error: dict | None = None
    fb_emitted = False
    async for event in _stream_with_provider(
        fallback_provider, fb_name, fb_model,
        history, current_layout, user_profile,
        required_tool_names, forced_tool_names, orchestration_context,
        typesafe_signals,
    ):
        if event['type'] == 'error':
            fb_error = event
            break
        if event['type'] == 'complete':
            result = event.get('result') or {}
            result['initial_model'] = primary_error.get('initial_model') or _current_model
            result['initial_provider'] = _PROVIDER_NAME
            result['fallback_used'] = True
            result['fallback_provider_used'] = True
            event['result'] = result
        fb_emitted = True
        yield event
        if event['type'] == 'complete':
            return

    _stream_logger.error(f"fallback provider '{fb_name}' também falhou: {(fb_error or {}).get('error_reason')}")
    if skip_primary and not fb_emitted:
        # O primário foi pulado e o reserva falhou antes de emitir qualquer coisa: tenta
        # o primário mesmo assim (o circuito pode estar velho) e entrega o erro DELE.
        last_error: dict | None = None
        async for event in primary_stream():
            if event['type'] == 'error':
                last_error = event
                break
            yield event
            if event['type'] == 'complete':
                _note_outcome(_PROVIDER_NAME, ok=True)
                return
        if last_error is not None and last_error.get('provider_error'):
            _note_outcome(_PROVIDER_NAME, ok=False)
        yield last_error or fb_error or primary_error
        return
    yield fb_error or primary_error
